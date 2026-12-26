"""Anonymous single-epoch radio routes for Ceres and the control bodies (docs/radio_access.md).

Usage (on the server, from the repo root):
    .venv/bin/python src/radio_public.py vlass-search             # CADC ObsCore + Horizons -> results/radio_vlass_snapshots.csv
    .venv/bin/python src/radio_public.py vlass-measure            # SODA cutouts, control bodies only
    .venv/bin/python src/radio_public.py vlass-measure --open-main   # adds Ceres (after the freeze only)
    .venv/bin/python src/radio_public.py racsmid --table FILE [--open-main]
                                    # RACS-mid1 time-domain components (CSIRO DAP collection 60982)

vlass routes: VLASS Quick Look images at CADC (anonymous TAP, anonymous SODA cutouts). Each image
is one 1 x 1 degree subtile observed in one session of about 36 minutes; its CAOM time bounds give
the window. Snapshots are found with geocentric JPL Horizons positions; cutouts are measured at the
VLA topocentric track (parallax is up to 15 arcsec for Mars, several VLASS beams). Measurement rules
are plan 3.11 (radio.measure_image): peak within one beam of the track over the window, rms in a 2
to 6 arcmin annulus, reference epochs measured at the fixed position, drop below half sensitivity.
racsmid: a catalogue route (weaker; no image): per-epoch PyBDSF components of RACS-mid1, so only
the planet and placebo checks and, after the freeze, a catalogue limit for Ceres snapshot 2.

BLINDNESS: without --open-main nothing is read within 0.5 degree of Ceres' position.
"""
from __future__ import annotations

import argparse
import io
import sys
import time

import numpy as np
import pandas as pd
import requests
from astropy.time import Time

from radio import (RESULTS, SEED, SNAPSHOTS, TARGETS, eirp_w, horizons, measure_image, sep_deg,
                   thermal_mjy, track_sep_arcsec, write_csv)
from pds import R_KM

CADC_TAP = "https://ws.cadc-ccda.hia-iha.nrc-cnrc.gc.ca/argus/sync"
RAVEN = "https://cadc-west-01.canfar.net/raven/files/"
VLASS_SNAPSHOTS = RESULTS / "radio_vlass_snapshots.csv"
VLASS_MEASURED = RESULTS / "radio_vlass_measured.csv"
BODIES = {**TARGETS, "Uranus": "799", "Neptune": "899"}
RADIUS_KM = {"Ceres": R_KM, "Saturn": 58232.0, "Mars": 3390.0, "Uranus": 25559.0, "Neptune": 24764.0,
             "Vesta": 262.7, "Pallas": 256.0, "Hygiea": 216.5}
PLANETS = ("Saturn", "Mars", "Uranus", "Neptune")
SPAN = ("2017-09-01", "2026-01-01")
VLASS_MHZ = 3000.0
CUT_DEG = 0.11  # cutout radius: the 6 arcmin outer edge of the rms annulus plus margin
VLA = "'-5@399'"
# Quick Look peak brightness reads about 15% low: Lacy et al. (2019; 50+ VLA calibrators, epoch 1), as quoted
# in Gordon et al. (2021, arXiv:2102.11753, sec. 3.2). Flux limits are divided by it.
QL_PEAK_SCALE = 0.85
N_RANDOM = 200


def cadc_tap(query: str) -> pd.DataFrame:
    r = requests.post(CADC_TAP, data={"LANG": "ADQL", "FORMAT": "csv", "QUERY": query}, timeout=600)
    if r.status_code != 200:
        raise RuntimeError(f"CADC TAP {r.status_code}: {r.text[:600]}")
    return pd.read_csv(io.StringIO(r.text))


def exact(command: str, jd: np.ndarray, center: str | None = None) -> pd.DataFrame:
    """Horizons positions at the given Julian dates, row for row (geocentric unless center is given).
    Horizons returns a TLIST in time order, so the times are queried sorted and mapped back."""
    extra = {"CENTER": center} if center else {}
    jd = np.round(np.asarray(jd, float), 6)
    u = np.unique(jd)
    res = pd.concat([horizons(command, TLIST="'" + " ".join(f"{t:.6f}" for t in u[i:i + 45]) + "'",
                              TLIST_TYPE="JD", **extra) for i in range(0, len(u), 45)], ignore_index=True)
    res = res.sort_values("jd").reset_index(drop=True)
    if len(res) != len(u) or np.abs(res.jd.to_numpy() - u).max() > 1e-5:
        raise RuntimeError(f"Horizons returned {len(res)} rows for {len(u)} times")
    return res.iloc[np.searchsorted(u, jd)].reset_index(drop=True)


