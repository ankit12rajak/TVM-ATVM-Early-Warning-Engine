"""Feature engineering: turn logs + transactions + maintenance into one row per
(machine, component, snapshot time). Snapshot k = ``now - k days``.

Every count is compared with the machine's own 30-day normal, so a naturally
noisy machine is not flagged just for being noisy - only for getting worse.

All counts are computed at once as numpy arrays indexed
[machine, component, day-back] and summed over windows with cumulative sums,
so scoring the whole fleet takes well under a second.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from . import catalog

HOUR = 3600.0
BASELINE_DAYS = 30
NEW_WINDOW = 3
DSR_CAP = 120.0

COMP_INDEX = {c: i for i, c in enumerate(catalog.COMPONENTS)}

FEATURES = [
    "comp_id",
    "cnt_1d", "cnt_3d", "cnt_7d", "cnt_30d",
    "err_1d", "err_3d", "warn_3d",
    "trend_1d", "trend_3d", "trend_7d",
    "new_templates_3d",
    "machine_cnt_1d", "machine_trend_3d",
    "txn_fail_rate_1d", "txn_fail_rate_7d", "txn_fail_trend",
    "latency_1d", "latency_trend",
    "days_since_repair", "age_years", "footfall",
]

# For the anomaly detector: one row per machine
MACHINE_FEATURES = [f"{c}_{f}" for c in catalog.COMPONENTS for f in ("trend_3d", "err_3d", "new_templates_3d")] + [
    "machine_trend_3d", "txn_fail_trend", "latency_trend", "txn_fail_rate_1d",
]


def _h(dt: datetime) -> float:
    return dt.timestamp() / HOUR


@dataclass
class Frames:
    logs: pd.DataFrame      # machine_id, component, level, template_id, th (hours), ts
    txns: pd.DataFrame      # machine_id, d (days back), issued, failed, latsum, latn
    maint: pd.DataFrame     # machine_id, component, closed_h
    machines: pd.DataFrame  # _id, install_date, footfall


def _frame(coll, match: dict, fields: list[str], time_field: str) -> tuple[pd.DataFrame, np.ndarray]:
    """Fetch fields + a timestamp as epoch milliseconds (much faster than datetime objects)."""
    proj = {"_id": 0, **{f: 1 for f in fields}, "_t": {"$toLong": f"${time_field}"}}
    cols: dict[str, list] = {f: [] for f in fields}
    t: list[int] = []
    for d in coll.aggregate([{"$match": match}, {"$project": proj}]):
        for f in fields:
            cols[f].append(d.get(f))
        t.append(d["_t"])
    return pd.DataFrame(cols), np.asarray(t, dtype="int64")


def load_frames(db, now: datetime, lookback_days: int) -> Frames:
    since = now - timedelta(days=lookback_days + BASELINE_DAYS + 2)
    logs, ms = _frame(db.raw_logs, {"ts": {"$gte": since, "$lte": now}},
                      ["machine_id", "component", "level", "template_id"], "ts")
    logs["th"] = ms / 3.6e6
    logs["ts"] = pd.to_datetime(ms, unit="ms", utc=True)
    # transactions are summed per machine and day-back in MongoDB (day d = (now-24(d+1)h, now-24d h])
    rows = db.transactions.aggregate([
        {"$match": {"hour": {"$gte": since, "$lte": now}}},
        {"$project": {"machine_id": 1, "issued": 1, "failed": 1, "avg_latency_ms": 1,
                      "d": {"$floor": {"$divide": [{"$subtract": [{"$subtract": [now, "$hour"]}, 1800000]}, 86400000]}}}},
        {"$match": {"d": {"$gte": 0}}},
        {"$group": {"_id": {"m": "$machine_id", "d": "$d"}, "issued": {"$sum": "$issued"}, "failed": {"$sum": "$failed"},
                    "latsum": {"$sum": {"$ifNull": ["$avg_latency_ms", 0]}},
                    "latn": {"$sum": {"$cond": [{"$eq": [{"$ifNull": ["$avg_latency_ms", None]}, None]}, 0, 1]}}}},
    ])
    txns = pd.DataFrame([{"machine_id": r["_id"]["m"], "d": int(r["_id"]["d"]), "issued": r["issued"],
                          "failed": r["failed"], "latsum": r["latsum"], "latn": r["latn"]} for r in rows])
    maint, ms = _frame(db.maintenance, {"type": {"$in": ["corrective", "predictive"]}, "component": {"$ne": None},
                                        "closed_ts": {"$lte": now}}, ["machine_id", "component"], "closed_ts")
    maint["closed_h"] = ms / 3.6e6
    machines = pd.DataFrame(list(db.machines.find({}, {"_id": 1, "install_date": 1, "footfall": 1})))
    return Frames(logs, txns, maint, machines)


def failure_events(logs: pd.DataFrame) -> pd.DataFrame:
    """A failure = a CRITICAL line attributed to a hardware component."""
    if logs.empty:
        return logs
    return logs[(logs["level"] == "CRITICAL") & logs["component"].isin(catalog.COMPONENTS)]


def _cs(a: np.ndarray) -> np.ndarray:
    """Cumulative sum along the last axis with a leading zero."""
    z = np.zeros(a.shape[:-1] + (1,), dtype=a.dtype)
    return np.concatenate([z, np.cumsum(a, axis=-1, dtype=a.dtype)], axis=-1)


def _win(cs: np.ndarray, ks: np.ndarray, n: int) -> np.ndarray:
    """Sum over days [k, k+n) for each k -> array [..., len(ks)]."""
    K = cs.shape[-1] - 1
    return cs[..., np.minimum(ks + n, K)] - cs[..., np.minimum(ks, K)]


def build_features(fr: Frames, now: datetime, ks: list[int], horizon_days: int = 7) -> pd.DataFrame:
    now_h = _h(now)
    ks = np.asarray(sorted(set(ks)), dtype=int)
    nk = len(ks)
    K = int(ks.max()) + BASELINE_DAYS + 2
    comps = catalog.COMPONENTS
    C = len(comps)
    mids = list(fr.machines["_id"])
    M = len(mids)
    midx = {m: i for i, m in enumerate(mids)}
    logs = fr.logs
    if logs.empty or M == 0:
        return pd.DataFrame(columns=["machine_id", "component", "k"] + FEATURES)

    # ---------------------------------------------------------------- logs
    age = now_h - logs["th"].to_numpy()
    mi_all = logs["machine_id"].map(midx).to_numpy(dtype=float)
    keep = (age >= 0) & (age < K * 24) & ~np.isnan(mi_all)
    l = logs[keep]
    idx = np.floor(age[keep] / 24).astype(int)
    mi = mi_all[keep].astype(int)
    ci = l["component"].map(COMP_INDEX).fillna(-1).to_numpy(dtype=int)
    lvl = l["level"].to_numpy()
    normal = lvl != "CRITICAL"

    mcnt = np.zeros((M, K))
    np.add.at(mcnt, (mi[normal], idx[normal]), 1)
    sel = normal & (ci >= 0)
    cnt, err, warn = np.zeros((M, C, K)), np.zeros((M, C, K)), np.zeros((M, C, K))
    np.add.at(cnt, (mi[sel], ci[sel], idx[sel]), 1)
    e = sel & (lvl == "ERROR")
    np.add.at(err, (mi[e], ci[e], idx[e]), 1)
    w = sel & (lvl == "WARN")
    np.add.at(warn, (mi[w], ci[w], idx[w]), 1)

    # new message types: seen in the last 3 days but not in the 27 days before
    tcode, tuniq = pd.factorize(l["template_id"])
    st = sel & (tcode >= 0)
    pres = np.zeros((M, C, max(len(tuniq), 1), K), dtype=np.int16)  # int16 keeps memory low for big fleets
    pres[mi[st], ci[st], tcode[st], idx[st]] = 1
    pcs = _cs(pres)
    recent = _win(pcs, ks, NEW_WINDOW) > 0
    before = (pcs[..., np.minimum(ks + BASELINE_DAYS, K)] - pcs[..., np.minimum(ks + NEW_WINDOW, K)]) > 0
    new_t = (recent & ~before).sum(axis=2)  # [M, C, nk]
    del pres, pcs

    c_cs, e_cs, w_cs, m_cs = _cs(cnt), _cs(err), _cs(warn), _cs(mcnt)
    cnt1, cnt3, cnt7, cnt30 = (_win(c_cs, ks, n) for n in (1, 3, 7, BASELINE_DAYS))
    base = cnt30 / BASELINE_DAYS
    m1, m3, m30 = (_win(m_cs, ks, n) for n in (1, 3, BASELINE_DAYS))
    mbase = m30 / BASELINE_DAYS

    # -------------------------------------------------------- transactions
    iss, fl, ls, ln = (np.zeros((M, K)) for _ in range(4))
    tx = fr.txns
    if not tx.empty:
        tmi = tx["machine_id"].map(midx).to_numpy(dtype=float)
        ti = tx["d"].to_numpy(dtype=int)
        tk = (ti < K) & ~np.isnan(tmi)
        tm, ti = tmi[tk].astype(int), ti[tk]
        for arr, col in ((iss, "issued"), (fl, "failed"), (ls, "latsum"), (ln, "latn")):
            np.add.at(arr, (tm, ti), tx[col].to_numpy(dtype=float)[tk])
    i_cs, f_cs, ls_cs, ln_cs = _cs(iss), _cs(fl), _cs(ls), _cs(ln)

    def fail_rate(n):
        f_, i_ = _win(f_cs, ks, n), _win(i_cs, ks, n)
        return f_ / np.maximum(i_ + f_, 1)

    f1, f7, f30 = fail_rate(1), fail_rate(7), fail_rate(BASELINE_DAYS)
    l1 = _win(ls_cs, ks, 1) / np.maximum(_win(ln_cs, ks, 1), 1)
    l30 = _win(ls_cs, ks, BASELINE_DAYS) / np.maximum(_win(ln_cs, ks, BASELINE_DAYS), 1)
    lat_trend = np.where((l30 > 0) & (l1 > 0), l1 / np.where(l30 > 0, l30, 1), 1.0)

    # ------------------------------------- failures, repairs, labels per (m, c)
    t_h = now_h - 24 * ks.astype(float)  # snapshot times
    fails = l[(lvl == "CRITICAL") & (ci >= 0)]
    f_mi, f_ci = mi[(lvl == "CRITICAL") & (ci >= 0)], ci[(lvl == "CRITICAL") & (ci >= 0)]
    fail_t: dict[tuple, np.ndarray] = {}
    if len(fails):
        for (a, b), g in pd.DataFrame({"m": f_mi, "c": f_ci, "t": fails["th"].to_numpy()}).groupby(["m", "c"]):
            fail_t[(a, b)] = np.sort(g["t"].to_numpy())
    rep_t: dict[tuple, np.ndarray] = {}
    mt = fr.maint
    if not mt.empty:
        rm = mt["machine_id"].map(midx)
        rc = mt["component"].map(COMP_INDEX)
        ok = rm.notna() & rc.notna()
        for (a, b), g in pd.DataFrame({"m": rm[ok].astype(int), "c": rc[ok].astype(int),
                                       "t": mt["closed_h"][ok]}).groupby(["m", "c"]):
            rep_t[(a, b)] = np.sort(g["t"].to_numpy())

    down = np.zeros((M, C, nk), dtype=bool)
    dsr = np.full((M, C, nk), DSR_CAP)
    dtf = np.full((M, C, nk), np.nan)
    label = np.full((M, C, nk), np.nan)
    labelled = t_h + 24 * horizon_days <= now_h
    empty = np.array([])
    for m in range(M):
        for c in range(C):
            ft = fail_t.get((m, c), empty)
            rp = rep_t.get((m, c), empty)
            if rp.size:
                ri = np.searchsorted(rp, t_h, side="right")
                has = ri > 0
                dsr[m, c] = np.where(has, np.minimum((t_h - rp[np.maximum(ri - 1, 0)]) / 24, DSR_CAP), DSR_CAP)
            if ft.size:
                fi = np.searchsorted(ft, t_h, side="right")
                last_f = np.where(fi > 0, ft[np.maximum(fi - 1, 0)], -np.inf)
                repaired = (np.searchsorted(rp, t_h, side="right") - np.searchsorted(rp, last_f, side="right")) > 0 \
                    if rp.size else np.zeros(nk, dtype=bool)
                down[m, c] = (fi > 0) & ~repaired
                has_next = fi < ft.size
                nxt = np.where(has_next, ft[np.minimum(fi, ft.size - 1)], np.nan)
                dtf[m, c] = (nxt - t_h) / 24
            label[m, c] = np.where(labelled, (dtf[m, c] <= horizon_days).astype(float), np.nan)

    # -------------------------------------------------------------- assemble
    machines = fr.machines
    age_years = np.array([
        (now - d.to_pydatetime() if hasattr(d, "to_pydatetime") else now - d).days / 365 if pd.notna(d) else 3.0
        for d in machines["install_date"]]) if "install_date" in machines else np.full(M, 3.0)
    footfall = machines["footfall"].to_numpy(dtype=float) if "footfall" in machines else np.ones(M)

    shape = (M, C, nk)
    bm = lambda a: np.broadcast_to(a[:, None, :], shape)          # [M, nk] -> [M, C, nk]
    bmc = lambda a: np.broadcast_to(a[:, None, None], shape)      # [M] -> [M, C, nk]
    out = {
        "machine_id": np.broadcast_to(np.array(mids, dtype=object)[:, None, None], shape),
        "component": np.broadcast_to(np.array(comps, dtype=object)[None, :, None], shape),
        "k": np.broadcast_to(ks[None, None, :], shape),
        "t": np.broadcast_to(t_h[None, None, :], shape),
        "comp_id": np.broadcast_to(np.arange(C)[None, :, None], shape),
        "cnt_1d": cnt1, "cnt_3d": cnt3, "cnt_7d": cnt7, "cnt_30d": cnt30,
        "err_1d": _win(e_cs, ks, 1), "err_3d": _win(e_cs, ks, 3), "warn_3d": _win(w_cs, ks, 3),
        "trend_1d": (cnt1 + 1) / (base + 1),
        "trend_3d": (cnt3 / 3 + 1) / (base + 1),
        "trend_7d": (cnt7 / 7 + 1) / (base + 1),
        "new_templates_3d": new_t,
        "machine_cnt_1d": bm(m1),
        "machine_trend_3d": bm((m3 / 3 + 1) / (mbase + 1)),
        "days_since_repair": dsr,
        "age_years": bmc(age_years),
        "footfall": bmc(footfall),
        "down": down,
        "txn_fail_rate_1d": bm(f1), "txn_fail_rate_7d": bm(f7),
        "txn_fail_trend": bm((f1 + 0.005) / (f30 + 0.005)),
        "latency_1d": bm(l1), "latency_trend": bm(lat_trend),
        "days_to_failure": dtf,
        "label": label,
    }
    df = pd.DataFrame({k: np.asarray(v).reshape(-1) for k, v in out.items()})
    for col in ("comp_id", "k"):
        df[col] = df[col].astype(int)
    return df


def machine_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """Pivot component rows into one row per (machine, snapshot) for anomaly detection."""
    piv = df.pivot_table(index=["machine_id", "k"], columns="component",
                         values=["trend_3d", "err_3d", "new_templates_3d"], aggfunc="first")
    piv.columns = [f"{c}_{f}" for f, c in piv.columns]
    first = df.groupby(["machine_id", "k"])[["machine_trend_3d", "txn_fail_trend", "latency_trend", "txn_fail_rate_1d"]].first()
    out = piv.join(first).reset_index()
    for col in MACHINE_FEATURES:
        if col not in out:
            out[col] = 0.0
    return out.fillna(0.0)
