"""Config and options flow for the Hikvision Live View integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    CONF_USERNAME,
    CONF_VERIFY_SSL,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .const import (
    CONF_CHANNELS,
    CONF_RTSP_PORT,
    CONF_STREAM,
    CONF_USE_SSL,
    DEFAULT_PORT,
    DEFAULT_RTSP_PORT,
    DEFAULT_STREAM,
    DOMAIN,
    STREAM_MAIN,
    STREAM_SUB,
)
from .hikvision import (
    HikvisionAuthError,
    HikvisionChannel,
    HikvisionClient,
    HikvisionConnectionError,
    HikvisionError,
    parse_host_input,
)

_LOGGER = logging.getLogger(__name__)

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Optional(CONF_PORT, default=DEFAULT_PORT): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=65535)
        ),
        vol.Required(CONF_USERNAME, default="admin"): str,
        vol.Required(CONF_PASSWORD): str,
        vol.Optional(CONF_USE_SSL, default=False): bool,
        vol.Optional(CONF_VERIFY_SSL, default=True): bool,
    }
)


class HikvisionConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ask for the device address and the account, then find its channels."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the setup form."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host, typed_port = parse_host_input(user_input[CONF_HOST])
            port = user_input.get(CONF_PORT) or DEFAULT_PORT
            if typed_port and port == DEFAULT_PORT:
                port = typed_port
            username = user_input[CONF_USERNAME].strip()

            client = HikvisionClient(
                self.hass,
                host=host,
                port=port,
                username=username,
                password=user_input[CONF_PASSWORD],
                use_ssl=user_input.get(CONF_USE_SSL, False),
                verify_ssl=user_input.get(CONF_VERIFY_SSL, True),
            )

            try:
                device = await client.async_get_device_info()
            except HikvisionAuthError:
                errors["base"] = "invalid_auth"
            except HikvisionConnectionError:
                errors["base"] = "cannot_connect"
            except HikvisionError:
                _LOGGER.exception("Unexpected answer from %s during setup", host)
                errors["base"] = "unknown"
            else:
                channels: list[HikvisionChannel] = []
                try:
                    channels = await client.async_get_channels()
                except HikvisionError as err:
                    _LOGGER.debug(
                        "Cannot read the channel list of %s: %s", host, err
                    )
                if not channels:
                    channels = [HikvisionChannel(id="101", name=device.name)]

                await self.async_set_unique_id(device.serial or f"{host}:{port}")
                self._abort_if_unique_id_configured()

                return self.async_create_entry(
                    title=device.name or host,
                    data={
                        CONF_HOST: host,
                        CONF_PORT: port,
                        CONF_USERNAME: username,
                        CONF_PASSWORD: user_input[CONF_PASSWORD],
                        CONF_USE_SSL: user_input.get(CONF_USE_SSL, False),
                        CONF_VERIFY_SSL: user_input.get(CONF_VERIFY_SSL, True),
                        CONF_CHANNELS: [
                            {"id": channel.id, "name": channel.name}
                            for channel in channels
                        ],
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> HikvisionOptionsFlow:
        """Return the options flow."""
        return HikvisionOptionsFlow()


class HikvisionOptionsFlow(OptionsFlowWithReload):
    """Change the stream and the RTSP port."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the options form."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        schema = vol.Schema(
            {
                vol.Required(CONF_STREAM, default=DEFAULT_STREAM): SelectSelector(
                    SelectSelectorConfig(
                        options=[STREAM_MAIN, STREAM_SUB],
                        translation_key=CONF_STREAM,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Required(
                    CONF_RTSP_PORT, default=DEFAULT_RTSP_PORT
                ): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
            }
        )
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                schema, self.config_entry.options
            ),
        )
