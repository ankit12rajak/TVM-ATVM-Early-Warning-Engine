"""Error-code catalogue for TVM / ATVM machines.

The codes below are an illustrative, vendor-neutral catalogue modelled on the
sub-systems every ticket vending machine has. Replace or extend it with the real
vendor code list when available: the rest of the pipeline reads everything from here.

Each event has a ``stage`` that the simulator uses to decide when it appears:
  baseline  - harmless noise that happens on healthy machines too
  precursor - happens on healthy machines rarely, but ramps up before a failure
  late      - (almost) only appears in the last ~3 days before a failure
  failure   - the breakdown itself
"""

COMPONENTS = [
    "PRINTER",
    "COIN_HOPPER",
    "NOTE_ACCEPTOR",
    "CARD_READER",
    "TOUCHSCREEN",
    "NETWORK",
    "POWER",
]

COMPONENT_LABELS = {
    "PRINTER": "Ticket printer",
    "COIN_HOPPER": "Coin hopper",
    "NOTE_ACCEPTOR": "Note acceptor",
    "CARD_READER": "Smart-card reader",
    "TOUCHSCREEN": "Touchscreen",
    "NETWORK": "Network / UTS link",
    "POWER": "Power / UPS",
    "SYSTEM": "System",
}

# Whether a failure of this component takes the whole machine out of service.
TAKES_MACHINE_DOWN = {
    "PRINTER": True,
    "COIN_HOPPER": False,
    "NOTE_ACCEPTOR": False,
    "CARD_READER": False,
    "TOUCHSCREEN": True,
    "NETWORK": True,
    "POWER": True,
}

# Mean days between failures for an average machine (scaled per machine).
MTBF_DAYS = {
    "PRINTER": 190,
    "COIN_HOPPER": 220,
    "NOTE_ACCEPTOR": 250,
    "CARD_READER": 340,
    "TOUCHSCREEN": 560,
    "NETWORK": 280,
    "POWER": 460,
}

# What a technician should do, and the spare to carry.
ACTIONS = {
    "PRINTER": {
        "action": "Clean thermal printhead, check cutter blade alignment and paper-path rollers; replace printhead if temperature alarms persist.",
        "spare": "Thermal printhead TPH-80 / cutter assembly",
    },
    "COIN_HOPPER": {
        "action": "Empty and clean coin hopper, remove bent/foreign coins, check hopper motor current; replace hopper belt if retries continue.",
        "spare": "Hopper motor + belt kit HP-220",
    },
    "NOTE_ACCEPTOR": {
        "action": "Clean note validator sensors and transport belt, empty stacker, recalibrate validator.",
        "spare": "Note validator head NV-11",
    },
    "CARD_READER": {
        "action": "Clean card reader antenna area, reseat reader cable, update SAM/reader firmware.",
        "spare": "Contactless reader module CR-500",
    },
    "TOUCHSCREEN": {
        "action": "Recalibrate touch panel, check controller cable; replace touch overlay if dead zones remain.",
        "spare": "Touch overlay 17\" + controller",
    },
    "NETWORK": {
        "action": "Check LAN/4G router and patch cable, verify UTS server reachability, replace router if link keeps dropping.",
        "spare": "4G router / patch cable",
    },
    "POWER": {
        "action": "Check incoming voltage and earthing, test UPS battery; replace battery pack if backup time is low.",
        "spare": "UPS battery pack 12V 9Ah x2",
    },
}

