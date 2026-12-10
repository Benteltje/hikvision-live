"""Tests for the camera entity."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from homeassistant import config_entries
from homeassistant.components import camera as camera_component
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
)
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr

from custom_components.hikvision_live.const import (
    CONF_STREAM,
    CONF_USE_SSL,
    DOMAIN,
)
from custom_components.hikvision_live.hikvision import (
    HikvisionChannel,
    HikvisionDevice,
    HikvisionError,
)

JPEG = b"\xff\xd8\xff\xe0fake-jpeg\xff\xd9"
DEVICE = HikvisionDevice(
    name="Front door",
    model="DS-2CD2143G2-I",
    serial="DS-2CD2143G2-123456",
    firmware="V5.7.3",
)
CHANNELS = [HikvisionChannel(id="101", name="Front door")]
USER_INPUT = {
    CONF_HOST: "192.168.1.64",
    CONF_PORT: 8000,
    CONF_USERNAME: "admin",
    CONF_PASSWORD: "p@ss",
    CONF_USE_SSL: False,
    CONF_VERIFY_SSL: True,
}

DEVICE_INFO = (
    "custom_components.hikvision_live.hikvision."
    "HikvisionClient.async_get_device_info"
)
GET_CHANNELS = (
    "custom_components.hikvision_live.hikvision.HikvisionClient.async_get_channels"
)
GET_PICTURE = (
    "custom_components.hikvision_live.hikvision.HikvisionClient.async_get_picture"
)


@pytest.fixture
def picture():
    """Patch the snapshot request for the whole test."""
    mock = AsyncMock(return_value=JPEG)
    with patch(GET_PICTURE, mock):
        yield mock


@pytest.fixture
def device():
    """Patch the device information and the channel list for the whole test."""
    with (
        patch(DEVICE_INFO, AsyncMock(return_value=DEVICE)),
        patch(GET_CHANNELS, AsyncMock(return_value=CHANNELS)),
    ):
        yield


async def async_setup_device(hass: HomeAssistant) -> str:
    """Create the config entry and wait for the camera. Return the entity ID."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()

    assert hass.config_entries.async_entries(DOMAIN)[0].state is ConfigEntryState.LOADED
    return "camera.front_door"


async def test_camera_entity(hass: HomeAssistant, device, picture) -> None:
    """Create one idle camera entity with device information."""
    entity_id = await async_setup_device(hass)
    state = hass.states.get(entity_id)

    assert state is not None
    assert state.state == "idle"
    assert state.attributes["brand"] == "Hikvision"

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert len(devices) == 1
    device_entry = devices[0]
    assert (DOMAIN, entry.unique_id) in device_entry.identifiers
    assert device_entry.model == "DS-2CD2143G2-I"
    assert device_entry.sw_version == "V5.7.3"
    assert device_entry.serial_number == "DS-2CD2143G2-123456"


async def test_stream_source(hass: HomeAssistant, device, picture) -> None:
    """Return the RTSP URL with encoded credentials."""
    entity_id = await async_setup_device(hass)

    source = await camera_component.async_get_stream_source(hass, entity_id)
    assert source == "rtsp://admin:p%40ss@192.168.1.64:554/Streaming/Channels/101"


async def test_snapshot(hass: HomeAssistant, device, picture) -> None:
    """Return the JPEG of the ISAPI snapshot."""
    entity_id = await async_setup_device(hass)

    image = await camera_component.async_get_image(hass, entity_id)
    assert image.content == JPEG
    assert image.content_type == "image/jpeg"
    picture.assert_awaited_once_with("101", None, None)


async def test_snapshot_is_cached(hass: HomeAssistant, device, picture) -> None:
    """Ask the camera at most once per second."""
    entity_id = await async_setup_device(hass)

    await camera_component.async_get_image(hass, entity_id)
    await camera_component.async_get_image(hass, entity_id)

    assert picture.await_count == 1


async def test_snapshot_failure_marks_unavailable(
    hass: HomeAssistant, device, picture
) -> None:
    """Mark the camera unavailable when no snapshot can be read."""
    picture.side_effect = HikvisionError("offline")
    entity_id = await async_setup_device(hass)

    with pytest.raises(HomeAssistantError):
        await camera_component.async_get_image(hass, entity_id)

    assert hass.states.get(entity_id).state == "unavailable"


async def test_sub_stream_option(hass: HomeAssistant, device, picture) -> None:
    """Use the sub stream after the option changes."""
    entity_id = await async_setup_device(hass)
    entry = hass.config_entries.async_entries(DOMAIN)[0]

    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_STREAM: "sub", "rtsp_port": 10554}
    )
    await hass.async_block_till_done()

    source = await camera_component.async_get_stream_source(hass, entity_id)
    assert source == "rtsp://admin:p%40ss@192.168.1.64:10554/Streaming/Channels/102"
