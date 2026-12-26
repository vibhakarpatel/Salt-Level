#!/usr/bin/python3

# Salt Tank Level Program

# Last Change 4/18/2020 2130
# Added MQTT QoS and Retain

import time						# Sleep Function
import lgpio						# GPIO Controls
import json
import os
import threading
import paho.mqtt.client as mqtt	# Allow publishing to MQTT Server

'''  Define Variables   '''
Trigger	= 2				# Bay 1 Trigger on BCM GPIO 2
Echo	= 17			# Bay 1 Echo on BCM GPIO 17
Trigger2 = 3			# Bay 2 Trigger on BCM GPIO 3
Echo2 = 27				# Bay 2 Echo on BCM GPIO 27
Wait	= 2				# Set time between pulses in seconds
Pulse	= 0.00001		# Set ultrasonic pulse length in seconds
EchoTimeout = 0.03		# Maximum wait for an ultrasonic echo in seconds
SensorGap = 0.06		# Pause between sensors to avoid acoustic cross-talk
ReadingInterval = 600	# Seconds between readings
Samples	= 25			# Number of samples to take for average
SensorToBottom = 340		# Distance from sensor face to tank bottom in millimetres
SaltBlockHeight = 270		# Height of one new salt block in millimetres
Broker_IP = os.environ.get("MQTT_BROKER_HOST", "192.168.1.143")
Broker_Port = int(os.environ.get("MQTT_BROKER_PORT", "1883"))
Broker_Username = os.environ.get("MQTT_USERNAME")
Broker_Password = os.environ.get("MQTT_PASSWORD")
DeviceId = "water_softener_salt"
StateTopic = "water_softener_salt"
AvailabilityTopic = "water_softener_salt/availability"
RefreshTopic = "{}/refresh/set".format(StateTopic)
DiscoveryPrefix = "homeassistant"
RefreshRequested = threading.Event()
GPIOChip = 0
GPIOHandle = lgpio.gpiochip_open(GPIOChip)


''' Set pins as output and input   '''
lgpio.gpio_claim_output(GPIOHandle, Trigger, 0)	# Bay 1 Trigger
lgpio.gpio_claim_input(GPIOHandle, Echo)		# Bay 1 Echo
lgpio.gpio_claim_output(GPIOHandle, Trigger2, 0)	# Bay 2 Trigger
lgpio.gpio_claim_input(GPIOHandle, Echo2)		# Bay 2 Echo

''' Define functions'''

def measure(trigger, echo):
	# Measure the distance from one sensor to the salt surface.
	lgpio.gpio_write(GPIOHandle, trigger, 1)
	time.sleep(Pulse)
	lgpio.gpio_write(GPIOHandle, trigger, 0)
	timeout = time.perf_counter() + EchoTimeout
	while lgpio.gpio_read(GPIOHandle, echo) == 0:
		if time.perf_counter() >= timeout:
			raise RuntimeError("Timed out waiting for echo on BCM GPIO {}".format(echo))
	start = time.perf_counter()
	timeout = start + EchoTimeout
	while lgpio.gpio_read(GPIOHandle, echo) == 1:
		if time.perf_counter() >= timeout:
			raise RuntimeError("Echo pulse timed out on BCM GPIO {}".format(echo))
	stop = time.perf_counter()
	elapsed = stop-start
	return round(elapsed * 171500.0, 2)

def measure_average(trigger, echo):
	total_distance = 0
	for sample in range(Samples):
		if sample:
			time.sleep(Wait)
		total_distance += measure(trigger, echo)
	return total_distance / Samples

def get_bay_metrics(distance):
	salt_height = SensorToBottom - distance
	return {
		"percent": round(salt_height / SaltBlockHeight * 100, 1),
		"salt_height": round(salt_height, 2)
	}

def create_mqtt_client():
	try:
		client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, client_id=DeviceId)
	except AttributeError:
		client = mqtt.Client(client_id=DeviceId)
	client.on_message = on_refresh_message
	if Broker_Username is not None or Broker_Password is not None:
		if not Broker_Username or not Broker_Password:
			raise RuntimeError("MQTT_USERNAME and MQTT_PASSWORD must both be set")
		client.username_pw_set(Broker_Username, Broker_Password)
	client.will_set(AvailabilityTopic, "offline", qos=1, retain=True)
	client.connect(Broker_IP, Broker_Port)
	client.loop_start()
	return client

