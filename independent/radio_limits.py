"""Phase 9 independent check: radio flux limits (S_lim) and transmitter power limits (EIRP).

Written from preregistration.md section 6.11 and plan 3.11 / 5G only; it does not import or
read src/radio.py or src/radio_public.py.

Formulas (preregistration 6.11):
  thermal  S_th = 2 k T_b Omega / lambda^2,  Omega = pi (470 km / d)^2,  T_b = 180 K,  lambda = c / f
  S_lim    = 5 x rms                    (ASKAP image route)
           = 5 x rms / 0.85             (VLASS Quick Look, flux-scale correction)
  EIRP_lim = 4 pi d^2 x (S_lim - S_th) x B

rms = 1.4826 x MAD (about the median) of the image pixels in the 2-6 arcmin annulus around the
position.

Commands (server, repo root):
  .venv/bin/python independent/radio_limits.py selftest      # plan test values
  .venv/bin/python independent/radio_limits.py check         # committed CSV rows and prereg numbers
  .venv/bin/python independent/radio_limits.py vlass-rms     # re-measure VLASS control rms from CADC cutouts
  # after the freeze:
  .venv/bin/python independent/radio_limits.py vlass-rms --open-main   # re-measure the Ceres rows
  .venv/bin/python independent/radio_limits.py limits --rms-csv results/radio_vlass_measured.csv --open-main \
      [--remeasured independent/results/radio_vlass_rms_ceres.csv]
"""
from __future__ import annotations

import argparse
import io
import json
import math
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "independent" / "results"

K_B = 1.380649e-23  # J/K
C = 299_792_458.0  # m/s
AU = 149_597_870_700.0  # m
R_CERES = 470e3  # m, the study's reference sphere
T_B = 180.0  # K
MJY = 1e-29  # W m^-2 Hz^-1
VLASS_SCALE = 0.85
VLASS_B_MHZ = 2072.0
VLASS_F_MHZ = 3000.0
MAD = 1.4826


def thermal_mjy(d_au, f_mhz, t_b=T_B, radius_m=R_CERES):
    lam = C / (np.asarray(f_mhz, float) * 1e6)
    omega = math.pi * (radius_m / (np.asarray(d_au, float) * AU)) ** 2
    return 2 * K_B * t_b * omega / lam**2 / MJY


def eirp_w(d_au, s_mjy, b_mhz):
    d = np.asarray(d_au, float) * AU
    return 4 * math.pi * d**2 * np.asarray(s_mjy, float) * MJY * np.asarray(b_mhz, float) * 1e6


def s_lim_mjy(rms_mjy, vlass: bool):
    return 5.0 * np.asarray(rms_mjy, float) / (VLASS_SCALE if vlass else 1.0)


def limits(rms_mjy, d_au, f_mhz, b_mhz, vlass: bool) -> dict:
    s = s_lim_mjy(rms_mjy, vlass)
    th = thermal_mjy(d_au, f_mhz)
    return {"s_lim_mjy": s, "thermal_mjy": th, "eirp_lim_w": eirp_w(d_au, np.maximum(s - th, 0.0), b_mhz)}


def track_sep_arcmin(img: np.ndarray, wcs, track) -> np.ndarray:
    """Angular distance (arcmin) of every pixel centre from the nearest point of the track."""
    ny, nx = img.shape
    yy, xx = np.mgrid[0:ny, 0:nx]
    pra, pdec = wcs.pixel_to_world_values(xx, yy)
    sep = np.full(img.shape, np.inf)
    r1, d1 = map(np.radians, (pra, pdec))
    for a, d in track:
        r0, d0 = math.radians(a), math.radians(d)
        cosd = np.sin(d0) * np.sin(d1) + np.cos(d0) * np.cos(d1) * np.cos(r1 - r0)
        sep = np.minimum(sep, np.degrees(np.arccos(np.clip(cosd, -1, 1))) * 60.0)
    return sep


def annulus_rms(img: np.ndarray, sep: np.ndarray, r_in_arcmin=2.0, r_out_arcmin=6.0) -> tuple[float, int]:
    """1.4826 x MAD about the median of finite pixels 2-6 arcmin from the track."""
    v = img[(sep >= r_in_arcmin) & (sep <= r_out_arcmin) & np.isfinite(img)]
    return float(MAD * np.median(np.abs(v - np.median(v)))), int(v.size)


