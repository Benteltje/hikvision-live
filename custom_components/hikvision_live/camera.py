"""Camera platform for the Hikvision Live View integration."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import override

from homeassistant.components.camera import Camera, CameraEntityFeature
from homeassistant.components.stream import CONF_RTSP_TRANSPORT
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import HikvisionConfigEntry
from .const import (
    CONF_RTSP_PORT,
    CONF_STREAM,
    DEFAULT_RTSP_PORT,
    DEFAULT_STREAM,
    DOMAIN,
    MANUFACTURER,
)
from .hikvision import (
    HikvisionChannel,
    HikvisionClient,
    HikvisionDevice,
    HikvisionError,
)

_LOGGER = logging.getLogger(__name__)

# Do not ask the camera for a new JPEG more than once per second.
MIN_SNAPSHOT_INTERVAL = 1.0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HikvisionConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up one camera entity per channel."""
    data = entry.runtime_data
    stream = entry.options.get(CONF_STREAM, DEFAULT_STREAM)
    rtsp_port = entry.options.get(CONF_RTSP_PORT, DEFAULT_RTSP_PORT)
    single_channel = len(data.channels) == 1
    device_id = entry.unique_id or entry.entry_id

    async_add_entities(
        HikvisionCamera(
            client=data.client,
            device=data.device,
            device_id=device_id,
            channel=channel,
            unique_id=f"{device_id}_{channel.id}",
            entity_name=None if single_channel else channel.name,
            stream=stream,
            rtsp_port=rtsp_port,
        )
        for channel in data.channels
    )


class HikvisionCamera(Camera):
    """A Hikvision camera or one channel of a recorder."""

    _attr_brand = MANUFACTURER
    _attr_has_entity_name = True
    _attr_supported_features = CameraEntityFeature.STREAM

    def __init__(
        self,
        *,
        client: HikvisionClient,
        device: HikvisionDevice,
        device_id: str,
        channel: HikvisionChannel,
        unique_id: str,
        entity_name: str | None,
        stream: str,
        rtsp_port: int,
    ) -> None:
        """Set up the camera entity."""
        super().__init__()
        self._client = client
        self._channel = channel
        self._stream = stream
        self._rtsp_port = rtsp_port
        self._attr_unique_id = unique_id
        self._attr_name = entity_name
        self._attr_model = device.model
        self.content_type = "image/jpeg"
        self._last_image: bytes | None = None
        self._last_image_time = 0.0
        self._image_lock = asyncio.Lock()

        # TCP is more reliable for Hikvision streams than UDP.
        self.stream_options[CONF_RTSP_TRANSPORT] = "tcp"

        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            name=device.name,
            manufacturer=MANUFACTURER,
            model=device.model,
            sw_version=device.firmware,
            serial_number=device.serial,
            configuration_url=client.base_url,
        )

    @property
    @override
    def use_stream_for_stills(self) -> bool:
        """Use the ISAPI JPEG snapshot for still images."""
        return False

    @override
    async def async_camera_image(
        self, width: int | None = None, height: int | None = None
    ) -> bytes | None:
        """Return one JPEG snapshot from the camera."""
        now = time.monotonic()
        async with self._image_lock:
            if (
                self._last_image is not None
                and now - self._last_image_time < MIN_SNAPSHOT_INTERVAL
            ):
                return self._last_image

            try:
                image = await self._client.async_get_picture(
                    self._channel.id, width, height
                )
            except HikvisionError as err:
                _LOGGER.debug(
                    "Cannot get a snapshot from %s: %s", self._channel.name, err
                )
                self._set_available(False)
                return self._last_image

            self._last_image = image
            self._last_image_time = time.monotonic()
            self._set_available(True)
            return image

    def _set_available(self, available: bool) -> None:
        """Update availability, but only when it changed."""
        if self._attr_available == available:
            return
        self._attr_available = available
        if self.entity_id is not None:
            self.async_write_ha_state()

    @override
    async def stream_source(self) -> str | None:
        """Return the RTSP URL of the live stream."""
        return self._client.rtsp_url(self._channel.id, self._stream, self._rtsp_port)
