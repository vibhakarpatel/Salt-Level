#!/usr/bin/python3

# Salt Tank Level Program

# Last Change 4/18/2020 2130
# Added MQTT QoS and Retain

import time						# Sleep Function
import RPi.GPIO as GPIO			# GPIO Controls
import json
import paho.mqtt.client as mqtt	# Allow publishing to MQTT Server

# sudo python3 -m pip install paho-mqtt

''' Use BCM GPIO references instead of physical pin numbers   '''
GPIO.setmode(GPIO.BCM)
GPIO.setwarnings(False)

'''  Define Variables   '''
Trigger	= 8				# Bay 1 Trigger on BCM GPIO 8
Echo	= 25			# Bay 1 Echo on BCM GPIO 25
Trigger2 = 9			# Bay 2 Trigger on BCM GPIO 9
Echo2 = 26				# Bay 2 Echo on BCM GPIO 26
Wait	= 2				# Set time between pulses in seconds
Pulse	= 0.00001		# Set ultrasonic pulse length in seconds
EchoTimeout = 0.03		# Maximum wait for an ultrasonic echo in seconds
SensorGap = 0.06		# Pause between sensors to avoid acoustic cross-talk
ReadingInterval = 600	# Seconds between readings
Samples	= 11			# Number of samples to take for average
lvTop	= 76				# Top of Tank from Sensor in millimetres  *** Depends on your tank ***
lvBlock	= 102				# Salt level increase in millimetres per salt block  *** Depends on block size and tank ***
TopLv	= 838				# Tank top level from bottom in millimetres  *** Depends on your tank ***
BottomLv= 279				# Top of water level from absolute bottom in millimetres *** Depends on your tank ***
lvEmpty	= TopLv-BottomLv	# Water level in tank is empty from Sensor
Broker_IP = "10.74.1.224"	# MQTT Broker IP *** IP address of your MQTT Broker ***
Broker_Port = 1883		# MQTT Broker Port *** Port of your MQTT Broker 1883 is default ***
DeviceId = "water_softener_salt"
StateTopic = "water_softener_salt"
AvailabilityTopic = "water_softener_salt/availability"
DiscoveryPrefix = "homeassistant"


''' Set pins as output and input   '''
GPIO.setup(Trigger, GPIO.OUT)	# Bay 1 Trigger
GPIO.setup(Echo, GPIO.IN)		# Bay 1 Echo
GPIO.setup(Trigger2, GPIO.OUT)	# Bay 2 Trigger
GPIO.setup(Echo2, GPIO.IN)		# Bay 2 Echo

''' Set trigger to False (Low)   '''
GPIO.output(Trigger, False)
GPIO.output(Trigger2, False)

''' Define functions'''

def measure(trigger, echo):
	# Measure the distance from one sensor to the salt surface.
	GPIO.output(trigger, True)
	time.sleep(Pulse)
	GPIO.output(trigger, False)
	timeout = time.perf_counter() + EchoTimeout
	while GPIO.input(echo) == 0:
		if time.perf_counter() >= timeout:
			raise RuntimeError("Timed out waiting for echo on BCM GPIO {}".format(echo))
	start = time.perf_counter()
	timeout = start + EchoTimeout
	while GPIO.input(echo) == 1:
		if time.perf_counter() >= timeout:
			raise RuntimeError("Echo pulse timed out on BCM GPIO {}".format(echo))
	stop = time.perf_counter()
	elapsed = stop-start
	return round(elapsed * 171500.0, 2) - lvTop

def measure_average(trigger, echo):
	total_distance = 0
	for sample in range(Samples):
		if sample:
			time.sleep(Wait)
		total_distance += measure(trigger, echo)
	return total_distance / Samples

def get_bay_metrics(distance):
	return {
		"blocks": round((distance - lvTop) / lvBlock, 1),
		"percent": round((lvEmpty - distance + lvTop) / lvEmpty * 100, 1),
		"salt_height": round(TopLv - distance, 2)
	}

def create_mqtt_client():
	try:
		client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, client_id=DeviceId)
	except AttributeError:
		client = mqtt.Client(client_id=DeviceId)
	client.will_set(AvailabilityTopic, "offline", qos=1, retain=True)
	client.connect(Broker_IP, Broker_Port)
	client.loop_start()
	return client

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
		("salt_height", "Salt Height", "mm", "measurement"),
		("blocks", "Blocks to Fill", "blocks", "measurement")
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

def publish_bay_states(client, bays):
	for bay, metrics in bays.items():
		for metric in ("percent", "salt_height", "blocks"):
			topic = "{}/{}/{}".format(StateTopic, bay.lower(), metric)
			publish(client, topic, str(metrics[metric]))

def main():
	client = None
	try:
		client = create_mqtt_client()
		publish(client, AvailabilityTopic, "online")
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
			time.sleep(ReadingInterval)
	except KeyboardInterrupt:
		print("Stopping salt monitor.")
	finally:
		if client is not None:
			client.loop_stop()
			client.disconnect()
		GPIO.cleanup()

if __name__ == "__main__":
	main()
