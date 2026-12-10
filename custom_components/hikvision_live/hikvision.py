"""Client and parsers for the Hikvision ISAPI protocol.

The integration only needs a small part of ISAPI: the device information, the
list of streaming channels, a JPEG snapshot and the RTSP address of the live
stream. All HTTP requests use HTTP digest authentication, which is the default
on Hikvision cameras and recorders.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote, urlsplit
from xml.etree import ElementTree

try:  # Home Assistant 2026.12 and later ship httpx2
    import httpx2 as httpx
except ImportError:  # Home Assistant 2026.11 and earlier
    import httpx

from homeassistant.core import HomeAssistant
from homeassistant.helpers.httpx_client import get_async_client

from .const import (
    DEFAULT_PORT,
    ISAPI_DEVICE_INFO,
    ISAPI_PICTURE,
    ISAPI_STREAMING_CHANNELS,
    REQUEST_TIMEOUT,
    RTSP_PATH,
    STREAM_SUB,
)

_LOGGER = logging.getLogger(__name__)


class HikvisionError(Exception):
    """Base error for this integration."""


class HikvisionAuthError(HikvisionError):
    """The device rejected the user name or the password."""


class HikvisionConnectionError(HikvisionError):
    """The device did not answer."""


@dataclass(frozen=True, slots=True)
class HikvisionDevice:
    """Information about a camera or recorder."""

    name: str
    model: str | None = None
    serial: str | None = None
    firmware: str | None = None


@dataclass(frozen=True, slots=True)
class HikvisionChannel:
    """One main stream channel of a camera or recorder."""

    id: str
    name: str


def parse_host_input(value: str) -> tuple[str, int | None]:
    """Return the host and the optional port from what the user typed.

    Users often paste "http://192.168.1.64:8000". Accept that and keep the
    port they typed.
    """
    value = value.strip()
    if not value:
        return value, None
    if "://" in value:
        parts = urlsplit(value)
        host = parts.hostname or value
        try:
            port = parts.port
        except ValueError:
            port = None
        return host, port
    value = value.rstrip("/")
    if value.startswith("[") and "]" in value:
        host, _, rest = value[1:].partition("]")
        port_part = rest.lstrip(":")
        return host, int(port_part) if port_part.isdigit() else None
    if value.count(":") == 1:
        host, _, port_part = value.partition(":")
        if port_part.isdigit():
            return host, int(port_part)
    return value, None


def build_base_url(host: str, port: int, use_ssl: bool) -> str:
    """Return the HTTP base URL of the device."""
    scheme = "https" if use_ssl else "http"
    default_port = 443 if use_ssl else DEFAULT_PORT
    host_part = f"[{host}]" if ":" in host else host
    if port == default_port:
        return f"{scheme}://{host_part}"
    return f"{scheme}://{host_part}:{port}"


def stream_channel_id(channel_id: str, stream: str) -> str:
    """Return the ISAPI channel ID of the main or the sub stream."""
    if len(channel_id) > 2 and channel_id[-2:] in ("01", "02"):
        base = channel_id[:-2]
    else:
        base = channel_id
    suffix = "02" if stream == STREAM_SUB else "01"
    return f"{base}{suffix}" if len(channel_id) > 2 else channel_id


def build_rtsp_url(
    host: str,
    port: int,
    username: str,
    password: str,
    channel_id: str,
    stream: str,
) -> str:
    """Return the RTSP URL of a channel, with encoded credentials."""
    host_part = f"[{host}]" if ":" in host else host
    user = quote(username, safe="")
    secret = quote(password, safe="")
    path = RTSP_PATH.format(channel=stream_channel_id(channel_id, stream))
    return f"rtsp://{user}:{secret}@{host_part}:{port}{path}"


def _strip_namespaces(root: ElementTree.Element) -> ElementTree.Element:
    """Remove the XML namespace from all tags."""
    for element in root.iter():
        if isinstance(element.tag, str) and "}" in element.tag:
            element.tag = element.tag.rsplit("}", 1)[1]
    return root


def _parse_xml(text: str) -> ElementTree.Element:
    """Parse XML from the device, without its namespace."""
    try:
        root = ElementTree.fromstring(text.lstrip("\ufeff"))
    except ElementTree.ParseError as err:
        raise HikvisionError(f"The device sent invalid XML: {err}") from err
    return _strip_namespaces(root)


def _get_text(element: ElementTree.Element, path: str) -> str | None:
    """Return the text of a child element, or None."""
    value = element.findtext(path)
    if value is None:
        return None
    value = value.strip()
    return value or None


def parse_device_info(text: str) -> HikvisionDevice:
    """Parse the answer of /ISAPI/System/deviceInfo."""
    root = _parse_xml(text)
    name = _get_text(root, "deviceName") or _get_text(root, "model")
    return HikvisionDevice(
        name=name or "Hikvision camera",
        model=_get_text(root, "model"),
        serial=_get_text(root, "serialNumber"),
        firmware=_get_text(root, "firmwareVersion"),
    )


def parse_channels(text: str) -> list[HikvisionChannel]:
    """Parse the answer of /ISAPI/Streaming/channels.

    Only the enabled main stream channels are returned. A channel ID ends with
    "01" for the main stream and with "02" for the sub stream.
    """
    root = _parse_xml(text)
    channels: list[HikvisionChannel] = []
    for node in root.iter("StreamingChannel"):
        channel_id = _get_text(node, "id")
        if not channel_id or len(channel_id) <= 2 or not channel_id.endswith("01"):
            continue
        enabled = _get_text(node, "enabled")
        if enabled is not None and enabled.lower() in ("false", "0"):
            continue
        try:
            number = int(channel_id) // 100
        except ValueError:
            continue
        name = _get_text(node, "channelName") or f"Camera {number}"
        channels.append(HikvisionChannel(id=channel_id, name=name))
    channels.sort(key=lambda channel: int(channel.id))
    return channels


class HikvisionClient:
    """Small async client for the ISAPI interface of one device."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        host: str,
        port: int = DEFAULT_PORT,
        username: str,
        password: str,
        use_ssl: bool = False,
        verify_ssl: bool = True,
    ) -> None:
        """Set up the client."""
        self.host = host
        self.port = port
        self.base_url = build_base_url(host, port, use_ssl)
        self._username = username
        self._password = password
        self._auth = httpx.DigestAuth(username, password)
        self._client = get_async_client(hass, verify_ssl=verify_ssl)

    def rtsp_url(self, channel_id: str, stream: str, port: int) -> str:
        """Return the RTSP URL of a channel."""
        return build_rtsp_url(
            self.host, port, self._username, self._password, channel_id, stream
        )

    async def _async_get(
        self, path: str, params: Mapping[str, Any] | None = None
    ) -> httpx.Response:
        """Do one authenticated GET request."""
        url = f"{self.base_url}{path}"
        try:
            response = await self._client.get(
                url,
                auth=self._auth,
                params=params,
                timeout=REQUEST_TIMEOUT,
                follow_redirects=True,
            )
        except httpx.TimeoutException as err:
            raise HikvisionConnectionError(
                f"The device at {self.host} did not answer in time"
            ) from err
        except httpx.HTTPError as err:
            raise HikvisionConnectionError(
                f"Cannot connect to the device at {self.host}: {err}"
            ) from err

        if response.status_code in (401, 403):
            raise HikvisionAuthError(
                f"The device at {self.host} rejected the credentials "
                f"(HTTP {response.status_code})"
            )
        if response.status_code >= 400:
            raise HikvisionError(
                f"The device at {self.host} returned HTTP {response.status_code} "
                f"for {path}"
            )
        return response

    async def async_get_device_info(self) -> HikvisionDevice:
        """Return the device information."""
        response = await self._async_get(ISAPI_DEVICE_INFO)
        return parse_device_info(response.text)

    async def async_get_channels(self) -> list[HikvisionChannel]:
        """Return the enabled main stream channels of the device."""
        response = await self._async_get(ISAPI_STREAMING_CHANNELS)
        return parse_channels(response.text)

    async def async_get_picture(
        self, channel_id: str, width: int | None = None, height: int | None = None
    ) -> bytes:
        """Return one JPEG snapshot of a channel."""
        params: dict[str, int] = {}
        if width and height:
            params = {
                "videoResolutionWidth": width,
                "videoResolutionHeight": height,
            }
        response = await self._async_get(
            ISAPI_PICTURE.format(channel=channel_id), params or None
        )
        content_type = response.headers.get("Content-Type", "").lower()
        if "xml" in content_type or "text" in content_type:
            raise HikvisionError("The device sent an error instead of a picture")
        if not response.content:
            raise HikvisionError("The device sent an empty picture")
        return response.content
