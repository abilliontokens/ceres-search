"""Radio snapshots of Ceres and the control bodies in the RACS and VAST surveys (plan 3.11, 5G).

Usage (on the server, from the repo root):
    .venv/bin/python src/radio.py search               # ObsCore + JPL Horizons -> results/radio_snapshots.csv
    .venv/bin/python src/radio.py catalogue            # anonymous CASDA catalogue route, control bodies only
    .venv/bin/python src/radio.py catalogue --open-main   # adds Ceres limits and random positions
    .venv/bin/python src/radio.py measure [--open-main]   # image route; needs CASDA_USER, CASDA_PASSWORD in .env

catalogue route: anonymous CASDA TAP tables. VAST DR1 tables list single observations. The RACS
tables were built from mosaics of neighbouring tiles, so a moving body can be diluted by other
dates; a snapshot is used only where most nearby components come from the wanted observation.
measure route: full image for the snapshot itself, 0.25 degree cutouts for reference epochs.
Flux limit is 5 x local rms minus Ceres' thermal model; EIRP = 4 pi d^2 S B.
"""
from __future__ import annotations

import argparse
import io
import os
import re
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from astropy.time import Time

from pds import DATA, ROOT, R_KM

TAP = "https://casda.csiro.au/casda_vo_tools/tap/sync"
HORIZONS = "https://ssd.jpl.nasa.gov/api/horizons.api"
RESULTS = ROOT / "results"
SNAPSHOTS = RESULTS / "radio_snapshots.csv"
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
    return df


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

@lru_cache(maxsize=1)
def vast_tables() -> set[str]:
    t = tap("SELECT table_name FROM TAP_SCHEMA.tables WHERE table_name LIKE 'AS207.vast_extragal_dr1%components%'")
    return set(t.table_name)


def source_of(row, snaps_images: pd.DataFrame):
    """(tables, columns, own-observation test) for one snapshot, or a reason why there is none."""
    year = Time((row.t_min + row.t_max) / 2, format="mjd").jyear
    if row.survey == "VAST":
        tag = row.field[5:9] + ("p" if row.field[9] == "+" else "m") + row.field[10:12]
        name = f"AS207.vast_extragal_dr1_vast_{tag}_sb{row.sbid}_components_v01"
        if name not in vast_tables():
            return "no VAST DR1 table for this observation"
        return [name], ("ra_deg_cont", "dec_deg_cont", "flux_peak", "rms_image"), "", None
    basic = ("ra", "dec", "peak_flux", "noise")
    if abs(row.freq_mhz - 887.5) < 5 and year < 2021.5:
        tables = [f"AS110.racs_dr1_sources_{p}_v2021_08_v02" for p in ("galacticcut", "galacticregion")]
        return tables, basic, ", sbid, tile_id AS field", lambda t: (t.sbid == row.sbid) & (t.field == row.field)
    if abs(row.freq_mhz - 1367.5) < 5:
        return ["AS110.racs_mid_components_v01"], basic, ", sbid", lambda t: t.sbid == row.sbid
    # the low2 and high catalogues name only the field: usable when the field was observed once
    if abs(row.freq_mhz - 887.5) < 5 and 2021.5 <= year < 2022.8:
        table, window = "AS110.racs_low2_v02", (59400, 59900)
    elif abs(row.freq_mhz - 1655.5) < 5:
        table, window = "AS110.racs_high_components_v01", (59400, 59900)
    else:
        return "no public catalogue for this survey epoch"
    same = snaps_images[(snaps_images.field == row.field) & (snaps_images.freq_mhz == row.freq_mhz)
                        & snaps_images.t_min.between(*window)]
    if same.sbid.nunique() != 1:
        return f"catalogue does not say which of {same.sbid.nunique()} observations of the field it used"
    return [table], basic, ", field_id AS field", lambda t: t.field == row.field


def cone(tables, cols, extra, ra: float, dec: float, radius_deg: float) -> pd.DataFrame:
    ra_c, dec_c, peak, noise = cols
    half = radius_deg / np.cos(np.radians(dec))
    lo, hi = (ra - half) % 360, (ra + half) % 360
    in_ra = f"{ra_c} BETWEEN {lo} AND {hi}" if lo < hi else f"({ra_c} > {lo} OR {ra_c} < {hi})"
    parts = [tap(f"SELECT {ra_c} AS ra, {dec_c} AS dec, {peak} AS peak, {noise} AS noise{extra} FROM {t} "
                 f"WHERE {dec_c} BETWEEN {dec - radius_deg} AND {dec + radius_deg} AND {in_ra}")
             for t in tables]
    # empty replies carry text columns, so set the numeric types after joining
    return pd.concat(parts, ignore_index=True).astype({"ra": float, "dec": float, "peak": float, "noise": float})


def catalogue_one(row, images: pd.DataFrame) -> tuple[dict, pd.DataFrame | None]:
    out = {"target": row.target, "sbid": row.sbid, "field": row.field, "survey": row.survey,
           "freq_mhz": row.freq_mhz, "mid_utc": row.mid_utc, "sep_deg": row.sep_deg, "delta_au": row.delta_au,
           "status": "used"}
    src = source_of(row, images)
    if isinstance(src, str):
        return {**out, "status": src}, None
    tables, cols, extra, own = src
    comps = cone(tables, cols, extra, row.ra, row.dec, 0.5)
    if not len(comps):
        return {**out, "status": "position not covered by the catalogue"}, None
    mine = own(comps) if own else pd.Series(True, index=comps.index)
    dist = sep_deg(comps.ra, comps.dec, row.ra, row.dec)
    near = dist < 0.25
    fraction = float(mine[near].mean()) if near.any() else 0.0
    out["own_fraction"] = round(fraction, 2)
    local = comps[mine & (dist < 0.5)]
    if fraction < 0.5 or len(local) < 5:
        return {**out, "status": "catalogue positions there come from another observation"}, None
    rms = float(local.noise.median())
    hits = comps[track_sep_arcsec(comps.ra, comps.dec, row) <= row.s_resolution_max]
    out.update(rms_mjy=round(rms, 3), beam_arcsec=round(row.s_resolution_max, 1),
               motion_arcsec=row.motion_arcsec,
               peak_mjy=None, snr=None, offset_arcsec=None)
    if len(hits):
        best = hits.loc[hits.peak.idxmax()]
        out.update(peak_mjy=round(float(best.peak), 3), snr=round(float(best.peak / rms), 1),
                   offset_arcsec=round(float(track_sep_arcsec(best.ra, best.dec, row)), 1))
    return out, comps[mine]