def track_peak(img: np.ndarray, sep: np.ndarray, beam_arcmin: float) -> float:
    """Largest finite pixel within one beam (BMAJ) of the track."""
    v = img[(sep <= beam_arcmin) & np.isfinite(img)]
    return float(v.max()) if v.size else float("nan")


def rel(a, b):
    return float(a / b - 1.0)


# ------------------------------------------------------------------ commands

def cmd_selftest(_):
    th = float(thermal_mjy(1.96, 1655.5))
    e = float(eirp_w(3.55, 1.25, 288.0))
    out = {"thermal_1.96AU_1655.5MHz_180K_mJy": th, "plan": 0.122, "rel": rel(th, 0.122),
           "eirp_3.55AU_1.25mJy_288MHz_W": e, "plan_eirp": 1.28e4, "rel_eirp": rel(e, 1.28e4)}
    out["pass"] = abs(out["rel"]) < 0.01 and abs(out["rel_eirp"]) < 0.01
    print(json.dumps(out, indent=1))
    return out


def cmd_check(_):
    res = {"selftest": cmd_selftest(None)}
    snaps = pd.read_csv(ROOT / "results" / "radio_snapshots.csv")
    ceres = snaps[snaps.target == "Ceres"].copy()
    ceres["thermal_mjy"] = thermal_mjy(ceres.delta_au, ceres.freq_mhz)
    # EIRP per 1 mJy of in-band transmitter flux, so a later S_lim converts directly.
    ceres["eirp_per_mjy_w"] = eirp_w(ceres.delta_au, 1.0, ceres.bandwidth_mhz)
    res["askap_ceres"] = ceres[["sbid", "field", "freq_mhz", "bandwidth_mhz", "delta_au", "thermal_mjy", "eirp_per_mjy_w"]].to_dict("records")
    res["askap_thermal_range_mjy"] = [float(ceres.thermal_mjy.min()), float(ceres.thermal_mjy.max())]
    res["askap_thermal_plan_range_mjy"] = [0.01, 0.12]

    vs = pd.read_csv(ROOT / "results" / "radio_vlass_snapshots.csv")
    vc = vs[vs.target == "Ceres"].copy()
    vc["thermal_indep"] = thermal_mjy(vc.delta_au, VLASS_F_MHZ)
    vc["rel"] = vc.thermal_indep / vc.thermal_mjy - 1
    res["vlass_ceres_thermal"] = vc[["obs_id", "delta_au", "thermal_mjy", "thermal_indep", "rel"]].to_dict("records")

    # preregistration 6.11 projection from the control rms 0.152 mJy: EIRP raw (5 rms) and corrected (/0.85)
    prereg = {"V1": (1.66e4, 2.11e4), "V2": (5.40e3, 7.94e3), "V3": (8.13e3, 1.11e4), "V4": (1.95e4, 2.46e4)}
    proj = []
    for (name, (raw_w, cor_w)), r in zip(prereg.items(), vc.itertuples()):
        th = float(thermal_mjy(r.delta_au, VLASS_F_MHZ))
        e_raw = float(eirp_w(r.delta_au, 5 * 0.152 - th, VLASS_B_MHZ))
        e_cor = float(eirp_w(r.delta_au, 5 * 0.152 / VLASS_SCALE - th, VLASS_B_MHZ))
        proj.append({"snap": name, "obs_id": r.obs_id, "eirp_raw_w": e_raw, "prereg_raw_w": raw_w, "rel_raw": rel(e_raw, raw_w),
                     "eirp_corr_w": e_cor, "prereg_corr_w": cor_w, "rel_corr": rel(e_cor, cor_w)})
    res["vlass_projection"] = proj

    meas = pd.read_csv(ROOT / "results" / "radio_vlass_measured.csv")
    meas["s_lim_mjy"] = s_lim_mjy(meas.rms_mjy, True)
    meas["snr_check"] = meas.peak_mjy / meas.rms_mjy
    meas["snr_rel"] = meas.snr_check / meas.snr - 1
    res["vlass_controls"] = meas[["target", "obs_id", "rms_mjy", "s_lim_mjy", "peak_mjy", "snr", "snr_check", "snr_rel"]].to_dict("records")

    worst = max([abs(x["rel"]) for x in res["vlass_ceres_thermal"]] + [abs(p["rel_raw"]) for p in proj] + [abs(p["rel_corr"]) for p in proj])
    res["max_abs_rel_vs_committed"] = worst
    res["pass_10pct"] = bool(worst <= 0.10 and res["selftest"]["pass"])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "radio_check.json").write_text(json.dumps(res, indent=1, default=float))
    print(json.dumps({k: res[k] for k in ("askap_thermal_range_mjy", "vlass_ceres_thermal", "vlass_projection", "max_abs_rel_vs_committed", "pass_10pct")}, indent=1, default=float))


