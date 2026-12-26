"""Radio snapshots of Ceres and the control bodies in the RACS and VAST surveys (plan 3.11, 5G).

Usage (on the server, from the repo root):
    .venv/bin/python src/radio.py search               # ObsCore + JPL Horizons -> results/radio_snapshots.csv
    .venv/bin/python src/radio.py catalogue            # anonymous CASDA catalogue route, control bodies only
    .venv/bin/python src/radio.py catalogue --open-main   # adds Ceres limits and random positions
    .venv/bin/python src/radio.py measure [--open-main]   # image route; needs CASDA_USER, CASDA_PASSWORD in .env

measure route (plan 3.11): full image for the snapshot itself, 0.25 degree cutouts for reference
epochs; flux limit 5 x local rms minus Ceres' thermal model; EIRP = 4 pi d^2 S B.
catalogue route: a separate, weaker method on the anonymous single-observation component tables
(VAST DR1); its limit is the flux of 90% completeness, its outputs are named catalogue_*.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from astropy.time import Time

from frames import hash_mod
from pds import DATA, ROOT, R_KM

TAP = "https://casda.csiro.au/casda_vo_tools/tap/sync"
HORIZONS = "https://ssd.jpl.nasa.gov/api/horizons.api"
RESULTS = ROOT / "results"
SNAPSHOTS = RESULTS / "radio_snapshots.csv"
PLACEBOS = RESULTS / "radio_placebos.csv"
TARGETS = {"Ceres": "1;", "Saturn": "699", "Mars": "499", "Vesta": "4;", "Pallas": "2;", "Hygiea": "10;"}
POSITIVE = {"Saturn": 58232.0, "Mars": 3390.0}  # disk radius, km
POSITIVE_T_B = 200.0  # K, rough disk value used only to rank control snapshots by expected strength
SPAN = ("2019-01-01", "2026-12-25")
MATCH_DEG = 3.0
T_B = 180.0  # K, measured at 1 mm; an upper bound at decimetre wavelengths (docs/facts.md)
AU_M = 1.495978707e11
C = 299792458.0
K_B = 1.380649e-23
FIELD = re.compile(r"(RACS|VAST)_\d{4}[+-]\d{2}[A-Z]?")
COLLECTIONS = "('The Rapid ASKAP Continuum Survey','VAST')"
N_RANDOM = 200
TYPICAL_RMS_MJY = {887.5: 0.25, 943.5: 0.25, 1367.5: 0.2, 1655.5: 0.2}  # to rank planet snapshots before measuring
SEED = 20261226


def thermal_mjy(dist_au: float, freq_mhz: float, t_b: float = T_B) -> float:
    """Rayleigh-Jeans flux of a 470 km disk."""
    omega = np.pi * (R_KM * 1e3 / (dist_au * AU_M)) ** 2
    return float(2 * K_B * t_b * omega / (C / (freq_mhz * 1e6)) ** 2 / 1e-29)


def eirp_w(dist_au: float, s_mjy: float, band_hz: float) -> float:
    return float(4 * np.pi * (dist_au * AU_M) ** 2 * s_mjy * 1e-29 * band_hz)


# --- services ---------------------------------------------------------------------------------

def tap(query: str) -> pd.DataFrame:
    r = requests.post(TAP, data={"REQUEST": "doQuery", "LANG": "ADQL", "FORMAT": "csv", "QUERY": query},
                      timeout=600)
    r.raise_for_status()
    if r.text.lstrip().startswith("<?xml"):
        raise RuntimeError(r.text[:600])
    return pd.read_csv(io.StringIO(r.text))


def horizons(command: str, **time_args) -> pd.DataFrame:
    """Geocentric astrometric ra, dec (deg) and distance (AU) with Julian dates."""
    params = {"format": "text", "COMMAND": f"'{command}'", "CENTER": "'500@399'", "EPHEM_TYPE": "OBSERVER",
              "QUANTITIES": "'1,20'", "ANG_FORMAT": "DEG", "CSV_FORMAT": "YES", "CAL_FORMAT": "JD",
              **time_args}
    text = requests.get(HORIZONS, params=params, timeout=120).text
    if "$$SOE" not in text:
        raise RuntimeError(text[:800])
    rows = []
    for line in text.split("$$SOE")[1].split("$$EOE")[0].strip().splitlines():
        f = [x.strip() for x in line.split(",")]
        values = [x for x in f[1:] if re.fullmatch(r"-?\d+(\.\d+)?", x)]
        rows.append((float(f[0]), float(values[0]), float(values[1]), float(values[2])))
    return pd.DataFrame(rows, columns=["jd", "ra", "dec", "delta_au"])


def sep_deg(ra1, dec1, ra2, dec2):
    a, b, c, d = map(np.radians, (ra1, dec1, ra2, dec2))
    h = np.sin((d - b) / 2) ** 2 + np.cos(b) * np.cos(d) * np.sin((c - a) / 2) ** 2
    return np.degrees(2 * np.arcsin(np.sqrt(np.clip(h, 0, 1))))


# --- snapshot search --------------------------------------------------------------------------

def observations() -> pd.DataFrame:
    """One row per (sbid, field): image centre, beam, frequency, scan times, bandwidth."""
    images = tap(f"SELECT obs_id, obs_collection, filename, obs_publisher_did, access_url, s_ra, s_dec, "
                 f"s_resolution_max, em_min FROM ivoa.obscore WHERE obs_collection IN {COLLECTIONS} "
                 f"AND dataproduct_subtype = 'cont.restored.t0' AND filename LIKE 'image.i.%taylor.0.restored%'")
    images = images[~images.filename.str.contains("iqr|cres|weights")]
    vis = tap(f"SELECT obs_id, filename, t_min, t_max, em_min AS vis_em_min, em_max AS vis_em_max "
              f"FROM ivoa.obscore WHERE obs_collection IN {COLLECTIONS} "
              f"AND dataproduct_type = 'visibility' AND filename LIKE '%beam00%'")
    for df in (images, vis):
        df["sbid"] = df.obs_id.str.extract(r"(\d+)$").astype(int)
        df["field"] = df.filename.str.extract(f"({FIELD.pattern})")[0]
    vis = vis.groupby(["sbid", "field"], as_index=False).agg(
        t_min=("t_min", "min"), t_max=("t_max", "max"), vis_em_min=("vis_em_min", "min"),
        vis_em_max=("vis_em_max", "max"))
    images = images.drop_duplicates(["sbid", "field"])
    obs = images.merge(vis, on=["sbid", "field"], how="inner")
    obs["time_source"] = "visibility"
    # RACS-low1 blocks hold several fields; the first data release catalogue gives each field's start
    scans = pd.concat(tap(
        f"SELECT sbid, tile_id, MIN(obs_start_time) AS start FROM AS110.racs_dr1_sources_{part}_v2021_08_v02 "
        f"GROUP BY sbid, tile_id") for part in ("galacticcut", "galacticregion"))
    scans = scans.groupby(["sbid", "tile_id"], as_index=False).start.min()
    obs = obs.merge(scans, left_on=["sbid", "field"], right_on=["sbid", "tile_id"], how="left")
    hit = obs.start.notna()
    obs.loc[hit, "t_min"] = obs.start[hit]
    obs.loc[hit, "t_max"] = obs.start[hit] + 900 / 86400
    obs.loc[hit, "time_source"] = "dr1_catalogue_start+15min"
    obs["freq_mhz"] = np.round(C / obs.em_min / 1e6, 1)
    obs["bandwidth_mhz"] = np.round((C / obs.vis_em_min - C / obs.vis_em_max) / 1e6, 0)
    return obs.drop(columns=["tile_id", "start"])


def search() -> pd.DataFrame:
    obs = observations()
    print(len(obs), "observations with image and visibility metadata")
    mid_jd = (obs.t_min + obs.t_max).to_numpy() / 2 + 2400000.5
    out = []
    for target, command in TARGETS.items():
        eph = horizons(command, START_TIME=f"'{SPAN[0]}'", STOP_TIME="'2026-12-31'", STEP_SIZE="'6h'")
        ra = np.degrees(np.unwrap(np.radians(eph.ra)))
        near = sep_deg(np.interp(mid_jd, eph.jd, ra), np.interp(mid_jd, eph.jd, eph.dec),
                       obs.s_ra.to_numpy(), obs.s_dec.to_numpy()) <= MATCH_DEG + 0.1
        m = obs[near].sort_values("t_min").reset_index(drop=True)
        times = np.column_stack([m.t_min, (m.t_min + m.t_max) / 2, m.t_max]).ravel() + 2400000.5
        exact = pd.concat([horizons(command, TLIST="'" + " ".join(f"{t:.6f}" for t in times[i:i + 45]) + "'",
                                    TLIST_TYPE="JD")
                           for i in range(0, len(times), 45)], ignore_index=True)
        start, mid, end = (exact.iloc[k::3].reset_index(drop=True) for k in range(3))
        m = m.assign(target=target, ra=mid.ra, dec=mid.dec, delta_au=mid.delta_au,
                     ra_start=start.ra, dec_start=start.dec, ra_end=end.ra, dec_end=end.dec)
        m["sep_deg"] = sep_deg(m.ra, m.dec, m.s_ra, m.s_dec)
        m["motion_arcsec"] = 3600 * sep_deg(m.ra_start, m.dec_start, m.ra_end, m.dec_end)
        m = m[m.sep_deg <= MATCH_DEG]
        print(target, len(m), "snapshots")
        out.append(m)
    df = pd.concat(out, ignore_index=True)
    mjd_mid = (df.t_min + df.t_max) / 2
    df["minutes"] = np.round((df.t_max - df.t_min) * 1440, 1)
    df["mid_utc"] = Time(mjd_mid.to_numpy(), format="mjd").strftime("%Y-%m-%d %H:%M")
    df["survey"] = np.where(df.obs_collection == "VAST", "VAST", "RACS")
    cols = ["target", "survey", "sbid", "field", "freq_mhz", "bandwidth_mhz", "mid_utc", "t_min", "t_max",
            "minutes", "time_source", "ra", "dec", "ra_start", "dec_start", "ra_end", "dec_end", "delta_au",
            "sep_deg", "motion_arcsec", "s_ra", "s_dec", "s_resolution_max", "filename", "obs_publisher_did",
            "access_url"]
    df = df[cols].round({"ra": 6, "dec": 6, "ra_start": 6, "dec_start": 6, "ra_end": 6, "dec_end": 6,
                         "delta_au": 5, "sep_deg": 3, "motion_arcsec": 1, "t_min": 6, "t_max": 6})
    write_csv(df, SNAPSHOTS)
    write_csv(placebos(df), PLACEBOS)
    return df


def placebos(snaps: pd.DataFrame) -> pd.DataFrame:
    """20 asteroid snapshots by the hash rule: 4 Vesta, 2 Pallas, then 14 of the other Vesta, Pallas and Hygiea."""
    pool = snaps[snaps.target.isin(["Vesta", "Pallas", "Hygiea"])]
    pool = pool.loc[sorted(pool.index, key=lambda i: hash_mod(
        f"{pool.target[i]}:{pool.sbid[i]}:{pool.field[i]}", 10**12))]
    first = pd.concat([pool[pool.target == "Vesta"].head(4), pool[pool.target == "Pallas"].head(2)])
    chosen = pd.concat([first, pool.drop(first.index).head(14)])
    return chosen[["target", "sbid", "field", "mid_utc", "freq_mhz"]]


def write_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    df.to_csv(tmp, index=False)
    tmp.replace(path)


def track_sep_arcsec(ra, dec, row) -> np.ndarray:
    """Distance from points to the body's path during the observation (straight line)."""
    scale = np.cos(np.radians(row.dec))

    def xy(a, d):
        return ((np.asarray(a) - row.ra + 180) % 360 - 180) * scale * 3600, (np.asarray(d) - row.dec) * 3600

    x, y = xy(ra, dec)
    x0, y0 = xy(row.ra_start, row.dec_start)
    x1, y1 = xy(row.ra_end, row.dec_end)
    dx, dy = x1 - x0, y1 - y0
    length2 = dx * dx + dy * dy
    u = np.clip(((x - x0) * dx + (y - y0) * dy) / length2, 0, 1) if length2 > 0 else 0.0
    return np.hypot(x - x0 - u * dx, y - y0 - u * dy)


