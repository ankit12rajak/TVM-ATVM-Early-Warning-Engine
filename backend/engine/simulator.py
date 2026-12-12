"""Synthetic TVM/ATVM fleet simulator.

No public ticket-machine log dataset exists, so this produces realistic data with
the same shape real machines produce:
  * raw log lines (some with error codes, some free text only)
  * hourly transaction aggregates (tickets issued, failed, latency)
  * maintenance records (corrective repairs = failure labels, preventive visits)
  * hidden ground truth (sim_failures) used only to evaluate the predictions

How a failure looks in the data: during the ``lead`` days before a failure the
component's precursor errors ramp up (quadratically), in the final ~72 h "late"
errors appear that a healthy machine almost never logs, then the failure event
is written and the component (or the whole machine) is down until repaired.
About 10% of failures are silent (no precursors) and machines differ in how
noisy they are, so the model has to learn trends, not absolute counts.
"""
from __future__ import annotations

import math
import string
import zlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import numpy as np

from . import catalog
from .logformat import format_line
from .stations import STATE_NAMES, STATIONS

HOUR = 3600.0

TECHS = ["R. Patil", "S. Khan", "A. Shinde", "M. Iyer", "P. Desai", "K. Naik"]
_FMT = string.Formatter()

# rates per hour
BASELINE_RATE = 0.035
PRECURSOR_BASE = 0.010
PRECURSOR_PEAK = 0.33
LATE_PEAK = 0.22
LATE_WINDOW_H = 72.0
UNCODED_SHARE = 0.25
TRAFFIC_EVENTS = {"PRN-101", "NTA-101", "CRD-101", "TCH-101"}


def to_hours(dt: datetime) -> float:
    return dt.timestamp() / HOUR


def from_hours(h: float) -> datetime:
    return datetime.fromtimestamp(h * HOUR, tz=timezone.utc)


def diurnal(ist_hour: np.ndarray) -> np.ndarray:
    """Relative ticket demand by hour of day (IST)."""
    curve = np.array([
        0.05, 0.03, 0.02, 0.02, 0.15, 0.45, 0.9, 1.4, 1.7, 1.6, 1.1, 0.9,
        0.85, 0.85, 0.9, 1.0, 1.2, 1.5, 1.7, 1.6, 1.1, 0.7, 0.4, 0.15,
    ])
    return curve[ist_hour % 24]


@dataclass
class Failure:
    component: str
    t: float            # failure time (unix hours)
    lead: float         # hours of precursor ramp before t
    downtime: float     # hours until repaired
    silent: bool

    @property
    def repair(self) -> float:
        return self.t + self.downtime


@dataclass
class Machine:
    machine_id: str
    kind: str
    station_code: str
    station_name: str
    line: str
    lat: float
    lon: float
    footfall: float
    state: str
    install_date: datetime
    vendor: str
    firmware: str
    noise: float
    quality: float
    failures: dict[str, list[Failure]] = field(default_factory=dict)

    def doc(self) -> dict:
        return {
            "_id": self.machine_id,
            "machine_id": self.machine_id,
            "kind": self.kind,
            "station_code": self.station_code,
            "station_name": self.station_name,
            "line": self.line,
            "location": {"type": "Point", "coordinates": [self.lon, self.lat]},
            "footfall": self.footfall,
            "state": self.state,
            "state_name": STATE_NAMES[self.state],
            "install_date": self.install_date,
            "vendor": self.vendor,
            "firmware": self.firmware,
        }


