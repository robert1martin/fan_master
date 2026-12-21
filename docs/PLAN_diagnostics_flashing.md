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

## 2. Architektur: Diagnose-Panel in der Integration (Entscheidung 2026-12-21)

Keine HA-App, kein Options-Flow-Formular. Die Integration bringt ein eigenes **Seitenleisten-Panel**
mit (Weboberfläche), das über die **WebSocket-API von HA** mit der Integration spricht.
Login/Rechte über HA (Panel nur für Admins), funktioniert bei jeder Installationsart.

```
custom_components/fan_master/
  diag/                 # pure asyncio, ohne HA-Abhängigkeit (Phase 1+2 fertig)
    transport.py  uds.py  session.py  heded.py  params.py
    flasher.py          # Phase 3/4: Download-Ablauf 1.2 (PARAM + APPL), Fortschritt-Callback
    lzss.py             # Phase 5
    dtc_names.py        # DTC-Klartexte aus den Firmware-Headern
  diag_manager.py       # ein Job gleichzeitig, Job-Status + Fortschritt, Modbus-Pause, Backups
  websocket.py          # WS-Befehle fan_master/diag/* (require_admin)
  panel.py              # registriert Panel + statischen Pfad /fan_master_panel/
  paramcfg/             # mitgelieferte ParamConfigs (ecu<ID>_<layouthash>.json)
  frontend/
    fan-master-panel.js # ein Web-Component-Bundle (LitElement aus HA-Frontend, kein Build-Schritt)
```

### 2.1 WebSocket-API (alle `require_admin`)
| Befehl | Zweck |
|---|---|
| `fan_master/diag/overview` | Einträge (Master) + Slaves mit Identifikation (aus Cache, optional `refresh`) |
| `fan_master/diag/identify` | ECU-Info eines Geräts live lesen |
| `fan_master/diag/dtcs` / `dtcs_clear` | Fehlerspeicher lesen (Klartext) / löschen |
| `fan_master/diag/params_read` | Schema (Gruppen, Einheit, Min/Max, Doku) + aktuelle Werte + Defaults |
| `fan_master/diag/params_write` | geänderte Werte → Job (Backup, Download, Reset, Zurücklesen) |
| `fan_master/diag/params_backups` / `params_restore` | Backups auflisten / wiederherstellen |
| `fan_master/diag/firmware_list` / `firmware_upload` | Firmware-Dateien verwalten (Upload per HTTP-View) |
| `fan_master/diag/flash` | APPL-Update eines Geräts → Job |
| `fan_master/diag/subscribe_jobs` | Live-Fortschritt aller Jobs (Event-Stream) |

### 2.2 Job-Modell
- `diag_manager` führt genau **einen** Diagnose-Job gleichzeitig aus (ein Socket); weitere werden abgelehnt
  („Diagnose beschäftigt“) – first come, first serve, auch gegenüber dem PC-Tool.
- Jobs laufen als HA-Hintergrund-Task, unabhängig davon ob das Panel offen ist; Fortschritt/Log
  per WS-Subscription. Beim Entladen der Integration wird ein laufender Job sauber zu Ende geführt
  oder (vor dem Löschen) abgebrochen.
- Während eines Jobs am Master: Modbus-Polling pausiert, Entities „nicht verfügbar“.
  Während eines Jobs an Slave N: Schreibzugriffe auf Slave N gesperrt.
- Backups/Firmware unter `/config/fan_master/` (`backups/`, `firmware/`).

### 2.3 Oberfläche (Panel „Fan Master“ in der Seitenleiste)
- **Übersicht:** Master + Slaves als Karten: Versionen, HW, Applikationsstatus, Verbindung, DTC-Anzahl.
- **Gerät:** Tabs *Info* · *Fehlerspeicher* · *Parameter* · *Firmware*.
- **Parameter:** gruppiert nach Name (`BSW.Supply`, `ASW.FAN.Regulator`, …), Eingabe je Typ (Zahl mit
  Einheit/Grenzen, Schalter, Text), geänderte Felder markiert, „Auf Standard“, Diff-Ansicht vor dem
  Schreiben, Fortschrittsdialog, Backup-Liste mit Wiederherstellen.
