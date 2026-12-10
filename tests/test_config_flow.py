"""Tests for the config and options flow."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from homeassistant import config_entries
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
)
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.hikvision_live.const import (
    CONF_CHANNELS,
    CONF_STREAM,
    CONF_USE_SSL,
    DOMAIN,
)
from custom_components.hikvision_live.hikvision import (
    HikvisionAuthError,
    HikvisionChannel,
    HikvisionConnectionError,
    HikvisionDevice,
    HikvisionError,
)

DEVICE = HikvisionDevice(
    name="Front door",
    model="DS-2CD2143G2-I",
    serial="DS-2CD2143G2-123456",
    firmware="V5.7.3",
)
CHANNELS = [
    HikvisionChannel(id="101", name="Front door"),
    HikvisionChannel(id="201", name="Garage"),
]
USER_INPUT = {
    CONF_HOST: "http://192.168.1.64:8000",
    CONF_PORT: 80,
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


async def async_start_flow(hass: HomeAssistant) -> dict:
    """Start a user flow and return the form."""
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )


async def test_user_flow_creates_entry(hass: HomeAssistant) -> None:
    """Create one entry with all channels that the device reports."""
    result = await async_start_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    with (
        patch(DEVICE_INFO, AsyncMock(return_value=DEVICE)),
        patch(GET_CHANNELS, AsyncMock(return_value=CHANNELS)),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], USER_INPUT
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Front door"
    assert result["data"][CONF_HOST] == "192.168.1.64"
    assert result["data"][CONF_PORT] == 8000
    assert result["data"][CONF_USERNAME] == "admin"
    assert result["data"][CONF_CHANNELS] == [
        {"id": "101", "name": "Front door"},
        {"id": "201", "name": "Garage"},
    ]


async def test_user_flow_without_channel_list(hass: HomeAssistant) -> None:
    """Use channel 101 when the device refuses the channel list."""
    result = await async_start_flow(hass)

    with (
        patch(DEVICE_INFO, AsyncMock(return_value=DEVICE)),
        patch(GET_CHANNELS, AsyncMock(side_effect=HikvisionError("no rights"))),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], USER_INPUT
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_CHANNELS] == [{"id": "101", "name": "Front door"}]


async def test_user_flow_invalid_auth(hass: HomeAssistant) -> None:
    """Show an error for a wrong password."""
    result = await async_start_flow(hass)

    with patch(DEVICE_INFO, AsyncMock(side_effect=HikvisionAuthError("401"))):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], USER_INPUT
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}


async def test_user_flow_cannot_connect(hass: HomeAssistant) -> None:
    """Show an error when the device does not answer."""
    result = await async_start_flow(hass)

    with patch(
        DEVICE_INFO, AsyncMock(side_effect=HikvisionConnectionError("timeout"))
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], USER_INPUT
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_user_flow_already_configured(hass: HomeAssistant) -> None:
    """Abort when the same device is added twice."""
    with (
        patch(DEVICE_INFO, AsyncMock(return_value=DEVICE)),
        patch(GET_CHANNELS, AsyncMock(return_value=CHANNELS)),
    ):
        first = await async_start_flow(hass)
        first = await hass.config_entries.flow.async_configure(
            first["flow_id"], USER_INPUT
        )
        assert first["type"] is FlowResultType.CREATE_ENTRY

        second = await async_start_flow(hass)
        second = await hass.config_entries.flow.async_configure(
            second["flow_id"], USER_INPUT
        )

    assert second["type"] is FlowResultType.ABORT
    assert second["reason"] == "already_configured"


async def test_options_flow_changes_stream(hass: HomeAssistant) -> None:
    """Store the sub stream option."""
    with (
        patch(DEVICE_INFO, AsyncMock(return_value=DEVICE)),
        patch(GET_CHANNELS, AsyncMock(return_value=CHANNELS)),
        patch(GET_PICTURE, AsyncMock(return_value=b"jpeg")),
    ):
        result = await async_start_flow(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], USER_INPUT
        )
        entry = hass.config_entries.async_entries(DOMAIN)[0]

        result = await hass.config_entries.options.async_init(entry.entry_id)
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "init"

        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_STREAM: "sub", "rtsp_port": 10554}
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {CONF_STREAM: "sub", "rtsp_port": 10554}


async def test_options_flow_form(hass: HomeAssistant) -> None:
    """Show the options form with the current values."""
    with patch(DEVICE_INFO, AsyncMock(return_value=DEVICE)), patch(
        GET_CHANNELS, AsyncMock(return_value=CHANNELS)
    ):
        result = await async_start_flow(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], USER_INPUT
        )

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
