"""GRaND gamma-ray point-source search (plan 3.10).

Counts in 0.5 to 2.7 MeV (L1B channels 56..303 at 8.9 keV per channel) of each BGO spectrum
are joined to the pointing table on SCLK and fitted with
    counts ~ Poisson(LIVE_TIME * (exp(X beta) + a * m(t)))
X: constant, sphere solid angle f(DIST), triples rate, instrument setting, spherical harmonics
to degree 4 of the sub-spacecraft point, plus two terms the data need for chi2/dof <= 1.5: a
quadratic in the direction to Ceres in the instrument frame (DIR_U, DIR_V, DIR_W; the response
depends on where the spacecraft points) and a piecewise-linear time term (knot every KNOT_DAYS). m(t) = (385 km / range to surface point s)^2 while s is above the
spacecraft's horizon, else 0, so a is counts/s at 385 km straight overhead.
The scan uses the score statistic (background profiled), TS = U^2/I for U > 0.

Usage (on the server, from the repo root):
    .venv/bin/python src/gamma.py practice             # HAMO (CSH): fit, threshold, fakes
    .venv/bin/python src/gamma.py main --open-main     # LAMO (CSL) + XMO1 (CXL), after the freeze
Output: results/practice/gamma.json, results/gamma/main.json.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import sph_harm_y

from frames import AHUNA_LATLON
from limits import limit
from pds import DATA, ROOT, R_KM

L1B = DATA / "grand" / "l1b" / "DWNCGRD_1B" / "DATA"
TPE_MAP = DATA / "grand" / "l2" / "DWNCGRD_2" / "DATA" / "HYDROGEN" / "GRD_TPE_NEUTRON_COUNTS_MAP.TAB"
CHANNELS = (56, 304)  # 0.5 to 2.7 MeV, half-open
KNOT_DAYS = 2.0
MIN_LIVE_FRACTION = 0.75  # of the phase median (about 400 s in HAMO, 121 s in LAMO)
TRIPLES_SIGMA = 6.0  # solar particle events and power cycles: distance from the 1-day median
STEP_DEG = 2.0
SHUFFLES = 200
FAKES = 200
FAKE_SIGMAS = (1, 2, 3, 4, 5, 7, 10)  # fake amplitudes in units of the typical sigma of a
SEED = 20261226
RANGE_REF_KM = 385.0  # m = 1 at this range straight overhead
CHUNK = 500  # grid points per block of templates
SEP_DEG = 20.0  # peaks closer than this are one source; a fake counts only if the scan peaks this close to it
# EPG fixed-width columns: name, 0-based start, width (from the PDS label)
EPG_COLS = [("SCLK", 0, 10), ("ET_MID", 30, 12), ("LIVE_TIME", 51, 8), ("LON", 59, 8),
            ("LAT", 67, 8), ("DIST", 75, 12), ("TRIPLES_RATE", 197, 9), ("INSTR_CONFIG", 206, 4),
            ("DIR_U", 123, 13), ("DIR_V", 136, 13), ("DIR_W", 149, 13)]


def read_epg() -> pd.DataFrame:
    path = next(L1B.glob("*-EPG.TAB"))
    return pd.read_fwf(path, colspecs=[(s, s + w) for _, s, w in EPG_COLS],
                       names=[n for n, _, _ in EPG_COLS], header=None)


def read_counts(phase: str) -> pd.DataFrame:
    """SCLK and summed counts in CHANNELS for one mission phase's BGOC table."""
    path = next(L1B.glob(f"*-{phase}-BGOC.TAB"))
    raw = np.memmap(path, np.uint8, "r")
    width = int(np.argmax(raw[:20000] == 10)) + 1
    rows = raw.reshape(-1, width)
    out = np.empty(len(rows), np.int64)
    sclk = np.empty(len(rows), np.int64)
    a, b = (42 + 6 * c for c in CHANNELS)
    for i in range(0, len(rows), 20000):
        block = np.asarray(rows[i:i + 20000])
        out[i:i + len(block)] = block[:, a:b].view("S6").astype(np.int64).sum(axis=1)
        sclk[i:i + len(block)] = block[:, :10].view("S10").astype(np.int64)[:, 0]
    return pd.DataFrame({"SCLK": sclk, "counts": out})