# --- VLASS snapshot search --------------------------------------------------------------------

def vlass_images() -> pd.DataFrame:
    ql = cadc_tap("SELECT obs_id, obs_publisher_did, s_ra, s_dec, t_min, t_max, s_resolution, s_region "
                  "FROM ivoa.ObsCore WHERE obs_collection = 'VLASS' AND calib_level = 2")
    ql["epoch"] = ql.obs_id.str.extract(r"^VLASS(\d\.\d)")[0]
    ql["tile"] = ql.obs_id.str.extract(r"\.(T\d+t\d+)\.")[0]
    return ql.dropna(subset=["s_region"]).reset_index(drop=True)


def edge_arcmin(region: str, ra0: float, dec0: float, ra: float, dec: float) -> float:
    """Signed distance from a point to the edge of an ICRS polygon (positive inside), arcmin."""
    from matplotlib.path import Path as MPath

    v = np.array(region.split()[2:], float).reshape(-1, 2)
    scale = np.cos(np.radians(dec0))
    xy = np.column_stack([((v[:, 0] - ra0 + 180) % 360 - 180) * scale, v[:, 1] - dec0]) * 60
    p = np.array([((ra - ra0 + 180) % 360 - 180) * scale, dec - dec0]) * 60
    a, b = xy, np.roll(xy, -1, axis=0)
    ab = b - a
    u = np.clip(((p - a) * ab).sum(1) / (ab * ab).sum(1), 0, 1)
    d = np.hypot(*(a + u[:, None] * ab - p).T).min()
    return float(d if MPath(xy).contains_point(p) else -d)


