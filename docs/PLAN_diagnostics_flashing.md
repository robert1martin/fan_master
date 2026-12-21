# Implementierungsplan: Parametrieren & Flashen über Home Assistant

Status: Entwurf – basiert auf Analyse von Master-/Slave-Firmware und HED-Diagnosetool (Stand 2026-12-21).
Keine Firmware-Änderung erforderlich.

## 1. Technische Grundlagen (Analyse-Ergebnis)

### 1.1 Transport: UDS über TCP (proprietär, kein DoIP)
- Port **10000** (Default aus `FBL_Appl_NVM.hpp:94`, im NVM änderbar), gleicher Port in APPL und FBL.
- Ein Client gleichzeitig (ein W5500-Socket). Das PC-Tool und HA können nicht parallel verbunden sein.
- Frame: 8-Byte-Header + UDS-PDU
  | Byte | Inhalt |
  |---|---|
  | 0 | `0x55` Sync |
  | 1 | `(1 << 4) \| (len >> 8)` – Protokollversion 1 + Länge Bit 11..8 |
  | 2 | `len & 0xFF` |
  | 3–4 | CRC-16/CCITT (poly 0x1021, init 0xFFFF, xorout 0xFFFF, reflected) über Byte 5..Ende |
  | 5–6 | Subsystem-ID: `0` = Master, `1..30` = Slave N (= Modbus-Slave-ID = Funkadresse) |
  | 7 | `0x00` reserviert |
  | 8.. | UDS-PDU |
- Timing: APPL P2 600 ms / P2* 3 s, FBL P2 1 s / P2* 6 s, S3 6 s → TesterPresent `3E 00` alle 2 s.
- `7F xx 78` (response pending) → auf P2* verlängern. Bei Slaves sendet der Master das alle 500 ms, solange die Funkantwort aussteht.
- Max. UDS-Länge ca. 1040 B; Transferblock 1023 B (aus RequestDownload-Antwort lesen, nicht hart kodieren).

### 1.2 Ablauf Flashen / Parameter-Download (Master und Slave identisch, keine Security-Access)
1. `22 00 21` Device-ID prüfen (Master **11**, Slave **9**) – muss zur `ECUId` der Firmware-Datei passen.
2. `22 00 20` ApplicationState (1 = FBL, 3 = APPL).
3. `10 03` Extended → `10 02` Programming → ECU springt nach ~200 ms in den FBL.
   - Master: TCP-Verbindung bricht ab → ~2 s warten, neu verbinden, `22 00 20` bis State = 1.
   - Slave: TCP zum Master bleibt, Slave meldet sich per Funk aus dem FBL zurück.
4. `2E F1 01 YYYY MM DD hh mm ss` Systemzeit in FBL schreiben (sonst NRC 0x22 bei 0x34).
5. `31 01 01 90 05` Erase starten → `31 03 01 90` pollen (1 s) bis fertig → `31 02 01 90`.
6. `34` RequestDownload (addressAndLengthFormat `0x44`)
   - APPL: Adresse `0x08010000`, Daten = Image + 12-Byte-SecureBoot-Trailer `BA BE F4 12 <CRC32 BE> 45 41 0B ED`
     (CRC32 = IEEE/zlib über das Image, = `Checksum` aus .heded).
     dataFormat `0x10` = LZSS-komprimiert (Fallback `0x00` unkomprimiert, wenn abgelehnt).
   - PARAM: Master `0x0803D800`, Slave `0x0803E800`, dataFormat `0x00`, kein Trailer.
7. `36 <bsc> <data>` in Blöcken ≤ maxNumberOfBlockLength, Blockzähler ab 1, Überlauf 0xFF→0x00.
8. `37` TransferExit.
9. Nur APPL: `31 01 01 95 05 08 01 00 00` Verify → pollen `31 03 01 95` → `31 02 01 95`.
10. `11 01` Hard Reset → warten, ApplicationState = 3 prüfen.

Abbruch (Strom/Netz) → Teil bleibt `NOT_VERIFIED`, FBL startet die APPL nicht und bleibt erreichbar
(Master über TCP, Slave über Funk) → Vorgang einfach wiederholen. FBL-Update wird **nicht** angeboten.