def chance_rate(row, comps: pd.DataFrame, rms: float, rng) -> float:
    """Fraction of random places (same field, nearby) with a >= 5 sigma component inside one beam."""
    r = 0.4 * np.sqrt(rng.uniform(size=N_RANDOM))
    phi = rng.uniform(0, 2 * np.pi, N_RANDOM)
    dec = row.dec + r * np.sin(phi)
    ra = row.ra + r * np.cos(phi) / np.cos(np.radians(row.dec))
    bright = comps[comps.peak >= 5 * rms]
    return float(np.mean([(sep_deg(bright.ra, bright.dec, a, d) * 3600 <= row.s_resolution_max).any()
                          for a, d in zip(ra, dec)]))


def limits(row, rms_mjy: float) -> dict:
    band = row.bandwidth_mhz * 1e6
    thermal = thermal_mjy(row.delta_au, row.freq_mhz)
    s = max(5 * rms_mjy - thermal, 0.0)
    return {"s_lim_mjy": round(5 * rms_mjy, 3), "thermal_mjy": round(thermal, 3),
            "eirp_lim_w": float(f"{eirp_w(row.delta_au, s, band):.3g}")}


def catalogue(open_main: bool) -> None:
    snaps = pd.read_csv(SNAPSHOTS)
    images = observations()
    rng = np.random.default_rng(SEED)
    controls = []
    for row in snaps[snaps.target != "Ceres"].itertuples():
        controls.append(catalogue_one(row, images)[0])
    controls = pd.DataFrame(controls)
    used = controls[controls.status == "used"]
    print(used.to_string(index=False))
    print(controls.groupby(["target", "status"]).size().to_string())
    # positive controls: the two usable snapshots of each body with the largest predicted disk flux over rms
    planets = used[used.target.isin(list(POSITIVE))]
    expected = [thermal_mjy(r.delta_au, r.freq_mhz, POSITIVE_T_B) * (POSITIVE[r.target] / R_KM) ** 2 / r.rms_mjy
                for r in planets.itertuples()]
    controls.loc[planets.index, "expected_snr"] = np.round(expected, 1)
    chosen = controls.loc[planets.index].sort_values("expected_snr", ascending=False).groupby("target").head(2)
    controls["positive_control"] = controls.index.isin(chosen.index)
    print(f"positive controls at >= 10 sigma within one beam: {int((chosen.snr >= 10).sum())} of {len(chosen)}")
    write_csv(controls, RESULTS / "radio_controls_catalogue.csv")
    if not open_main:
        return
    ceres = []
    for row in snaps[snaps.target == "Ceres"].itertuples():
        out, comps = catalogue_one(row, images)
        if comps is not None:
            out.update(limits(row, out["rms_mjy"]))
            out["detected_5sigma"] = bool(out["snr"] is not None and out["snr"] >= 5)
            out["chance_rate"] = chance_rate(row, comps, out["rms_mjy"], rng)
        ceres.append(out)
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


def measure(open_main: bool) -> None:
    casda = casda_session()
    snaps = pd.read_csv(SNAPSHOTS)
    images = observations()
    if not open_main:
        snaps = snaps[snaps.target != "Ceres"]
    rows = []
    done = RESULTS / "radio_images.csv"
    if done.exists():
        rows = pd.read_csv(done).to_dict("records")
    seen = {(r["target"], r["sbid"], r["field"]) for r in rows}
    for row in snaps.itertuples():
        if (row.target, row.sbid, row.field) in seen:
            continue
        out = {"target": row.target, "sbid": row.sbid, "field": row.field, "mid_utc": row.mid_utc,
               "freq_mhz": row.freq_mhz}
        out["sensitivity"] = sensitivity(casda, row, row)
        if out["sensitivity"] < 0.5:
            out["status"] = "sensitivity below half of the peak"
        else:
            out.update(fetch_and_measure(casda, row, row))
        if out["status"] == "used":
            band = out.get("header_band_mhz", row.bandwidth_mhz)
            if row.target == "Ceres":
                out.update(limits(row._replace(bandwidth_mhz=band), out["rms_mjy"]))
            # reference epochs: every other image whose centre is within reach of the same place
            refs = images[(sep_deg(images.s_ra, images.s_dec, row.ra, row.dec) <= 2.0) & (images.sbid != row.sbid)]
            spot = row._replace(ra_start=row.ra, dec_start=row.dec, ra_end=row.ra, dec_end=row.dec, motion_arcsec=0.0)
            ref_snr = [m["snr"] for m in (fetch_and_measure(casda, r, spot, 0.25) for r in refs.itertuples())
                       if m["status"] == "used"]
            out.update(reference_epochs=len(ref_snr), reference_max_snr=max(ref_snr, default=None))
        rows.append(out)
        write_csv(pd.DataFrame(rows), done)
        print(out, flush=True)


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
