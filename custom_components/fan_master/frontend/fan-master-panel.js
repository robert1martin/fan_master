/* Fan Master diagnostics panel - plain custom element, no build step, no dependencies. */
const TEXTS = {
  en: {
    title: "Fan Master Diagnostics", identifyAll: "Identify all devices", master: "Master",
    slave: "Slave", online: "Connected", offline: "Offline", dtc: "DTC present", noDtc: "No DTC",
    back: "Back", info: "Info", dtcs: "Fault memory", refresh: "Refresh", read: "Read",
    clear: "Clear fault memory", confirmClear: "Really clear the fault memory of this device?",
    code: "Code", text: "Description", status: "Status", active: "Active", yes: "yes", no: "no",
    noEntries: "No Fan Master loaded.", staleFrontend: "The panel ({panel}) is older than the installed integration ({backend}). Please reload the page (Ctrl+F5 / clear app cache).", noDtcs: "Fault memory is empty.", notRead: "Not read yet.",
    busy: "Diagnostic port busy (e.g. PC tool connected)", failed: "Diagnostic error",
    job: "Diagnostic job running", identifying: "Identifying...", cleared: "Fault memory cleared.",
    deviceId: "Device ID", appState: "Application state", fbl: "Bootloader version",
    appl: "Application version", build: "Build date", hw: "Hardware version", serial: "Serial number",
    supply: "Supply voltage", rtc: "RTC battery", fw: "Firmware", host: "Host",
    dataset: "Dataset plausible", unknown: "unknown",
    params: "Parameters", valid: "valid", invalid: "invalid", search: "Search...", onlyDiff: "Only changed (\u2260 default)",
    discard: "Reset (discard changes)", allDefault: "All to default", write: "Write", pending: "pending changes",
    confirmWrite: "Write these parameters?", writeWarn: "The device will be put into the bootloader and restarted. For the master, Modbus is interrupted for about 20 s. A backup is saved automatically before writing.",
    writeOk: "Parameters written, verified and accepted by the device.", writeNotAccepted: "Parameters were written, but the device does not report a plausible dataset - please check the fault memory.", defaultLbl: "Default", showBackups: "Show backups", restore: "Restore",
    confirmRestore: "Restore this backup? The device will be restarted.", noBackups: "No backups.", backups: "Backups", validErr: "Validation",
    badNum: "Invalid number", outOfRange: "Value out of range", strTooLong: "Too long (max {n} bytes)", storedAs: "will be stored as",
    typed: "entered", invalidN: "invalid", checkFailed: "Validation failed", backupCreate: "Create backup", backupDone: "Backup saved:",
    backupAll: "Back up all devices", backupAllRes: "Backup", okN: "ok", failedN: "failed", reason: "Reason", reasonManual: "manual", reasonBefore: "before write",
    layoutStored: "Layout stored", layoutExpected: "Software expects", layoutMigration: "Layout migration",
    unknownSw: "Unknown software version {v} \u2013 parameters can only be written after the matching firmware file (.heded) has been uploaded.",
    migAlert: "Parameter layout differs (software update). Values were carried over into the new layout \u2013 please review and write.",
    migUnreadable: "The stored layout is unknown; the defaults of the new layout are shown.",
    migReport: "Migration report", migRenamed: "Renamed", migNew: "New (default)", migDropped: "Dropped", migReset: "Reset (invalid)", migDefChg: "Changed defaults (note)", migTaken: "taken over unchanged",
    confirmMig: "Layout migration is active: the whole parameter block is rewritten in the new layout.", unknownLayout: "unknown",
    firmware: "Firmware", fwInstalled: "Installed", fwUpload: "Upload firmware file", fwUploading: "Uploading...", fwUploaded: "Firmware file imported:",
    fwAvailable: "Available firmware files", fwNone: "No firmware files for this device type.", fwNewer: "newer", fwSame: "same", fwOlder: "older", fwUnknownCmp: "?",
    bulkBtn: "Update all fan controllers", bulkTitle: "Update all fan controllers", bulkFile: "Firmware", bulkOnlyOutdated: "Only outdated", bulkNoFw: "No fan controller firmware stored. Upload one on the firmware tab of a fan controller.",
    bulkNote: "The bootloader is not updated by the bulk update.", bulkWillUpdate: "Will be updated", bulkSkipOffline: "offline", bulkSkipUpToDate: "already up to date", bulkSkipNewer: "newer version installed", bulkSkipBootloader: "Bootloader update required – flash individually in the firmware tab", bulkReadingFbl: "Reading bootloader versions …", bulkInstalledFile: "device / file", bulkStart: "Start update", bulkCancel: "Close",
    bulkConfirm: "Update {n} fan controller(s) to application {v}? Parameters are backed up first and migrated if needed. This takes several minutes per device.", bulkNothing: "No fan controller needs an update.", bulkProgress: "Fan controller", bulkResult: "Result", bulkOk: "updated", bulkErr: "failed", bulkSkipped: "skipped", bulkDone: "Bulk update finished.", slaveCol: "Fan controller",
    fwFlash: "Flash", fwDelete: "Delete", fwConfirmDelete: "Delete this firmware file?", fwSelect: "Select", fwSelected: "selected", fwWithFbl: "Also flash bootloader",
    fwFblWarn: "Attention: The device must not lose power during the bootloader update. If this goes wrong, the device can only be rescued via USB with the PC tool. The application is always flashed as well.",
    fwFblMismatch: "Attention: The file contains a different bootloader ({file}) than the device ({installed}). Flashing the application without the matching bootloader only makes sense if you know exactly what you are doing.",
    fwDowngrade: "Allow downgrade", fwFlashDone: "Firmware flashed.", fwParams: "Parameters", fwParamsUnchanged: "unchanged", fwParamsMigrated: "migrated to the new layout", fwParamsRewritten: "rewritten",
    fwConfirmTitle: "Flash firmware?", fwConfirmBackup: "A parameter backup is created first; parameters are migrated to the new layout if required.", fwConfirmMaster: "Master: Modbus is interrupted for about 1 minute.", fwNeedIdent: "Read the device information first.",
    fwGitFetch: "Fetch latest firmware from Git", fwGitFetching: "Loading firmware from Git (approx. 17 MB)...", fwGitImported: "Version {v} imported.", fwGitPresent: "Version {v} already present.", fwGitHint: "Set up the Git source in the options of the integration.",
    fwFileFbl: "Bootloader", fwFileAppl: "Application", fwNotAccepted: "Firmware flashed, but the device does not report a plausible dataset - please check parameters and fault memory.",
    prog_check: "Checking", prog_backup: "Backing up parameters", prog_fbl_bootloader: "Bootloader: entering", prog_fbl_erase: "Bootloader: erasing", prog_fbl_transfer: "Bootloader: transfer", prog_fbl_verify: "Bootloader: verifying", prog_fbl_patch: "Bootloader: updating (do not power off!)", prog_fbl_done: "Bootloader updated",
    prog_appl_bootloader: "Application: entering bootloader", prog_appl_erase: "Application: erasing", prog_appl_transfer: "Application: transfer", prog_appl_verify: "Application: verifying", prog_appl_reset: "Application: restarting", prog_appl_done: "Application flashed", prog_verify_versions: "Verifying versions",
    prog_params: "Parameters: updating", prog_params_read: "Parameters: reading", prog_params_bootloader: "Parameters: entering bootloader", prog_params_transfer: "Parameters: transfer", prog_params_erase: "Parameters: erasing", prog_params_verify: "Parameters: verifying", prog_params_reset: "Parameters: restarting", prog_params_done: "Parameters written", prog_verify: "Verifying", prog_done: "Done",

  },
  de: {
    title: "Fan Master Diagnose", identifyAll: "Alle Ger\u00e4te identifizieren", master: "Master",
    slave: "Slave", online: "Verbunden", offline: "Offline", dtc: "Fehler vorhanden", noDtc: "Kein Fehler",
    back: "Zur\u00fcck", info: "Info", dtcs: "Fehlerspeicher", refresh: "Aktualisieren", read: "Lesen",
    clear: "Fehlerspeicher l\u00f6schen", confirmClear: "Fehlerspeicher dieses Ger\u00e4ts wirklich l\u00f6schen?",
    code: "Code", text: "Beschreibung", status: "Status", active: "Aktiv", yes: "ja", no: "nein",
    noEntries: "Kein Fan Master geladen.", staleFrontend: "Das Panel ({panel}) ist älter als die installierte Integration ({backend}). Bitte die Seite neu laden (Strg+F5 bzw. App-Cache leeren).", noDtcs: "Fehlerspeicher ist leer.", notRead: "Noch nicht gelesen.",
    busy: "Diagnose-Port belegt (z. B. PC-Tool verbunden)", failed: "Diagnosefehler",
    job: "Diagnose l\u00e4uft", identifying: "Identifiziere...", cleared: "Fehlerspeicher gel\u00f6scht.",
    deviceId: "Ger\u00e4te-ID", appState: "Anwendungszustand", fbl: "Bootloader-Version",
    appl: "Applikationsversion", build: "Build-Datum", hw: "Hardware-Version", serial: "Seriennummer",
    supply: "Versorgungsspannung", rtc: "RTC-Batterie", fw: "Firmware", host: "Host",
    dataset: "Datensatz plausibel", unknown: "unbekannt",
    params: "Parameter", valid: "g\u00fcltig", invalid: "ung\u00fcltig", search: "Suchen...", onlyDiff: "Nur ge\u00e4nderte (\u2260 Standard)",
    discard: "Zur\u00fccksetzen (\u00c4nderungen verwerfen)", allDefault: "Alle auf Standard", write: "Schreiben", pending: "\u00c4nderungen offen",
    confirmWrite: "Diese Parameter schreiben?", writeWarn: "Das Ger\u00e4t wird daf\u00fcr in den Bootloader versetzt und neu gestartet. Beim Master ist Modbus daf\u00fcr ca. 20 s unterbrochen. Vor dem Schreiben wird automatisch ein Backup gespeichert.",
    writeOk: "Parameter geschrieben, verifiziert und vom Gerät übernommen.", writeNotAccepted: "Parameter wurden geschrieben, aber das Gerät meldet keinen plausiblen Datensatz – bitte Fehlerspeicher prüfen.", defaultLbl: "Standard", showBackups: "Backups anzeigen", restore: "Wiederherstellen",
    confirmRestore: "Dieses Backup wiederherstellen? Das Ger\u00e4t wird neu gestartet.", noBackups: "Keine Backups.", backups: "Backups", validErr: "Pr\u00fcfung",
    badNum: "Ung\u00fcltige Zahl", outOfRange: "Wert au\u00dferhalb", strTooLong: "Zu lang (max. {n} Bytes)", storedAs: "wird gespeichert als",
    typed: "eingegeben", invalidN: "ung\u00fcltig", checkFailed: "Pr\u00fcfung fehlgeschlagen", backupCreate: "Backup erstellen", backupDone: "Backup gespeichert:",
    backupAll: "Alle Ger\u00e4te sichern", backupAllRes: "Backup", okN: "ok", failedN: "fehlgeschlagen", reason: "Grund", reasonManual: "manuell", reasonBefore: "vor Schreiben",
    layoutStored: "Layout gespeichert", layoutExpected: "Software erwartet", layoutMigration: "Layout-Migration",
    unknownSw: "Unbekannte Software-Version {v} \u2013 Parameter k\u00f6nnen erst geschrieben werden, wenn die passende Firmware-Datei (.heded) hochgeladen wurde.",
    migAlert: "Parameter-Layout weicht ab (Software-Update). Werte wurden ins neue Layout \u00fcbernommen \u2013 bitte pr\u00fcfen und schreiben.",
    migUnreadable: "Das gespeicherte Layout ist unbekannt; die Standardwerte des neuen Layouts werden angezeigt.",
    migReport: "Migrationsbericht", migRenamed: "Umbenannt", migNew: "Neu (Default)", migDropped: "Entfallen", migReset: "Zur\u00fcckgesetzt (Grund)", migDefChg: "Ge\u00e4nderte Defaults (Hinweis)", migTaken: "unver\u00e4ndert \u00fcbernommen",
    confirmMig: "Layout-Migration aktiv: Der gesamte Parameterblock wird im neuen Layout neu geschrieben.", unknownLayout: "unbekannt",
    firmware: "Firmware", fwInstalled: "Installiert", fwUpload: "Firmware-Datei hochladen", fwUploading: "Lade hoch...", fwUploaded: "Firmware-Datei importiert:",
    fwAvailable: "Verf\u00fcgbare Firmware-Dateien", fwNone: "Keine Firmware-Dateien f\u00fcr diesen Ger\u00e4tetyp.", fwNewer: "neuer", fwSame: "gleich", fwOlder: "\u00e4lter", fwUnknownCmp: "?",
    bulkBtn: "Alle L\u00fcfter-Controller aktualisieren", bulkTitle: "Alle L\u00fcfter-Controller aktualisieren", bulkFile: "Firmware", bulkOnlyOutdated: "Nur veraltete", bulkNoFw: "Keine L\u00fcfter-Controller-Firmware gespeichert. Auf dem Firmware-Tab eines L\u00fcfter-Controllers hochladen.",
    bulkNote: "Der Bootloader wird beim Sammel-Update nicht aktualisiert.", bulkWillUpdate: "Wird aktualisiert", bulkSkipOffline: "offline", bulkSkipUpToDate: "bereits aktuell", bulkSkipNewer: "neuere Version installiert", bulkSkipBootloader: "Bootloader-Update erforderlich – bitte einzeln im Firmware-Tab flashen", bulkReadingFbl: "Lese Bootloader-Versionen …", bulkInstalledFile: "Gerät / Datei", bulkStart: "Update starten", bulkCancel: "Schlie\u00dfen",
    bulkConfirm: "{n} L\u00fcfter-Controller auf Applikation {v} aktualisieren? Vorher wird ein Parameter-Backup erstellt, die Parameter werden bei Bedarf migriert. Das dauert mehrere Minuten pro Ger\u00e4t.", bulkNothing: "Kein L\u00fcfter-Controller muss aktualisiert werden.", bulkProgress: "L\u00fcfter-Controller", bulkResult: "Ergebnis", bulkOk: "aktualisiert", bulkErr: "fehlgeschlagen", bulkSkipped: "\u00fcbersprungen", bulkDone: "Sammel-Update abgeschlossen.", slaveCol: "L\u00fcfter-Controller",
    fwFlash: "Flashen", fwDelete: "L\u00f6schen", fwConfirmDelete: "Diese Firmware-Datei l\u00f6schen?", fwSelect: "Ausw\u00e4hlen", fwSelected: "ausgew\u00e4hlt", fwWithFbl: "Bootloader mitflashen",
    fwFblWarn: "Achtung: W\u00e4hrend des Bootloader-Updates darf die Stromversorgung des Ger\u00e4ts nicht unterbrochen werden. Bei einem Fehler in diesem Moment ist das Ger\u00e4t nur noch \u00fcber USB mit dem PC-Tool zu retten. Die Applikation wird dabei immer mitgeflasht.",
    fwFblMismatch: "Achtung: Die Datei enth\u00e4lt einen anderen Bootloader ({file}) als das Ger\u00e4t ({installed}). Die Applikation ohne passenden Bootloader zu flashen ist nur sinnvoll, wenn du genau wei\u00dft, was du tust.",
    fwDowngrade: "Downgrade erlauben", fwFlashDone: "Firmware geflasht.", fwParams: "Parameter", fwParamsUnchanged: "unver\u00e4ndert", fwParamsMigrated: "ins neue Layout migriert", fwParamsRewritten: "neu geschrieben",
    fwConfirmTitle: "Firmware flashen?", fwConfirmBackup: "Vorher wird ein Parameter-Backup erstellt; die Parameter werden bei Bedarf ins neue Layout migriert.", fwConfirmMaster: "Master: Modbus ist ca. 1 Minute unterbrochen.", fwNeedIdent: "Zuerst die Ger\u00e4teinfo lesen.",
    fwGitFetch: "Neueste Firmware von Git laden", fwGitFetching: "Lade Firmware von Git (ca. 17 MB)...", fwGitImported: "Version {v} importiert.", fwGitPresent: "Version {v} bereits vorhanden.", fwGitHint: "Git-Quelle in den Optionen der Integration einrichten.",
    fwFileFbl: "Bootloader", fwFileAppl: "Applikation", fwNotAccepted: "Firmware geflasht, aber das Ger\u00e4t meldet keinen plausiblen Datensatz - bitte Parameter und Fehlerspeicher pr\u00fcfen.",
    prog_check: "Pr\u00fcfe", prog_backup: "Sichere Parameter", prog_fbl_bootloader: "Bootloader: starte Bootloader", prog_fbl_erase: "Bootloader: l\u00f6sche", prog_fbl_transfer: "Bootloader: \u00dcbertragung", prog_fbl_verify: "Bootloader: pr\u00fcfe", prog_fbl_patch: "Bootloader: aktualisiere (Strom nicht trennen!)", prog_fbl_done: "Bootloader aktualisiert",
    prog_appl_bootloader: "Applikation: starte Bootloader", prog_appl_erase: "Applikation: l\u00f6sche", prog_appl_transfer: "Applikation: \u00dcbertragung", prog_appl_verify: "Applikation: pr\u00fcfe", prog_appl_reset: "Applikation: Neustart", prog_appl_done: "Applikation geflasht", prog_verify_versions: "Pr\u00fcfe Versionen",
    prog_params: "Parameter: aktualisiere", prog_params_read: "Parameter: lese", prog_params_bootloader: "Parameter: starte Bootloader", prog_params_transfer: "Parameter: \u00dcbertragung", prog_params_erase: "Parameter: l\u00f6sche", prog_params_verify: "Parameter: pr\u00fcfe", prog_params_reset: "Parameter: Neustart", prog_params_done: "Parameter geschrieben", prog_verify: "Pr\u00fcfe", prog_done: "Fertig",

  },
};