def clean(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Documented row cuts, each counted. df must be in time order."""
    flow = {"rows": len(df)}
    usual = df.LIVE_TIME[df.LIVE_TIME > 0].median()
    df = df[(df.LIVE_TIME >= MIN_LIVE_FRACTION * usual) & (df.TRIPLES_RATE > 0)]
    flow["missing_or_short_live_time"] = flow["rows"] - len(df)
    n = len(df)
    df = df[df.INSTR_CONFIG > 0]  # 0: instrument not configured for science
    flow["not_configured"] = n - len(df)
    n = len(df)
    day = max(3, int(86400 / np.median(np.diff(df.ET_MID))) | 1)
    dev = df.TRIPLES_RATE - df.TRIPLES_RATE.rolling(day, center=True, min_periods=1).median()
    scale = 1.4826 * np.median(np.abs(dev - np.median(dev)))
    df = df[np.abs(dev) <= TRIPLES_SIGMA * scale]
    flow["triples_outlier"] = n - len(df)
    flow["used"] = len(df)
    return df.reset_index(drop=True), flow


def solid_angle(dist_km):
    return 2 * np.pi * (1 - np.sqrt(1 - (R_KM / np.asarray(dist_km, float)) ** 2))


def sh4(lat, lon) -> np.ndarray:
    theta, phi = np.radians(90 - np.asarray(lat)), np.radians(lon)
    cols = []
    for l in range(1, 5):
        for m in range(l + 1):
            y = sph_harm_y(l, m, theta, phi)
            cols.append(y.real)
            if m:
                cols.append(y.imag)
    return np.column_stack(cols)


@dataclass
class Phase:
    """One mission phase: counts side (y, live, moving) and geometry side (fixed, lat, lon, dist).
    Triples, time, pointing and setting terms describe the instrument, so they stay with the counts."""
    name: str
    y: np.ndarray
    live: np.ndarray
    moving: np.ndarray  # background columns that belong to the counts: triples, time, pointing
    fixed: np.ndarray  # background columns that belong to the geometry: constant, f(DIST), SH4
    lat: np.ndarray
    lon: np.ndarray
    dist: np.ndarray

    @property
    def X(self) -> np.ndarray:
        return np.hstack([self.fixed, self.moving])

    def rolled(self, k: int) -> "Phase":
        """Counts shifted in time against the geometry by k rows."""
        return replace(self, y=np.roll(self.y, k), live=np.roll(self.live, k),
                       moving=np.roll(self.moving, k, axis=0))


def make_phase(name: str, df: pd.DataFrame) -> Phase:
    days = (df.ET_MID.to_numpy() - df.ET_MID.iloc[0]) / 86400.0
    knots = np.arange(KNOT_DAYS, days[-1], KNOT_DAYS)
    hinges = [np.maximum(0.0, days - k) / KNOT_DAYS for k in knots]
    trip = df.TRIPLES_RATE.to_numpy(float)
    # other high-voltage settings than the most common one get their own level
    modes = [(df.INSTR_CONFIG == c).to_numpy(float) for c in df.INSTR_CONFIG.value_counts().index[1:]]
    u, v, w = (df[c].to_numpy(float) for c in ("DIR_U", "DIR_V", "DIR_W"))
    # zero when nadir pointing (u, v, w) = (0, 0, 1); w*w = 1 - u*u - v*v
    pointing = [u, v, w - 1, u * u, v * v, u * v, u * w, v * w]
    moving = np.column_stack([trip / np.median(trip) - 1, days / KNOT_DAYS, *hinges, *pointing, *modes])
    omega = solid_angle(df.DIST.to_numpy())
    fixed = np.column_stack([np.ones(len(df)), omega - omega.mean(), sh4(df.LAT, df.LON)])
    return Phase(name, df.counts.to_numpy(float), df.LIVE_TIME.to_numpy(float), moving, fixed,
                 df.LAT.to_numpy(float), df.LON.to_numpy(float), df.DIST.to_numpy(float))


def load_phase(tag: str, epg: pd.DataFrame) -> tuple[Phase, dict]:
    df = read_counts(tag).merge(epg, on="SCLK", how="left", validate="1:1")
    df, flow = clean(df.sort_values("ET_MID").reset_index(drop=True))
    return make_phase(tag, df), flow


def fit(y, live, X, beta=None) -> tuple[np.ndarray, np.ndarray]:
    """Poisson maximum likelihood with mu = live * exp(X beta); returns (beta, mu)."""
    if beta is None:
        beta = np.zeros(X.shape[1])
        beta[0] = np.log(y.sum() / live.sum())
    ridge = 1e-8 * np.eye(X.shape[1])
    for _ in range(50):
        mu = live * np.exp(X @ beta)
        step = np.linalg.solve((X * mu[:, None]).T @ X + ridge, X.T @ (y - mu))
        beta = beta + step
        if np.abs(step).max() < 1e-9:
            break
    return beta, live * np.exp(X @ beta)


def chi2_dof(y, mu, npar: int) -> float:
    return float(np.sum((y - mu) ** 2 / mu) / (len(y) - npar))


def grid(step: float = STEP_DEG) -> tuple[np.ndarray, np.ndarray]:
    """Cell-centred surface points, longitude 0..360 east."""
    lat, lon = np.meshgrid(np.arange(-90 + step / 2, 90, step), np.arange(step / 2, 360, step), indexing="ij")
    return lat.ravel(), lon.ravel()


def unit(lat, lon) -> np.ndarray:
    la, lo = np.radians(lat), np.radians(lon)
    return np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], axis=-1)


def templates(ph: Phase, lat, lon) -> np.ndarray:
    """m_s(t), shape (rows, points)."""
    cos = unit(ph.lat, ph.lon) @ unit(lat, lon).T
    d2 = ph.dist[:, None] ** 2 + R_KM ** 2 - 2 * R_KM * ph.dist[:, None] * cos
    return np.where(cos > (R_KM / ph.dist)[:, None], RANGE_REF_KM ** 2 / d2, 0.0)


def score(phases: list[Phase], mus: list[np.ndarray], V: list[np.ndarray], lat, lon, chunk=CHUNK):
    """U for every point and every column of V (V[p] = live * (y - mu) / mu per phase),
    and the information I (background profiled) per point and phase."""
    U = np.zeros((len(lat), V[0].shape[1]))
    info = np.zeros((len(phases), len(lat)))
    for p, (ph, mu) in enumerate(zip(phases, mus)):
        X = ph.X
        inv = np.linalg.inv((X * mu[:, None]).T @ X + 1e-8 * np.eye(X.shape[1]))
        for i in range(0, len(lat), chunk):
            s = slice(i, i + chunk)
            M = templates(ph, lat[s], lon[s])
            U[s] += M.T @ V[p]
            cross = M.T @ (X * ph.live[:, None])
            info[p, s] = (M ** 2).T @ (ph.live ** 2 / mu) - np.einsum("ij,jk,ik->i", cross, inv, cross)
    return U, info


def to_ts(U, info_total):
    info = info_total.reshape(-1, *([1] * (U.ndim - 1)))
    a = np.divide(U, info, out=np.zeros_like(U), where=info > 0)
    return np.where(U > 0, U * a, 0.0), np.maximum(a, 0.0)


def exact_ts(phases: list[Phase], lat: float, lon: float) -> tuple[float, float, float]:
    """(TS = 2 dlnL, a, sigma_a) from a full refit of background and amplitude a >= 0 at one point."""
    n = sum(len(p.y) for p in phases)
    k = sum(p.X.shape[1] for p in phases)
    X, live, y, t = np.zeros((n, k)), np.empty(n), np.empty(n), np.empty(n)
    theta, i, j = np.zeros(k + 1), 0, 0
    for ph in phases:
        r, c = slice(i, i + len(ph.y)), slice(j, j + ph.X.shape[1])
        X[r, c], live[r], y[r] = ph.X, ph.live, ph.y
        t[r] = ph.live * templates(ph, np.array([lat]), np.array([lon]))[:, 0]
        theta[c], _ = fit(ph.y, ph.live, ph.X)
        i, j = r.stop, c.stop

    def loglike(mu):
        return np.sum(y * np.log(mu) - mu)

    mu0 = live * np.exp(X @ theta[:k])
    ridge = 1e-8 * np.eye(k + 1)
    best = loglike(mu0)
    for _ in range(50):
        bg = live * np.exp(X @ theta[:k])
        mu = bg + theta[k] * t
        J = np.column_stack([X * bg[:, None], t])
        H = (J / mu[:, None]).T @ J + ridge
        step = np.linalg.solve(H, J.T @ ((y - mu) / mu))
        theta += step
        theta[k] = max(theta[k], 0.0)
        new = loglike(live * np.exp(X @ theta[:k]) + theta[k] * t)
        if abs(new - best) < 1e-7:
            best = new
            break
        best = new
    bg = live * np.exp(X @ theta[:k])
    J = np.column_stack([X * bg[:, None], t])
    cov = np.linalg.inv((J / (bg + theta[k] * t)[:, None]).T @ J + ridge)
    return float(2 * (best - loglike(mu0))), float(theta[k]), float(np.sqrt(cov[k, k]))


def scan(phases: list[Phase], mus, betas, rng, step=STEP_DEG, shuffles=SHUFFLES):
    """Real-data TS map and the maximum TS of each time-shifted data set."""
    lat, lon = grid(step)
    V = []
    offsets = []
    for ph, mu in zip(phases, mus):
        # offset of at least one day: rows are at least one accumulation apart
        gap = int(np.ceil(86400 / ph.live.max()))
        offsets.append(rng.integers(gap, len(ph.y) - gap, shuffles))
        V.append(np.empty((len(ph.y), shuffles + 1)))
        V[-1][:, 0] = ph.live * (ph.y - mu) / mu
    for p, (ph, beta) in enumerate(zip(phases, betas)):
        for i, k in enumerate(offsets[p]):
            r = ph.rolled(int(k))
            _, mu = fit(r.y, r.live, r.X, beta)
            V[p][:, i + 1] = r.live * (r.y - mu) / mu
    U, info = score(phases, mus, V, lat, lon)
    ts, a = to_ts(U, info.sum(axis=0))
    return lat, lon, ts[:, 0], a[:, 0], info, ts[:, 1:].max(axis=0), offsets


def split_halves(ph: Phase) -> list[Phase]:
    """The phase in two halves by time. Background columns that carry nothing new within a half (time
    hinges whose knot lies before or after it are linear or zero there, settings it never used) are dropped
    by a pivoted QR, or the half's fit would be singular."""
    from scipy.linalg import qr

    k = len(ph.y) // 2
    out = []
    for a in (slice(0, k), slice(k, None)):
        fx, mv = ph.fixed[a], ph.moving[a]
        X = np.hstack([fx, mv])
        _, r, piv = qr(X / np.maximum(np.abs(X).max(axis=0), 1e-12), mode="economic", pivoting=True)
        rank = int((np.abs(np.diag(r)) > 1e-9 * abs(r[0, 0])).sum())
        keep = np.sort(piv[:rank])
        keep_mv = keep[keep >= fx.shape[1]] - fx.shape[1]
        out.append(replace(ph, name=f"{ph.name}{'ab'[len(out)]}", y=ph.y[a], live=ph.live[a],
                           moving=mv[:, keep_mv], fixed=fx, lat=ph.lat[a], lon=ph.lon[a], dist=ph.dist[a]))
    return out


def add_fake(ph: Phase, a: float, lat: float, lon: float, rng) -> np.ndarray:
    m = templates(ph, np.array([lat]), np.array([lon]))[:, 0]
    return ph.y + rng.poisson(a * m * ph.live)

def inject(phases, betas, mus, info, threshold, rng, n=FAKES, step=STEP_DEG) -> list[dict]:
    """Poisson fakes at random places; recovered = the scan's highest peak is above threshold and within
    SEP_DEG of the fake (a noise peak elsewhere is not a recovery). tier_a: also >= 2 sigma in every phase
    (the two halves in practice, LAMO and XMO1 in the main run) at that peak."""
    lat, lon = grid(step)
    info_arr = np.asarray(info)  # [phase, point]
    total = info_arr.sum(axis=0)
    sigma = float(np.median(1 / np.sqrt(total[total > 0])))
    out = []
    for f in FAKE_SIGMAS:
        amp = f * sigma
        true_lat = np.degrees(np.arcsin(rng.uniform(-1, 1, n)))
        true_lon = rng.uniform(0, 360, n)
        V = [np.empty((len(ph.y), n)) for ph in phases]
        for i in range(n):
            for p, ph in enumerate(phases):
                y = add_fake(ph, amp, true_lat[i], true_lon[i], rng)
                _, mu = fit(y, ph.live, ph.X, betas[p])
                V[p][:, i] = ph.live * (y - mu) / mu
        Ulist = []
        U = np.zeros((len(lat), n))
        for p, ph in enumerate(phases):
            Up = np.concatenate([templates(ph, lat[s:s + CHUNK], lon[s:s + CHUNK]).T @ V[p]
                                 for s in range(0, len(lat), CHUNK)])
            Ulist.append(Up)
            U += Up
        ts, a = to_ts(U, total)
        best = ts.argmax(axis=0)
        cos = np.sum(unit(lat[best], lon[best]) * unit(true_lat, true_lon), axis=1)
        err = np.degrees(np.arccos(np.clip(cos, -1, 1)))
        hit = (ts[best, np.arange(n)] > threshold) & (err <= SEP_DEG)
        sig_p = [Ulist[p][best, np.arange(n)] / np.sqrt(np.maximum(info_arr[p, best], 1e-12))
                 for p in range(len(phases))]
        hit_a = hit & np.all(np.array(sig_p) >= 2.0, axis=0) if len(phases) > 1 else hit
        near = np.argmax(unit(lat, lon) @ unit(true_lat, true_lon).T, axis=0)
        out.append({
            "amplitude_cps_at_385km": round(amp, 5),
            "sigma_units": f,
            "recovered_fraction": float(hit.mean()),
            "tier_a_fraction": float(hit_a.mean()),
            "median_amplitude_at_true_place": round(float(np.median(a[near, np.arange(n)])), 5),
            "median_position_error_deg_recovered": round(float(np.median(err[hit])), 2) if hit.any() else None,
            "limit": limit(int(hit.sum()), n),
            "limit_tier_a": limit(int(hit_a.sum()), n),
        })
        print(out[-1], flush=True)
    return out

def prepare(tags, epg):
    phases, betas, mus, info = [], [], [], {}
    for tag in tags:
        ph, flow = load_phase(tag, epg)
        beta, mu = fit(ph.y, ph.live, ph.X)
        info[tag] = {"cut_flow": flow, "parameters": ph.X.shape[1],
                     "chi2_dof": round(chi2_dof(ph.y, mu, ph.X.shape[1]), 3),
                     "mean_rate_cps": round(float(ph.y.sum() / ph.live.sum()), 3)}
        print(tag, info[tag], flush=True)
        phases.append(ph)
        betas.append(beta)
        mus.append(mu)
    return phases, betas, mus, info


def candidates(lat, lon, ts, a, threshold, phases, sep_deg=SEP_DEG) -> list[dict]:
    """Peaks above threshold, strongest first, with each phase's own fit."""
    peaks, vec = [], unit(lat, lon)
    for i in np.argsort(ts)[::-1]:
        if ts[i] <= threshold:
            break
        if all(vec[i] @ vec[j] < np.cos(np.radians(sep_deg)) for j in peaks):
            peaks.append(i)
    out = []
    for i in peaks:
        row = {"lat": float(lat[i]), "lon_e": float(lon[i]), "ts": round(float(ts[i]), 2),
               "amplitude_cps_at_385km": round(float(a[i]), 5)}
        for ph in phases:
            t, amp, err = exact_ts([ph], lat[i], lon[i])
            row[f"sigma_{ph.name}"] = round(amp / err, 2)
        out.append(row)
    return out


def neutron_residual(lat: float, lon_e: float) -> dict:
    """Degree-4 spherical-harmonic fit to the thermal + epithermal neutron map; residual at one place."""
    t = np.loadtxt(TPE_MAP)
    lo, hi, west, east, rate, err = t[:, 1], t[:, 2], t[:, 3], t[:, 4], t[:, 5], t[:, 6]
    clat, clon = (lo + hi) / 2, (west + east) / 2
    X = np.column_stack([np.ones(len(t)), sh4(clat, clon)])
    beta = np.linalg.lstsq(X / err[:, None], rate / err, rcond=None)[0]
    res = rate - X @ beta
    lon180 = (lon_e + 180) % 360 - 180
    i = int(np.flatnonzero((lo <= lat) & (lat < hi) & (west <= lon180) & (lon180 < east))[0])
    return {"residual_cps": float(res[i]), "residual_over_error": float(res[i] / err[i]),
            "rms_residual_cps": float(res.std()), "pixel": [float(lo[i]), float(hi[i]), float(west[i]), float(east[i])]}


def run(tags, open_main: bool) -> dict:
    rng = np.random.default_rng(SEED)
    phases, betas, mus, per_phase = prepare(tags, read_epg())
    lat, lon, ts, a, info, null_max, offsets = scan(phases, mus, betas, rng)
    threshold = float(np.percentile(null_max, 99))
    result = {"phases": per_phase, "knot_days": KNOT_DAYS, "grid_deg": STEP_DEG,
              "shuffles": SHUFFLES, "threshold_ts": round(threshold, 2),
              "null_max_ts_median": round(float(np.median(null_max)), 2),
              "typical_sigma_a_cps": round(float(np.median(1 / np.sqrt(info.sum(axis=0)))), 5)}
    print({k: v for k, v in result.items() if k != "phases"}, flush=True)
    # check the score statistic against a full refit, on a shifted data set
    shifted = [ph.rolled(int(o[0])) for ph, o in zip(phases, offsets)]
    V = []
    for ph, beta in zip(shifted, betas):
        _, mu = fit(ph.y, ph.live, ph.X, beta)
        V.append((ph.live * (ph.y - mu) / mu)[:, None])
    s_ts = to_ts(score(phases, mus, V, lat, lon)[0], info.sum(axis=0))[0][:, 0]
    i = int(s_ts.argmax())
    result["score_vs_exact_ts_at_null_peak"] = [round(float(s_ts[i]), 2), round(exact_ts(shifted, lat[i], lon[i])[0], 2)]
    if not open_main:  # practice: the two halves of the one phase play LAMO and XMO1
        halves = split_halves(phases[0])
        hb, hm, hinfo = [], [], []
        for h in halves:
            b, mu = fit(h.y, h.live, h.X)
            hb.append(b); hm.append(mu)
            _, inf = score([h], [mu], [(h.live * (h.y - mu) / mu)[:, None]], lat, lon)
            hinfo.append(inf[0])
        result["fakes"] = inject(halves, hb, hm, np.array(hinfo), threshold, rng)
    else:
        result["fakes"] = inject(phases, betas, mus, info, threshold, rng)
    if open_main:
        result["candidates"] = candidates(lat, lon, ts, a, threshold, phases)
        t, amp, err = exact_ts(phases, *AHUNA_LATLON)
        result["ahuna"] = {"ts": t, "amplitude_cps_at_385km": amp, "sigma": err, "passes_ts_9": t >= 9}
        result["neutron_at_ahuna"] = neutron_residual(*AHUNA_LATLON)
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["practice", "main"])
    ap.add_argument("--open-main", action="store_true")
    args = ap.parse_args()
    if args.mode == "main" and not args.open_main:
        print("main opens candidate-level output; pass --open-main (after the freeze)", file=sys.stderr)
        return 2
    main_run = args.mode == "main"
    result = run(["CSL", "CXL"] if main_run else ["CSH"], main_run)
    out = ROOT / "results" / ("gamma/main.json" if main_run else "practice/gamma.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(result, indent=1) + "\n")
    tmp.replace(out)
    print("wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