TAP = "https://ws.cadc-ccda.hia-iha.nrc-cnrc.gc.ca/argus/sync"
SODA = "https://cadc-west-01.canfar.net/raven/files/"


def _get(url: str, data: dict | None = None, timeout=180) -> bytes:
    body = urllib.parse.urlencode(data).encode() if data else None
    with urllib.request.urlopen(urllib.request.Request(url, data=body), timeout=timeout) as r:
        return r.read()


def vlass_image_uri(obs_id: str) -> str:
    q = ("SELECT a.uri FROM caom2.Observation o JOIN caom2.Plane p ON o.obsID=p.obsID "
         "JOIN caom2.Artifact a ON p.planeID=a.planeID "
         f"WHERE o.collection='VLASS' AND o.observationID='{obs_id}'")
    rows = pd.read_csv(io.BytesIO(_get(TAP, {"LANG": "ADQL", "FORMAT": "csv", "QUERY": q})))
    # Quick Look ("ql") only; some observations also carry a Single Epoch ("se") image.
    uri = [u for u in rows.uri if u.startswith("nrao:") and ".ql." in u and u.endswith("tt0.subim.fits")]
    if len(uri) != 1:
        raise RuntimeError(f"{obs_id}: {len(uri)} image artifacts")
    return uri[0]


def vlass_cutout(uri: str, ra: float, dec: float, r_deg=0.11):
    from astropy.io import fits
    from astropy.wcs import WCS

    url = SODA + uri + "?" + urllib.parse.urlencode({"CIRCLE": f"{ra} {dec} {r_deg}"})
    with fits.open(io.BytesIO(_get(url))) as h:
        hdu = h[0]
        img = np.squeeze(hdu.data).astype(float)
        wcs = WCS(hdu.header).celestial
        return img, wcs, dict(hdu.header)


def _freq_width_mhz(hdr: dict) -> float:
    """|CDELT| of the FREQ axis (axis 3 or 4) in MHz, NaN if the cutout header has none."""
    for i in (3, 4):
        if str(hdr.get(f"CTYPE{i}", "")).strip().upper() == "FREQ":
            return abs(float(hdr[f"CDELT{i}"])) / 1e6
    return float("nan")


