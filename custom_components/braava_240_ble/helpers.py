"""Shared device-info helper for the Braava 240 BLE integration."""

from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo

from .const import DOMAIN


def device_info(
    address: str,
    sw_version: str | None = None,
    hw_version: str | None = None,
    serial_number: str | None = None,
) -> DeviceInfo:
    """Return a DeviceInfo for the Braava 240."""
    # Optional fields go in only when known, as keyword arguments: setting
    # them on the DeviceInfo by key is deprecated since HA 2026.12.
    optional: dict[str, str] = {}
    if sw_version:
        optional["sw_version"] = sw_version
    if hw_version:
        optional["hw_version"] = hw_version
    if serial_number:
        optional["serial_number"] = serial_number
    return DeviceInfo(
        identifiers={(DOMAIN, address)},
        connections={(CONNECTION_BLUETOOTH, address)},
        name="Braava 240",
        manufacturer="iRobot",
        model="Braava 240",
        **optional,
    )
