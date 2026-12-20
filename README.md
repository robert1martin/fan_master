# fan_master

[![Releases](https://img.shields.io/github/release/robert1martin/fan_master/all.svg?style=for-the-badge)](https://github.com/robert1martin/fan_master/releases)

Home Assistant integration for the **Fan Master** (RFHC Master) and the fan controllers (slaves) connected to it.
The integration polls the Fan Master over Modbus TCP (port 502) and needs no YAML configuration.

## Setup

* **Automatic discovery (recommended):** the Fan Master is found via DHCP (MAC prefix `00:41:00:0B`,
  hostname `RFHC Master-NNNN`). The device serial number is derived from the MAC address and used as the
  unique ID, so the entry follows the device if its IP address changes.
* **Manual setup:** *Settings > Devices & services > Add integration > Fan Master*, then enter the IP
  address and port (default 502). The serial number cannot be read over Modbus, so the host is used as the
  unique ID. When the device is later discovered at the same IP address, the entry is upgraded to the serial
  number automatically.
* Host and port can be changed with *Reconfigure*.

Fan controllers are detected from the coding mask of the master. Each coded slave becomes its own device
(named after its location in the master parameter set) that is linked to the master. New slaves appear
without a restart; a device can only be deleted once its slave is no longer coded.

Upgrading from version 1.x: the configuration changed completely (no name, Modbus address or slave count
anymore). Remove the old entry and add the Fan Master again.

## Options

| Option | Default | Description |
| --- | --- | --- |
| Polling interval | 10 s | 5 to 300 seconds |

## Entities

Fan Master: software/bootloader version, worst dew point, lowest supply temperature, number of coded
slaves, problem sensors for DTC and implausible parameter dataset, cooling locked.

Per fan controller: climate (off / auto / heat / cool / fan only = boost, room temperature and humidity),
operating mode select, boost level, sensors for supply (also unfiltered), return, room temperature,
humidity, dew point, fan speed and fan 1 to 11 RPM, active mode, signal strength, link quality, software
version, binary sensors for window, DTC, sleep and connection, and a debug mode switch.
Diagnostic and rarely used entities (second RSSI, LQI, fans 3 to 11, debug) are disabled by default.

## Known limitations

* Slave 30 cannot be read because of an off-by-one error in the Fan Master firmware; it is reported as
  unavailable.
* The Fan Master allows at most 4 concurrent TCP connections.
* The devices have no temperature setpoint, so the climate entity does not offer a target temperature.