- **Firmware:** Upload `.heded/.hedz`, Anzeige installiert/verfügbar, Flashen mit Fortschritt,
  Sammel-Update aller Slaves (nacheinander, Master zuletzt).
- Sprache folgt der HA-Spracheinstellung (de/en).

Die bisherigen Aktionen `diagnostic_probe` / `read_parameters` bleiben als Lese-Aktionen für
Automationen erhalten. Optional später zusätzlich Update-Entities, die auf dieselben Jobs zugreifen.

## 4. Phasen & Aufwand (aktualisiert)

| Phase | Inhalt | Status |
|---|---|---|
| 1 | Transport + UDS + Lese-Aktion, live verifiziert (Master + Slaves per Funk) | ✔ 2.1.0b1 |
| 2 | Firmware-Container + Parameterblock bauen/lesen, = Firmware-DefaultParam; live gelesen, CRC gültig | ✔ 2.1.0b3 |
| 3a | Panel-Grundgerüst: Panel/Static/WS-API, `diag_manager` mit Jobs, Übersicht + Info + Fehlerspeicher | 2 Tage |
| 3b | `flasher.py` PARAM-Download, Parameter-Editor im Panel, Backups/Restore; Live-Test an Slave 1 | 2–3 Tage |
| 4 | APPL-Flash (unkomprimiert) + Firmware-Tab, Modbus-Pause, Recovery (Gerät im FBL) | 2–3 Tage |
| 5 | LZSS, Sammel-Update, Feinschliff, Doku | 1–2 Tage |

## 5. Risiken & offene Punkte
1. **Einzelner Diagnose-Socket:** PC-Tool und HA blockieren sich gegenseitig → HA öffnet die Verbindung nur für die Dauer eines Auftrags und schließt sie danach (Leerlauf-Timeout wenige Sekunden). First come, first serve: Ist der Port belegt (Verbindung abgewiesen), meldet HA „Diagnoseport belegt“ und versucht es nicht dauerhaft erneut. Innerhalb von HA serialisiert ein Lock alle Diagnoseaufträge.
2. ~~LayoutHash-Abweichung Master~~ – erledigt, Fehlinterpretation: `3899162764` = `0xE868808C`, identisch mit `Param.hpp:86`. HA prüft trotzdem vor dem Schreiben den LayoutHash des gelesenen Blocks gegen die ParamConfig.
3. **Seriennummer per Diagnose lesbar:** DID `0x0007` liefert die 16-Bit-Seriennummer (`FBL_Appl_DIAG.cpp:64`). Damit kann auch die manuelle Einrichtung künftig die Seriennummer als `unique_id` verwenden (wenn der Diagnoseport frei ist).
3b. **Slave 30:** Modbus-Bug betrifft nur Modbus; Diagnose-Routing über Subsystem-ID 30 noch zu verifizieren.
4. **Funkstörungen** bei Slave-Flash: Retries pro Block; bei Abbruch bleibt Slave im FBL → Update-Entity bietet Wiederholung an.
5. **Master-Flash** unterbricht Modbus und Funk für ~10–30 s; Slaves laufen autark weiter (Timeout 240 s).
6. Noch nicht am Gerät verifiziert: exakte Bytes von 0x34-Format (LZSS-Flag `0x10`), Verify-Routine-Optionen, Verhalten von 0x23 über Funk (Blockgröße). → Phase 1 beginnt mit einem Live-Lese-Test.

## 6. Nächste Schritte
1. Phase 3a: Panel-Grundgerüst (nur lesend) – Übersicht, Info, Fehlerspeicher.
2. Phase 3b: Parameter schreiben über das Panel, erster Live-Test an Slave 1 mit unkritischem Parameter.