const INT_RANGE = { uint8_t: [0, 255], int8_t: [-128, 127], uint16_t: [0, 65535], int16_t: [-32768, 32767], uint32_t: [0, 4294967295], int32_t: [-2147483648, 2147483647] };
const PANEL_VERSION = new URL(import.meta.url).searchParams.get("v");
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

const STYLE = `
:host { display: block; background: var(--primary-background-color); color: var(--primary-text-color); min-height: 100vh; font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif); }
.bar { display: flex; align-items: center; gap: 8px; height: 56px; padding: 0 12px; background: var(--app-header-background-color, var(--primary-color)); color: var(--app-header-text-color, #fff); font-size: 20px; position: sticky; top: 0; z-index: 2; }
.bar .grow { flex: 1; }
*, *::before, *::after { box-sizing: border-box; }
.content { padding: 16px; max-width: 1200px; margin: 0 auto; }
input, select, button { max-width: 100%; }
.card, .grid > *, .toolbar > * { min-width: 0; }
.card { background: var(--card-background-color, #fff); border-radius: var(--ha-card-border-radius, 12px); border: 1px solid var(--divider-color); padding: 16px; margin-bottom: 16px; }
.card h2 { margin: 0 0 8px; font-size: 18px; font-weight: 500; }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px; }
.dev { cursor: pointer; margin: 0; padding: 12px; transition: box-shadow .15s; }
.dev:hover { box-shadow: 0 2px 8px rgba(0,0,0,.25); }
.dev b { display: block; margin-bottom: 4px; }
.sec { color: var(--secondary-text-color); font-size: 13px; }
.ok { color: var(--success-color, #43a047); } .err { color: var(--error-color, #db4437); }
.btn { background: var(--primary-color); color: var(--text-primary-color, #fff); border: 0; border-radius: 18px; padding: 8px 18px; font: inherit; cursor: pointer; margin: 4px 8px 4px 0; }
.btn.flat { background: transparent; color: var(--primary-color); border: 1px solid var(--divider-color); }
.btn.danger { background: var(--error-color, #db4437); }
.btn:disabled { opacity: .5; cursor: default; }
.alert { padding: 10px 14px; border-radius: 8px; margin-bottom: 12px; border-left: 4px solid var(--error-color, #db4437); background: color-mix(in srgb, var(--error-color, #db4437) 12%, transparent); }
.alert.info { border-color: var(--primary-color); background: color-mix(in srgb, var(--primary-color) 12%, transparent); }
.alert.success { border-color: var(--success-color, #43a047); background: color-mix(in srgb, var(--success-color, #43a047) 12%, transparent); }
table { border-collapse: collapse; width: 100%; } td, th { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--divider-color); font-size: 14px; }
th { color: var(--secondary-text-color); font-weight: 500; } td.k { color: var(--secondary-text-color); width: 40%; }
.tabs { display: flex; flex-wrap: nowrap; gap: 4px; border-bottom: 1px solid var(--divider-color); margin-bottom: 12px; overflow-x: auto; -webkit-overflow-scrolling: touch; max-width: 100%; }
.tab { padding: 10px 16px; white-space: nowrap; flex: 0 0 auto; cursor: pointer; border-bottom: 2px solid transparent; color: var(--secondary-text-color); }
.tab.on { color: var(--primary-color); border-color: var(--primary-color); }
.toolbar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin: 8px 0; }
.toolbar input[type=search] { padding: 6px 10px; border: 1px solid var(--divider-color); border-radius: 8px; background: transparent; color: inherit; font: inherit; }
details.grp { border: 1px solid var(--divider-color); border-radius: 8px; margin: 8px 0; padding: 0 10px; }
details.grp > summary { cursor: pointer; padding: 8px 0; font-weight: 500; }
.prow { display: grid; grid-template-columns: minmax(160px, 1fr) minmax(140px, 1fr) 2fr; gap: 8px; align-items: center; padding: 4px 6px; border-top: 1px solid var(--divider-color); }
.prow.chg { background: color-mix(in srgb, var(--primary-color) 14%, transparent); }
.prow input.bad { border-color: var(--error-color, #db4437); }
.phint { font-size: 12px; margin-top: 2px; } .phint.err { color: var(--error-color, #db4437); } .phint.warn { color: var(--warning-color, #ffa600); }
.prow > * { min-width: 0; overflow-wrap: anywhere; }
.prow input[type=text], .prow input[type=number] { width: 100%; max-width: 100%; min-width: 0; box-sizing: border-box; padding: 4px 8px; border: 1px solid var(--divider-color); border-radius: 6px; background: transparent; color: inherit; font: inherit; }
.dot { display: none; width: 8px; height: 8px; border-radius: 50%; background: var(--warning-color, #ffa600); margin-left: 6px; vertical-align: middle; }
.prow.ndef .dot { display: inline-block; }
.badge { padding: 2px 10px; border-radius: 10px; font-size: 12px; border: 1px solid currentColor; }
.spin { display: inline-block; width: 14px; height: 14px; border: 2px solid var(--divider-color); border-top-color: var(--primary-color); border-radius: 50%; animation: s 1s linear infinite; vertical-align: middle; }
@keyframes s { to { transform: rotate(360deg); } }
@media (max-width: 600px) {
  .content { padding: 8px; }
  .card { padding: 12px; }
  .bar { padding: 0 4px; font-size: 18px; }
  details.grp { padding: 0 12px 8px; }
  .prow { grid-template-columns: minmax(0, 1fr); gap: 4px; padding: 8px 4px; overflow-wrap: anywhere; }
  .toolbar input[type=search] { width: 100%; }
  table.resp, table.resp tbody, table.resp tr, table.resp td { display: block; width: 100%; }
  table.resp thead { display: none; }
  table.resp tr { border: 1px solid var(--divider-color); border-radius: 8px; margin-bottom: 8px; padding: 6px; }
  table.resp td { border: none; padding: 2px 6px; overflow-wrap: anywhere; }
  table.resp td[data-label]::before { content: attr(data-label) ": "; color: var(--secondary-text-color); font-size: 12px; }
  table.resp td.actions { display: flex; flex-wrap: wrap; gap: 6px; }
  table.resp td.actions .btn { margin: 2px 0; }
  td.k { width: auto; }
}
`;

class FanMasterPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null; this._narrow = false;
    this._entries = []; this._job = null; this._unsub = null;
    this._view = null;       // null = overview, else {entry_id, device}
    this._tab = "info";
    this._busy = new Set();  // "entry:device" keys currently loading
    this._errors = {};       // key -> message
    this._dtcs = {};         // key -> list
    this._notice = null;
    this._started = false;
    this._params = {};       // key -> {data}
    this._paramEdits = {};   // key -> {paramName: editedValue}
    this._pFilter = ""; this._pOnlyDiff = false; this._pOpen = new Set();
    this._backups = {};      // key -> list | undefined
    this._backupAllRes = {}; // entry_id -> {ok, failed:[names]}
    this._fw = {};           // key -> list of firmware summaries
    this._fwSel = {};        // key -> {filename, withFbl, downgrade}
    this._uploading = false;
    this._bulk = {};         // entry_id -> {files, filename, onlyOutdated, running, result}
    this._fetching = false;
    this._fwSrc = {};        // entry_id -> {master, slave} configured flags
    this.shadowRoot.addEventListener("click", (e) => this._onClick(e));
    this.shadowRoot.addEventListener("input", (e) => this._onParamInput(e));
    this.shadowRoot.addEventListener("change", (e) => { this._onFwInput(e); this._onParamInput(e); });
    this.shadowRoot.addEventListener("toggle", (e) => {
      const d = e.target;
      if (d?.classList?.contains("grp") && !this._pFilter && !this._pOnlyDiff) { if (d.open) this._pOpen.add(d.dataset.group); else this._pOpen.delete(d.dataset.group); }
    }, true);
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._started) { this._started = true; this._start(); }
  }
  set narrow(v) { this._narrow = v; this._render(); }
  set panel(_v) {}
  get _t() { return TEXTS[(this._hass?.language || "en").startsWith("de") ? "de" : "en"]; }

  disconnectedCallback() { if (this._unsub) { this._unsub(); this._unsub = null; } this._started = false; }

  async _start() {
    await this._loadOverview();
    try {
      this._unsub = await this._hass.connection.subscribeMessage((ev) => { this._job = ev.job; this._render(); }, { type: "fan_master/diag/subscribe_jobs" });
    } catch (err) { console.warn("fan_master: job subscription failed", err); }
  }

  async _loadOverview() {
    try { const ov = await this._hass.callWS({ type: "fan_master/diag/overview" }); this._fwSrc = {}; this._entries = ov.entries; this._backendVersion = ov.version; } catch (err) { this._notice = { type: "error", text: this._errText(err) }; }
    this._render();
  }

  _errText(err) {
    if (err?.code === "busy") return this._t.busy;
    return `${this._t.failed}: ${err?.message || err?.code || err}`;
  }

  _key(entryId, device) { return `${entryId}:${device}`; }

  async _call(type, entryId, device) {
    const key = this._key(entryId, device);
    this._busy.add(key); delete this._errors[key]; this._render();
    try { return await this._hass.callWS({ type, entry_id: entryId, device }); }
    catch (err) { this._errors[key] = this._errText(err); return null; }
    finally { this._busy.delete(key); this._render(); }
  }

  async _identify(entryId, device) {
    const info = await this._call("fan_master/diag/identify", entryId, device);
    if (!info) return;
    const entry = this._entries.find((e) => e.entry_id === entryId);
    if (!entry) return;
    const ident = { info, timestamp: Date.now() / 1000 };
    if (device === 0) entry.master.identification = ident;
    else { const s = entry.slaves.find((x) => x.id === device); if (s) s.identification = ident; }
    this._render();
  }

  async _identifyAll(entryId) {
    const entry = this._entries.find((e) => e.entry_id === entryId);
    if (!entry) return;
    const devices = [0, ...entry.slaves.map((s) => s.id)];
    for (const d of devices) { const k = this._key(entryId, d); this._busy.add(k); delete this._errors[k]; }
    this._render();
    try {
      const res = await this._hass.callWS({ type: "fan_master/diag/identify_all", entry_id: entryId });
      const ts = Date.now() / 1000;
      for (const d of devices) {
        const info = res[String(d)];
        if (!info) continue;
        if (info.error) { this._errors[this._key(entryId, d)] = `${this._t.failed}: ${info.error}`; continue; }
        const ident = { info, timestamp: ts };
        if (d === 0) entry.master.identification = ident;
        else { const s = entry.slaves.find((x) => x.id === d); if (s) s.identification = ident; }
      }
    } catch (err) {
      const text = this._errText(err);
      for (const d of devices) this._errors[this._key(entryId, d)] = text;
    } finally {
      for (const d of devices) this._busy.delete(this._key(entryId, d));
    }
    this._render();
    this._loadOverview();
  }

  async _readDtcs(entryId, device) {
    const list = await this._call("fan_master/diag/dtcs", entryId, device);
    if (list) this._dtcs[this._key(entryId, device)] = list;
    this._render();
  }

  async _clearDtcs(entryId, device) {
    if (!confirm(this._t.confirmClear)) return;
    if (await this._call("fan_master/diag/dtcs_clear", entryId, device)) {
      this._notice = { type: "success", text: this._t.cleared };
      await this._readDtcs(entryId, device);
      this._loadOverview();
    }
  }

  _onClick(e) {
    const el = e.target.closest("[data-act]");
    if (!el || el.disabled) return;
    const { act, entry, device } = el.dataset;
    const dev = device === undefined ? undefined : Number(device);
    this._notice = null;
    if (act === "open") { this._view = { entry_id: entry, device: dev }; this._tab = "info"; this._render(); }
    else if (act === "back") { this._view = null; this._loadOverview(); }
    else if (act === "tab") {
      this._tab = el.dataset.tab; this._render();
      if (this._tab === "firmware" && this._view && !this._fw[this._key(this._view.entry_id, this._view.device)]) this._fwLoad(this._view.entry_id, this._view.device);
    }
    else if (act === "identify") this._identify(entry, dev);
    else if (act === "identify_all") this._identifyAll(entry);
    else if (act === "read_dtcs") this._readDtcs(entry, dev);
    else if (act === "clear_dtcs") this._clearDtcs(entry, dev);
    else if (act === "p_read") this._paramRead(entry, dev);
    else if (act === "p_discard") { delete this._paramEdits[this._key(entry, dev)]; this._render(); }
    else if (act === "p_default") this._paramAllDefault(entry, dev);
    else if (act === "p_onlydiff") { this._pOnlyDiff = !this._pOnlyDiff; this._render(); }
    else if (act === "p_write") this._paramWrite(entry, dev);
    else if (act === "p_backups") this._loadBackups(entry, dev);
    else if (act === "p_backup") this._paramBackup(entry, dev);
    else if (act === "backup_all") this._backupAll(entry);
    else if (act === "p_restore") this._paramRestore(entry, dev, el.dataset.file);
    else if (act === "fw_load") this._fwLoad(entry, dev);
    else if (act === "fw_select") this._fwSelect(entry, dev, el.dataset.file);
    else if (act === "fw_delete") this._fwDelete(entry, dev, el.dataset.file);
    else if (act === "fw_flash") this._fwFlash(entry, dev);
    else if (act === "fw_git") this._fwGitFetch(entry, dev);
    else if (act === "bulk_open") this._bulkOpen(entry);
    else if (act === "bulk_close") { delete this._bulk[entry]; this._render(); }
    else if (act === "bulk_start") this._bulkStart(entry);
  }

  // -- parameters ---------------------------------------------------------
  _pSame(p, a, b) {
    if (p.type === "number") { const x = Number(a), y = Number(b); return Math.abs(x - y) <= 1e-6 * Math.max(1, Math.abs(x), Math.abs(y)); }
    if (p.type === "bool") return !!a === !!b;
    return String(a ?? "") === String(b ?? "");
  }
  // Locale independent: one optional "," or "." as decimal separator, no thousands separators.
  _pParse(s) {
    const v = String(s ?? "").replace(/\s+/g, "");
    if (!/^-?(\d+([.,]\d+)?|[.,]\d+)$/.test(v)) return null;
    return Number(v.replace(",", "."));
  }
  _pFmt(x) { return String(Number(Number(x).toPrecision(6))); }
  _pRangeErr(p) {
    const lo = p.min == null ? "-\u221e" : this._pFmt(p.min), hi = p.max == null ? "\u221e" : this._pFmt(p.max);
    return `${this._t.outOfRange} ${lo} \u2026 ${hi}`;
  }
  // Mirrors ParamDef.encode/decode of the backend: returns {err} or {num, eff}.
  _pEval(p, raw) {
    const num = this._pParse(raw);
    if (num === null || !Number.isFinite(num)) return { err: this._t.badNum };
    if ((p.min != null && num < p.min) || (p.max != null && num > p.max)) return { err: this._pRangeErr(p) };
    let eff = num;
    if (p.raw_type === "float") eff = Math.fround(num);
    else if (p.int) {
      const sc = p.scaling || 1, off = p.scaling_offset || 0, r = INT_RANGE[p.raw_type];
      let rv = (num - off) / sc;
      if (r && (rv < r[0] || rv > r[1])) return { err: this._pRangeErr(p) };
      rv = rv < 0 ? Math.ceil(rv - 0.5) : Math.floor(rv + 0.5); // half away from zero
      if (r && (rv < r[0] || rv > r[1])) return { err: this._pRangeErr(p) };
      eff = rv * sc + off;
    }
    return { num, eff };
  }
  // State of one parameter: edited?, error, effective value, change flag, hint.
  _pState(key, p, data) {
    const ed = this._paramEdits[key]; const edited = !!ed && p.name in ed; const old = data.values[p.name];
    const st = { edited, old, cur: old, eff: old, err: null, hint: "", chg: false, raw: old };
    if (!edited) return st;
    const raw = (st.raw = ed[p.name]);
    if (p.type === "number") {
      const ev = this._pEval(p, raw);
      if (ev.err) { st.err = ev.err; return st; }
      st.cur = st.eff = ev.eff; st.chg = !this._pSame(p, ev.eff, old);
      if (Math.abs(ev.eff - ev.num) > 1e-9 * Math.max(1, Math.abs(ev.num)) && this._pFmt(ev.eff) !== this._pFmt(ev.num)) st.hint = `${this._t.storedAs} ${this._pFmt(ev.eff)} ${p.unit || ""}`.trim();
    } else if (p.type === "string") {
      if (new TextEncoder().encode(String(raw)).length > p.maxlen) { st.err = this._t.strTooLong.replace("{n}", p.maxlen); return st; }
      st.cur = st.eff = String(raw); st.chg = st.cur !== String(old ?? "");
    } else { st.cur = st.eff = !!raw; st.chg = !!raw !== !!old; }
    return st;
  }
  _pChanges(key) {
    const data = this._params[key]?.data; const out = [];
    if (!data) return out;
    for (const p of data.schema) {
      const st = this._pState(key, p, data);
      if (st.edited && !st.err && st.chg) out.push({ p, old: st.old, cur: st.cur, typed: st.raw, hint: !!st.hint });
    }
    return out;
  }
  _pInvalid(key) {
    const data = this._params[key]?.data; if (!data) return [];
    return data.schema.map((p) => ({ p, st: this._pState(key, p, data) })).filter((x) => x.st.err);
  }
  _pHint(st) { return st.err ? { cls: "err", text: st.err } : st.hint ? { cls: "warn", text: st.hint } : { cls: "", text: "" }; }
  _onParamInput(e) {
    const el = e.target;
    if (el?.id === "psearch") { this._pFilter = el.value; this._refreshParamList(); return; }
    const name = el?.dataset?.pname;
    if (name === undefined || !this._view) return;
    const key = this._key(this._view.entry_id, this._view.device);
    const data = this._params[key]?.data; const p = data?.schema.find((x) => x.name === name);
    if (!p) return;
    (this._paramEdits[key] ||= {})[name] = p.type === "bool" ? el.checked : el.value;
    const row = el.closest(".prow");
    if (row) {
      const st = this._pState(key, p, data); const h = this._pHint(st);
      row.classList.toggle("chg", st.chg);
      row.classList.toggle("ndef", !this._pSame(p, st.eff, p.default));
      el.classList.toggle("bad", !!st.err);
      const hel = row.querySelector(".phint"); if (hel) { hel.className = `phint ${h.cls}`; hel.textContent = h.text; }
    }
    this._updatePending(key);
  }
  _pMig(key) { return !!this._params[key]?.data?.migration; }
  _pCount(key) { return this._pChanges(key).length + (this._pMig(key) ? 1 : 0); }
  _pWritable(key) { return this._params[key]?.data?.writable !== false; }
  _pendingText(n, m, mig) { const t = this._t; return `${n} ${t.pending}${mig ? ` (${t.layoutMigration})` : ""}${m ? `, ${m} ${t.invalidN}` : ""}`; }
  _updatePending(key) {
    const n = this._pCount(key), m = this._pInvalid(key).length;
    const el = this.shadowRoot.querySelector("#pending"); if (el) { el.textContent = this._pendingText(n, m, this._pMig(key)); el.classList.toggle("err", m > 0); }
    const w = this.shadowRoot.querySelector('[data-act="p_write"]'); if (w) w.disabled = !n || m > 0 || !!this._job || !this._pWritable(key);
  }
  _refreshParamList() {
    const { entry_id: eid, device } = this._view; const key = this._key(eid, device);
    const host = this.shadowRoot.querySelector("#plist"); if (host) host.innerHTML = this._renderParamList(key);
    this._updatePending(key);
  }
  async _paramRead(eid, device) {
    const key = this._key(eid, device);
    const data = await this._call("fan_master/diag/params_read", eid, device);
    if (data) { this._params[key] = { data }; delete this._paramEdits[key]; }
    this._render();
  }
  _paramAllDefault(eid, device) {
    const key = this._key(eid, device); const data = this._params[key]?.data; if (!data) return;
    this._paramEdits[key] = Object.fromEntries(data.schema.map((p) => [p.name, p.type === "number" ? String(p.default) : p.default]));
    this._render();
  }
  async _paramWrite(eid, device) {
    const key = this._key(eid, device); const t = this._t;
    if (this._pInvalid(key).length) return;
    if (!this._pWritable(key)) return;
    const ch = this._pChanges(key); const mig = this._pMig(key); if (!ch.length && !mig) return;
    const changes = Object.fromEntries(ch.map((c) => [c.p.name, c.cur]));
    let chk;
    try { chk = await this._hass.callWS({ type: "fan_master/diag/params_check", entry_id: eid, device, changes }); }
    catch (err) { this._notice = { type: "error", text: this._errText(err) }; this._render(); return; }
    if (!chk.valid) {
      const msg = Object.entries(chk.errors).map(([n, m]) => `${n.replace(/^Param\./, "")}: ${m}`).join("; ");
      this._notice = { type: "error", text: `${t.checkFailed}: ${msg}` }; this._render(); return;
    }
    const lines = ch.map((c) => {
      const eff = chk.effective?.[c.p.name] ?? c.cur;
      return `${c.p.name.replace(/^Param\./, "")}: ${c.old} \u2192 ${eff}${c.hint ? ` (${t.typed}: ${c.typed})` : ""}`;
    }).join("\n");
    if (!confirm(`${t.confirmWrite}\n\n${mig ? `${t.confirmMig}\n\n` : ""}${lines}${lines ? "\n\n" : ""}${t.writeWarn}`)) return;
    await this._paramWriteCall({ type: "fan_master/diag/params_write", entry_id: eid, device, changes }, key, eid, device);
  }
  async _paramBackup(eid, device) {
    const r = await this._call("fan_master/diag/params_backup", eid, device);
    if (r) { this._notice = { type: "success", text: `${this._t.backupDone} ${r.filename}` }; this._backups[this._key(eid, device)] = await this._hass.callWS({ type: "fan_master/diag/params_backups", entry_id: eid, device }).catch(() => undefined); }
    this._render();
  }
  async _backupAll(eid) {
    const key = `${eid}:all`; const entry = this._entries.find((e) => e.entry_id === eid); if (!entry) return;
    this._busy.add(key); delete this._backupAllRes[eid]; this._render();
    try {
      const r = (await this._hass.callWS({ type: "fan_master/diag/params_backup_all", entry_id: eid })).results;
      const name = (d) => (Number(d) === 0 ? this._t.master : entry.slaves.find((s) => s.id === Number(d))?.name || `${this._t.slave} ${d}`);
      const ids = Object.keys(r);
      this._backupAllRes[eid] = { ok: ids.filter((d) => r[d].ok).length, failed: ids.filter((d) => !r[d].ok).map((d) => `${name(d)} (${r[d].error})`) };
      for (const d of ids) this._backups[this._key(eid, Number(d))] = undefined;
    } catch (err) { this._notice = { type: "error", text: this._errText(err) }; }
    finally { this._busy.delete(key); this._render(); }
  }
  async _paramRestore(eid, device, file) {
    if (!confirm(this._t.confirmRestore)) return;
    await this._paramWriteCall({ type: "fan_master/diag/params_restore", entry_id: eid, device, filename: file }, this._key(eid, device), eid, device);
  }
  async _paramWriteCall(msg, key, eid, device) {
    this._busy.add(key); delete this._errors[key]; this._render();
    let ok = false;
    try { const res = await this._hass.callWS(msg); ok = true; const warn = res && (res.accepted === false || (res.warnings && res.warnings.length)); this._notice = warn ? { type: "error", text: `${this._t.writeNotAccepted}${res.warnings && res.warnings.length ? " (" + res.warnings.join(", ") + ")" : ""}` } : { type: "success", text: this._t.writeOk }; }
    catch (err) { this._notice = { type: "error", text: this._errText(err) }; }
    finally { this._busy.delete(key); }
    if (ok) { delete this._paramEdits[key]; this._backups[key] = undefined; await this._paramRead(eid, device); this._loadOverview(); }
    else this._render();
  }
  async _loadBackups(eid, device) {
    const key = this._key(eid, device);
    const list = await this._call("fan_master/diag/params_backups", eid, device);
    if (list) this._backups[key] = list;
    this._render();
  }
  _renderParamList(key) {
    const t = this._t; const data = this._params[key]?.data; if (!data) return "";
    const q = this._pFilter.trim().toLowerCase(); const dis = this._job ? "disabled" : "";
    const groups = new Map();
    for (const p of data.schema) {
      const st = this._pState(key, p, data);
      const ndef = !this._pSame(p, st.eff, p.default);
      if (q && !p.name.toLowerCase().includes(q)) continue;
      if (this._pOnlyDiff && !ndef) continue;
      const chg = st.chg;
      const h = this._pHint(st);
      let input;
      if (p.type === "bool") input = `<input type="checkbox" data-pname="${esc(p.name)}" ${st.cur ? "checked" : ""} ${dis}>`;
      else if (p.type === "string") input = `<input type="text" data-pname="${esc(p.name)}" class="${st.err ? "bad" : ""}" value="${esc(st.raw)}" ${dis}>`;
      else input = `<input type="text" inputmode="decimal" autocomplete="off" data-pname="${esc(p.name)}" class="${st.err ? "bad" : ""}" value="${esc(st.raw)}" ${dis}>`;
      const dflt = p.type === "bool" ? (p.default ? "\u2713" : "\u2717") : p.default;
      const row = `<div class="prow ${chg ? "chg" : ""} ${ndef ? "ndef" : ""}" title="${esc(p.doc || p.name)}">
        <div>${esc(p.label)}<span class="dot"></span>${p.doc ? `<div class="sec">${esc(p.doc)}</div>` : ""}</div>
        <div>${input} ${esc(p.unit || "")}<div class="phint ${h.cls}">${esc(h.text)}</div></div><div class="sec">${esc(t.defaultLbl)}: ${esc(dflt)} ${esc(p.unit || "")}</div></div>`;
      if (!groups.has(p.group)) groups.set(p.group, []);
      groups.get(p.group).push(row);
    }
    const forceOpen = !!q || this._pOnlyDiff;
    return [...groups].map(([g, rows]) => `<details class="grp" data-group="${esc(g)}" ${forceOpen || this._pOpen.has(g) ? "open" : ""}><summary>${esc(g || "-")} <span class="sec">(${rows.length})</span></summary>${rows.join("")}</details>`).join("");
  }
  _renderMigration(data) {
    const t = this._t; const r = data.migration; const nm = (x) => esc(String(x).replace(/^Param\./, ""));
    const list = (title, items) => items.length ? `<div><b>${esc(title)} (${items.length})</b><ul>${items.map((i) => `<li>${i}</li>`).join("")}</ul></div>` : "";
    const body = [
      list(t.migRenamed, (r.renamed || []).map(([a, b]) => `${nm(a)} \u2192 ${nm(b)}`)),
      list(t.migNew, (r.new_defaults || []).map(nm)),
      list(t.migDropped, (r.dropped || []).map(nm)),
      list(t.migReset, (r.reset_invalid || []).map(([n, v, why]) => `${nm(n)}: ${esc(v)} (${esc(why)})`)),
      list(t.migDefChg, (r.default_changed || []).map(([n, a, b]) => `${nm(n)}: ${esc(a)} \u2192 ${esc(b)}`)),
      `<div class="sec">${(r.taken || []).length} ${esc(t.migTaken)}</div>`,
    ].join("");
    return `<div class="alert info">${esc(t.migAlert)}${data.stored_unreadable ? `<br>${esc(t.migUnreadable)}` : ""}
      <details><summary>${esc(t.migReport)}</summary>${body}</details></div>`;
  }
  _renderParams(eid, device, key, disabled) {
    const t = this._t; const data = this._params[key]?.data;
    const d = `data-entry="${esc(eid)}" data-device="${device}"`;
    const readBtn = `<button class="btn" data-act="p_read" ${d} ${disabled}>${esc(t.read)}</button>`;
    let main = `<p class="sec">${esc(t.notRead)}</p>${readBtn}`;
    if (data) {
      const n = this._pCount(key), m = this._pInvalid(key).length, mig = this._pMig(key), wr = this._pWritable(key);
      const unk = t.unknownLayout;
      main = `<div class="toolbar">${readBtn}
        <span class="badge ${data.valid ? "ok" : "err"}" title="${esc(data.validation_error || "")}">${esc(data.valid ? t.valid : t.invalid)}</span>
        <span class="sec">${esc(t.appl)} ${esc(data.appl_version)} \u2022 ${esc(t.layoutStored)}: ${esc(data.stored_layout || data.layout_hash)} / ${esc(t.layoutExpected)}: ${esc(data.target_layout || unk)}</span>
        <span class="badge ${data.layout_match ? "ok" : "err"}">${esc(data.layout_match ? "OK" : data.target_layout ? "\u2260" : "?")}</span></div>
        ${data.valid || data.validation_error === "unknown stored layout" ? "" : `<div class="alert">${esc(t.validErr)}: ${esc(data.validation_error)}</div>`}
        ${wr ? "" : `<div class="alert">${esc(t.unknownSw.replace("{v}", data.appl_version || "?"))}</div>`}
        ${mig ? this._renderMigration(data) : ""}
        <div class="toolbar"><input type="search" id="psearch" placeholder="${esc(t.search)}" value="${esc(this._pFilter)}">
        <button class="btn ${this._pOnlyDiff ? "" : "flat"}" data-act="p_onlydiff">${esc(t.onlyDiff)}</button>
        <button class="btn flat" data-act="p_discard" ${d} ${disabled}>${esc(t.discard)}</button>
        <button class="btn flat" data-act="p_default" ${d} ${disabled}>${esc(t.allDefault)}</button>
        <button class="btn" data-act="p_write" ${d} ${!n || m || this._job || this._busy.has(key) || !wr ? "disabled" : ""}>${esc(t.write)}</button>
        <span class="sec ${m ? "err" : ""}" id="pending">${esc(this._pendingText(n, m, mig))}</span></div>
        <div id="plist">${this._renderParamList(key)}</div>`;
    }
    const bl = this._backups[key];
    const rows = bl && bl.length ? `<table class="resp"><tbody>${bl.map((b) => `<tr><td>${esc(b.timestamp)}</td><td data-label="${esc(t.appl)}">${esc(b.appl_version)}</td><td>${esc(b.reason === "manual" ? t.reasonManual : t.reasonBefore)}</td><td class="actions"><button class="btn flat" data-act="p_restore" ${d} data-file="${esc(b.filename)}" ${disabled}>${esc(t.restore)}</button></td></tr>`).join("")}</tbody></table>` : `<p class="sec">${esc(t.noBackups)}</p>`;
    const backups = `<h2 style="margin-top:16px">${esc(t.backups)}</h2><button class="btn flat" data-act="p_backups" ${d} ${disabled}>${esc(t.showBackups)}</button><button class="btn flat" data-act="p_backup" ${d} ${disabled}>${esc(t.backupCreate)}</button>${bl ? rows : ""}`;
    return main + backups;
  }

  // -- firmware -----------------------------------------------------------
  _ident(entryId, device) {
    const entry = this._entries.find((e) => e.entry_id === entryId);
    return device === 0 ? entry?.master.identification : entry?.slaves.find((s) => s.id === device)?.identification;
  }
  _verCmp(a, b) {
    const x = String(a || "").split(".").map(Number), y = String(b || "").split(".").map(Number);
    if (x.length < 3 || y.length < 3 || x.some(Number.isNaN) || y.some(Number.isNaN)) return "unknown";
    for (let i = 0; i < 3; i++) { if (x[i] !== y[i]) return x[i] > y[i] ? "newer" : "older"; }
    return "same";
  }
  _fwBadge(c) {
    const t = this._t; const m = { newer: [t.fwNewer, "ok"], same: [t.fwSame, ""], older: [t.fwOlder, "err"], unknown: [t.fwUnknownCmp, ""] }[c];
    return `<span class="badge ${m[1]}">${esc(m[0])}</span>`;
  }
  async _fwLoad(eid, device) {
    const key = this._key(eid, device); const ident = this._ident(eid, device);
    try { this._fw[key] = await this._hass.callWS({ type: "fan_master/diag/firmware_list", device: Number(device) }); }
    catch (err) { this._notice = { type: "error", text: this._errText(err) }; }
    const sel = this._fwSel[key];
    if (sel && !(this._fw[key] || []).some((f) => f.filename === sel.filename)) delete this._fwSel[key];
    this._render();
  }
  _fwSelect(eid, device, file) {
    const key = this._key(eid, device); const f = (this._fw[key] || []).find((x) => x.filename === file); if (!f) return;
    const info = this._ident(eid, device)?.info;
    this._fwSel[key] = { filename: file, withFbl: !!f.fbl_version && f.fbl_version !== info?.fbl_version, downgrade: false };
    this._render();
  }
  async _bulkOpen(eid) {
    this._bulk[eid] = { files: null, filename: null, onlyOutdated: true, running: false, result: null, plan: null, planning: false, planSeq: 0 };
    this._render();
    try {
      const files = await this._hass.callWS({ type: "fan_master/diag/firmware_list", device: 1 });
      this._bulk[eid].files = files; this._bulk[eid].filename = files[0]?.filename || null;
    } catch (err) { this._notice = { type: "error", text: this._errText(err) }; delete this._bulk[eid]; }
    this._render();
    this._bulkLoadPlan(eid);
  }
  async _bulkLoadPlan(eid) {
    const b = this._bulk[eid]; if (!b || !b.filename) return;
    const seq = ++b.planSeq; b.planning = true; b.plan = null; this._render();
    let plan = null;
    try { plan = await this._hass.callWS({ type: "fan_master/diag/flash_all_slaves_plan", entry_id: eid, filename: b.filename, only_outdated: b.onlyOutdated }); }
    catch (err) { this._notice = { type: "error", text: this._errText(err) }; }
    if (this._bulk[eid] !== b || b.planSeq !== seq) return;
    b.planning = false; b.plan = plan; this._render(); this._loadOverview();
  }
  _bulkPlan(entry, b) {
    const f = (b.files || []).find((x) => x.filename === b.filename);
    if (b.plan) {
      const m = { offline: "offline", up_to_date: "uptodate", newer_installed: "newer", bootloader_differs: "bootloader" };
      return entry.slaves.map((s) => {
        const p = b.plan.plan.find((x) => x.id === s.id);
        return { s, reason: p && p.action === "skip" ? (m[p.reason] || p.reason) : null, fbl: p?.fbl_version, note: p?.note };
      });
    }
    return entry.slaves.map((s) => {
      const cmp = f ? this._verCmp(f.appl_version, s.sw_version) : "unknown";
      let reason = null;
      if (s.comm_timeout) reason = "offline"; else if (cmp === "older") reason = "newer"; else if (b.onlyOutdated && cmp === "same") reason = "uptodate";
      return { s, reason };
    });
  }
  _onBulkInput(e) {
    const el = e.target; const eid = el?.dataset?.bulkEntry; const b = eid && this._bulk[eid]; if (!b) return false;
    if (el.dataset.bulk === "file") b.filename = el.value; else if (el.dataset.bulk === "outdated") b.onlyOutdated = el.checked;
    this._render(); this._bulkLoadPlan(eid); return true;
  }
  async _bulkStart(eid) {
    const t = this._t; const b = this._bulk[eid]; const entry = this._entries.find((e) => e.entry_id === eid); if (!b || !entry) return;
    const f = b.files.find((x) => x.filename === b.filename); if (!f) return;
    if (b.planning || !b.plan) return;
    const n = this._bulkPlan(entry, b).filter((p) => !p.reason).length; if (!n) return;
    if (!confirm(t.bulkConfirm.replace("{n}", n).replace("{v}", f.appl_version) + "\n\n" + t.bulkNote)) return;
    b.running = true; b.result = null; this._notice = null; this._render();
    try { b.result = await this._hass.callWS({ type: "fan_master/diag/flash_all_slaves", entry_id: eid, filename: b.filename, only_outdated: b.onlyOutdated }); this._notice = { type: "success", text: t.bulkDone }; }
    catch (err) { this._notice = { type: "error", text: this._errText(err) }; }
    b.running = false; this._render(); this._loadOverview();
    this._bulkLoadPlan(eid);
  }
  _renderBulk(entry) {
    const t = this._t; const b = this._bulk[entry.entry_id]; if (!b) return "";
    const eid = esc(entry.entry_id); const dis = b.running || this._job ? "disabled" : "";
    const filesFbl = (bb) => (bb.files || []).find((x) => x.filename === bb.filename)?.fbl_version || null;
    let body = `<h2>${esc(t.bulkTitle)}</h2><p class="sec">${esc(t.bulkNote)}</p>`;
    if (!b.files) return `<div class="card" style="margin-top:12px">${body}<span class="spin"></span></div>`;
    if (!b.files.length) return `<div class="card" style="margin-top:12px">${body}<p class="sec">${esc(t.bulkNoFw)}</p><button class="btn flat" data-act="bulk_close" data-entry="${eid}">${esc(t.bulkCancel)}</button></div>`;
    const bld = (v) => (v ? new Date(v).toLocaleString(this._hass.language) : "-");
    const opts = b.files.map((f) => `<option value="${esc(f.filename)}" ${f.filename === b.filename ? "selected" : ""}>${esc(f.appl_version)} (${esc(bld(f.appl_build))})</option>`).join("");
    const plan = this._bulkPlan(entry, b); const n = plan.filter((p) => !p.reason).length;
    const reasonText = { offline: t.bulkSkipOffline, uptodate: t.bulkSkipUpToDate, newer: t.bulkSkipNewer, bootloader: t.bulkSkipBootloader };
    const reasonMap = { offline: "offline", up_to_date: "uptodate", newer_installed: "newer", bootloader_differs: "bootloader" };
    const fileFbl = b.plan?.fbl_version || filesFbl(b);
    const res = b.result?.results || {};
    const rows = plan.map(({ s, reason, fbl, note }) => {
      const r = res[String(s.id)];
      let cell;
      if (r) {
        const pm = { unchanged: t.fwParamsUnchanged, migrated: t.fwParamsMigrated, rewritten: t.fwParamsRewritten }[r.params] || r.params || "";
        const warn = [r.accepted === false ? "dataset" : "", ...(r.warnings || [])].filter(Boolean).join(", ");
        if (r.status === "ok") cell = `<span class="ok">${esc(t.bulkOk)}</span> ${esc(r.appl_version || "")} \u2022 ${esc(t.fwParams)}: ${esc(pm)}${warn ? ` <span class="err">(${esc(warn)})</span>` : ""}`;
        else if (r.status === "error") cell = `<span class="err">${esc(t.bulkErr)}: ${esc(r.error)}</span>`;
        else cell = `<span class="sec">${esc(t.bulkSkipped)}: ${esc(reasonText[reasonMap[r.reason]] || r.reason || "")}</span>`;
      } else cell = reason ? `<span class="sec">${esc(t.bulkSkipped)}: ${esc(reasonText[reason])}</span>` : `<span class="ok">${esc(t.bulkWillUpdate)}</span>`;
      const fblCell = !fileFbl ? "-" : `${esc(fbl || (s.comm_timeout ? "-" : "?"))} / ${esc(fileFbl)}`;
      return `<tr><td data-label="${esc(t.slaveCol)}">${esc(s.name)} <span class="sec">(${s.id})</span></td><td data-label="${esc(t.appl)}">${esc(s.sw_version || "-")}</td><td data-label="${esc(t.fwFileFbl)}">${fblCell}${note ? ` <span class="err" title="${esc(note)}">!</span>` : ""}</td><td data-label="${esc(t.bulkResult)}">${cell}</td></tr>`;
    }).join("");
    body += `<div><label>${esc(t.bulkFile)}: <select data-bulk="file" data-bulk-entry="${eid}" ${dis}>${opts}</select></label>
      <label style="margin-left:12px"><input type="checkbox" data-bulk="outdated" data-bulk-entry="${eid}" ${b.onlyOutdated ? "checked" : ""} ${dis}> ${esc(t.bulkOnlyOutdated)}</label></div>
      ${b.planning ? `<p class="sec"><span class="spin"></span> ${esc(t.bulkReadingFbl)}</p>` : `<table class="resp"><thead><tr><th>${esc(t.slaveCol)}</th><th>${esc(t.appl)}</th><th>${esc(t.fwFileFbl)} (${esc(t.bulkInstalledFile)})</th><th>${esc(t.bulkResult)}</th></tr></thead><tbody>${rows}</tbody></table>`}
      ${n || b.planning ? "" : `<p class="sec">${esc(t.bulkNothing)}</p>`}
      <div style="margin-top:12px"><button class="btn danger" data-act="bulk_start" data-entry="${eid}" ${dis} ${n && !b.planning && b.plan ? "" : "disabled"}>${esc(t.bulkStart)}</button>
      <button class="btn flat" data-act="bulk_close" data-entry="${eid}" ${b.running ? "disabled" : ""}>${esc(t.bulkCancel)}</button>${b.running ? ' <span class="spin"></span>' : ""}</div>`;
    return `<div class="card" style="margin-top:12px">${body}</div>`;
  }
  _onFwInput(e) {
    if (this._onBulkInput(e)) return;
    const el = e.target; if (!el?.dataset?.fw || !this._view) return;
    const { entry_id: eid, device } = this._view; const key = this._key(eid, device);
    if (el.dataset.fw === "upload") { const f = el.files?.[0]; el.value = ""; if (f) this._fwUpload(f, eid, device); return; }
    const sel = this._fwSel[key]; if (!sel) return;
    if (el.dataset.fw === "withfbl") sel.withFbl = el.checked;
    else if (el.dataset.fw === "downgrade") sel.downgrade = el.checked;
    this._render();
  }
  // Gzip in the browser: keeps the ~17 MB container small on the wire (parse_firmware accepts gzip).
  async _gzipBlob(file) {
    if (typeof CompressionStream === "undefined" || /\.hedz$/i.test(file.name)) return file;
    return await new Response(file.stream().pipeThrough(new CompressionStream("gzip"))).blob();
  }
  async _fwUpload(file, eid, device) {
    this._uploading = true; this._notice = { type: "info", text: this._t.fwUploading }; this._render();
    try {
      const blob = await this._gzipBlob(file);
      const fd = new FormData(); fd.append("file", blob, file.name);
      const resp = await fetch("/api/fan_master/firmware", { method: "POST", headers: { Authorization: `Bearer ${this._hass.auth.data.access_token}` }, body: fd });
      const body = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(body.message || `HTTP ${resp.status}`);
      this._notice = { type: "success", text: `${this._t.fwUploaded} ${body.filename} (APPL ${body.appl_version}${body.fbl_version ? `, FBL ${body.fbl_version}` : ""})` };
    } catch (err) { this._notice = { type: "error", text: `${this._t.failed}: ${err.message || err}` }; }
    this._uploading = false;
    await this._fwLoad(eid, device);
  }
  async _fwSourceStatus(eid) {
    if (this._fwSrc[eid]) return;
    this._fwSrc[eid] = { master: false, slave: false };
    try { this._fwSrc[eid] = await this._hass.callWS({ type: "fan_master/diag/firmware_source_status", entry_id: eid }); } catch (err) { /* keep defaults */ }
    this._render();
  }
  async _fwGitFetch(eid, device) {
    const t = this._t; this._fetching = true; this._notice = { type: "info", text: t.fwGitFetching }; this._render();
    try {
      const res = await this._hass.callWS({ type: "fan_master/diag/firmware_fetch", entry_id: eid, kind: Number(device) === 0 ? "master" : "slave" });
      const tpl = res.status === "imported" ? t.fwGitImported : t.fwGitPresent;
      this._notice = { type: "success", text: tpl.replace("{v}", res.appl_version || "?") };
    } catch (err) { this._notice = { type: "error", text: `${t.failed}: ${err?.message || err?.code || err}` }; }
    this._fetching = false;
    await this._fwLoad(eid, device);
  }
  async _fwDelete(eid, device, file) {
    if (!confirm(`${this._t.fwConfirmDelete}\n${file}`)) return;
    try { await this._hass.callWS({ type: "fan_master/diag/firmware_delete", filename: file }); } catch (err) { this._notice = { type: "error", text: this._errText(err) }; }
    await this._fwLoad(eid, device);
  }
  _fblMismatchText(f, info) {
    return this._t.fwFblMismatch.replace("{file}", f.fbl_version).replace("{installed}", info.fbl_version ?? "?");
  }
  async _fwFlash(eid, device) {
    const t = this._t; const key = this._key(eid, device); const sel = this._fwSel[key];
    const f = (this._fw[key] || []).find((x) => x.filename === sel?.filename); const info = this._ident(eid, device)?.info; if (!f || !info) return;
    const entry = this._entries.find((e) => e.entry_id === eid);
    const name = device === 0 ? t.master : entry?.slaves.find((s) => s.id === device)?.name || `${t.slave} ${device}`;
    const withFbl = !!sel.withFbl && !!f.fbl_version;
    const lines = [t.fwConfirmTitle, "", `${name} (${entry?.title || ""})`, `${t.fwFileAppl}: ${info.appl_version} \u2192 ${f.appl_version}`];
    if (withFbl) lines.push(`${t.fwFileFbl}: ${info.fbl_version} \u2192 ${f.fbl_version}`, "", t.fwFblWarn);
    else if (f.fbl_version && f.fbl_version !== info.fbl_version) lines.push("", this._fblMismatchText(f, info));
    lines.push("", t.fwConfirmBackup); if (device === 0) lines.push(t.fwConfirmMaster);
    if (!confirm(lines.join("\n"))) return;
    this._busy.add(key); delete this._errors[key]; this._notice = null; this._render();
    try {
      const res = await this._hass.callWS({ type: "fan_master/diag/flash", entry_id: eid, device, filename: f.filename, include_fbl: withFbl, allow_downgrade: !!sel.downgrade });
      const pm = { unchanged: t.fwParamsUnchanged, migrated: t.fwParamsMigrated, rewritten: t.fwParamsRewritten }[res.params] || res.params;
      const w = res.warnings || []; const warn = res.accepted === false || w.length > 0;
      this._notice = { type: warn ? "error" : "success", text: `${warn ? t.fwNotAccepted : t.fwFlashDone} APPL ${res.appl_version}, FBL ${res.fbl_version}. ${t.fwParams}: ${pm}.${res.backup ? ` Backup: ${res.backup}` : ""}${w.length ? ` (${w.join(", ")})` : ""}` };
      delete this._params[key]; delete this._paramEdits[key]; this._backups[key] = undefined;
    } catch (err) { this._notice = { type: "error", text: this._errText(err) }; }
    finally { this._busy.delete(key); }
    const notice = this._notice;
    await this._identify(eid, device); this._notice = notice;
    this._loadOverview(); this._fwLoad(eid, device);
  }
  _renderFirmware(eid, device, key, disabled) {
    const t = this._t; const d = `data-entry="${esc(eid)}" data-device="${device}"`;
    const info = this._ident(eid, device)?.info;
    const identBtn = `<button class="btn" data-act="identify" ${d} ${disabled}>${esc(t.refresh)}</button>`;
    if (!info) return `<p class="sec">${esc(t.fwNeedIdent)}</p>${identBtn}`;
    const bld = (v) => (v ? new Date(v).toLocaleString(this._hass.language) : "-");
    const inst = `<table><tr><td class="k">${esc(t.appl)}</td><td>${esc(info.appl_version)} (${esc(bld(info.appl_build))})</td></tr>
      <tr><td class="k">${esc(t.fbl)}</td><td>${esc(info.fbl_version)}</td></tr></table>${identBtn}`;
    this._fwSourceStatus(eid);
    const gitOk = !!this._fwSrc[eid]?.[Number(device) === 0 ? "master" : "slave"];
    const git = gitOk
      ? ` <button class="btn flat" data-act="fw_git" ${d} ${disabled || this._fetching || this._uploading ? "disabled" : ""}>${esc(t.fwGitFetch)}</button>${this._fetching ? ` <span class="spin"></span> ${esc(t.fwGitFetching)}` : ""}`
      : `<p class="sec" style="font-size:12px">${esc(t.fwGitHint)}</p>`;
    const up = `<label class="btn flat" style="display:inline-block"><input type="file" accept=".heded,.hedz" data-fw="upload" hidden ${disabled || this._uploading ? "disabled" : ""}>${esc(this._uploading ? t.fwUploading : t.fwUpload)}</label>${git}`;
    const list = this._fw[key];
    const sel = this._fwSel[key];
    let table = "";
    if (list) {
      table = list.length ? `<table class="resp"><thead><tr><th>${esc(t.fwFileAppl)}</th><th>${esc(t.build)}</th><th>${esc(t.fwFileFbl)}</th><th></th></tr></thead><tbody>${list.map((f) => {
        const on = sel?.filename === f.filename;
        return `<tr><td data-label="${esc(t.fwFileAppl)}">${esc(f.appl_version)} ${this._fwBadge(this._verCmp(f.appl_version, info.appl_version))}</td><td data-label="${esc(t.build)}">${esc(bld(f.appl_build))}</td><td data-label="${esc(t.fwFileFbl)}">${esc(f.fbl_version || "-")} ${f.fbl_version ? this._fwBadge(this._verCmp(f.fbl_version, info.fbl_version)) : ""}</td>
          <td class="actions"><button class="btn ${on ? "" : "flat"}" data-act="fw_select" ${d} data-file="${esc(f.filename)}" ${disabled}>${esc(on ? t.fwSelected : t.fwSelect)}</button>
          <button class="btn flat" data-act="fw_delete" ${d} data-file="${esc(f.filename)}" ${disabled}>${esc(t.fwDelete)}</button></td></tr>`;
      }).join("")}</tbody></table>` : `<p class="sec">${esc(t.fwNone)}</p>`;
    }
    let flash = "";
    const f = sel && (list || []).find((x) => x.filename === sel.filename);
    if (f) {
      const older = this._verCmp(f.appl_version, info.appl_version) === "older" || (sel.withFbl && this._verCmp(f.fbl_version, info.fbl_version) === "older");
      const fblDiffers = !!f.fbl_version && f.fbl_version !== info.fbl_version;
      const fblOpt = f.fbl_version ? `<div><label><input type="checkbox" data-fw="withfbl" ${sel.withFbl ? "checked" : ""} ${disabled}> ${esc(t.fwWithFbl)}</label></div>${sel.withFbl ? `<div class="alert">${esc(t.fwFblWarn)}</div>` : fblDiffers ? `<div class="alert"><b>${esc(this._fblMismatchText(f, info))}</b></div>` : ""}` : "";
      const dg = older ? `<div><label><input type="checkbox" data-fw="downgrade" ${sel.downgrade ? "checked" : ""} ${disabled}> ${esc(t.fwDowngrade)}</label></div>` : "";
      flash = `<div style="margin-top:12px">${fblOpt}${dg}<button class="btn danger" data-act="fw_flash" ${d} ${disabled || (older && !sel.downgrade) ? "disabled" : ""}>${esc(t.fwFlash)}</button></div>`;
    }
    return `<h2>${esc(t.fwInstalled)}</h2>${inst}<h2 style="margin-top:16px">${esc(t.fwAvailable)}</h2>${up}${table}${flash}`;
  }

  _render() {
    if (!this._hass) return;
    const t = this._t;
    const job = this._job;
    const jobBanner = job ? `<div class="alert info"><span class="spin"></span> ${esc(t.job)}: ${job.bulk ? `${esc(t.bulkProgress)} ${job.bulk.index}/${job.bulk.total}: ${esc(job.bulk.name)}` : `${esc(job.kind)} (${job.device === 0 ? t.master : `${t.slave} ${job.device}`})`}${job.progress != null ? ` ${Math.round(job.progress)}%` : ""}${job.message ? ` - ${esc(t["prog_" + job.message] || job.message)}` : ""}</div>` : "";
    const notice = this._notice ? `<div class="alert ${this._notice.type}">${esc(this._notice.text)}</div>` : "";
    const body = this._view ? this._renderDetail() : this._renderOverview();
    const stale = this._backendVersion && PANEL_VERSION && this._backendVersion !== PANEL_VERSION
      ? `<div class="alert">${esc(t.staleFrontend.replace("{panel}", PANEL_VERSION).replace("{backend}", this._backendVersion))}</div>` : "";
    this.shadowRoot.innerHTML = `<style>${STYLE}</style>
      <div class="bar"><ha-menu-button></ha-menu-button><span class="grow">${esc(t.title)}</span></div>
      <div class="content">${stale}${jobBanner}${notice}${body}</div>`;
    const menu = this.shadowRoot.querySelector("ha-menu-button");
    if (menu) { menu.hass = this._hass; menu.narrow = this._narrow; }
  }

  _spin(key) { return this._busy.has(key) ? ' <span class="spin"></span>' : ""; }

  _renderOverview() {
    const t = this._t;
    if (!this._entries.length) return `<div class="card">${esc(t.noEntries)}</div>`;
    return this._entries.map((e) => {
      let r;
      const m = e.master;
      const mkey = this._key(e.entry_id, 0);
      const anyBusy = [...this._busy].some((k) => k.startsWith(e.entry_id + ":"));
      const card = (device, name, sub, ok, dtc, extra, ident) => {
        const key = this._key(e.entry_id, device);
        return `<div class="card dev" data-act="open" data-entry="${esc(e.entry_id)}" data-device="${device}">
          <b>${esc(name)}${this._spin(key)}</b><div class="sec">${esc(sub)}</div>
          <div class="${ok ? "ok" : "err"}">${ok ? t.online : t.offline}</div>
          <div class="${dtc ? "err" : "ok"}">${dtc ? t.dtc : t.noDtc}</div>
          ${extra ? `<div class="sec">${esc(extra)}</div>` : ""}
          ${ident ? `<div class="sec">${esc(t.appl)}: ${esc(ident.info.appl_version)}</div>` : ""}
          ${this._errors[key] ? `<div class="err sec">${esc(this._errors[key])}</div>` : ""}</div>`;
      };
      const slaves = e.slaves.map((s) => card(s.id, s.name, `${t.slave} ${s.id}` + (s.sw_version ? ` \u2022 ${s.sw_version}` : ""), !s.comm_timeout, s.dtc, s.rssi != null ? `RSSI ${s.rssi}` : "", s.identification)).join("");
      return `<div class="card"><h2>Fan Master ${esc(e.title)}</h2>
        <div class="sec">${esc(t.host)}: ${esc(e.host)} \u2022 ${esc(t.fw)}: ${esc(m.appl_version)} (FBL ${esc(m.fbl_version)}) \u2022 ${esc(t.dataset)}: ${m.dataset_plausible ? t.yes : t.no}</div>
        <button class="btn" data-act="identify_all" data-entry="${esc(e.entry_id)}" ${anyBusy || this._job ? "disabled" : ""}>${esc(t.identifyAll)}</button>
        <button class="btn flat" data-act="backup_all" data-entry="${esc(e.entry_id)}" ${anyBusy || this._job ? "disabled" : ""}>${esc(t.backupAll)}</button>
        <button class="btn flat" data-act="bulk_open" data-entry="${esc(e.entry_id)}" ${anyBusy || this._job || this._bulk[e.entry_id] ? "disabled" : ""}>${esc(t.bulkBtn)}</button>${this._busy.has(e.entry_id + ":all") ? ' <span class="spin"></span>' : ""}
        ${this._backupAllRes[e.entry_id] ? (r = this._backupAllRes[e.entry_id], `<div class="${r.failed.length ? "err" : "ok"} sec">${esc(t.backupAllRes)}: ${r.ok} ${esc(t.okN)}${r.failed.length ? `, ${r.failed.length} ${esc(t.failedN)}: ${esc(r.failed.join("; "))}` : ""}</div>`) : ""}
        <div class="grid" style="margin-top:12px">${card(0, t.master, m.appl_version || "", true, m.dtc, "", m.identification)}${slaves}</div>
        ${this._errors[mkey] ? "" : ""}</div>${this._renderBulk(e)}`;
    }).join("");
  }

  _renderDetail() {
    const t = this._t;
    const { entry_id: eid, device } = this._view;
    const entry = this._entries.find((e) => e.entry_id === eid);
    if (!entry) return `<button class="btn flat" data-act="back">${esc(t.back)}</button>`;
    const slave = entry.slaves.find((s) => s.id === device);
    const name = device === 0 ? t.master : slave?.name || `${t.slave} ${device}`;
    const key = this._key(eid, device);
    const disabled = this._busy.has(key) || this._job ? "disabled" : "";
    const err = this._errors[key] ? `<div class="alert">${esc(this._errors[key])}</div>` : "";
    const tabs = ["info", "dtcs", "params", "firmware"].map((id) => `<div class="tab ${this._tab === id ? "on" : ""}" data-act="tab" data-tab="${id}">${esc(t[id])}</div>`).join("");
    const content = this._tab === "info" ? this._renderInfo(entry, device, key, disabled) : this._tab === "params" ? this._renderParams(eid, device, key, disabled) : this._tab === "firmware" ? this._renderFirmware(eid, device, key, disabled) : this._renderDtcs(eid, device, key, disabled);
    return `<button class="btn flat" data-act="back">\u2190 ${esc(t.back)}</button>
      <div class="card"><h2>${esc(name)} <span class="sec">(${esc(entry.title)})</span>${this._spin(key)}</h2>
      <div class="tabs">${tabs}</div>${err}${content}</div>`;
  }

  _renderInfo(entry, device, key, disabled) {
    const t = this._t;
    const ident = device === 0 ? entry.master.identification : entry.slaves.find((s) => s.id === device)?.identification;
    const btn = `<button class="btn" data-act="identify" data-entry="${esc(entry.entry_id)}" data-device="${device}" ${disabled}>${esc(t.refresh)}</button>`;
    if (!ident) return `<p class="sec">${esc(t.notRead)}</p>${btn}`;
    const i = ident.info;
    const mv = (v) => (v == null ? t.unknown : `${(v / 1000).toFixed(2)} V`);
    const rows = [[t.deviceId, i.device_id], [t.appState, i.app_state_name ?? i.app_state], [t.fbl, i.fbl_version], [t.appl, i.appl_version],
      [t.build, i.appl_build ? new Date(i.appl_build).toLocaleString(this._hass.language) : null], [t.hw, i.hw_version], [t.serial, i.serial]];
    if (device === 0) rows.push([t.supply, mv(i.supply_voltage_mv)], [t.rtc, mv(i.rtc_battery_mv)]);
    const table = rows.filter((r) => r[1] != null && r[1] !== "").map((r) => `<tr><td class="k">${esc(r[0])}</td><td>${esc(r[1])}</td></tr>`).join("");
    return `<table>${table}</table><p class="sec">${new Date(ident.timestamp * 1000).toLocaleString(this._hass.language)}</p>${btn}`;
  }

  _renderDtcs(eid, device, key, disabled) {
    const t = this._t;
    const list = this._dtcs[key];
    const data = `data-entry="${esc(eid)}" data-device="${device}"`;
    let body = `<p class="sec">${esc(t.notRead)}</p>`;
    if (list) {
      body = list.length ? `<table class="resp"><thead><tr><th>${t.code}</th><th>${t.text}</th><th>${t.status}</th><th>${t.active}</th></tr></thead><tbody>${list.map((d) =>
        `<tr title="${esc(d.flags.join(", "))}"><td data-label="${esc(t.code)}">0x${esc(d.code)}</td><td>${esc(d.text)}</td><td data-label="${esc(t.status)}">0x${esc(d.status)}</td><td data-label="${esc(t.active)}" class="${d.active ? "err" : ""}">${d.active ? t.yes : t.no}</td></tr>`).join("")}</tbody></table>` : `<p class="ok">${esc(t.noDtcs)}</p>`;
    }
    return `${body}<button class="btn" data-act="read_dtcs" ${data} ${disabled}>${esc(t.read)}</button>
      <button class="btn danger" data-act="clear_dtcs" ${data} ${disabled}>${esc(t.clear)}</button>`;
  }
}

if (!customElements.get("fan-master-panel")) customElements.define("fan-master-panel", FanMasterPanel);