def header_times(ql: pd.DataFrame, ephs: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Windows for images CADC gives no time bounds (most are epoch 4.1), from the image header's DATE-OBS
    and DATE-END (else the epoch's 95th-percentile length). Only images a body passes within 1 degree of
    during the epoch (plus 30 days) are opened, and only their header is read, from a cutout at the image centre."""
    timed = ql[ql.t_min.notna()]
    length = (timed.t_max - timed.t_min).groupby(timed.epoch).quantile(0.95)
    span = timed.groupby("epoch").agg(lo=("t_min", "min"), hi=("t_max", "max"))
    untimed = ql[ql.t_min.isna() & ql.epoch.isin(span.index)]
    pick = []
    for e, g in untimed.groupby("epoch"):
        for eph in ephs.values():
            mjd = eph.jd.to_numpy() - 2400000.5
            w = eph[(mjd >= span.lo[e] - 30) & (mjd <= span.hi[e] + 30)]
            s = sep_deg(g.s_ra.to_numpy()[:, None], g.s_dec.to_numpy()[:, None], w.ra.to_numpy()[None], w.dec.to_numpy()[None])
            pick += list(g.index[s.min(axis=1) <= 1.0])
    pick = sorted(set(pick))
    uris = artifacts(list(ql.loc[pick, "obs_publisher_did"]))
    for i in pick:
        uri = uris.get((ql.at[i, "obs_publisher_did"], "science"))
        image = cutout(uri, ql.at[i, "s_ra"], ql.at[i, "s_dec"], 0.002) if uri else None
        if image and image[0].get("DATE-OBS"):
            ql.at[i, "t_min"] = Time(image[0]["DATE-OBS"], format="isot", scale="utc").mjd
            if image[0].get("DATE-END"):
                ql.at[i, "t_max"] = Time(image[0]["DATE-END"], format="isot", scale="utc").mjd
                ql.at[i, "time_source"] = "header DATE-OBS to DATE-END"
            else:
                ql.at[i, "t_max"] = ql.at[i, "t_min"] + length[ql.at[i, "epoch"]]
                ql.at[i, "time_source"] = "header DATE-OBS + epoch 95th-percentile length"
    print(f"{len(untimed)} images without CADC time bounds; {len(pick)} near a body; "
          f"{int(ql.time_source.str.startswith('header').sum())} timed from their headers")
    return ql


def vlass_search() -> pd.DataFrame:
    ql = vlass_images()
    print(len(ql), "VLASS Quick Look images,", ql.epoch.nunique(), "epochs")
    ephs = {body: horizons(command, START_TIME=f"'{SPAN[0]}'", STOP_TIME=f"'{SPAN[1]}'", STEP_SIZE="'6h'")
            for body, command in BODIES.items()}
    ql["time_source"] = np.where(ql.t_min.notna(), "CADC time bounds", "none")
    ql = header_times(ql, ephs)
    ql = ql[ql.t_min.notna()].reset_index(drop=True)
    mid_jd = (ql.t_min + ql.t_max).to_numpy() / 2 + 2400000.5
    out = []
    for body, command in BODIES.items():
        eph = ephs[body]
        ra = np.degrees(np.unwrap(np.radians(eph.ra)))
        near = sep_deg(np.interp(mid_jd, eph.jd, ra) % 360, np.interp(mid_jd, eph.jd, eph.dec),
                       ql.s_ra.to_numpy(), ql.s_dec.to_numpy()) <= 1.0
        m = ql[near].sort_values("t_min").reset_index(drop=True)
        if not len(m):
            continue
        times = np.column_stack([m.t_min, (m.t_min + m.t_max) / 2, m.t_max]).ravel() + 2400000.5
        geo, topo = exact(command, times), exact(command, times, VLA)
        g = [geo.iloc[k::3].reset_index(drop=True) for k in range(3)]
        t = [topo.iloc[k::3].reset_index(drop=True) for k in range(3)]
        m = m.assign(target=body, ra=g[1].ra, dec=g[1].dec, delta_au=g[1].delta_au,
                     ra_start=t[0].ra, dec_start=t[0].dec, ra_end=t[2].ra, dec_end=t[2].dec,
                     tra=t[1].ra, tdec=t[1].dec)
        m["edge_arcmin"] = [edge_arcmin(r.s_region, r.s_ra, r.s_dec, r.ra, r.dec) for r in m.itertuples()]
        m = m[m.edge_arcmin > 0].copy()
        m["sep_deg"] = sep_deg(m.ra, m.dec, m.s_ra, m.s_dec)
        m["motion_arcsec"] = 3600 * sep_deg(m.ra_start, m.dec_start, m.ra_end, m.dec_end)
        m["parallax_arcsec"] = 3600 * sep_deg(m.ra, m.dec, m.tra, m.tdec)
        # neighbouring subtiles overlap and share the same visibilities: keep the one where the
        # body is farthest from the edge among images of one epoch with overlapping windows
        m = m.sort_values("t_min")
        group = (m.t_min > m.t_max.shift().cummax()) | (m.epoch != m.epoch.shift())
        m["group"] = group.cumsum()
        m["independent"] = m.edge_arcmin == m.groupby("group").edge_arcmin.transform("max")
        print(body, len(m), "images,", int(m.independent.sum()), "independent snapshots")
        out.append(m)
    df = pd.concat(out, ignore_index=True)
    df["mid_utc"] = Time(((df.t_min + df.t_max) / 2).to_numpy(), format="mjd").strftime("%Y-%m-%d %H:%M")
    df["minutes"] = np.round((df.t_max - df.t_min) * 1440, 1)
    df["thermal_mjy"] = [round(thermal_mjy(r.delta_au, VLASS_MHZ) * (RADIUS_KM[r.target] / R_KM) ** 2, 3)
                         for r in df.itertuples()]
    cols = ["target", "epoch", "obs_id", "mid_utc", "t_min", "t_max", "minutes", "time_source", "delta_au", "ra", "dec",
            "tra", "tdec", "ra_start", "dec_start", "ra_end", "dec_end", "motion_arcsec", "parallax_arcsec",
            "sep_deg", "edge_arcmin", "independent", "thermal_mjy", "s_ra", "s_dec", "s_resolution",
            "obs_publisher_did", "s_region"]
    df = df[cols].round({"ra": 6, "dec": 6, "tra": 6, "tdec": 6, "ra_start": 6, "dec_start": 6, "ra_end": 6,
                         "dec_end": 6, "delta_au": 5, "sep_deg": 3, "edge_arcmin": 2, "motion_arcsec": 1,
                         "parallax_arcsec": 2, "t_min": 6, "t_max": 6})
    write_csv(df, VLASS_SNAPSHOTS)
    return df


# --- VLASS cutouts ----------------------------------------------------------------------------

def artifacts(dids: list[str]) -> dict[tuple[str, str], str]:
    """{(publisher did, 'science' or 'noise'): artifact uri}."""
    out = {}
    for i in range(0, len(dids), 40):
        ids = ",".join(f"'{d}'" for d in dids[i:i + 40])
        a = cadc_tap("SELECT p.publisherID, a.uri, a.productType FROM caom2.Plane p JOIN caom2.Artifact a "
                     f"ON a.planeID = p.planeID WHERE p.publisherID IN ({ids}) "
                     "AND a.productType IN ('science', 'noise') AND a.uri LIKE '%.fits'")
        out.update({(r.publisherID, r.productType): r.uri for r in a.itertuples()})
    return out


def cutout(uri: str, ra: float, dec: float, radius_deg: float):
    """(header, data) of a SODA cutout, fetched into memory; None if the service returns no image."""
    from astropy.io import fits

    for attempt in range(3):
        try:
            r = requests.get(RAVEN + uri, params={"CIRCLE": f"{ra} {dec} {radius_deg}"}, timeout=300)
        except requests.RequestException:
            time.sleep(10 * (attempt + 1))
            continue
        if r.status_code == 200 and r.content[:6] == b"SIMPLE":
            with fits.open(io.BytesIO(r.content)) as hdul:
                return hdul[0].header, np.asarray(hdul[0].data, dtype=np.float32)
        if r.status_code in (400, 404):
            return None
        time.sleep(10 * (attempt + 1))
    return None


def median_near(header, data, ra: float, dec: float, radius_arcsec: float = 30.0) -> float:
    from astropy.wcs import WCS

    image = np.squeeze(data)
    x, y = WCS(header).celestial.world_to_pixel_values(ra, dec)
    r = radius_arcsec / (abs(header["CDELT2"]) * 3600)
    yy, xx = np.indices(image.shape)
    v = image[np.hypot(xx - x, yy - y) <= r]
    v = v[np.isfinite(v)]
    return float(np.median(v)) if v.size else float("nan")


def chance_rate(header, data, row, rms_mjy: float, rng) -> float:
    """Fraction of 200 copies of the track, shifted 1.5 to 5 arcmin, whose peak reaches 5 times rms."""
    from astropy.wcs import WCS

    image = np.squeeze(data)
    wcs = WCS(header).celestial
    pix = abs(header["CDELT2"]) * 3600
    beam = header["BMAJ"] * 3600
    hits = []
    for _ in range(N_RANDOM):
        r, phi = rng.uniform(90, 300), rng.uniform(0, 2 * np.pi)
        dx, dy = r * np.cos(phi) / 3600, r * np.sin(phi) / 3600
        scale = np.cos(np.radians(row.dec))
        spot = row._replace(ra=row.ra + dx / scale, dec=row.dec + dy, ra_start=row.ra_start + dx / scale,
                            dec_start=row.dec_start + dy, ra_end=row.ra_end + dx / scale, dec_end=row.dec_end + dy)
        x, y = wcs.world_to_pixel_values(spot.ra, spot.dec)
        half = int(np.ceil((beam + spot.motion_arcsec) / pix)) + 1
        x0, y0 = int(round(float(x))) - half, int(round(float(y))) - half
        if x0 < 0 or y0 < 0 or x0 + 2 * half >= image.shape[1] or y0 + 2 * half >= image.shape[0]:
            continue
        ys, xs = np.mgrid[y0:y0 + 2 * half + 1, x0:x0 + 2 * half + 1]
        a, d = wcs.pixel_to_world_values(xs, ys)
        v = image[ys, xs][track_sep_arcsec(a, d, spot) <= beam]
        v = v[np.isfinite(v)]
        if v.size:
            hits.append(v.max() * 1e3 >= 5 * rms_mjy)
    return round(float(np.mean(hits)), 3) if hits else float("nan")


def expected_peak_mjy(row, beam_arcsec: float, t_b: float = 200.0) -> float:
    """Thermal disk flux at t_b, reduced for a disk larger than the beam (Gaussian approximation)."""
    s = thermal_mjy(row.delta_au, VLASS_MHZ, t_b) * (RADIUS_KM[row.target] / R_KM) ** 2
    diameter = 2 * RADIUS_KM[row.target] / (row.delta_au * 1.495978707e8) * 206265
    return s * beam_arcsec ** 2 / (beam_arcsec ** 2 + diameter ** 2)


def vlass_measure(open_main: bool) -> None:
    snaps = pd.read_csv(VLASS_SNAPSHOTS, dtype={"epoch": str})
    snaps = snaps[snaps.independent]
    if not open_main:
        snaps = snaps[snaps.target != "Ceres"]
    ql = vlass_images()
    rows = pd.read_csv(VLASS_MEASURED).to_dict("records") if VLASS_MEASURED.exists() else []
    seen = {(r["target"], r["obs_id"]) for r in rows}
    todo = snaps[[(r.target, r.obs_id) not in seen for r in snaps.itertuples()]]
    refs = {}
    tile = lambda obs_id: obs_id.split(".")[2]
    for r in todo.itertuples():
        # other images of the position, except those sharing the snapshot's data (same epoch and tile,
        # or an overlapping time window); one per epoch and tile
        hit = ql[(sep_deg(ql.s_ra, ql.s_dec, r.tra, r.tdec) <= 1.0) & ~((ql.epoch == r.epoch) & (ql.tile == tile(r.obs_id)))
                 & ~((ql.t_min <= r.t_max) & (ql.t_max >= r.t_min))]
        hit = hit[[edge_arcmin(h.s_region, h.s_ra, h.s_dec, r.tra, r.tdec) > 0 for h in hit.itertuples()]]
        refs[r.obs_id, r.target] = hit.sort_values("t_min").drop_duplicates(["epoch", "tile"])
    uris = artifacts(sorted(set(todo.obs_publisher_did) | {d for h in refs.values() for d in h.obs_publisher_did}))
    rng = np.random.default_rng(SEED)
    for r in todo.itertuples():
        out = {"target": r.target, "obs_id": r.obs_id, "epoch": r.epoch, "mid_utc": r.mid_utc,
               "delta_au": r.delta_au, "sep_deg": r.sep_deg, "edge_arcmin": r.edge_arcmin}
        spot = r._replace(ra=r.tra, dec=r.tdec)  # VLA topocentric track
        science, noise = uris.get((r.obs_publisher_did, "science")), uris.get((r.obs_publisher_did, "noise"))
        if not science:
            out["status"] = "no science artifact"
        else:
            # sensitivity: noise map at the image centre over noise map at the position
            centre = cutout(noise, r.s_ra, r.s_dec, 0.01) if noise else None
            here = cutout(noise, r.tra, r.tdec, 0.01) if noise else None
            sens = (median_near(*centre, r.s_ra, r.s_dec) / median_near(*here, r.tra, r.tdec)
                    if centre and here else float("nan"))
            out["sensitivity"] = round(sens, 3)
            image = cutout(science, r.tra, r.tdec, CUT_DEG + r.motion_arcsec / 3600)
            if sens < 0.5:
                out["status"] = "sensitivity below half"
            elif image is None:
                out["status"] = "cutout failed"
            else:
                header, data = image
                out.update(measure_image(header, data, spot))
                out["beam_arcsec"] = round(header["BMAJ"] * 3600, 2)
                out["band_mhz"] = round(abs(header.get("CDELT3", 2.0e9)) / 1e6)
                if out["status"] == "used":
                    out["chance_5sigma"] = chance_rate(header, data, spot, out["rms_mjy"], rng)
                    out["expected_peak_mjy"] = round(expected_peak_mjy(r, out["beam_arcsec"]), 3)
                    out["expected_snr"] = round(out["expected_peak_mjy"] / out["rms_mjy"], 1)
                    if r.target == "Ceres":
                        out.update(vlass_limit(r.delta_au, out["rms_mjy"], out["band_mhz"]))
            if out.get("status") == "used":
                fixed = spot._replace(ra_start=r.tra, dec_start=r.tdec, ra_end=r.tra, dec_end=r.tdec, motion_arcsec=0.0)
                snr = []
                for h in refs[r.obs_id, r.target].itertuples():
                    uri = uris.get((h.obs_publisher_did, "science"))
                    im = cutout(uri, r.tra, r.tdec, CUT_DEG) if uri else None
                    m = measure_image(*im, fixed) if im else {"status": "cutout failed"}
                    if m["status"] == "used":
                        snr.append((h.epoch, m["snr"]))
                out.update(reference_epochs=len(snr), reference_max_snr=max((s for _, s in snr), default=None),
                           reference_snr=";".join(f"{e}:{s}" for e, s in snr))
        rows.append(out)
        write_csv(pd.DataFrame(rows), VLASS_MEASURED)
        print(out, flush=True)
    m = pd.DataFrame(rows)
    if not gate_report(m) and "eirp_lim_w" in m:
        # Ceres limits only stand when the planets were found (plan 3.11 gate)
        m.loc[m.target == "Ceres", ["s_tx_lim_mjy", "eirp_lim_w"]] = None
        m.loc[(m.target == "Ceres") & (m.status == "used"), "status"] = "used, no limit: planet gate failed"
        write_csv(m, VLASS_MEASURED)


def vlass_limit(delta_au: float, rms_mjy: float, band_mhz: float) -> dict:
    """5 x local rms, divided by the Quick Look peak flux scale, minus Ceres' thermal model; EIRP from that."""
    raw = 5 * rms_mjy
    s_lim = raw / QL_PEAK_SCALE
    thermal = thermal_mjy(delta_au, VLASS_MHZ)
    s_tx = max(s_lim - thermal, 0.0)
    return {"thermal_mjy": round(thermal, 3), "s_lim_raw_mjy": round(raw, 3), "s_lim_mjy": round(s_lim, 3),
            "s_tx_lim_mjy": round(s_tx, 3), "eirp_lim_w": float(f"{eirp_w(delta_au, s_tx, band_mhz * 1e6):.3g}")}


def gate_report(m: pd.DataFrame) -> bool:
    used = m[m.status == "used"]
    planets = used[used.target.isin(PLANETS) & (used.expected_snr >= 10)]
    print("planet snapshots predicted at >= 10 sigma, found at >= 10 sigma within one beam:")
    print(planets.groupby("target").apply(lambda g: f"{int((g.snr >= 10).sum())}/{len(g)}").to_string())
    four = pd.concat([planets[planets.target == t].nlargest(2, "expected_snr") for t in ("Saturn", "Mars")])
    ok = bool(len(four) == 4 and (four.snr >= 10).sum() >= 3)
    print(f"plan 3.11 gate on the two strongest Saturn and Mars snapshots: {int((four.snr >= 10).sum())} of "
          f"{len(four)} at >= 10 sigma: {'pass' if ok else 'FAIL'}")
    plac = used[used.target.isin(["Vesta", "Pallas", "Hygiea"])]
    print(f"placebos: {int((plac.snr >= 5).sum())} of {len(plac)} at >= 5 sigma; mean chance rate "
          f"{plac.chance_5sigma.mean():.3f}; expected thermal SNR median {plac.expected_snr.median():.1f}")
    return ok


# --- RACS-mid1 time-domain catalogue ----------------------------------------------------------

def racsmid(table: str, open_main: bool) -> None:
    """Planet and placebo checks (and, after the freeze, Ceres snapshot 2) in the per-epoch RACS-mid1
    components. Found = a component within one PSF major axis of the track; local noise = median
    component noise within 15 arcmin; completeness from the same sources measured in other epochs."""
    from astropy.io import fits
    from scipy.spatial import cKDTree

    snaps = pd.read_csv(SNAPSHOTS)
    snaps = snaps[snaps.freq_mhz == 1367.5]
    cols = ["RA", "Dec", "Peak_flux", "Noise", "PSF_Maj", "Tile_sep", "SBID", "Maj_axis", "Min_axis"]
    with fits.open(table, memmap=True) as h:
        d = h[1].data
        c = pd.DataFrame({k: np.asarray(d[k]).astype(float) for k in cols})
    c["SBID"] = c.SBID.astype(int)
    snaps = snaps[snaps.sbid.isin(c.SBID.unique())]
    if not open_main:
        snaps = snaps[snaps.target != "Ceres"]
    xyz = lambda ra, dec: np.column_stack([np.cos(np.radians(dec)) * np.cos(np.radians(ra)),
                                           np.cos(np.radians(dec)) * np.sin(np.radians(ra)), np.sin(np.radians(dec))])
    chord = lambda arcsec: 2 * np.sin(np.radians(arcsec / 3600) / 2)
    out = []
    for r in snaps.itertuples():
        mine = c[c.SBID == r.sbid]
        near = mine[sep_deg(mine.RA, mine.Dec, r.ra, r.dec) <= 0.25]
        row = {"target": r.target, "sbid": r.sbid, "field": r.field, "mid_utc": r.mid_utc, "delta_au": r.delta_au,
               "sep_deg": r.sep_deg}
        if len(near) < 5:
            out.append({**row, "status": "position not covered"})
            continue
        noise = float(near.Noise.median())
        beam = float(mine.PSF_Maj.median())
        hits = mine[track_sep_arcsec(mine.RA, mine.Dec, r) <= beam]
        row.update(status="used", noise_mjy=round(noise, 3), beam_arcsec=round(beam, 1),
                   peak_mjy=round(float(hits.Peak_flux.max()), 2) if len(hits) else None,
                   snr=round(float(hits.Peak_flux.max() / noise), 1) if len(hits) else None)
        if r.target in RADIUS_KM:
            s = thermal_mjy(r.delta_au, r.freq_mhz, 200.0) * (RADIUS_KM[r.target] / R_KM) ** 2
            diameter = 2 * RADIUS_KM[r.target] / (r.delta_au * 1.495978707e8) * 206265
            row["expected_snr"] = round(s * beam ** 2 / (beam ** 2 + diameter ** 2) / noise, 1)
        # completeness: compact sources of other epochs within 1 degree that this epoch's catalogue covers
        others = c[(c.SBID != r.sbid) & (sep_deg(c.RA, c.Dec, r.ra, r.dec) <= 1.0)
                   & (c.Maj_axis < 1.3 * c.PSF_Maj)]
        if len(others):
            pos = xyz(others.RA, others.Dec)
            covered = np.array([len(n) >= 5 for n in cKDTree(xyz(mine.RA, mine.Dec)).query_ball_point(pos, chord(900))])
            dist = cKDTree(xyz(mine.RA, mine.Dec)).query(pos)[0]
            ratio = (others.Peak_flux / noise).to_numpy()[covered]
            found = (dist <= chord(beam))[covered]
            edges = [3, 5, 7, 10, 14, 20, np.inf]
            row["completeness"] = ";".join(f"{lo}-{hi}:{int(found[(ratio >= lo) & (ratio < hi)].sum())}/"
                                           f"{int(((ratio >= lo) & (ratio < hi)).sum())}" for lo, hi in zip(edges, edges[1:]))
        out.append(row)
        print(row, flush=True)
    write_csv(pd.DataFrame(out), RESULTS / ("radio_racsmid_all.csv" if open_main else "radio_racsmid_controls.csv"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mode", choices=["vlass-search", "vlass-measure", "racsmid"])
    ap.add_argument("--open-main", action="store_true")
    ap.add_argument("--table", help="RACS-mid_time_domain_components.fits from CSIRO DAP collection 60982")
    args = ap.parse_args()
    import warnings
    from astropy.wcs import FITSFixedWarning

    warnings.simplefilter("ignore", FITSFixedWarning)
    if args.mode == "vlass-search":
        vlass_search()
    elif args.mode == "vlass-measure":
        vlass_measure(args.open_main)
    else:
        racsmid(args.table, args.open_main)
    return 0


if __name__ == "__main__":
    sys.exit(main())