# code, component, severity, stage, message variants (format fields filled by simulator)
EVENTS = [
    # ---------------- PRINTER ----------------
    ("PRN-101", "PRINTER", "INFO", "baseline", [
        "Ticket paper roll low, approx {pct}% remaining",
        "Paper near-end sensor active, roll at {pct}%",
    ]),
    ("PRN-201", "PRINTER", "WARN", "precursor", [
        "Printhead temperature high: {temp}C",
        "Thermal head over-temperature warning {temp}C, throttling print speed",
    ]),
    ("PRN-202", "PRINTER", "WARN", "precursor", [
        "Ticket print slow: {ms} ms",
        "Print job took {ms} ms, exceeds threshold",
    ]),
    ("PRN-301", "PRINTER", "ERROR", "late", [
        "Cutter motor stall detected, attempt {k}",
        "Cutter blade did not return to home position (retry {k})",
    ]),
    ("PRN-900", "PRINTER", "CRITICAL", "failure", [
        "Printer fault: unable to issue ticket, printer offline",
        "Thermal printer hardware failure, ticketing disabled",
    ]),
    # ---------------- COIN HOPPER ----------------
    ("HOP-101", "COIN_HOPPER", "INFO", "baseline", [
        "Hopper {n} coin level low ({coin} INR coins)",
        "Coin hopper {n} near empty for {coin} INR",
    ]),
    ("HOP-201", "COIN_HOPPER", "WARN", "precursor", [
        "Hopper {n} dispense retry cnt={k} coin={coin}",
        "Change dispense retried {k} times on hopper {n}",
    ]),
    ("HOP-202", "COIN_HOPPER", "WARN", "precursor", [
        "Coin jam cleared on hopper {n}",
        "Hopper {n} coin path obstruction auto-cleared",
    ]),
    ("HOP-301", "COIN_HOPPER", "ERROR", "late", [
        "Hopper {n} motor overcurrent {amp}A",
        "Hopper {n} drive current abnormal ({amp}A), motor strain",
    ]),
    ("HOP-900", "COIN_HOPPER", "CRITICAL", "failure", [
        "Coin hopper {n} failure, change dispensing disabled",
        "Hopper {n} out of order, exact fare only mode",
    ]),
    # ---------------- NOTE ACCEPTOR ----------------
    ("NTA-101", "NOTE_ACCEPTOR", "INFO", "baseline", [
        "Note rejected: {note} INR, reason=worn",
        "Banknote {note} INR returned to customer (not recognised)",
    ]),
    ("NTA-201", "NOTE_ACCEPTOR", "WARN", "precursor", [
        "Note validator sensor dirty, reject rate {pct}%",
        "Validator optical sensor contamination, rejects at {pct}%",
    ]),
    ("NTA-202", "NOTE_ACCEPTOR", "WARN", "precursor", [
        "Note transport jam cleared",
        "Banknote stuck in transport path, auto-recovered",
    ]),
    ("NTA-301", "NOTE_ACCEPTOR", "ERROR", "late", [
        "Note acceptor belt slip detected",
        "Validator transport belt speed out of range ({pct}%)",
    ]),
    ("NTA-900", "NOTE_ACCEPTOR", "CRITICAL", "failure", [
        "Note acceptor failure, cash notes disabled",
        "Banknote validator offline, accepting coins/cards only",
    ]),
    # ---------------- CARD READER ----------------
    ("CRD-101", "CARD_READER", "INFO", "baseline", [
        "Card removed too early, txn {txn} cancelled",
        "Smart card not presented in time, txn {txn} timeout",
    ]),
    ("CRD-201", "CARD_READER", "WARN", "precursor", [
        "Smart card read retry {k}",
        "Contactless read failed, retrying ({k})",
    ]),
    ("CRD-202", "CARD_READER", "WARN", "precursor", [
        "Card authentication timeout {ms} ms",
        "SAM auth slow: {ms} ms",
    ]),
    ("CRD-301", "CARD_READER", "ERROR", "late", [
        "Card reader antenna error",
        "RF field lost on contactless reader",
    ]),
    ("CRD-900", "CARD_READER", "CRITICAL", "failure", [
        "Card reader failure, smart card top-up disabled",
        "Contactless reader not responding, card services off",
    ]),
    # ---------------- TOUCHSCREEN ----------------
    ("TCH-101", "TOUCHSCREEN", "INFO", "baseline", [
        "Session idle timeout, returning to home screen",
        "User session abandoned after {k} s",
    ]),
    ("TCH-201", "TOUCHSCREEN", "WARN", "precursor", [
        "Touch calibration drift {px} px",
        "Touch offset detected ({px} px), calibration recommended",
    ]),
    ("TCH-202", "TOUCHSCREEN", "WARN", "precursor", [
        "Repeated taps on same region, possible dead zone",
        "Unresponsive touch region suspected at ({x},{y})",
    ]),
    ("TCH-301", "TOUCHSCREEN", "ERROR", "late", [
        "Touch controller reset",
        "Touch controller USB disconnect/reconnect",
    ]),
    ("TCH-900", "TOUCHSCREEN", "CRITICAL", "failure", [
        "Touchscreen unresponsive, machine out of service",
        "Touch panel failure, no user input possible",
    ]),
    # ---------------- NETWORK ----------------
    ("NET-101", "NETWORK", "INFO", "baseline", [
        "UTS server latency {ms} ms",
        "Server round-trip {ms} ms",
    ]),
    ("NET-201", "NETWORK", "WARN", "precursor", [
        "Connection to UTS server lost, reconnected after {s}s",
        "Link down for {s}s, session re-established",
    ]),
    ("NET-202", "NETWORK", "WARN", "precursor", [
        "Offline transaction queue size {k}",
        "{k} transactions pending upload",
    ]),
    ("NET-301", "NETWORK", "ERROR", "late", [
        "Data sync with server failed (attempt {k})",
        "Upload of shift data failed, retry {k}",
    ]),
    ("NET-900", "NETWORK", "CRITICAL", "failure", [
        "Machine offline: no connection to UTS server",
        "Network unreachable, ticketing suspended",
    ]),
    # ---------------- POWER ----------------
    ("PWR-101", "POWER", "INFO", "baseline", [
        "Mains voltage {volt}V",
        "Supply voltage reading {volt}V",
    ]),
    ("PWR-201", "POWER", "WARN", "precursor", [
        "Voltage fluctuation detected {volt}V",
        "Supply dip to {volt}V, switched to UPS briefly",
    ]),
    ("PWR-202", "POWER", "WARN", "precursor", [
        "UPS battery low, backup {k} min",
        "UPS self-test: battery capacity {pct}%",
    ]),
    ("PWR-301", "POWER", "ERROR", "late", [
        "Unexpected reboot, last uptime {k} h",
        "Watchdog restart after power interruption",
    ]),
    ("PWR-900", "POWER", "CRITICAL", "failure", [
        "Power failure, machine shut down",
        "UPS exhausted, machine powered off",
    ]),
]

# System lines that are not tied to a component failure.
SYSTEM_EVENTS = {
    "boot": ("SYS-001", "SYSTEM", "INFO", ["System boot complete, firmware {fw}", "Application started, version {fw}"]),
    "maint": ("SYS-010", "SYSTEM", "INFO", ["Maintenance completed: {component} serviced by technician {tech}"]),
    "oos": ("SYS-900", "SYSTEM", "CRITICAL", ["Machine out of service"]),
}

EVENT_BY_CODE = {e[0]: e for e in EVENTS}
for _k, _e in SYSTEM_EVENTS.items():
    EVENT_BY_CODE[_e[0]] = (_e[0], _e[1], _e[2], _k, _e[3])

CODE_PREFIX_TO_COMPONENT = {
    "PRN": "PRINTER",
    "HOP": "COIN_HOPPER",
    "NTA": "NOTE_ACCEPTOR",
    "CRD": "CARD_READER",
    "TCH": "TOUCHSCREEN",
    "NET": "NETWORK",
    "PWR": "POWER",
    "SYS": "SYSTEM",
}

SEVERITY_RANK = {"INFO": 0, "WARN": 1, "ERROR": 2, "CRITICAL": 3}
