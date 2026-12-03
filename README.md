# Salt-Level

Monitors salt level in a water-softener brine tank with two ultrasonic sensors, one above each salt-block bay. Readings are published to MQTT and discovered by Home Assistant.

## Requirements

- Python 3
- Raspberry Pi with `RPi.GPIO`
- `paho-mqtt` (`python3 -m pip install paho-mqtt`)
- Home Assistant MQTT integration connected to the same broker

## Sensor setup

Both bays use the same calibration values (`lvTop`, `lvBlock`, `TopLv`, and `BottomLv`).

| Bay | Trigger (BCM) | Echo (BCM) |
|---|---:|---:|
| Bay 1 | 8 | 25 |
| Bay 2 | 9 | 26 |

The sensors are read sequentially with a short pause to reduce ultrasonic cross-talk. Each Echo wait times out after 30 ms. For HC-SR04 sensors, use a voltage divider or level shifter on each Echo line before connecting it to the Raspberry Pi's 3.3 V GPIO. BCM GPIO 9 and 26 are also SPI pins, so ensure SPI is not using them.

Set the broker IP, BCM pins, and calibration values in the script to match your installation before running.

## Home Assistant

Enable the MQTT integration in Home Assistant and configure its broker to match `Broker_IP` and `Broker_Port`. The script publishes retained MQTT Discovery configuration automatically, creating six entities under the **Water Softener Salt** device:

| Entity | Value |
|---|---|
| Bay 1 Fill | Percentage full |
| Bay 1 Salt Height | Salt height in millimetres |
| Bay 1 Blocks to Fill | Estimated blocks to fill |
| Bay 2 Fill | Percentage full |
| Bay 2 Salt Height | Salt height in millimetres |
| Bay 2 Blocks to Fill | Estimated blocks to fill |

Discovery settings publish to `homeassistant/sensor/.../config`. Retained sensor states publish under `water_softener_salt/bay1/` and `water_softener_salt/bay2/`. MQTT availability marks the device offline if the script disconnects.

Readings are averaged from 11 samples and published every 10 minutes by default.