def cmd_vlass_rms(a):
    """Re-measure rms (and peak) at the committed VLASS rows: controls by default; with --open-main
    (after the freeze) the Ceres rows only."""
    meas = pd.read_csv(ROOT / "results" / "radio_vlass_measured.csv")
    snaps = pd.read_csv(ROOT / "results" / "radio_vlass_snapshots.csv").set_index("obs_id")
    if a.open_main:
        _require_freeze()
        meas, tag = meas[meas.target == "Ceres"], "_ceres"
    else:
        meas, tag = meas[meas.target != "Ceres"], ""
    rows = []
    for r in meas.itertuples():
        s = snaps.loc[r.obs_id]
        uri = vlass_image_uri(r.obs_id)
        img, wcs, hdr = vlass_cutout(uri, s.ra, s.dec)
        t = np.linspace(0, 1, 21)
        track = list(zip(s.ra_start + t * (s.ra_end - s.ra_start), s.dec_start + t * (s.dec_end - s.dec_start)))
        sep = track_sep_arcmin(img, wcs, track)
        rms_jy, n = annulus_rms(img, sep)
        bmaj = float(hdr.get("BMAJ", np.nan)) * 3600
        peak = track_peak(img, sep, bmaj / 60.0) * 1e3
        rms = rms_jy * 1e3
        rows.append({"target": r.target, "obs_id": r.obs_id, "rms_indep_mjy": rms, "rms_committed_mjy": r.rms_mjy,
                     "rel": rms / r.rms_mjy - 1, "n_annulus_px": n,
                     "s_lim_indep_mjy": float(s_lim_mjy(rms, True)), "s_lim_committed_mjy": float(s_lim_mjy(r.rms_mjy, True)),
                     "peak_indep_mjy": peak, "peak_committed_mjy": r.peak_mjy, "peak_rel": peak / r.peak_mjy - 1,
                     "snr_indep": peak / rms, "snr_committed": r.snr, "bmaj_arcsec": bmaj,
                     "band_header_mhz": _freq_width_mhz(hdr), "band_committed_mhz": r.band_mhz})
        print(rows[-1], flush=True)
    df = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / f"radio_vlass_rms{tag}.csv", index=False)
    summary = {"n": len(df), "max_abs_rel": float(df.rel.abs().max()), "median_rel": float(df.rel.median()),
               "peak_max_abs_rel": float(df.peak_rel.abs().max()),
               "pass_10pct": bool(df.rel.abs().max() <= 0.10)}
    (OUT / f"radio_vlass_rms{tag}.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))


def _require_freeze():
    import subprocess

    tags = subprocess.run(["git", "-C", str(ROOT), "tag", "-l", "prereg-freeze-v1"], capture_output=True, text=True).stdout
    if "prereg-freeze-v1" not in tags:
        raise SystemExit("prereg-freeze-v1 does not exist: main-sample radio limits stay closed")


def _vlass_rows(m: pd.DataFrame, rms: pd.Series, source: str) -> list[dict]:
    """Independent thermal, S_lim, EIRP for VLASS Ceres rows, against the committed columns."""
    lim = limits(rms, m.delta_au, VLASS_F_MHZ, m.band_mhz, vlass=True)
    out = []
    for i, r in enumerate(m.itertuples()):
        row = {"obs_id": r.obs_id, "epoch": r.epoch, "rms_source": source, "rms_mjy": float(rms.iloc[i]),
               "delta_au": r.delta_au, "band_mhz": r.band_mhz}
        for k in ("thermal_mjy", "s_lim_mjy", "eirp_lim_w"):
            row[k + "_indep"] = float(lim[k][i])
            row[k + "_committed"] = float(getattr(r, k))
            row[k + "_rel"] = rel(row[k + "_indep"], row[k + "_committed"])
        row["s_lim_raw_mjy_indep"] = float(5.0 * rms.iloc[i])
        row["s_lim_raw_mjy_rel"] = rel(row["s_lim_raw_mjy_indep"], r.s_lim_raw_mjy)
        row["s_tx_lim_mjy_indep"] = float(max(lim["s_lim_mjy"][i] - lim["thermal_mjy"][i], 0.0))
        row["s_tx_lim_mjy_rel"] = rel(row["s_tx_lim_mjy_indep"], r.s_tx_lim_mjy)
        row["max_abs_rel_slim_eirp"] = max(abs(row["s_lim_mjy_rel"]), abs(row["eirp_lim_w_rel"]))
        row["pass_10pct"] = bool(row["max_abs_rel_slim_eirp"] <= 0.10)
        out.append(row)
    return out


def _catalogue_rows() -> tuple[list[dict], list[dict]]:
    """Catalogue route (6.11): k90 = lowest flux/rms bin edge from which every bin with >= 10 sources
    is >= 90% complete; limit = k90 x local rms; thermal subtracted; EIRP over the snapshot bandwidth."""
    cat = pd.read_csv(ROOT / "results" / "radio_ceres_catalogue.csv")
    comp = json.loads((ROOT / "results" / "radio_catalogue_completeness.json").read_text())
    snaps = pd.read_csv(ROOT / "results" / "radio_snapshots.csv").set_index("sbid")
    out = []
    for r in cat[cat.catalogue_status == "used"].itertuples():
        bins = comp[str(r.sbid)]["bins"]
        k90 = next(b["from"] for i, b in enumerate(bins)
                   if all(x["found"] / x["n"] >= 0.9 for x in bins[i:] if x["n"] >= 10))
        b_mhz = float(snaps.loc[r.sbid, "bandwidth_mhz"])
        s90 = k90 * r.catalogue_rms_mjy
        th = float(thermal_mjy(r.delta_au, r.freq_mhz))
        e = float(eirp_w(r.delta_au, max(s90 - th, 0.0), b_mhz))
        out.append({"sbid": int(r.sbid), "k90_indep": k90, "k90_committed": comp[str(r.sbid)]["k90"],
                    "s90_mjy_indep": s90, "s90_mjy_committed": r.catalogue_s90_mjy, "s90_rel": rel(s90, r.catalogue_s90_mjy),
                    "thermal_mjy_indep": th, "thermal_mjy_committed": r.thermal_mjy, "thermal_rel": rel(th, r.thermal_mjy),
                    "eirp_lim_w_indep": e, "eirp_lim_w_committed": r.catalogue_eirp_lim_w, "eirp_rel": rel(e, r.catalogue_eirp_lim_w),
                    "band_mhz": b_mhz, "detected_committed": bool(r.catalogue_detected),
                    "pass_10pct": bool(max(abs(rel(s90, r.catalogue_s90_mjy)), abs(rel(e, r.catalogue_eirp_lim_w))) <= 0.10)})
    skipped = cat[cat.catalogue_status != "used"][["sbid", "catalogue_status"]].to_dict("records")
    return out, skipped


def cmd_limits(a):
    """After the freeze: Ceres VLASS S_lim and EIRP from the committed results/radio_vlass_measured.csv,
    read as it is (Ceres rows; rms_mjy, delta_au, band_mhz), with the formulas of preregistration 6.11
    only; optionally also from re-measured rms (output of `vlass-rms --open-main`). Plus the catalogue
    route row and the RACS-mid row as far as 6.11 defines a number."""
    if not a.open_main:
        raise SystemExit("needs --open-main")
    _require_freeze()
    m = pd.read_csv(a.rms_csv)
    m = m[m.target == "Ceres"].reset_index(drop=True)
    snaps = pd.read_csv(ROOT / "results" / "radio_vlass_snapshots.csv").set_index("obs_id")
    d_rel = (m.delta_au / snaps.loc[m.obs_id, "delta_au"].to_numpy() - 1).abs().max()
    rows = _vlass_rows(m, m.rms_mjy, "committed rms")
    if a.remeasured:
        rm = pd.read_csv(a.remeasured).set_index("obs_id").loc[m.obs_id]
        rows += _vlass_rows(m, rm.rms_indep_mjy.reset_index(drop=True), "re-measured rms (CADC cutout)")
    cat, cat_skipped = _catalogue_rows()
    rx = pd.read_csv(ROOT / "results" / "radio_racsmid_all.csv")
    rx = rx[rx.target == "Ceres"]
    res = {"input": str(a.rms_csv), "vlass": rows,
           "vlass_delta_au_max_rel_vs_snapshots_csv": float(d_rel),
           "vlass_max_abs_rel_slim_eirp": max(r["max_abs_rel_slim_eirp"] for r in rows),
           "vlass_pass_10pct": all(r["pass_10pct"] for r in rows),
           "catalogue": cat, "catalogue_not_used": cat_skipped,
           "racsmid": [{"sbid": int(r.sbid), "status": r.status, "noise_mjy": r.noise_mjy,
                        "five_sigma_mjy": 5 * r.noise_mjy, "peak_mjy": r.peak_mjy,
                        "component_on_track": bool(np.isfinite(r.peak_mjy))} for r in rx.itertuples()]}
    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(OUT / "radio_limits_main.csv", index=False)
    (OUT / "radio_limits_main.json").write_text(json.dumps(res, indent=1, default=float))
    print(json.dumps(res, indent=1, default=float))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("selftest")
    sub.add_parser("check")
    q = sub.add_parser("vlass-rms")
    q.add_argument("--open-main", action="store_true")
    q = sub.add_parser("limits")
    q.add_argument("--rms-csv", required=True)
    q.add_argument("--open-main", action="store_true")
    q.add_argument("--remeasured", help="re-measured Ceres rms CSV (vlass-rms --open-main output)")
    a = p.parse_args()
    {"selftest": cmd_selftest, "check": cmd_check, "vlass-rms": cmd_vlass_rms, "limits": cmd_limits}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
