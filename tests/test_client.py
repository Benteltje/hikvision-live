"""Test the ISAPI client against a fake device."""

from __future__ import annotations

import pytest
from aiohttp import web

from homeassistant.core import HomeAssistant

from custom_components.hikvision_live.hikvision import (
    HikvisionAuthError,
    HikvisionClient,
)

JPEG = b"\xff\xd8\xff\xe0fake-jpeg\xff\xd9"

DEVICE_INFO_XML = """<?xml version="1.0" encoding="UTF-8"?>
<DeviceInfo xmlns="http://www.hikvision.com/ver20/XMLSchema" version="2.0">
<deviceName>Front door</deviceName>
<model>DS-2CD2143G2-I</model>
<serialNumber>DS-2CD2143G2-123456</serialNumber>
<firmwareVersion>V5.7.3</firmwareVersion>
</DeviceInfo>
"""

CHANNELS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<StreamingChannelList xmlns="http://www.hikvision.com/ver20/XMLSchema" version="2.0">
<StreamingChannel><id>101</id><channelName>Front door</channelName><enabled>true</enabled></StreamingChannel>
<StreamingChannel><id>102</id><channelName>Front door</channelName><enabled>true</enabled></StreamingChannel>
</StreamingChannelList>
"""

CHALLENGE = 'Digest realm="IP Camera", nonce="abc123", qop="auth"'


async def _start_server(
    reject_auth: bool = False,
) -> tuple[web.AppRunner, int]:
    """Start a small fake ISAPI device and return its runner and port."""

    async def handler(request: web.Request) -> web.Response:
        if reject_auth:
            return web.Response(status=401, headers={"WWW-Authenticate": CHALLENGE})
        if not request.headers.get("Authorization", "").startswith("Digest"):
            return web.Response(status=401, headers={"WWW-Authenticate": CHALLENGE})
        if request.path == "/ISAPI/System/deviceInfo":
            return web.Response(text=DEVICE_INFO_XML, content_type="text/xml")
        if request.path == "/ISAPI/Streaming/channels":
            return web.Response(text=CHANNELS_XML, content_type="text/xml")
        if request.path == "/ISAPI/Streaming/channels/101/picture":
            return web.Response(body=JPEG, content_type="image/jpeg")
        return web.Response(status=404)

    app = web.Application()
    app.router.add_route("*", "/{path:.*}", handler)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    assert site._server is not None
    port = site._server.sockets[0].getsockname()[1]
    return runner, port


async def test_client_reads_device_channels_and_picture(
    hass: HomeAssistant, socket_enabled
) -> None:
    """Do the digest handshake, then read the device data and a snapshot."""
    runner, port = await _start_server()
    try:
        client = HikvisionClient(
            hass, host="127.0.0.1", port=port, username="admin", password="p@ss"
        )
        device = await client.async_get_device_info()
        channels = await client.async_get_channels()
        image = await client.async_get_picture("101")
    finally:
        await runner.cleanup()

    assert device.name == "Front door"
    assert device.serial == "DS-2CD2143G2-123456"
    assert [channel.id for channel in channels] == ["101"]
    assert image == JPEG


async def test_client_reports_bad_credentials(
    hass: HomeAssistant, socket_enabled
) -> None:
    """Raise an auth error when the device refuses the digest credentials."""
    runner, port = await _start_server(reject_auth=True)
    try:
        client = HikvisionClient(
            hass, host="127.0.0.1", port=port, username="admin", password="wrong"
        )
        with pytest.raises(HikvisionAuthError):
            await client.async_get_device_info()
    finally:
        await runner.cleanup()
