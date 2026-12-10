"""Set up the Hikvision Live View integration."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady

from .const import (
    CONF_CHANNELS,
    CONF_USE_SSL,
    DEFAULT_PORT,
    PLATFORMS,
)
from .hikvision import (
    HikvisionAuthError,
    HikvisionChannel,
    HikvisionClient,
    HikvisionDevice,
    HikvisionError,
)

type HikvisionConfigEntry = ConfigEntry[HikvisionData]


@dataclass(slots=True)
class HikvisionData:
    """Runtime data of one Hikvision config entry."""

    client: HikvisionClient
    device: HikvisionDevice
    channels: list[HikvisionChannel]


async def async_setup_entry(hass: HomeAssistant, entry: HikvisionConfigEntry) -> bool:
    """Set up one camera or recorder from a config entry."""
    client = HikvisionClient(
        hass,
        host=entry.data[CONF_HOST],
        port=entry.data.get(CONF_PORT, DEFAULT_PORT),
        username=entry.data[CONF_USERNAME],
        password=entry.data[CONF_PASSWORD],
        use_ssl=entry.data.get(CONF_USE_SSL, False),
        verify_ssl=entry.data.get(CONF_VERIFY_SSL, True),
    )

    try:
        device = await client.async_get_device_info()
    except HikvisionAuthError as err:
        raise ConfigEntryAuthFailed(str(err)) from err
    except HikvisionError as err:
        raise ConfigEntryNotReady(str(err)) from err

    channels = [
        HikvisionChannel(id=item["id"], name=item["name"])
        for item in entry.data.get(CONF_CHANNELS, [])
    ]
    if not channels:
        channels = [HikvisionChannel(id="101", name=device.name)]

    entry.runtime_data = HikvisionData(
        client=client, device=device, channels=channels
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HikvisionConfigEntry) -> bool:
    """Unload one config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