class FleetSimulator:
    def __init__(self, now: datetime, history_days: int = 90, seed: int = 42, horizon_days: int = 120):
        self.now = now.replace(minute=0, second=0, microsecond=0)
        self.now_h = to_hours(self.now)
        self.start_h = self.now_h - history_days * 24
        self.end_h = self.now_h + horizon_days * 24
        self.seed = seed
        self.rng = np.random.default_rng(seed)
        self.machines: list[Machine] = []
        self._build_fleet()
        self._build_schedules()

    # ------------------------------------------------------------------ fleet
    def _build_fleet(self) -> None:
        rng = self.rng
        for code, name, line, lat, lon, footfall, kind, state in STATIONS:
            count = 1 + int(footfall >= 1.2) + int(footfall >= 1.8)
            for i in range(count):
                age_years = float(rng.uniform(0.5, 7.0))
                # spread machines a few metres apart inside the station
                jlat = lat + float(rng.normal(0, 0.00025))
                jlon = lon + float(rng.normal(0, 0.00025))
                self.machines.append(Machine(
                    machine_id=f"{kind}-{code}-{i + 1:02d}",
                    kind=kind,
                    station_code=code,
                    station_name=name,
                    line=line,
                    lat=round(jlat, 6),
                    lon=round(jlon, 6),
                    footfall=footfall,
                    state=state,
                    install_date=self.now - timedelta(days=age_years * 365),
                    vendor=str(rng.choice(["Vendor A", "Vendor B"])),
                    firmware=str(rng.choice(["4.2.1", "4.3.0", "5.0.2"])),
                    noise=float(rng.uniform(0.5, 1.9)),
                    quality=float(rng.lognormal(0, 0.3)),
                ))

    def _scale_h(self, m: Machine, comp: str) -> float:
        age_years = (self.now - m.install_date).days / 365
        age_factor = max(0.55, 1.0 - 0.06 * age_years)
        return catalog.MTBF_DAYS[comp] * m.quality * age_factor * 24

    def _schedule_from(self, comp: str, scale_h: float, last_repair: float, rng: np.random.Generator) -> list[Failure]:
        fails: list[Failure] = []
        while True:
            interval = scale_h * float(rng.weibull(2.0)) / 0.8862
            interval = max(interval, 10 * 24)
            t = last_repair + interval
            if t > self.end_h:
                break
            lead = min(float(rng.uniform(6, 14)) * 24, 0.6 * interval)
            downtime = float(rng.uniform(3, 30))
            silent = bool(rng.random() < 0.10)
            fails.append(Failure(comp, t, lead, downtime, silent))
            last_repair = t + downtime
        return fails

    def _build_schedules(self) -> None:
        rng = self.rng
        for m in self.machines:
            for comp in catalog.COMPONENTS:
                scale_h = self._scale_h(m, comp)
                # last repair happened some time before the history window
                last_repair = self.start_h - float(rng.uniform(0, scale_h))
                m.failures[comp] = self._schedule_from(comp, scale_h, last_repair, rng)
        self.by_id = {m.machine_id: m for m in self.machines}

    def apply_intervention(self, machine_id: str, comp: str, t_h: float) -> str:
        """A technician serviced ``comp`` at time t_h (from a resolved work order).
        A broken part is repaired now; a degrading part is fixed before it fails,
        and a fresh wear cycle starts. Returns what happened."""
        m = self.by_id.get(machine_id)
        if m is None or comp not in m.failures:
            return "unknown"
        fails = m.failures[comp]
        for i, f in enumerate(fails):
            if f.t <= t_h < f.repair:
                f.downtime = max(t_h - f.t, 0.05)
                return "repaired"
            if f.t > t_h:
                if f.t - f.lead <= t_h + 24:
                    rng = np.random.default_rng(zlib.crc32(f"{self.seed}|fix|{machine_id}|{comp}|{int(t_h * 60)}".encode()))
                    m.failures[comp] = fails[:i] + self._schedule_from(comp, self._scale_h(m, comp), t_h, rng)
                    return "failure_prevented"
                return "no_fault"
        return "no_fault"

    # --------------------------------------------------------------- helpers
    @staticmethod
    def _progress(hours: np.ndarray, fails: list[Failure]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """For each hour: ramp progress p in [0,1] toward the next failure,
        hours until that failure, and whether the component is down."""
        p = np.zeros_like(hours)
        until = np.full_like(hours, np.inf)
        down = np.zeros(hours.shape, dtype=bool)
        for f in fails:
            in_ramp = (hours >= f.t - f.lead) & (hours < f.t)
            if not f.silent:
                p = np.where(in_ramp, np.clip((hours - (f.t - f.lead)) / f.lead, 0, 1), p)
            until = np.where(in_ramp, f.t - hours, until)
            down |= (hours >= f.t) & (hours < f.repair)
        return p, until, down

    def _params(self, rng: np.random.Generator, comp: str, m: Machine) -> dict:
        return {
            "pct": int(rng.integers(5, 40)),
            "temp": int(rng.integers(62, 82)),
            "ms": int(rng.integers(1800, 4800)),
            "k": int(rng.integers(1, 7)),
            "n": int(rng.integers(1, 4)),
            "coin": int(rng.choice([1, 2, 5, 10, 20])),
            "amp": round(float(rng.uniform(1.8, 3.6)), 1),
            "note": int(rng.choice([10, 20, 50, 100, 200, 500])),
            "txn": int(rng.integers(100000, 999999)),
            "px": int(rng.integers(4, 30)),
            "x": int(rng.integers(0, 1280)),
            "y": int(rng.integers(0, 1024)),
            "s": int(rng.integers(2, 90)),
            "volt": int(rng.integers(176, 262)),
            "fw": m.firmware,
            "tech": str(rng.choice(TECHS)),
            "component": catalog.COMPONENT_LABELS.get(comp, comp),
        }

    def _line(self, rng, m: Machine, ts_h: float, code: str, comp: str, sev: str, variants: list[str],
              coded: bool | None = None) -> tuple[float, str]:
        tmpl = variants[int(rng.integers(0, len(variants)))]
        params = self._params(rng, comp, m)
        msg = tmpl.format(**{f: params[f] for _, f, _, _ in _FMT.parse(tmpl) if f})
        if coded is None:
            coded = rng.random() >= UNCODED_SHARE
        return ts_h, format_line(from_hours(ts_h), m.machine_id, sev, msg, code if coded else None)

    # ------------------------------------------------------------------ emit
    def emit(self, m: Machine, a_h: float, b_h: float, rng: np.random.Generator | None = None) -> dict:
        """Generate everything machine ``m`` writes in [a_h, b_h)."""
        rng = rng or np.random.default_rng(zlib.crc32(f"{self.seed}|{m.machine_id}|{int(a_h * 3600)}".encode()))
        # one extra hour before the window so the hour that ENDS inside it can be reported
        hours = np.arange(math.floor(a_h) - 1, math.ceil(b_h), 1.0)
        lines: list[tuple[float, str]] = []
        maint: list[dict] = []

        prog: dict[str, tuple] = {c: self._progress(hours, m.failures[c]) for c in catalog.COMPONENTS}
        machine_down = np.zeros(hours.shape, dtype=bool)
        for c in catalog.COMPONENTS:
            if catalog.TAKES_MACHINE_DOWN[c]:
                machine_down |= prog[c][2]

        ist_hour = ((hours + 5.5) % 24).astype(int)
        traffic_norm = diurnal(ist_hour)

        def in_window(t: float) -> bool:
            return a_h <= t < b_h

        for code, comp, sev, stage, variants in catalog.EVENTS:
            p, until, comp_down = prog[comp]
            silent_ok = ~(comp_down | machine_down)
            if stage == "baseline":
                rate = BASELINE_RATE * m.noise * np.ones_like(hours)
                if code in TRAFFIC_EVENTS:
                    rate = rate * traffic_norm * m.footfall
            elif stage == "precursor":
                rate = PRECURSOR_BASE * m.noise + PRECURSOR_PEAK * p ** 2
            elif stage == "late":
                late_p = np.where((until <= LATE_WINDOW_H) & (p > 0), 1 - until / LATE_WINDOW_H, 0.0)
                rate = 0.0006 * m.noise + LATE_PEAK * late_p
            else:  # failure events are written from the schedule below
                continue
            rate = np.where(silent_ok, rate, 0.0)
            counts = rng.poisson(rate)
            for idx in np.nonzero(counts)[0]:
                for _ in range(int(counts[idx])):
                    lines.append(self._line(rng, m, hours[idx] + float(rng.random()), code, comp, sev, variants))

        # failures, repairs and boot lines
        oos = catalog.SYSTEM_EVENTS["oos"]
        boot = catalog.SYSTEM_EVENTS["boot"]
        mnt = catalog.SYSTEM_EVENTS["maint"]
        fail_events = {e[1]: e for e in catalog.EVENTS if e[3] == "failure"}
        for comp in catalog.COMPONENTS:
            for f in m.failures[comp]:
                if in_window(f.t):
                    fe = fail_events[comp]
                    lines.append(self._line(rng, m, f.t, fe[0], comp, fe[2], fe[4]))
                    if catalog.TAKES_MACHINE_DOWN[comp]:
                        lines.append(self._line(rng, m, f.t + 0.001, oos[0], "SYSTEM", oos[2], oos[3], coded=True))
                if in_window(f.repair) and f.repair <= self.now_h + 1e-9:
                    params = self._params(rng, comp, m)
                    lines.append(self._line(rng, m, f.repair, mnt[0], comp, mnt[2], mnt[3], coded=True))
                    lines.append(self._line(rng, m, f.repair + 0.01, boot[0], "SYSTEM", boot[2], boot[3], coded=True))
                    maint.append({
                        "machine_id": m.machine_id,
                        "type": "corrective",
                        "component": comp,
                        "failure_ts": from_hours(f.t),
                        "opened_ts": from_hours(f.t),
                        "closed_ts": from_hours(f.repair),
                        "actual_cause": comp,
                        "technician": params["tech"],
                        "notes": catalog.ACTIONS[comp]["action"],
                        "source": "history",
                    })

        # preventive visits roughly every 35-55 days (cleaning, no component reset)
        t = self.start_h + float(rng.uniform(0, 45 * 24))
        while t < min(b_h, self.now_h):
            if in_window(t):
                maint.append({
                    "machine_id": m.machine_id,
                    "type": "preventive",
                    "component": None,
                    "opened_ts": from_hours(t),
                    "closed_ts": from_hours(t + 1.5),
                    "technician": str(rng.choice(TECHS)),
                    "notes": "Routine cleaning and inspection",
                    "source": "history",
                })
            t += float(rng.uniform(35, 55)) * 24

        # hourly transactions
        txns = []
        partial = np.zeros(hours.shape, dtype=bool)
        for c in catalog.COMPONENTS:
            if not catalog.TAKES_MACHINE_DOWN[c]:
                partial |= prog[c][2]
        risk = np.maximum.reduce([prog[c][0] for c in ("COIN_HOPPER", "NOTE_ACCEPTOR", "CARD_READER", "NETWORK")])
        demand = m.footfall * 55 * traffic_norm * np.where(partial, 0.7, 1.0) * np.where(machine_down, 0.0, 1.0)
        issued = rng.poisson(demand)
        fail_ratio = np.clip(0.008 * m.noise + 0.06 * risk + np.where(partial, 0.03, 0) + rng.normal(0, 0.003, hours.shape), 0, 0.5)
        failed = rng.binomial(issued + rng.poisson(0.02 * demand), fail_ratio)
        latency = 2100 + 1100 * prog["PRINTER"][0] + 500 * prog["NETWORK"][0] + rng.normal(0, 120, hours.shape)
        for i, h in enumerate(hours):
            if not (a_h <= h + 1 < b_h):  # report an hour once it has finished
                continue
            txns.append({
                "machine_id": m.machine_id,
                "hour": from_hours(h),
                "issued": int(issued[i]),
                "failed": int(failed[i]),
                "avg_latency_ms": None if machine_down[i] else round(float(latency[i]), 1),
                "up": not bool(machine_down[i]),
            })

        lines.sort(key=lambda x: x[0])
        return {"lines": [ln for t, ln in lines if a_h <= t < b_h], "transactions": txns, "maintenance": maint}

    # ------------------------------------------------------------------ truth
    def truth(self) -> list[dict]:
        out = []
        for m in self.machines:
            for comp, fails in m.failures.items():
                for f in fails:
                    if f.repair < self.start_h:
                        continue
                    out.append({
                        "machine_id": m.machine_id,
                        "component": comp,
                        "failure_ts": from_hours(f.t),
                        "repair_ts": from_hours(f.repair),
                        "lead_days": round(f.lead / 24, 2),
                        "silent": f.silent,
                        "future": f.t > self.now_h,
                    })
        return out

    def is_down_now(self, m: Machine) -> tuple[bool, str | None]:
        for comp, fails in m.failures.items():
            for f in fails:
                if f.t <= self.now_h < f.repair:
                    return True, comp
        return False, None
