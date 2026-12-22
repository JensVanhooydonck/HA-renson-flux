"""Run with: pip install pytest-homeassistant-custom-component && python -m pytest tests -o asyncio_mode=auto"""

from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.config_entries import SOURCE_USER
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er

from custom_components.renson_flux.coordinator import DOMAIN

HOST = "10.0.0.5"
API = f"https://{HOST}/api/v1/thirdparty"
GLOBAL = {"operational": True, "error": False, "filter_warning": True,
          "device_details": {"device_type": "Flux+", "serial": "SN1"}}
SENSORS = {"co2": {"enable": True, "level": "medium"},
           "humidity": {"enable": True, "level": "too_high"},
           "voc": {"enable": False, "level": "unknown"}}
LIMITS = {"lower_percent": 11, "upper_percent": 90}
AUTO = {"mode": "automatic", "breeze": {"enable": True}, "limits": LIMITS}
MAXIMUM = {"mode": "manual", "preset": "maximum", "percent": 90, "limits": LIMITS}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


def mock_api(aioclient_mock, status=200):
    for path, data in (("global", GLOBAL), ("sensors", SENSORS), ("ventilation", AUTO)):
        aioclient_mock.get(f"{API}/{path}", status=status, json={"data": data, "errors": []})
    aioclient_mock.put(f"{API}/ventilation", json={"data": MAXIMUM, "errors": []})


def state(hass, entity_id):
    return hass.states.get(entity_id).state


async def test_entities_and_services(hass, aioclient_mock):
    mock_api(aioclient_mock)
    entry = MockConfigEntry(domain=DOMAIN, data={"host": HOST, "api_key": "key"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # Version-1 entity IDs and unique IDs are kept.
    assert er.async_get(hass).async_get("sensor.renson_co2_level").unique_id == f"renson_flux_{HOST}_co2"
    assert state(hass, "sensor.renson_co2_level") == "medium"
    assert state(hass, "sensor.renson_humidity_level") == "too_high"
    assert state(hass, "sensor.renson_voc_level") == "unknown"
    assert state(hass, "sensor.renson_active_mode") == "automatic"
    assert state(hass, "sensor.renson_breeze_status") == "active"
    assert state(hass, "sensor.renson_fan_speed") == "unknown"  # not reported in automatic
    assert state(hass, "sensor.renson_upper_limit") == "90"
    assert state(hass, "binary_sensor.renson_operational") == "on"
    assert state(hass, "binary_sensor.renson_error") == "off"
    assert state(hass, "binary_sensor.renson_filter_warning") == "on"

    # A command shows the state from the PUT response without polling again.
    calls = len(aioclient_mock.mock_calls)
    await hass.services.async_call(DOMAIN, "set_maximum", {"timer": 15}, blocking=True)
    assert [(c[0], c[2]) for c in aioclient_mock.mock_calls[calls:]] == [
        ("PUT", {"mode": "manual", "preset": "maximum", "timer": 15})
    ]
    assert state(hass, "sensor.renson_active_mode") == "maximum"
    assert state(hass, "sensor.renson_fan_speed") == "90"
    assert state(hass, "sensor.renson_breeze_status") == "off"

    # Sleep resends the command in 120-minute chunks, then returns to automatic.
    calls = len(aioclient_mock.mock_calls)
    with patch("custom_components.renson_flux.coordinator.asyncio.sleep", AsyncMock()) as sleep:
        await hass.services.async_call(DOMAIN, "set_sleep", {"speed": 20, "timer": 150}, blocking=True)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert [c[2] for c in aioclient_mock.mock_calls[calls:]] == [
        {"mode": "manual", "percent": 20, "timer": 120},
        {"mode": "manual", "percent": 20, "timer": 30},
        {"mode": "automatic"},
    ]
    # (sleep(0) calls come from Home Assistant itself)
    assert [c.args[0] for c in sleep.await_args_list if c.args[0]] == [7200, 1800]

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_config_flow(hass, aioclient_mock):
    aioclient_mock.get(f"{API}/global", status=401, json={"data": None, "errors": [{}]})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data={"host": HOST, "api_key": "bad"}
    )
    assert result["errors"] == {"base": "invalid_auth"}

    aioclient_mock.clear_requests()
    mock_api(aioclient_mock)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": HOST, "api_key": "key"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "SN1"

    # The same unit cannot be added twice.
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data={"host": HOST, "api_key": "key"}
    )
    assert result["type"] is FlowResultType.ABORT