# --- catalogue route --------------------------------------------------------------------------
# A separate and weaker method than the plan's image limits: Selavy component tables of single
# observations (VAST DR1 only is anonymous). The RACS tables are mosaics of several dates, which
# dilute a moving source, so they are not used. Its limit is the flux, in units of the local rms,
# at which 90% of sources known from the field's other epochs are in that observation's table,
# at the body's distance from the field centre.

@lru_cache(maxsize=1)
def vast_tables() -> tuple[str, ...]:
    t = tap("SELECT table_name FROM TAP_SCHEMA.tables WHERE table_name LIKE 'AS207.vast_extragal_dr1%components%'")
    return tuple(t.table_name)


def field_tables(field: str) -> dict[int, str]:
    """{sbid: table} of every single-observation catalogue of one VAST field."""
    tag = field[5:9] + ("p" if field[9] == "+" else "m") + field[10:12]
    stem = f"AS207.vast_extragal_dr1_vast_{tag}_sb"
    return {int(t[len(stem):].split("_")[0]): t for t in vast_tables() if t.startswith(stem)}


@lru_cache(maxsize=None)
def components(table: str) -> pd.DataFrame:
    return tap("SELECT ra_deg_cont AS ra, dec_deg_cont AS dec, flux_peak AS peak, flux_int AS total, "
               f"rms_image AS noise FROM {table}")


