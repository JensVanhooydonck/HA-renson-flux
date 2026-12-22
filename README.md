# Renson Flux for Home Assistant

A lightweight, local Home Assistant custom component to monitor and control Renson Flux ventilation units. This integration connects directly to the Renson unit over your local network using the official third-party REST API—no cloud connection required.

## Features

All entities belong to one **Renson** device. They update every 60 seconds, and instantly after a command sent from Home Assistant. The Renson API has no push channel, so changes made in the Renson app show up on the next poll.

**Sensors:**
* **Active Mode** (`sensor.renson_active_mode`): Automatic, Manual, Minimum or Maximum.
* **Fan Speed** (`sensor.renson_fan_speed`): the fan percentage. The unit only reports it in manual mode.
* **Breeze Status** (`sensor.renson_breeze_status`): whether the summer bypass (breeze) is active.
* **CO2 / VOC / Humidity Level**: the unit's air quality readings. They show *Unknown* when a sensor isn't fitted.
* **Lower / Upper Limit** (diagnostic): the unit's ventilation limits in %.

**Binary sensors:**
* **Operational**: the unit is running.
* **Error**: the unit reports an error.
* **Filter Warning**: the filter needs replacing.

**Controls (Services):**
* `renson_flux.set_boost`: Set a custom fan percentage (11-100%) and duration.
* `renson_flux.set_minimum`: Drop the fan to the unit's lower limit for a set duration.
* `renson_flux.set_maximum`: Raise the fan to the unit's upper limit for a set duration.
* `renson_flux.set_sleep`: Hold a fan percentage for up to 12 hours (resends the command every 120 minutes), then return to automatic.
* `renson_flux.set_auto`: Instantly cancel all timers and return the unit to automatic demand management.

Services act on every configured Renson unit. A failed command now shows an error in the UI instead of only in the log.

### Upgrading from 1.x
Entity IDs stay the same, but the states of the original sensors changed:
* States are now lowercase codes (`high`, `too_high`, `manual`, `active`, …). The UI still shows them as *High*, *Too high*, and so on. Update automations and templates that compare against the old text (`"High"`, `"Too_High"`, `"Manual (40%)"`, `"Not Installed"`).
* **Active Mode** no longer includes the percentage. Use **Fan Speed** for that.
* The limit attributes on **Active Mode** were replaced by the **Lower / Upper Limit** sensors.

---

## Installation via HACS

The easiest way to install this integration is using the Home Assistant Community Store (HACS).

1. Open **HACS** in your Home Assistant sidebar.
2. Click the three dots in the top right corner and select **Custom repositories**.
3. Paste the URL of this GitHub repository into the **Repository** field.
4. Select **Integration** as the category and click **Add**.
5. Close the popup, search for **Renson Flux** in HACS, and click **Download**.
6. **Restart Home Assistant.**

---

## Configuration

This integration supports full UI configuration (Config Flow). You do not need to edit your `configuration.yaml`.

1. Go to **Settings > Devices & Services**.
2. Click **+ Add Integration** in the bottom right.
3. Search for **Renson Flux**.
4. Enter your unit's local **IP Address** and your 10-digit **API Key**.
5. Click **Submit**. Your sensors will appear instantly!

---

## Recommended Dashboard Card

Want a clean, ready-to-use control panel for your Home Assistant dashboard? Add a **Manual** card and paste the YAML below to get a simple readout with quick-action buttons for Shower Boosts, Sleep Mode, and Auto Reset.

```yaml
type: vertical-stack
cards:
  - type: grid
    columns: 2
    square: false
    cards:
      - show_name: true
        show_icon: true
        type: button
        name: 100% Boost (30m)
        icon: mdi:rocket-launch
        tap_action:
          action: call-service
          service: renson_flux.set_boost
          data:
            speed: 100
            timer: 30
      - type: button
        name: Minimum (60m)
        icon: mdi:fan-minus
        tap_action:
          action: call-service
          service: renson_flux.set_minimum
          data:
            timer: 60
      - type: button
        name: Sleep (8 Hours)
        icon: mdi:weather-night
        tap_action:
          action: call-service
          service: renson_flux.set_sleep
          data:
            speed: 20
            timer: 480
      - type: button
        name: Auto (Demand)
        icon: mdi:robot
        tap_action:
          action: call-service
          service: renson_flux.set_auto
  - type: entities
    title: 💨 Renson Flux Dashboard
    entities:
      - entity: sensor.renson_active_mode
        name: Current Mode
      - entity: sensor.renson_fan_speed
        name: Fan Speed
      - entity: sensor.renson_breeze_status
        name: Summer Breeze
      - entity: sensor.renson_co2_level
        name: CO2
      - entity: sensor.renson_voc_level
        name: VOC (Odors)
      - entity: sensor.renson_humidity_level
        name: Humidity
      - entity: binary_sensor.renson_filter_warning
        name: Filter
```
