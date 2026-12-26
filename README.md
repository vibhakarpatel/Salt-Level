# Salt-Level

Monitors salt level in a water-softener brine tank with two ultrasonic sensors, one above each salt-block bay. Readings are published to MQTT and discovered by Home Assistant.

## Requirements

- Raspberry Pi 4 with Docker Engine and Docker Compose
- `/dev/gpiochip0` available on the Pi
- Home Assistant MQTT integration connected to the same broker

## Sensor setup

Both bays use the same calibration values: `SensorToBottom` is the distance from the sensor face to the tank bottom, and `SaltBlockHeight` is the height of one new salt block. Salt height is `SensorToBottom` minus the measured distance to the salt surface; Fill % is salt height divided by `SaltBlockHeight`. Measure both values for your installation.

| Bay | Trigger (BCM) | Echo (BCM) |
|---|---:|---:|
| Bay 1 | 2 | 17 |
| Bay 2 | 3 | 27 |

The sensors are read sequentially with a short pause to reduce ultrasonic cross-talk. Each Echo wait times out after 30 ms. For HC-SR04 sensors, use a voltage divider or level shifter on each Echo line before connecting it to the Raspberry Pi's 3.3 V GPIO.

BCM GPIO 2 and 3 are also the I2C SDA and SCL pins. I2C is currently disabled on the target Pi; if enabling it, change the script's pins to match rewired sensors. Set the calibration values to match your installation.

## Run with Docker on Raspberry Pi OS

Install Docker Engine and Compose:

```sh
sudo apt update
sudo apt install -y docker.io docker-compose
```

In the project directory on the Pi, create the private MQTT settings file:

```sh
cd ~/salt-level
cp .env.example .env
nano .env
```

Set the broker username and password in `.env`:

```ini
MQTT_BROKER_HOST=192.168.*.*
MQTT_BROKER_PORT=1883
MQTT_USERNAME=replace-with-your-mqtt-username
MQTT_PASSWORD=replace-with-your-mqtt-password
```

Keep `.env` private, then build and start the container:

```sh
chmod 600 .env
sudo docker compose up -d --build
sudo docker compose ps
sudo docker compose logs -f
```

The image installs Raspberry Pi's `lgpio` package from its signed Debian repository, and Compose grants the container access to `/dev/gpiochip0`. This avoids the legacy `RPi.GPIO` board-detection failure in containers. The container is not privileged. The script reads broker settings from `.env`; the username and password must both be set.

## Home Assistant

Enable the MQTT integration in Home Assistant and configure its broker to match `MQTT_BROKER_HOST` and `MQTT_BROKER_PORT` from the Pi's `.env` file. The script publishes retained MQTT Discovery configuration automatically, creating four sensor entities and a button under the **Water Softener Salt** device:

| Entity | Value |
|---|---|
| Bay 1 Fill | Percentage full |
| Bay 1 Salt Height | Salt height in millimetres |
| Bay 2 Fill | Percentage full |
| Bay 2 Salt Height | Salt height in millimetres |
| Refresh Readings | Immediately measure both bays and publish updated values |

On startup, it also clears the retained Home Assistant discovery and state messages for the old Blocks in Tank entities.

Press **Refresh Readings** in Home Assistant to take a fresh measurement outside the normal 10-minute schedule. Both bays are sampled and their retained values are published to the same topics, so the existing graph receives the new points. A full refresh takes about 40 seconds. The button sends `refresh` to `water_softener_salt/refresh/set`.

Discovery settings publish to `homeassistant/sensor/.../config` and `homeassistant/button/.../config`. Retained sensor states publish under `water_softener_salt/bay1/` and `water_softener_salt/bay2/`. MQTT availability marks the device offline if the script disconnects.

Readings are averaged from 11 samples and published every 10 minutes by default.
