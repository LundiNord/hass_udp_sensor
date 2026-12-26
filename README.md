# UDP Sensors for Home Assistant

A Home Assistant integration for temperature, humidity, heat index and gas
sensors that send their readings as UDP packets. Each new sensor ID is added automatically as a
device. No MQTT broker or Node-RED is needed.

## Install

### With HACS

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=LundiNord&repository=hass_udp_sensor&category=integration)

Click the button, choose **Download**, and restart Home Assistant. You need
[HACS](https://hacs.xyz/) installed first.

If the button doesn't work, add the repository yourself:

1. In HACS, open the menu and choose **Custom repositories**.
2. Add `https://github.com/LundiNord/hass_udp_sensor` with the type **Integration**.
3. Download **UDP Sensors** and restart Home Assistant.

### By hand

Copy `custom_components/udp_sensors` into `custom_components` in your Home
Assistant config folder, then restart Home Assistant.

## Set up

[![Open your Home Assistant instance and start setting up UDP Sensors.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=udp_sensors)

1. Click the button, or go to **Settings > Devices & services > Add integration** and choose **UDP Sensors**.
2. Set the UDP port (default 5005) and how many minutes without a packet make a
   sensor unavailable (default 60). You can change both later with **Reconfigure**.
3. Point your sensors at Home Assistant's IP address and that port.

## Packet format

UTF-8 text in any of these forms:

```
TempBedroom:21.50
{"id":"abc123","temp":21.5,"humidity":48}
abc123,21.5,48
```

In the first form each packet holds one value. The name starts with `Temp`,
`Humi`, `HIndex` (heat index) or `Gas`, and the rest is the sensor ID, so
`TempBedroom`, `HumiBedroom` and `HIndexBedroom` become one device. Upper and
lower case matter.

Temperature and heat index are in °C, humidity is in % and gas is in ppm. Temperatures outside -60 to
125 °C and humidity outside 0 to 100 % are ignored. In JSON, these
names also work:

| Value | Names |
|---|---|
| ID | `id`, `sensor_id`, `uid` |
| Temperature | `temp`, `temperature`, `t` |
| Humidity | `humidity`, `hum`, `h` |
| Heat index | `heat_index`, `hindex` |
| Gas | `gas`, `gas_ppm` |

For another format, change `parse_packet` in `custom_components/udp_sensors/parser.py`.

## Try it without a sensor

```
echo -n '{"id":"test1","temp":21.5,"humidity":48}' | nc -u -w1 <home-assistant-ip> 5005
```

## If no sensor appears

Packets that can't be read are ignored. To see them in the log, add this to
`configuration.yaml` and restart:

```yaml
logger:
  logs:
    custom_components.udp_sensors: debug
```

## Gas readings

The integration shows the number the sensor sends and does not calibrate it.
Don't use it in place of a certified gas, smoke or CO alarm.

## Security

UDP has no login or encryption, so anyone on your network can send readings.
Don't forward the port to the internet.