def on_refresh_message(client, userdata, message):
	if message.topic == RefreshTopic and not message.retain and message.payload == b"refresh":
		RefreshRequested.set()
		print("Refresh requested from Home Assistant.")

def publish(client, topic, payload):
	info = client.publish(topic, payload, qos=1, retain=True)
	if info.rc != mqtt.MQTT_ERR_SUCCESS:
		raise RuntimeError("Could not publish MQTT topic {}".format(topic))
	info.wait_for_publish(timeout=10)
	if not info.is_published():
		raise RuntimeError("Timed out publishing MQTT topic {}".format(topic))

def publish_discovery(client):
	sensors = (
		("percent", "Fill", "%", "measurement"),
		("salt_height", "Salt Height", "mm", "measurement")
	)
	for bay_number in (1, 2):
		bay = "bay{}".format(bay_number)
		for metric, label, unit, state_class in sensors:
			unique_id = "{}_{}_{}".format(DeviceId, bay, metric)
			config = {
				"name": "Bay {} {}".format(bay_number, label),
				"unique_id": unique_id,
				"state_topic": "{}/{}/{}".format(StateTopic, bay, metric),
				"availability": [{
					"topic": AvailabilityTopic,
					"payload_available": "online",
					"payload_not_available": "offline"
				}],
				"unit_of_measurement": unit,
				"state_class": state_class,
				"device": {
					"identifiers": [DeviceId],
					"name": "Water Softener Salt",
					"manufacturer": "Salt-Level",
					"model": "Dual-bay ultrasonic monitor"
				}
			}
			if metric == "salt_height":
				config["device_class"] = "distance"
			topic = "{}/sensor/{}/config".format(DiscoveryPrefix, unique_id)
			publish(client, topic, json.dumps(config))
	unique_id = "{}_refresh".format(DeviceId)
	config = {
		"name": "Refresh Readings",
		"unique_id": unique_id,
		"command_topic": RefreshTopic,
		"payload_press": "refresh",
		"availability": [{
			"topic": AvailabilityTopic,
			"payload_available": "online",
			"payload_not_available": "offline"
		}],
		"device": {
			"identifiers": [DeviceId],
			"name": "Water Softener Salt",
			"manufacturer": "Salt-Level",
			"model": "Dual-bay ultrasonic monitor"
		}
	}
	topic = "{}/button/{}/config".format(DiscoveryPrefix, unique_id)
	publish(client, topic, json.dumps(config))

def clear_legacy_block_sensors(client):
	for bay_number in (1, 2):
		bay = "bay{}".format(bay_number)
		unique_id = "{}_{}_blocks".format(DeviceId, bay)
		config_topic = "{}/sensor/{}/config".format(DiscoveryPrefix, unique_id)
		state_topic = "{}/{}/blocks".format(StateTopic, bay)
		publish(client, config_topic, "")
		publish(client, state_topic, "")

def publish_bay_states(client, bays):
	for bay, metrics in bays.items():
		for metric in ("percent", "salt_height"):
			topic = "{}/{}/{}".format(StateTopic, bay.lower(), metric)
			publish(client, topic, str(metrics[metric]))

def main():
	client = None
	try:
		client = create_mqtt_client()
		result, _ = client.subscribe(RefreshTopic, qos=1)
		if result != mqtt.MQTT_ERR_SUCCESS:
			raise RuntimeError("Could not subscribe to refresh topic {}".format(RefreshTopic))
		publish(client, AvailabilityTopic, "online")
		clear_legacy_block_sensors(client)
		publish_discovery(client)
		print("Connected to MQTT; Home Assistant discovery published.")
		while True:
			bays = {
				"bay1": get_bay_metrics(measure_average(Trigger, Echo))
			}
			time.sleep(SensorGap)
			bays["bay2"] = get_bay_metrics(measure_average(Trigger2, Echo2))
			publish_bay_states(client, bays)
			print("Published salt readings: Bay 1 {}%, Bay 2 {}%".format(
				bays["bay1"]["percent"], bays["bay2"]["percent"]))
			RefreshRequested.wait(ReadingInterval)
			RefreshRequested.clear()
	except KeyboardInterrupt:
		print("Stopping salt monitor.")
	finally:
		if client is not None:
			client.loop_stop()
			client.disconnect()
		lgpio.gpiochip_close(GPIOHandle)

if __name__ == "__main__":
	main()
