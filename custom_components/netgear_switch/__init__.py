"""NETGEAR Switch: your NETGEAR Plus (smart managed) switches in Home Assistant.

Every port with its link, speed and traffic, PoE per port (power, on/off, power cycle), the
front panel LEDs and a restart button, for the models the py-netgear-plus library knows.
"""

from __future__ import annotations

from homeassistant.const import CONF_HOST, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN
from .coordinator import (
    ASK_PASSWORD_AFTER,
    CannotConnectError,
    InvalidAuthError,
    NetgearConfigEntry,
    NetgearCoordinator,
    connect,
)

PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SENSOR, Platform.SWITCH]

# Per entry: how many setups in a row the switch refused the login. Kept between the tries, as
# a switch without a free session refuses it the same way as a wrong password.
REFUSED: HassKey[dict[str, int]] = HassKey(f"{DOMAIN}_refused")


async def async_setup_entry(hass: HomeAssistant, entry: NetgearConfigEntry) -> bool:
    host = entry.data[CONF_HOST]
    refused = hass.data.setdefault(REFUSED, {})
    try:
        api = await hass.async_add_executor_job(connect, host, entry.data[CONF_PASSWORD])
    except InvalidAuthError as err:
        count = refused.pop(entry.entry_id, 0) + 1
        if count >= ASK_PASSWORD_AFTER:
            raise ConfigEntryAuthFailed(f"{host} refuses the login ({count} in a row)") from err
        refused[entry.entry_id] = count
        raise ConfigEntryNotReady(f"{host} refuses the login ({count} in a row), trying again") from err
    except CannotConnectError as err:
        raise ConfigEntryNotReady(f"{host}: {err}") from err
    refused.pop(entry.entry_id, None)
    coordinator = NetgearCoordinator(hass, entry, api)
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception:
        await coordinator.async_close()
        raise
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: NetgearConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_close()
    return unloaded
