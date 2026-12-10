"""Tests for the ISAPI helpers."""

from __future__ import annotations

import pytest

from custom_components.hikvision_live.hikvision import (
    HikvisionError,
    build_base_url,
    build_rtsp_url,
    parse_channels,
    parse_device_info,
    parse_host_input,
    stream_channel_id,
)

DEVICE_INFO_XML = """<?xml version="1.0" encoding="UTF-8"?>
<DeviceInfo xmlns="http://www.hikvision.com/ver20/XMLSchema" version="2.0">
<deviceName>Front door</deviceName>
<deviceID>88</deviceID>
<deviceDescription>IPCamera</deviceDescription>
<deviceLocation>gate</deviceLocation>
<systemContact>admin</systemContact>
<model>DS-2CD2143G2-I</model>
<serialNumber>DS-2CD2143G2-123456</serialNumber>
<macAddress>44:19:b6:00:11:22</macAddress>
<firmwareVersion>V5.7.3</firmwareVersion>
<deviceType>IPCamera</deviceType>
</DeviceInfo>
"""

CHANNELS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<StreamingChannelList xmlns="http://www.hikvision.com/ver20/XMLSchema" version="2.0">
<StreamingChannel>
<id>101</id>
<channelName>Front door</channelName>
<enabled>true</enabled>
<Video><videoCodecType>H.264</videoCodecType></Video>
</StreamingChannel>
<StreamingChannel>
<id>102</id>
<channelName>Front door</channelName>
<enabled>true</enabled>
<Video><videoCodecType>H.264</videoCodecType></Video>
</StreamingChannel>
<StreamingChannel>
<id>201</id>
<channelName>Garage</channelName>
<enabled>true</enabled>
<Video><videoCodecType>H.264</videoCodecType></Video>
</StreamingChannel>
<StreamingChannel>
<id>301</id>
<channelName>Off camera</channelName>
<enabled>false</enabled>
<Video><videoCodecType>H.264</videoCodecType></Video>
</StreamingChannel>
</StreamingChannelList>
"""


def test_parse_device_info() -> None:
    """Read the device name, model, serial and firmware."""
    device = parse_device_info(DEVICE_INFO_XML)
    assert device.name == "Front door"
    assert device.model == "DS-2CD2143G2-I"
    assert device.serial == "DS-2CD2143G2-123456"
    assert device.firmware == "V5.7.3"


def test_parse_device_info_without_serial() -> None:
    """Fall back to the model when the name is missing."""
    device = parse_device_info(
        "<DeviceInfo><model>DS-2CD</model><serialNumber> </serialNumber></DeviceInfo>"
    )
    assert device.name == "DS-2CD"
    assert device.serial is None


def test_parse_channels_keeps_enabled_main_streams() -> None:
    """List enabled main stream channels only, in order."""
    channels = parse_channels(CHANNELS_XML)
    assert [(channel.id, channel.name) for channel in channels] == [
        ("101", "Front door"),
        ("201", "Garage"),
    ]


def test_parse_channels_without_namespace() -> None:
    """Accept XML without a namespace and a missing channel name."""
    channels = parse_channels(
        "<StreamingChannelList><StreamingChannel><id>101</id></StreamingChannel>"
        "</StreamingChannelList>"
    )
    assert channels[0].name == "Camera 1"


def test_parse_channels_bad_xml() -> None:
    """Raise a clear error on invalid XML."""
    with pytest.raises(HikvisionError):
        parse_channels("<StreamingChannelList>")


@pytest.mark.parametrize(
    ("channel_id", "stream", "expected"),
    [
        ("101", "main", "101"),
        ("101", "sub", "102"),
        ("201", "main", "201"),
        ("201", "sub", "202"),
        ("1", "main", "1"),
    ],
)
def test_stream_channel_id(channel_id: str, stream: str, expected: str) -> None:
    """Map a main channel ID to the requested stream."""
    assert stream_channel_id(channel_id, stream) == expected


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("192.168.1.64", ("192.168.1.64", None)),
        ("192.168.1.64:8000", ("192.168.1.64", 8000)),
        ("http://192.168.1.64", ("192.168.1.64", None)),
        ("https://192.168.1.64:8443/", ("192.168.1.64", 8443)),
        ("  camera.local  ", ("camera.local", None)),
        ("2001:db8::1", ("2001:db8::1", None)),
        ("[2001:db8::1]:8000", ("2001:db8::1", 8000)),
    ],
)
def test_parse_host_input(typed: str, expected: tuple[str, int | None]) -> None:
    """Accept addresses with a scheme, a port or brackets."""
    assert parse_host_input(typed) == expected


def test_build_base_url() -> None:
    """Hide the default port and keep a custom port."""
    assert build_base_url("192.168.1.64", 80, False) == "http://192.168.1.64"
    assert build_base_url("192.168.1.64", 8000, False) == "http://192.168.1.64:8000"
    assert build_base_url("192.168.1.64", 443, True) == "https://192.168.1.64"


def test_build_rtsp_url_encodes_credentials() -> None:
    """Encode special characters in the user name and the password."""
    url = build_rtsp_url("192.168.1.64", 554, "admin", "p@ss:word", "101", "sub")
    assert url == "rtsp://admin:p%40ss%3Aword@192.168.1.64:554/Streaming/Channels/102"


def test_build_rtsp_url_ipv6() -> None:
    """Put brackets around an IPv6 address."""
    url = build_rtsp_url("2001:db8::1", 554, "admin", "secret", "101", "main")
    assert url == "rtsp://admin:secret@[2001:db8::1]:554/Streaming/Channels/101"