### 1.3 Firmware-Datei `.heded`
- JSON: `ECUId`, `ECUName`, `FlashParts[]` mit `Name` (FBL/APPL), `Version`, `Flashdata.Data` (**Hex-String**),
  `Flashdata.Checksum` (zlib-CRC32, nur APPL gültig), `DbgJson` (~7 MB, für HA unnötig), `ParameterCfg`.
- Größen: Master APPL 0.9.0 = 89 896 B, Slave APPL 0.74.0 = 114 900 B.
- `ParameterCfg` = `ParamConfig.json` → Parameterbeschreibung passt immer zur Software-Version.
- HA-Format: `.heded` ohne `DbgJson` (+gzip) ≈ 120–320 KB → `*.hedz` (Build-Skript-Erweiterung, optional).
  HA soll auch das Original-.heded akzeptieren (DbgJson wird beim Parsen verworfen).

### 1.4 Parameterblock
- Header LE: `MagicNumber 0xAB12` (u16), `CompatibilityIndex` (u16, Master 1 / Slave 4), `LayoutHash` (u32),
  danach Parameter LE gemäß `Offset`/`Type` aus ParamConfig, CRC-32C (poly 0xF4ACFB13 reflektiert, init/xorout 0xFFFFFFFF)
  als u32 LE am Ende. Master 744 B, Slave 180 B (Rest der 2-KB-Seite bleibt 0xFF).
- Firmware prüft Magic, CompatibilityIndex, LayoutHash, CRC → sonst Default-Parameter + `datasetPlausible = 0`.
- ParamConfig enthält Typ, Offset, Default, Einheit, Skalierung, Min/Max, Beschreibung, Enums, Arrays
  (Master 81, Slave 85 Parameter). Die Excel-Datei wird nicht benötigt.
- **Aktuelle Werte lesen:** `10 4F` (Development Session) + `23 44 <addr> <len>` (ReadMemoryByAddress)
  auf die Param-Adresse – funktioniert für Master und (geroutet) Slaves.

## 2. Architektur in der Integration

```
custom_components/fan_master/
  diag/
    transport.py   # asyncio TCP-Client, Framing, CRC16, Subsystem-Routing, Reconnect
    uds.py         # UDS-Client: request(), NRC/0x78-Handling, TesterPresent-Task, Sessions
    flasher.py     # Ablauf 1.2 (APPL + PARAM), Fortschritt-Callback, Abbruch-Sicherheit
    lzss.py        # Portierung LZSS.cs (248 Zeilen) – optional, Fallback unkomprimiert
    heded.py       # .heded/.hedz parsen, Version/ECUId/Checksumme/ParamConfig
    params.py      # ParamConfig → Schema; Block bauen/parsen (Header, LE-Encoding, CRC-32C)
  diag_manager.py  # Exklusiver Zugriff (asyncio.Lock), pausiert Modbus-Polling während Flash
  update.py        # UpdateEntity Master + je Slave
  (config_flow.py) # Options-Flow-Schritt „Parameter“ (Master/Slave wählen → Formular)
```

- **Exklusivität:** Nur ein Diagnosevorgang gleichzeitig (ein Socket). Während Flash/Param-Download
  Modbus-Schreibzugriffe sperren; Polling des betroffenen Slaves aussetzen, Entities „nicht verfügbar“.
- **Verbindung:** Diagnose-TCP nur bei Bedarf öffnen und danach schließen, damit das PC-Tool nutzbar bleibt.
- **Diagnose-Port:** in den Optionen einstellbar (Default 10000).

## 3. Benutzersicht in HA

### 3.1 Firmware-Update (Update-Plattform)
- Update-Entity „Firmware“ am Master und an jedem Slave: installierte Version (Modbus), verfügbare Version.
- Quelle der verfügbaren Firmware (Phase 1): Ordner `/config/fan_master_firmware/` mit `.heded`/`.hedz`.
  Integration wählt pro ECUId die höchste APPL-Version.
- Phase 2 (optional): Firmware als Assets an GitHub-Releases der Firmware-Repos, Download durch HA.
- Installieren: Fortschritt in %, Release-Notes aus Version/Datum, Fehler als Persistent Notification.
- Slaves nacheinander (nie parallel), Master zuletzt (Master-Reset unterbricht Funk zu allen Slaves).