def plane(ra, dec, ra0: float, dec0: float) -> np.ndarray:
    """Small-field coordinates in arcsec around (ra0, dec0)."""
    x = ((np.asarray(ra) - ra0 + 180) % 360 - 180) * np.cos(np.radians(dec0))
    return np.column_stack([x, np.asarray(dec) - dec0]) * 3600


def known_sources(refs: list[pd.DataFrame], ra0: float, dec0: float, match_arcsec: float = 5.0) -> pd.DataFrame:
    """Point sources seen in at least half of the reference epochs, isolated by 1 arcmin."""
    from scipy.spatial import cKDTree

    all_ = pd.concat([r.assign(epoch=i) for i, r in enumerate(refs)], ignore_index=True)
    all_ = all_.sort_values("peak", ascending=False).reset_index(drop=True)
    xy = plane(all_.ra, all_.dec, ra0, dec0)
    tree = cKDTree(xy)
    taken = np.zeros(len(all_), bool)
    rows = []
    for i in range(len(all_)):
        if taken[i]:
            continue
        group = [j for j in tree.query_ball_point(xy[i], match_arcsec) if not taken[j]]
        taken[group] = True
        g = all_.iloc[group]
        if g.epoch.nunique() >= max(2, (len(refs) + 1) // 2):
            rows.append((all_.ra[i], all_.dec[i], g.peak.median(), (g.total / g.peak).median()))
    src = pd.DataFrame(rows, columns=["ra", "dec", "peak", "extent"])
    if len(src) > 1:
        pos = plane(src.ra, src.dec, ra0, dec0)
        src = src[cKDTree(pos).query(pos, k=2)[0][:, 1] > 60]
    return src[src.extent < 1.3].reset_index(drop=True)


def completeness(row, tables: dict[int, str], beam_arcsec: float) -> dict:
    """Fraction of known sources in this observation's table against flux / local rms, in the ring
    0.35 degrees either side of the body's distance from the field centre."""
    from scipy.spatial import cKDTree

    mine = components(tables[row.sbid])
    src = known_sources([components(t) for s, t in tables.items() if s != row.sbid], row.s_ra, row.s_dec)
    src = src[np.abs(sep_deg(src.ra, src.dec, row.s_ra, row.s_dec) - row.sep_deg) <= 0.35]
    at = plane(src.ra, src.dec, row.s_ra, row.s_dec)
    tree = cKDTree(plane(mine.ra, mine.dec, row.s_ra, row.s_dec))
    around = tree.query_ball_point(at, 900)
    rms = np.array([np.median(mine.noise.to_numpy()[n]) if len(n) >= 5 else np.nan for n in around])
    found = tree.query(at)[0] <= beam_arcsec
    ratio = src.peak.to_numpy() / rms
    ok = np.isfinite(ratio)
    ratio, found = ratio[ok], found[ok]
    edges = [3, 4, 5, 6, 7, 8, 10, 14, 20, 40, np.inf]
    bins = [{"from": lo, "to": hi, "n": int(((ratio >= lo) & (ratio < hi)).sum()),
             "found": int(found[(ratio >= lo) & (ratio < hi)].sum())} for lo, hi in zip(edges, edges[1:])]
    # the limit is the lowest bin edge from which every bin with 10 or more sources reaches 90%
    s90 = None
    for b in reversed(bins):
        if b["n"] < 10:
            if s90 is None:
                continue
            break
        if b["found"] < 0.9 * b["n"]:
            break
        s90 = b["from"]
    return {"k90": s90, "reference_epochs": len(tables) - 1, "known_sources": int(len(ratio)), "bins": bins}


def catalogue_one(row) -> tuple[dict, pd.DataFrame | None]:
    out = {"target": row.target, "sbid": row.sbid, "field": row.field, "survey": row.survey,
           "freq_mhz": row.freq_mhz, "mid_utc": row.mid_utc, "sep_deg": row.sep_deg, "delta_au": row.delta_au,
           "catalogue_status": "used"}
    tables = field_tables(row.field) if row.survey == "VAST" else {}
    if row.sbid not in tables:
        return {**out, "catalogue_status": "no anonymous single-observation catalogue"}, None
    comps = components(tables[row.sbid])
    local = comps[sep_deg(comps.ra, comps.dec, row.ra, row.dec) < 0.25]
    if len(local) < 5:
        return {**out, "catalogue_status": "position not covered by the catalogue"}, None
    rms = float(local.noise.median())
    hits = comps[track_sep_arcsec(comps.ra, comps.dec, row) <= row.s_resolution_max]
    out.update(catalogue_rms_mjy=round(rms, 3), beam_arcsec=round(row.s_resolution_max, 1),
               catalogue_peak_mjy=None, catalogue_snr=None, offset_arcsec=None)
    if len(hits):
        best = hits.loc[hits.peak.idxmax()]
        out.update(catalogue_peak_mjy=round(float(best.peak), 3), catalogue_snr=round(float(best.peak / rms), 1),
                   offset_arcsec=round(float(track_sep_arcsec(best.ra, best.dec, row)), 1))
    return out, comps


def chance_rate(row, comps: pd.DataFrame, rms: float, rng) -> float:
    """Fraction of random places (same observation, nearby) with a >= 5 sigma component inside one beam."""
    r = 0.4 * np.sqrt(rng.uniform(size=N_RANDOM))
    phi = rng.uniform(0, 2 * np.pi, N_RANDOM)
    dec = row.dec + r * np.sin(phi)
    ra = row.ra + r * np.cos(phi) / np.cos(np.radians(row.dec))
    bright = comps[comps.peak >= 5 * rms]
    return float(np.mean([(sep_deg(bright.ra, bright.dec, a, d) * 3600 <= row.s_resolution_max).any()
                          for a, d in zip(ra, dec)]))


def limits(row, s_lim_mjy: float) -> tuple[float, float, float]:
    """(thermal flux, transmitter flux limit, EIRP limit) for a flux limit on the whole source."""
    thermal = thermal_mjy(row.delta_au, row.freq_mhz)
    s = max(s_lim_mjy - thermal, 0.0)
    return round(thermal, 3), round(s, 3), float(f"{eirp_w(row.delta_au, s, row.bandwidth_mhz * 1e6):.3g}")


def catalogue(open_main: bool) -> None:
    snaps = pd.read_csv(SNAPSHOTS)
    rng = np.random.default_rng(SEED)
    controls = pd.DataFrame([catalogue_one(row)[0] for row in snaps[snaps.target != "Ceres"].itertuples()])
    used = controls[controls.catalogue_status == "used"]
    print(used.to_string(index=False))
    print(controls.groupby(["target", "catalogue_status"]).size().to_string())
    # gate: every planet snapshot predicted at >= 10 sigma must be there at >= 10 sigma, and there are >= 3
    planets = used[used.target.isin(list(POSITIVE))]
    controls.loc[planets.index, "expected_snr"] = np.round(
        [thermal_mjy(r.delta_au, r.freq_mhz, POSITIVE_T_B) * (POSITIVE[r.target] / R_KM) ** 2 / r.catalogue_rms_mjy
         for r in planets.itertuples()], 1)
    bright = controls[controls.get("expected_snr", pd.Series(dtype=float)) >= 10]
    gate = bool(len(bright) >= 3 and (bright.catalogue_snr >= 10).all())
    print(f"catalogue gate: {int((bright.catalogue_snr >= 10).sum())} of {len(bright)} bright planet snapshots "
          f"at >= 10 sigma within one beam: {'pass' if gate else 'FAIL'}")
    write_csv(controls, RESULTS / "radio_controls_catalogue.csv")
    ceres, complete = [], {}
    for row in snaps[snaps.target == "Ceres"].itertuples():
        out, comps = catalogue_one(row)
        out.update(image_s_lim_mjy=None, image_eirp_lim_w=None)
        if comps is not None:
            c = completeness(row, field_tables(row.field), row.s_resolution_max)
            complete[str(row.sbid)] = c
            print(f"SB{row.sbid} completeness: k90 = {c['k90']}, {c['known_sources']} known sources, "
                  f"{c['reference_epochs']} reference epochs")
            for b in c["bins"]:
                print(f"  {b['from']:>4} to {b['to']:>4} x rms: {b['found']}/{b['n']}")
            if gate and c["k90"]:
                detected = out["catalogue_snr"] is not None and out["catalogue_snr"] >= 5
                s90 = c["k90"] * out["catalogue_rms_mjy"]
                thermal, s_tx, eirp = limits(row, s90)
                out.update(catalogue_detected=detected, catalogue_s90_mjy=round(s90, 3), thermal_mjy=thermal,
                           catalogue_s_tx_lim_mjy=s_tx, catalogue_eirp_lim_w=None if detected else eirp,
                           chance_rate=chance_rate(row, comps, out["catalogue_rms_mjy"], rng))
            else:
                out["catalogue_status"] = "no limit: gate or completeness not met"
        ceres.append(out)
    path = RESULTS / "radio_catalogue_completeness.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(complete, indent=1).replace("Infinity", "null") + "\n")
    tmp.replace(path)
    if not open_main:
        return
    ceres = pd.DataFrame(ceres)
    print(ceres.to_string(index=False))
    write_csv(ceres, RESULTS / "radio_ceres_catalogue.csv")


# --- image route ------------------------------------------------------------------------------

def measure_image(header, data: np.ndarray, row) -> dict:
    """Peak within one beam of the track and rms in a 2 to 6 arcmin annulus, from a FITS image in Jy/beam."""
    from astropy.wcs import WCS

    image = np.squeeze(data)
    wcs = WCS(header).celestial
    x, y = wcs.world_to_pixel_values(row.ra, row.dec)
    pix = abs(header["CDELT2"]) * 3600
    half = int(np.ceil((360 + row.motion_arcsec) / pix))
    x0, y0 = int(round(float(x))) - half, int(round(float(y))) - half
    xs, ys = np.meshgrid(np.arange(max(x0, 0), min(x0 + 2 * half + 1, image.shape[1])),
                         np.arange(max(y0, 0), min(y0 + 2 * half + 1, image.shape[0])))
    if not xs.size:
        return {"status": "position outside the image"}
    values = image[ys, xs]
    ra, dec = wcs.pixel_to_world_values(xs, ys)
    dist = track_sep_arcsec(ra, dec, row)
    good = np.isfinite(values)
    aperture = good & (dist <= header["BMAJ"] * 3600)
    ring = good & (dist >= 120) & (dist <= 360)
    if not aperture.any() or ring.sum() < 100:
        return {"status": "position outside the image"}
    r = values[ring]
    rms = 1.4826 * np.median(np.abs(r - np.median(r))) * 1e3
    peak = float(values[aperture].max()) * 1e3
    return {"status": "used", "peak_mjy": round(peak, 3), "rms_mjy": round(float(rms), 3),
            "snr": round(peak / float(rms), 1),
            "offset_arcsec": round(float(dist[aperture][values[aperture].argmax()]), 1)}


def casda_session():
    env = dict(os.environ)
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text().splitlines():
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip("\"'")
    if not (env.get("CASDA_USER") and env.get("CASDA_PASSWORD")):
        raise SystemExit("CASDA_USER and CASDA_PASSWORD are not set (.env); image route unavailable")
    from astroquery.casda import Casda

    casda = Casda()
    casda._auth = (env["CASDA_USER"], env["CASDA_PASSWORD"])  # login() would prompt for the password
    casda._authenticated = True
    return casda


def fetch_and_measure(casda, image, row, radius_deg=None) -> dict:
    """Stage one image (a cutout when radius_deg is given), measure at the row's position, delete it."""
    import astropy.units as u
    import diskguard
    from astropy.coordinates import SkyCoord
    from astropy.io import fits
    from astropy.table import Table

    table = Table({"access_url": [image.access_url], "obs_publisher_did": [image.obs_publisher_did]})
    if radius_deg:
        urls = casda.cutout(table, coordinates=SkyCoord(row.ra, row.dec, unit="deg"), radius=radius_deg * u.deg)
    else:
        urls = casda.stage_data(table)
    diskguard.ensure_room(2_000_000_000)
    folder = DATA / "radio"
    folder.mkdir(parents=True, exist_ok=True)
    files = casda.download_files([x for x in urls if not x.endswith(".checksum")], savedir=str(folder))
    out = {"status": "no file returned"}
    for f in files:
        with fits.open(f, memmap=True) as hdul:
            header = hdul[0].header
            out = measure_image(header, hdul[0].data, row)
            for axis in (3, 4):
                if str(header.get(f"CTYPE{axis}", "")).startswith("FREQ") and abs(header.get(f"CDELT{axis}", 0)) > 1e7:
                    out["header_band_mhz"] = abs(header[f"CDELT{axis}"]) / 1e6
            if not radius_deg and row.target == "Ceres" and out["status"] == "used":
                out["random_over_5sigma"] = random_positions(header, hdul[0].data, row)
        Path(f).unlink()
    return out


def random_positions(header, data, row) -> float:
    """Fraction of places at the body's distance from the field centre that reach 5 sigma."""
    rng = np.random.default_rng(SEED + int(row.sbid))
    pa = rng.uniform(0, 2 * np.pi, N_RANDOM)
    snr = []
    for p in pa:
        dec = row.s_dec + row.sep_deg * np.cos(p)
        ra = row.s_ra + row.sep_deg * np.sin(p) / np.cos(np.radians(dec))
        spot = row._replace(ra=ra, dec=dec, ra_start=ra, dec_start=dec, ra_end=ra, dec_end=dec, motion_arcsec=0.0)
        m = measure_image(header, data, spot)
        if m["status"] == "used":
            snr.append(m["snr"])
    return float(np.mean(np.array(snr) >= 5)) if snr else float("nan")


def sensitivity(casda, image, row) -> float:
    """sqrt(weight at the position / weight at the field centre), from cutouts of the weights image."""
    stem = re.escape(f"{row.field}")
    w = tap(f"SELECT filename, obs_publisher_did, access_url FROM ivoa.obscore WHERE obs_id = 'ASKAP-{row.sbid}' "
            f"AND dataproduct_subtype = 'cont.weight.t0' AND filename LIKE 'weights.i.%'")
    w = w[w.filename.str.contains(stem) & ~w.filename.str.contains("cres")]
    if not len(w):
        return float("nan")
    values = []
    for ra, dec in ((row.ra, row.dec), (row.s_ra, row.s_dec)):
        spot = row._replace(ra=ra, dec=dec)
        values.append(value_at(casda, next(w.itertuples()), spot))
    return float(np.sqrt(values[0] / values[1]))


def value_at(casda, image, row) -> float:
    """Median of a small cutout around the row's position."""
    import astropy.units as u
    from astropy.coordinates import SkyCoord
    from astropy.io import fits
    from astropy.table import Table

    table = Table({"access_url": [image.access_url], "obs_publisher_did": [image.obs_publisher_did]})
    urls = casda.cutout(table, coordinates=SkyCoord(row.ra, row.dec, unit="deg"), radius=1 * u.arcmin)
    folder = DATA / "radio"
    folder.mkdir(parents=True, exist_ok=True)
    out = float("nan")
    for f in casda.download_files([x for x in urls if not x.endswith(".checksum")], savedir=str(folder)):
        out = float(np.nanmedian(fits.getdata(f)))
        Path(f).unlink()
    return out


def expected_snr(row) -> float:
    """Predicted disk flux of a planet over the survey's typical rms."""
    flux = thermal_mjy(row.delta_au, row.freq_mhz, POSITIVE_T_B) * (POSITIVE[row.target] / R_KM) ** 2
    return flux / TYPICAL_RMS_MJY[row.freq_mhz]


def measure(open_main: bool) -> None:
    """Planet controls first (the two brightest usable snapshots of each), then the placebo list, then
    Ceres only if at least 3 of the 4 planet snapshots reach 10 sigma within one beam."""
    casda = casda_session()
    snaps = pd.read_csv(SNAPSHOTS)
    images = observations()
    done = RESULTS / "radio_images.csv"
    rows = pd.read_csv(done).to_dict("records") if done.exists() else []
    seen = {(r["target"], r["sbid"], r["field"]): r for r in rows}

    def one(row) -> dict:
        key = (row.target, row.sbid, row.field)
        if key in seen:
            return seen[key]
        out = {"target": row.target, "sbid": row.sbid, "field": row.field, "mid_utc": row.mid_utc,
               "freq_mhz": row.freq_mhz}
        out["sensitivity"] = sensitivity(casda, row, row)
        if out["sensitivity"] < 0.5:
            out["status"] = "sensitivity below half of the peak"
        else:
            out.update(fetch_and_measure(casda, row, row))
        if out["status"] == "used":
            if row.target == "Ceres":
                band = out.get("header_band_mhz", row.bandwidth_mhz)
                thermal, s_tx, eirp = limits(row._replace(bandwidth_mhz=band), 5 * out["rms_mjy"])
                out.update(image_s_lim_mjy=round(5 * out["rms_mjy"], 3), thermal_mjy=thermal,
                           image_s_tx_lim_mjy=s_tx, image_eirp_lim_w=eirp)
            # reference epochs: every other image whose centre is within reach of the same place
            refs = images[(sep_deg(images.s_ra, images.s_dec, row.ra, row.dec) <= 2.0) & (images.sbid != row.sbid)]
            spot = row._replace(ra_start=row.ra, dec_start=row.dec, ra_end=row.ra, dec_end=row.dec, motion_arcsec=0.0)
            ref_snr = [m["snr"] for m in (fetch_and_measure(casda, r, spot, 0.25) for r in refs.itertuples())
                       if m["status"] == "used"]
            out.update(reference_epochs=len(ref_snr), reference_max_snr=max(ref_snr, default=None))
        rows.append(out)
        seen[key] = out
        write_csv(pd.DataFrame(rows), done)
        print(out, flush=True)
        return out

    controls = []
    for planet in POSITIVE:
        ranked = sorted(snaps[snaps.target == planet].itertuples(), key=expected_snr, reverse=True)
        used = 0
        for row in ranked:
            out = one(row)
            if out["status"] == "used":
                controls.append(out)
                used += 1
            if used == 2:
                break
    hits = sum(c["snr"] >= 10 for c in controls)
    gate = hits >= 3
    print(f"image gate: {hits} of {len(controls)} planet snapshots at >= 10 sigma within one beam: "
          f"{'pass' if gate else 'FAIL'}", flush=True)
    for p in pd.read_csv(PLACEBOS).itertuples():
        match = snaps[(snaps.target == p.target) & (snaps.sbid == p.sbid) & (snaps.field == p.field)]
        one(next(match.itertuples()))
    if not open_main:
        return
    if not gate:
        print("image gate failed: no Ceres image limit is measured or written", file=sys.stderr)
        return
    for row in snaps[snaps.target == "Ceres"].itertuples():
        one(row)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["search", "catalogue", "measure"])
    ap.add_argument("--open-main", action="store_true")
    args = ap.parse_args()
    if args.mode == "search":
        search()
    elif args.mode == "catalogue":
        catalogue(args.open_main)
    else:
        measure(args.open_main)
    return 0


if __name__ == "__main__":
    sys.exit(main())
