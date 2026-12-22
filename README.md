# fan_master

[![Releases](https://img.shields.io/github/v/release/robert1martin/fan_master?style=for-the-badge)](https://github.com/robert1martin/fan_master/releases)

Home Assistant integration for the **Fan Master** (RFHC Master) and the fan controllers (slaves) connected to it.
The integration polls the Fan Master over Modbus TCP (port 502) and needs no YAML configuration.
Since 2.1 it also brings a **diagnostics panel** (sidebar) for fault memory, parameters and firmware updates
of the master and all fan controllers – the PC diagnostic tool is only needed as a USB emergency anchor.

Requires Home Assistant 2026.10 or newer.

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
anymore). Remove the old entry (a repair issue points to it) and add the Fan Master again.

## Options

| Option | Default | Description |
| --- | --- | --- |
| Polling interval | 10 s | 5 to 300 seconds |
| Diagnostic port | 10000 | TCP port of the diagnostic interface (panel, parameters, firmware) |
| Firmware source | – | Optional private Gitea server per device type (URL, repository, branch, path, access token) |

## Entities

Fan Master: software/bootloader version, worst dew point, lowest supply temperature, number of coded
slaves, problem sensors for DTC and implausible parameter dataset, cooling locked.

Per fan controller: climate (off / auto / heat / cool / fan only = boost, room temperature and humidity),
operating mode select, boost level, sensors for supply (also unfiltered), return, room temperature,
humidity, dew point, fan speed and fan 1 to 11 RPM, active mode, signal strength, link quality, software
version, binary sensors for window, DTC, sleep and connection, and a debug mode switch.
Every device also has a **firmware update entity** (application only) that offers the newest stored
firmware file.
Diagnostic and rarely used entities (second RSSI, LQI, fans 3 to 11, debug) are disabled by default.

## Diagnostics panel

The sidebar entry **Fan Master** (administrators only) talks to the devices over the diagnostic port
(UDS over TCP; fan controllers are reached by radio through the master).

* **Overview:** master and all fan controllers with versions, connection and fault state;
  *Identify all devices* and *Back up all devices*.
* **Info:** device ID, application state, application/bootloader version with build date, hardware
  version, serial number, supply and RTC battery voltage (master).
* **Fault memory:** read with plain-text descriptions, clear.
* **Parameters:** grouped editor with units, limits, defaults and descriptions; comma or dot as decimal
  separator; values that do not fit the resolution show the value that will actually be stored.
  Writing puts the device into its bootloader, downloads the parameter block, resets it, reads the block
  back and checks that the device accepts it.
  * A backup is saved automatically before every write (and manually on request) under
    `/config/fan_master/backups/`; backups can be restored from the panel.
  * The parameter layout always follows the **installed software**. After a software update with a
    changed layout the stored values are migrated by name (renames included) and a migration report is
    shown before writing. Layouts of all released software versions are bundled; new ones are learned
    from uploaded firmware files.
* **Firmware:** upload `.heded`/`.hedz` files (stored slim, without debug data, under
  `/config/fan_master/firmware/`), only files matching the device type are offered. Flashing updates the
  application and optionally the bootloader, verifies the versions afterwards and migrates/rewrites the
  parameters if required. Images are LZSS-compressed like in the PC tool.
* **Fetch from Git:** if a firmware source is configured in the options, *Fetch latest firmware from Git*
  downloads the newest `.heded` of the configured branch (highest `_v<version>_<date>` file name) and
  imports it. Server URL, repository and token are stored only in the local config entry (they are not part
  of this repository, are masked in errors and redacted in diagnostics; note that Home Assistant backups
  contain the config entries – use a read-only token).
* **Update all fan controllers:** flashes the application of all (outdated) fan controllers one after the
  other; offline controllers are skipped. The bootloader is never updated in bulk.

Read-only actions for automations: `fan_master.diagnostic_probe` and `fan_master.read_parameters`.

### Notes

* The device has a single diagnostic socket. The integration only occupies it while a job runs; if the
  PC tool is connected, the panel reports *diagnostic port busy* (first come, first served).
* While a job runs on the master, Modbus polling is paused and its entities are unavailable.
* **Bootloader update:** the power supply of the device must not be interrupted during the bootloader
  update (about 1–2 s after the transfer). If it is, the device can only be recovered via USB with the PC
  tool. The application is always flashed together with the bootloader. Bootloader updates are only
  offered manually per device.

## Known limitations

* Slave 30 cannot be read over Modbus because of an off-by-one error in the Fan Master firmware; it is
  reported as unavailable.
* The Fan Master allows at most 4 concurrent Modbus TCP connections.
* The devices have no temperature setpoint, so the climate entity does not offer a target temperature.