### 3.2 Parameter
- Options-Flow „Parameter bearbeiten“ → Gerät wählen (Master / Slave N) → HA liest aktuellen Block
  (Fallback: Defaults) → Formular mit allen Parametern (Gruppen nach Name-Präfix, Min/Max/Einheit/Enum)
  → „Übernehmen“ → Block bauen, Download (inkl. Reset), danach zurücklesen und vergleichen.
- Zusätzlich Dienste: `fan_master.read_parameters` (gibt Werte zurück), `fan_master.write_parameters`
  (Teilmenge ändern), `fan_master.reset_parameters` (Defaults) – für Automationen/Backup.
- Sicherung: vor jedem Schreiben aktuellen Block als JSON unter `/config/fan_master_backup/` ablegen.

### 3.3 Diagnose (Nebenprodukt)
- DTCs lesen (`19 02 09`) als Attribute/Diagnose-Sensor, Button „Fehlerspeicher löschen“ (`14 FF FF FF`).
- Zusätzliche DIDs: HW-Version (0x0001), Versorgungsspannung (0x0014), RTC-Batterie (0x0050).

## 4. Phasen & Aufwand (Schätzung)

| Phase | Inhalt | Aufwand |
|---|---|---|
| 1 | `transport.py` + `uds.py` + Tests gegen Mock; Live-Test: DIDs lesen am Master und einem Slave | 1–2 Tage |
| 2 | `heded.py`, `params.py` inkl. CRC-32C; Unit-Tests: aus ParamConfig-Defaults gebauter Block ≙ Firmware-Erwartung; Block von Gerät lesen/parsen | 1–2 Tage |
| 3 | `flasher.py` PARAM-Download Master + Slave, Options-Flow + Dienste, Backup | 2 Tage |
| 4 | APPL-Flash (unkomprimiert), Update-Entities, Modbus-Pause, Recovery (Gerät im FBL erkennen und Update erneut anbieten) | 2–3 Tage |
| 5 | LZSS-Portierung (schnellere Funk-Updates), DTC-Funktionen, Doku | 1–2 Tage |
| 6 | Optional: `.hedz`-Export im Build, GitHub-Release-Quelle | 1 Tag |

Gesamt ca. 8–12 Personentage. Jede Phase einzeln als Beta (`2.1.0bX`) testbar.

## 5. Risiken & offene Punkte
1. **Einzelner Diagnose-Socket:** PC-Tool und HA blockieren sich gegenseitig → HA öffnet die Verbindung nur für die Dauer eines Auftrags und schließt sie danach (Leerlauf-Timeout wenige Sekunden). First come, first serve: Ist der Port belegt (Verbindung abgewiesen), meldet HA „Diagnoseport belegt“ und versucht es nicht dauerhaft erneut. Innerhalb von HA serialisiert ein Lock alle Diagnoseaufträge.
2. ~~LayoutHash-Abweichung Master~~ – erledigt, Fehlinterpretation: `3899162764` = `0xE868808C`, identisch mit `Param.hpp:86`. HA prüft trotzdem vor dem Schreiben den LayoutHash des gelesenen Blocks gegen die ParamConfig.
3. **Seriennummer per Diagnose lesbar:** DID `0x0007` liefert die 16-Bit-Seriennummer (`FBL_Appl_DIAG.cpp:64`). Damit kann auch die manuelle Einrichtung künftig die Seriennummer als `unique_id` verwenden (wenn der Diagnoseport frei ist).
3b. **Slave 30:** Modbus-Bug betrifft nur Modbus; Diagnose-Routing über Subsystem-ID 30 noch zu verifizieren.
4. **Funkstörungen** bei Slave-Flash: Retries pro Block; bei Abbruch bleibt Slave im FBL → Update-Entity bietet Wiederholung an.
5. **Master-Flash** unterbricht Modbus und Funk für ~10–30 s; Slaves laufen autark weiter (Timeout 240 s).
6. Noch nicht am Gerät verifiziert: exakte Bytes von 0x34-Format (LZSS-Flag `0x10`), Verify-Routine-Optionen, Verhalten von 0x23 über Funk (Blockgröße). → Phase 1 beginnt mit einem Live-Lese-Test.

## 6. Vorgeschlagene nächste Schritte
1. Phase 1 umsetzen und mit einem Testskript live gegen den Master prüfen (nur lesende Dienste – kein Risiko).
2. Danach Phase 2–3 (Parameter) vor Phase 4 (Flashen), da geringeres Risiko und sofortiger Nutzen.
