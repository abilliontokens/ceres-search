"""Export maps, layers and findings for the offline 3D viewer (viewer/index.html).

Usage (on the server, repo root):
    src/jobs.sh run viewer 6G -- nice -n 15 env OMP_NUM_THREADS=1 .venv/bin/python src/viewer_export.py
    .venv/bin/python src/viewer_export.py --data-only     # findings and layers only, seconds
    .venv/bin/python src/viewer_export.py --unseal        # after the freeze: adds results/main

Writes viewer/assets/*.js: classic scripts that hold base64 images, compressed heights and JSON, because
a page opened from file:// can neither fetch files nor use them as WebGL textures.

Blindness: every input goes through allowed(), an explicit list of files. Point results inside the Ahuna
box, within 300 km of Ahuna or inside the Occator box are dropped by drop_sealed(). --unseal refuses to
run until the tag prereg-freeze-v1 exists.
"""
from __future__ import annotations

import argparse
import base64
import fnmatch
import gzip
import io
import json
import math
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from pds import DATA, R_KM, ROOT, gc_km, read_craters, read_gazetteer, read_map

OUT = ROOT / "viewer" / "assets"
FREEZE_TAG = "prereg-freeze-v1"
SUMMIT = (-10.332, 316.055)  # DTM maximum, docs/lab_notebook.md (Phase 0 gate)

ALLOWED = [
    "STATUS.md", "preregistration.md", "docs/lab_notebook.md", "docs/prior_work.md", "docs/occator_square.csv",
    "data/index/*.TAB", "data/manifests/*.csv", "data/tables/*",
    "data/proj/ahuna/index.csv", "data/proj/haulani/index.csv", "data/proj/occator/index.csv",
    "data/proj/occatorbox/index.csv",  # registration status only
    "data/scores/practice.csv", "data/tiles/tiles_global.csv",  # practice tile scores; practice set only; sealed tiles dropped by the assert below
    "data/tiles/tiles_ahuna.csv", "data/tiles/tiles_occator.csv",  # counts only for sealed areas
    "data/maps/CE_LAMO_*_CLR.IMG", "data/maps/CE_LAMO_L_*_DTM.IMG", "data/maps/CE_HAMO_G_*_DTM.IMG",
    "data/fakes/practice.csv",
    "data/lights/candidates_practice.csv", "data/vir/candidates_practice.csv",
    "results/paper_numbers.json", "results/radio_snapshots.csv", "results/radio_vlass_snapshots.csv",
    "results/radio_vlass_measured.csv", "results/radio_racsmid_controls.csv",
    "results/radio_catalogue_completeness.json",
    "results/practice/lights.json", "results/practice/heat.json", "results/practice/gamma.json",
    "results/practice/phase6_selftest_gamma.json",
    "results/practice/dryrun.json",
    "results/practice/claims_validation.json", "results/practice/claims_c2_controls.json",
    "results/practice/structures_diagnostics.json", "results/practice/structures_recall_practice.csv",
    "results/practice/stack_*_haulani*", "results/practice/reviews/*.csv",
    "results/practice/candidates/global/tiers_*.csv", "results/practice/candidates/global/cutflow_*.csv",
]
ALLOWED_MAIN = [
    "results/main/stack_change_*.csv", "results/main/stack_glint_*.csv", "results/main/stack_colour_*.csv",
    "results/main/candidates/*/tiers_*.csv", "results/claims/c[123].json", "results/radio_images.csv",
]
FORBIDDEN = ("data/dossiers", "data/scores", "data/review_keys", "data/claims")

unsealed = False
used: dict[str, float] = {}


def allowed(rel: str) -> Path:
    """Path of an input file, if it is on the list; records it for the source table."""
    ok = any(fnmatch.fnmatch(rel, p) for p in ALLOWED + (ALLOWED_MAIN if unsealed else []))
    if not ok or (rel.startswith(FORBIDDEN) and rel != "data/scores/practice.csv"):
        raise PermissionError(f"{rel} is not on the viewer's input list")
    path = ROOT / rel
    if path.exists():
        used[rel] = path.stat().st_mtime
    return path


def load_json(rel: str):
    return json.loads(allowed(rel).read_text())


def load_csv(rel: str) -> pd.DataFrame:
    return pd.read_csv(allowed(rel))


def exists(rel: str) -> bool:
    return allowed(rel).exists()


def frozen() -> bool:
    return bool(subprocess.run(["git", "tag", "-l", FREEZE_TAG], cwd=ROOT, capture_output=True, text=True).stdout.strip())


# ------------------------------------------------------------------ sealed areas

def is_sealed(lat, lon) -> np.ndarray:
    from frames import AHUNA_LATLON, AREAS, OCCATOR_BOX, REGION_KM

    lat, lon = np.asarray(lat, float), np.asarray(lon, float) % 360.0
    out = np.zeros(lat.shape, bool)
    for south, north, west, east in (AREAS["ahuna"], OCCATOR_BOX):
        out |= (lat >= south) & (lat <= north) & (lon >= west) & (lon <= east)
    for centre in (AHUNA_LATLON, SUMMIT):
        out |= gc_km(lat, lon, *centre) <= REGION_KM
    return out


def drop_sealed(df: pd.DataFrame, pairs=(("lat", "lon"),)) -> pd.DataFrame:
    """Rows with no known position inside a sealed area."""
    if unsealed or df.empty:
        return df
    bad = np.zeros(len(df), bool)
    for a, b in pairs:
        if a in df:
            bad |= is_sealed(df[a], df[b])
    return df[~bad]


# ------------------------------------------------------------------ maps

def block_mean(prod, f: int, l0: int = 0, l1: int | None = None, s0: int = 0, s1: int | None = None) -> np.ndarray:
    """float32 block means of valid pixels over [l0:l1, s0:s1] (trimmed to whole blocks), read in strips."""
    l1, s1 = l1 or prod.data.shape[0], s1 or prod.data.shape[1]
    rows, cols = (l1 - l0) // f, (s1 - s0) // f
    out = np.empty((rows, cols), np.float32)
    strip = max(1, 512 // f)
    for r in range(0, rows, strip):
        n = min(strip, rows - r)
        a = prod.data[l0 + r * f : l0 + (r + n) * f, s0 : s0 + cols * f].astype(np.float32)
        ok = (a != np.float32(prod.missing)) & (a > -1e30)
        a[~ok] = 0
        k = ok.reshape(n, f, cols, f).sum((1, 3))
        with np.errstate(invalid="ignore", divide="ignore"):
            out[r : r + n] = np.where(k > 0, a.reshape(n, f, cols, f).sum((1, 3)) / k, np.nan)
    return out


def sample(a: np.ndarray, line, samp, wrap: bool) -> np.ndarray:
    """Bilinear sample of a; NaN where any neighbour is missing falls back to the nearest pixel."""
    h, w = a.shape
    l0, s0 = np.floor(line).astype(int), np.floor(samp).astype(int)
    fl, fs = (line - l0).astype(np.float32), (samp - s0).astype(np.float32)

    def at(i, j):
        j = j % w if wrap else np.clip(j, 0, w - 1)
        return a[np.clip(i, 0, h - 1), j]

    v = (at(l0, s0) * (1 - fl) + at(l0 + 1, s0) * fl) * (1 - fs) + (at(l0, s0 + 1) * (1 - fl) + at(l0 + 1, s0 + 1) * fl) * fs
    near = at(np.rint(line).astype(int), np.rint(samp).astype(int))
    return np.where(np.isfinite(v), v, near)


def fill_missing(a: np.ndarray) -> tuple[np.ndarray, float]:
    from scipy import ndimage

    bad = ~np.isfinite(a)
    share = float(bad.mean())
    if share:
        idx = ndimage.distance_transform_edt(bad, return_distances=False, return_indices=True)
        a = a[tuple(idx)]
    return a, share


def global_map(kind: str, width: int, f: int) -> tuple[np.ndarray, float]:
    """Whole Ceres on a width x width/2 grid (north up, left edge at 0 E): the equatorial map, replaced
    beyond 58 to 62 degrees by the polar maps, whose brightness is matched in the overlap."""
    name = {"CLR": "CE_LAMO_G_{}_CLR", "DTM": "CE_HAMO_G_{}_DTM"}[kind]
    height = width // 2
    lat = 90.0 - (np.arange(height) + 0.5) * 180.0 / height
    lon = (np.arange(width) + 0.5) * 360.0 / width

    equ = read_map(allowed(f"data/maps/{name.format('00N_180E_EQU')}.IMG"))
    small = block_mean(equ, f)
    out = np.empty((height, width), np.float32)
    for r in range(0, height, 256):
        la, lo = np.meshgrid(lat[r : r + 256], lon, indexing="ij")
        line, samp = equ.grid.to_pix(la, lo)
        out[r : r + 256] = sample(small, (line - (f - 1) / 2) / f, (samp - (f - 1) / 2) / f, True)
    del small

    for tag, sign in (("90N_000E_STE", 1), ("90S_000E_STE", -1)):
        prod = read_map(allowed(f"data/maps/{name.format(tag)}.IMG"))
        g = prod.grid
        reach = int(2 * math.tan(math.radians(17.5)) * math.degrees(1) * g.ppd) + 4 * f
        l0, s0 = int(g.line0) - reach, int(g.samp0) - reach
        small = block_mean(prod, f, l0, l0 + 2 * reach, s0, s0 + 2 * reach)
        rows = np.flatnonzero(sign * lat > 56.0)
        la, lo = np.meshgrid(lat[rows], lon, indexing="ij")
        line, samp = g.to_pix(la, lo)
        polar = sample(small, (line - l0 - (f - 1) / 2) / f, (samp - s0 - (f - 1) / 2) / f, False)
        band = (np.abs(la) < 62.0) & np.isfinite(polar) & np.isfinite(out[rows])
        if kind == "CLR":
            p, e = polar[band], out[rows][band]
            polar = (polar - p.mean()) * (e.std() / p.std()) + e.mean()
        weight = np.clip((np.abs(la) - 58.0) / 4.0, 0, 1)
        eq = out[rows]
        weight = np.where(np.isfinite(polar), np.where(np.isfinite(eq), weight, 1.0), 0.0)
        out[rows] = np.where(np.isfinite(eq), eq, 0) * (1 - weight) + np.where(np.isfinite(polar), polar, 0) * weight
        out[rows] = np.where(np.isfinite(eq) | np.isfinite(polar), out[rows], np.nan)
        print(tag, kind, "overlap correlation", round(float(np.corrcoef(polar[band], eq[band])[0, 1]), 3), flush=True)
    return fill_missing(out)


def webp(a: np.ndarray, quality: int) -> str:
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = None
    buf = io.BytesIO()
    Image.fromarray(a, "L").convert("RGB").save(buf, "WEBP", quality=quality, method=4)
    return base64.b64encode(buf.getvalue()).decode()


def pack_heights(metres: np.ndarray, step: float) -> dict:
    """int16 heights in units of `step`, as 2-D differences in two byte planes, gzipped."""
    q = np.rint(metres / step).astype(np.int32)
    d = np.diff(np.diff(q, axis=0, prepend=0), axis=1, prepend=0).astype(np.int16).view(np.uint16)
    raw = (d & 255).astype(np.uint8).tobytes() + (d >> 8).astype(np.uint8).tobytes()
    return {"rows": q.shape[0], "cols": q.shape[1], "step": step,
            "gz": base64.b64encode(gzip.compress(raw, 9, mtime=0)).decode()}


def write_js(name: str, variable: str, obj) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = OUT / f"{name}.tmp"
    tmp.write_text(f"window.{variable}={json.dumps(obj, separators=(',', ':'), allow_nan=False)};\n")
    tmp.replace(OUT / f"{name}.js")
    print(f"{name}.js {(OUT / f'{name}.js').stat().st_size / 1e6:.1f} MB", flush=True)


CLOSEUPS = {  # key: (file name, title, photo reduction, height reduction)
    "ahuna": ("AHUNAMONS", "Ahuna Mons", 1, 2), "haulani": ("HAULANI", "Haulani", 1, 2),
    "ikapati": ("IKAPATI", "Ikapati", 1, 2), "occator": ("OCCATOR", "Occator", 1, 3),
}


def edges(grid, f: int, shape) -> list[float]:
    """[south, north, west, east] of the outer pixel edges after reduction by f."""
    n, w = grid.to_latlon(-0.5, -0.5)
    return [float(n) - shape[0] * f / grid.ppd, float(n), float(w), float(w) + shape[1] * f / grid.ppd]


def export_maps() -> dict:
    """Write globe.js and one file per close-up; returns the numbers the viewer needs up front."""
    from scipy import ndimage

    photo, photo_missing = global_map("CLR", 8192, 5)
    lo, hi = np.percentile(photo[::4, ::4], [0.2, 99.95])

    def tone(a):
        return np.rint(255 * np.clip((a - lo) / (hi - lo), 0, 1) ** 0.8).astype(np.uint8)

    dtm, dtm_missing = global_map("DTM", 3600, 6)
    # Heights are shown above the smooth oval that fits the terrain best, so that stretching the
    # relief does not stretch Ceres' flattened shape as well.
    lat = np.radians(90.0 - (np.arange(1800) + 0.5) / 10.0)
    s2, w = np.sin(lat) ** 2, np.cos(lat)
    b, a = np.polyfit(s2, dtm.mean(1), 1, w=np.sqrt(w))
    rel = dtm - (a + b * s2)[:, None]
    meta = {"r_eq_km": round(R_KM + a / 1000, 4), "flat_km": round(b / 1000, 4),
            "photo_missing": round(photo_missing, 5), "dtm_missing": round(dtm_missing, 5),
            "h_range_km": [round(float(v) / 1000, 2) for v in (rel.min(), rel.max())], "areas": {}}
    write_js("globe", "CERES_GLOBE", {"photo": webp(tone(photo), 82), "height": pack_heights(rel, 5.0)})

    for key, (name, title, fp, fh) in CLOSEUPS.items():
        clr = read_map(allowed(f"data/maps/CE_LAMO_L_{name}_EQU_CLR.IMG"))
        img, miss_c = fill_missing(block_mean(clr, fp))
        box_c = edges(clr.grid, fp, img.shape)
        # Same brightness scale as the globe: linear fit on the common ground.
        rows = 90.0 - (np.arange(4096) + 0.5) * 180 / 4096
        cols = (np.arange(8192) + 0.5) * 360 / 8192
        r = np.flatnonzero((rows > box_c[0]) & (rows < box_c[1]))[::4]
        c = np.flatnonzero((cols > box_c[2]) & (cols < box_c[3]))[::4]
        la, lo_ = np.meshgrid(rows[r], cols[c], indexing="ij")
        line, samp = clr.grid.to_pix(la, lo_)
        fine = block_mean(clr, 8)
        x = sample(fine, (line - 3.5) / 8, (samp - 3.5) / 8, False)
        y = photo[np.ix_(r, c)]
        ok = np.isfinite(x)
        corr = float(np.corrcoef(x[ok], y[ok])[0, 1])
        img = (img - x[ok].mean()) * (y[ok].std() / x[ok].std()) + y[ok].mean()

        hgt = read_map(allowed(f"data/maps/CE_LAMO_L_{name}_EQU_DTM.IMG"))
        h, miss_h = fill_missing(block_mean(hgt, fh))
        box_h = edges(hgt.grid, fh, h.shape)
        la = box_h[1] - (np.arange(h.shape[0]) + 0.5) * fh / hgt.grid.ppd
        lo_ = box_h[2] + (np.arange(h.shape[1]) + 0.5) * fh / hgt.grid.ppd
        h = h - (a + b * np.sin(np.radians(la)) ** 2)[:, None]
        # The published Occator height map holds a false 16 km step in its first 31 lines (lat 35.88 to 36,
        # lon 251 to 256). Heights that far from the global map are replaced by the global map.
        g = sample(rel, *np.meshgrid((90 - la) * 10 - 0.5, lo_ * 10 - 0.5, indexing="ij"), True)
        wrong = ndimage.binary_dilation(np.abs(h - g) > 4000, iterations=2)
        h = np.where(wrong, g, h)
        meta["areas"][key] = {
            "title": title, "photo_box": [round(v, 5) for v in box_c], "height_box": [round(v, 5) for v in box_h],
            "photo_m_px": round(clr.grid.m_per_px * fp, 1), "height_m_px": round(hgt.grid.m_per_px * fh, 1),
            "h_range_km": [round(float(v) / 1000, 2) for v in np.percentile(h, [0.05, 99.95])],
            "photo_missing": round(miss_c, 5), "height_missing": round(miss_h, 5), "height_replaced": round(float(wrong.mean()), 5),
            "match_with_globe_r": round(corr, 3)}
        write_js(f"area_{key}", f"CERES_AREA_{key}", {"photo": webp(tone(img), 82), "height": pack_heights(h, 1.0)})
        print(key, meta["areas"][key], flush=True)
    (OUT / "maps.json").write_text(json.dumps(meta))
    return meta


# ------------------------------------------------------------------ layers

PRACTICE = "Practice result. Not a discovery."
TYPE_WORDS = {"Crater": "Crater", "Tholus": "Dome-shaped hill", "Catena": "Chain of craters or pits", "Mons": "Mountain",
              "Labes": "Landslide", "Labēs": "Landslide", "Facula": "Bright patch", "Fossa": "Long narrow trough",
              "Rupes": "Cliff", "Planum": "High plain", "Sulcus": "Grooved ground", "Planitia": "Low plain",
              "Labyrinthus": "Network of valleys", "Regio": "Large region"}
CAMERA = {"FC2": "Dawn's main camera", "FC1": "Dawn's spare camera"}


def f(v, digits=1, unit="") -> str:
    return f"{float(v):,.{digits}f}{unit}"


def layer(id_, group, name, note, source, points, total=None, **extra) -> dict:
    return {"id": id_, "group": group, "name": name, "note": note, "source": source, "points": points,
            "total": total if total is not None else len(points), **extra}


def pt(lat, lon, title, rows, main=True, extra=None) -> list:
    p = [round(float(lon) % 360, 4), round(float(lat), 4), int(main), title, rows]
    return p + [extra] if extra is not None else p


def map_layers() -> list[dict]:
    gaz = read_gazetteer(allowed("data/tables/CERES_nomenclature_center_pts.kmz"))
    names = [pt(r.lat, r.lon, r.name_, [["What it is", TYPE_WORDS.get(str(r.type).split(",")[0], str(r.type))],
                                        ["Width", f(r.diameter_km, 1 if r.diameter_km < 10 else 0, " km")]],
                extra=float(r.diameter_km))
             for r in gaz.rename(columns={"name": "name_"}).itertuples()]
    out = [layer("names", "map", "Named places", "Official names of craters, mountains and other features.",
                 "data/tables/CERES_nomenclature_center_pts.kmz", names)]

    ids = set(load_json("results/practice/claims_c2_controls.json")["volumes_m_km2"])
    allowed("data/tables/ceres_dawn_fc2_craterdatabase_zeilnhofer_2020")
    db = read_craters()
    db = db[db["id"].isin(ids) & db["D_km"].between(14, 24)].drop_duplicates("id")
    shown = drop_sealed(db)
    out.append(layer(
        "controls", "map", "Comparison craters",
        "Ordinary craters of similar size. The study will check whether the crater beside Ahuna Mons resembles "
        "the mountain more than these do.",
        "results/practice/claims_c2_controls.json",
        [pt(r.lat, r.lon, "Comparison crater", [["Width", f(r.D_km, 1, " km")], ["Depth", f(r.depth_km, 2, " km")],
                                                ["Catalogue number", r.id]], extra=float(r.D_km))
         for r in shown.itertuples()],
        total=len(ids),
        hidden=f"{len(db) - len(shown)} of {len(db)} lie in sealed ground and are not drawn." if len(shown) < len(db) else ""))

    gaz = gaz.set_index("name")
    b = read_craters()
    b = b.loc[gc_km(b["lat"], b["lon"], -8.47, 315.30).argmin()]
    sq = load_csv("docs/occator_square.csv").iloc[0]
    verdicts = claim_verdicts()
    tested = lambda k: ["Result", verdicts[k]] if k in verdicts else ["Tested yet", "No"]  # noqa: E731
    claims = [
        pt(*gaz.loc["Ahuna Mons", ["lat", "lon"]], "Ahuna Mons", [["The claim", "It is a pyramid"], tested("c1")]),
        pt(b["lat"], b["lon"], "Crater beside Ahuna Mons",
           [["The claim", "The mountain is an upside-down copy of this crater"], ["Width", f(b["D_km"], 0, " km")],
            tested("c2")]),
        pt(sq["lat"], sq["lon"], "The “square” in Occator",
           [["The claim", "It has an unusually geometric shape"], ["Size", f"about {int(sq['size_m'])} m"],
            tested("c3")]),
    ]
    note = "Three claims made by other people. " + (
        "Click one to see the study's result." if verdicts else "This study will test them once the rules are frozen.")
    out.append(layer("claims", "map", "Places in the published claims", note,
                     "docs/occator_square.csv, docs/prior_work.md" + (", results/claims" if verdicts else ""), claims))
    return out


def claim_verdicts() -> dict:
    """Verdicts of the main claim runs (results/claims/c1-c3.json); empty while sealed."""
    if not unsealed:
        return {}
    return {k: load_json(f"results/claims/{k}.json").get("verdict") for k in ("c1", "c2", "c3")
            if exists(f"results/claims/{k}.json")}


STATUS_WORDS = {"ok": "Accepted: lines up with the map",
                "no overlap with the grid": "Rejected: does not reach the mapped area",
                "overlap under 4096 px": "Rejected: too little of it lies in the mapped area",
                "no match (correlation under 0.4)": "Rejected: could not be matched to the map"}


def photo_layer() -> tuple[dict, list[dict], dict]:
    from frames import FC_VOLUMES, index

    for v in FC_VOLUMES:
        allowed(f"data/index/{v}.TAB")
    idx = index()
    idx = idx.drop_duplicates("product")
    near = idx[idx["m_px"] <= 200]
    count = np.zeros((180, 360), np.int32)
    best = np.full((180, 360), 9999.0)
    for r in near.sort_values("m_px", ascending=False).itertuples():
        a, b = int(math.floor(90 - r.lat_max)), int(math.ceil(90 - r.lat_min))
        w, e = r.lon_w % 360, r.lon_w % 360 + (r.lon_e - r.lon_w if r.lon_e - r.lon_w == 360 else (r.lon_e - r.lon_w) % 360)
        cols = np.arange(int(w), max(int(math.ceil(e)), int(w) + 1)) % 360
        rows = slice(max(a, 0), min(b, 180))
        count[rows, cols] += 1
        best[rows, cols] = r.m_px
    coverage = {"count": base64.b64encode(np.minimum(count, 65535).astype("<u2").tobytes()).decode(),
                "best_m": base64.b64encode(np.minimum(best * 10, 65535).astype("<u2").tobytes()).decode(),
                "photos": int(len(near)), "max": int(count.max()), "median": int(np.median(count))}

    geo = idx.set_index("product")
    rows, areas = {}, []
    for area, title in (("ahuna", "Ahuna Mons"), ("haulani", "Haulani"), ("occator", "Occator square"),
                        ("occatorbox", "Occator, extra views")):
        rel = f"data/proj/{area}/index.csv"
        df = load_csv(rel)
        areas.append({"name": title, "accepted": int((df["status"] == "ok").sum()), "total": int(len(df)), "source": rel,
                      "reasons": {STATUS_WORDS.get(k, k): int(v) for k, v in df["status"].value_counts().items()}})
        for r in df.itertuples():
            if r.product in rows and rows[r.product][2]:
                continue
            g = geo.loc[r.product]
            rows[r.product] = pt(
                g["lat_c"], g["lon_c"], "Dawn photo",
                [["Taken", str(r.time)[:16].replace("T", " ")], ["Sharpness", f(r.m_px, 0 if r.m_px >= 10 else 1, " m per pixel")],
                 ["Camera", CAMERA.get("FC" + r.product[2], "")], ["Filter", "Clear" if r.filter == 1 else f"Colour filter F{int(r.filter)}"],
                 ["Result", STATUS_WORDS.get(r.status, r.status)], ["Photo ID", r.product], ["Listed in", rel]],
                main=r.status == "ok",
                extra=[round(float(g[k]) % 360 if k[:3] == "lon" and g["lon_e"] - g["lon_w"] < 360 else float(g[k]), 3)
                       for k in ("lon_w", "lon_e", "lat_min", "lat_max")])
    lay = layer("photos", "map", "Photos checked against the map",
                "Each dot is the centre of one Dawn photo. Faint dots were rejected. Click a dot to see the outer "
                "frame of the photo.", "data/proj/*/index.csv and data/index/*.TAB", list(rows.values()))
    return lay, areas, coverage


def tile_latlon(tid: str) -> tuple[float, float]:
    a, b = tid.removesuffix("_p").split("_")
    return float(a), float(b)


def flagged_tiles() -> tuple[list, str]:
    """Real practice tiles that a practice reviewer called artificial-looking (reviews in results/practice)."""
    notes = {(-47.787, 276.298): "A seam where two photos were joined, cutting across a crater.",
             (-4.096, 277.808): "A cluster of small craters."}
    text = allowed("docs/lab_notebook.md").read_text()
    for a, b in notes:
        if f"{a}, {b}" not in text:
            raise ValueError(f"lab notebook no longer describes tile {a}, {b}")
    pts = []
    for key, files in (("key_round1", ("practice_r1", "practice_r3")), ("key_round2", ("practice2_r4", "practice2_r5"))):
        k = load_csv(f"results/practice/reviews/{key}.csv").set_index("blind_id")
        flags = pd.DataFrame({n: load_csv(f"results/practice/reviews/{n}.csv").set_index("tile_id")["class"]
                              .eq("artificial-looking") for n in files}).reindex(k.index).fillna(False).astype(bool)
        hit = k[(k["kind"] == "real") & flags.any(axis=1)]
        for bid, r in hit.iterrows():
            lat, lon = tile_latlon(r["tile_id"])
            both = bool(flags.loc[bid].all())
            rows = [["Flagged by", "both practice reviewers" if both else "one of two practice reviewers"]]
            if (note := notes.get((round(lat, 3), round(lon, 3)))):
                rows.append(["What it turned out to be", note])
            elif not both:
                rows.append(["Follow-up", "None. A tile counts only when both reviewers flag it."])
            else:
                rows.append(["Follow-up", "None on record."])
            pts.append((lat, lon, rows, both))
    df = drop_sealed(pd.DataFrame(pts, columns=["lat", "lon", "rows", "both"]))
    return ([pt(r.lat, r.lon, "Tile that looked artificial", r.rows, main=r.both) for r in df.itertuples()],
            "results/practice/reviews, docs/lab_notebook.md")


CHANGE_WORDS = {"confirmed": "seen again in a third photo", "refuted": "a third photo showed nothing",
                "one side only": "only seen in photos from one side of the date", "no further frame": "no third photo to check with",
                "unclear in further frames": "further photos were unclear"}


def stack_layers(folder: str, area: str, where: str, practice: bool) -> list[dict]:
    """Change, glint and colour layers of one area; the same tables exist for practice and main runs."""
    out = []
    rel = f"{folder}/stack_change_{area}.csv"
    if exists(rel):
        df = load_csv(rel)
        n = len(df)
        df = drop_sealed(df)
        best = int(df["pass_all"].sum()) if "pass_all" in df else 0
        out.append(layer(
            f"change_{area}", "practice" if practice else "main", f"Changes between photos, {where}",
            f"Spots that look different in two photos taken at least 30 days apart. {n:,} were found; "
            f"{int((df['status'] == 'confirmed').sum())} showed up again in a third photo and {best} passed every check.",
            rel,
            [pt(r.lat, r.lon, "Possible change",
                [["Size", f"{int(r.npix)} pixels"], ["Direction", "got brighter" if r.peak_z > 0 else "got darker"],
                 ["Third photo", CHANGE_WORDS.get(r.status, r.status)],
                 ["All checks", "passed" if getattr(r, "pass_all", False) else "not passed"],
                 ["First and second photo", f"{r.early}, {r.late}"]],
                main=r.status == "confirmed") for r in df.itertuples()], total=n))
    rel = f"{folder}/stack_glint_{area}.csv"
    if exists(rel):
        df = load_csv(rel)
        n = len(df)
        df = drop_sealed(df)
        rows = []
        for r in df.itertuples():
            d = [["Seen as a point in", f"{int(getattr(r, 'n_point_like', 1))} photo(s)"]]
            if hasattr(r, "pass_all"):
                d.append(["All checks", "passed" if r.pass_all else "not passed"])
            rows.append(pt(r.lat, r.lon, "Short flash of light", d + [["Photo", getattr(r, "products", getattr(r, "product", ""))]],
                           main=getattr(r, "n_point_like", 1) >= 2))
        passed = int(df["pass_all"].sum()) if "pass_all" in df else 0
        out.append(layer(
            f"glint_{area}", "practice" if practice else "main", f"Flashes, {where}",
            f"Spots that were much brighter in one photo than in the others. {n} were found, {sum(p[2] for p in rows)} "
            f"appeared in two photos and {passed} passed every check.", rel, rows, total=n))
    rel = f"{folder}/stack_colour_{area}.csv"
    if exists(rel):
        df = load_csv(rel)
        n = len(df)
        df = drop_sealed(df)
        out.append(layer(
            f"colour_{area}", "practice" if practice else "main", f"Odd colours, {where}",
            "Patches whose colour differs most from the ground around them. They set the scale for what is ordinary.",
            rel,
            [pt(r.lat, r.lon, "Patch of unusual colour",
                [["Size", f"{int(r.npix)} pixels"], ["Photo set", {"HAMO": "2015, from high orbit", "XMO1": "2016, from low orbit"}.get(r.set, r.set)]])
             for r in df.itertuples()], total=n))
    return out


def practice_layers() -> list[dict]:
    out = []
    rel = "data/lights/candidates_practice.csv"
    df = load_csv(rel)
    n = len(df)
    df = drop_sealed(df, (("lat_dtm", "lon_dtm"), ("lat", "lon")))
    flow = load_csv("results/practice/candidates/global/cutflow_lights.csv")
    rep = flow[flow["step"].str.startswith("Tier A repeats", na=False)]
    repeat = f" {int(rep['n_out'].iloc[0])} of them repeated at the same place." if len(rep) else ""
    lat = df["lat_dtm"].where(np.isfinite(df["lat_dtm"]), df["lat"]) if "lat_dtm" in df else df["lat"]
    lon = df["lon_dtm"].where(np.isfinite(df["lon_dtm"]), df["lon"]) if "lon_dtm" in df else df["lon"]
    out.append(layer(
        "lights", "practice", "Bright dots in night photos",
        f"{n} dots in {load_json('results/practice/lights.json')['frames']} practice photos of the night side. "
        f"Most are particle hits on the camera.{repeat}", rel,
        [pt(a, o, "Bright dot in a night photo",
            [["Taken", str(r.time)[:16].replace("T", " ")], ["Sharpness", f(r.res, 0, " m per pixel")],
             ["If it were a lamp", f"about {float(f'{r.power_w:.2g}'):,.0f} W"], ["Photo ID", r.product]])
         for a, o, r in zip(lat, lon, df.itertuples())], total=n))

    rel = "results/practice/candidates/global/tiers_heat.csv"
    df = load_csv(rel)
    pix = load_csv("data/vir/candidates_practice.csv")
    n = len(df)
    df = drop_sealed(df)
    h = load_json("results/practice/heat.json")
    rows = []
    for r in df.itertuples():
        near = pix[(pix["product"].isin(str(r.frames).split())) & (gc_km(pix["lat"], pix["lon"], r.lat, r.lon) < 5)]
        extra = [["Warmer than expected by", f(near["dT"].max(), 0, " °C")]] if len(near) else []
        rows.append(pt(r.lat, r.lon, "Warm spot", extra + [
            ["Measured", str(r.first)[:16].replace("T", " ")],
            ["Seen on more than one date", "no" if r.tier != "A" else "yes"], ["Measurement ID", str(r.frames)]]))
    out.append(layer(
        "heat", "practice", "Warm spots",
        f"{h['flagged_pixels']} heat pixels in {h['cubes_used']} practice scans, grouped into {n} spots. "
        f"None was seen on two dates.", rel, rows, total=n))
    if (df["tier"] == "A").any():
        out[-1]["note"] = out[-1]["note"].replace(" None was seen on two dates.", "")

    out += stack_layers("results/practice", "haulani", "Haulani", True)
    pts, src = flagged_tiles()
    out.append(layer("tiles", "practice", "Tiles that looked artificial",
                     "Real map tiles that a practice reviewer called artificial-looking. All reviewers are AI models.",
                     src, pts))
    return out


STREAM_WORDS = {"structures": "shapes in the map", "lights": "lights at night", "heat": "warm spots", "glints": "flashes",
                "change": "changes between photos", "colour": "odd colours", "gamma": "gamma rays", "radio": "radio"}
AREA_WORDS = {"ahuna": "Ahuna Mons", "occator": "Occator", "global": "all of Ceres", "haulani": "Haulani"}


def main_layers() -> list[dict]:
    out = []
    for area, where in (("ahuna", "Ahuna Mons"), ("occator", "Occator")):
        out += stack_layers("results/main", area, where, False)
    for path in sorted((ROOT / "results/main/candidates").glob("*/tiers_*.csv")):
        rel = path.relative_to(ROOT).as_posix()
        df = load_csv(rel)
        if df.empty:
            continue
        stream, area = path.stem.removeprefix("tiers_"), path.parent.name
        out.append(layer(f"cand_{stream}_{area}", "main",
                         f"Candidates: {STREAM_WORDS.get(stream, stream)}, {AREA_WORDS.get(area, area)}",
                         "Items that needed checking. A: unexplained after every check. B: weak or seen once. C: explained.",
                         rel, [pt(r.lat, r.lon, f"Candidate, group {r.tier}", [["Why", str(r.reason)]], main=r.tier == "A")
                               for r in df.itertuples()]))
    return out


# ------------------------------------------------------------------ findings

def doc_value(rel: str, pattern: str) -> re.Match:
    m = re.search(pattern, allowed(rel).read_text(), re.S)
    if not m:
        raise ValueError(f"{rel}: no match for {pattern!r}")
    return m


def pct(x: float, digits: int = 0) -> str:
    return f"{math.floor(100 * x * 10**digits + 0.5 + 1e-6) / 10**digits:.{digits}f}%"


def checks() -> list[dict]:
    """The practice gates: what was asked, what was measured, and whether it passed."""
    d = load_json("results/practice/structures_diagnostics.json")
    pn = load_json("results/paper_numbers.json")["reviewers"]
    c = load_json("results/practice/claims_validation.json")
    li, he, ga = (load_json(f"results/practice/{n}.json") for n in ("lights", "heat", "gamma"))
    reg = load_json("results/practice/stack_register_haulani.json")
    v = load_csv("results/radio_vlass_measured.csv")
    planets = v[v["target"].isin(["Saturn", "Mars", "Uranus", "Neptune"])]
    power = next((p for p, r in li["recall"].items() if r >= 0.5), None)
    share = reg["passed"] / reg["frames"]
    rev = "; ".join(f"{pn[r]['fakes_found']} of {pn[r]['fakes']} and {pn[r]['random_real_flagged']} of {pn[r]['random_real']}"
                    for r in ("R1", "R3", "R4", "R5"))
    out = [
        {"name": "Photos line up with the map", "state": "pass" if share >= 0.9 else "fail", "need": "at least 90%",
         "got": f"{pct(share, 1)} ({reg['passed']} of {reg['frames']} Haulani photos)",
         "source": "results/practice/stack_register_haulani.json"},
        {"name": "Computer finds planted blocks in the map",
         "state": "pass" if d["practice"]["frac_0.0022"]["gate_recall"] >= 0.5 else "fail", "need": "at least 50%",
         "got": pct(d["practice"]["frac_0.0022"]["gate_recall"], 1),
         "then": "The automatic search of all Ceres was dropped. Reviewers will look at every tile near Ahuna Mons and in Occator instead.",
         "source": "results/practice/structures_diagnostics.json"},
        {"name": "Reviewers find planted shapes and leave real ground alone",
         "state": "pass" if all(pn[r]["fake_recall_ge8px"] >= 0.8 and pn[r]["artificial_rate_random_real"] <= 0.02 for r in ("R4", "R5")) else "fail",
         "need": "at least 80% found, at most 2% false alarms",
         "got": f"planted shapes found and real tiles wrongly flagged, for four reviewers: {rev}",
         "then": "A tile now counts only when both reviewers flag it.", "source": "results/paper_numbers.json"},
        {"name": "Pyramid test tells pyramids from domes", "state": "pass" if c["gate_pass"] else "fail",
         "need": "at least 90% of pyramids, at most 10% of domes",
         "got": f"{c['pyramids']['flagged']} of {c['pyramids']['n']} made-up pyramids, {c['domes']['flagged']} of {c['domes']['n']} made-up domes",
         "source": "results/practice/claims_validation.json"},
        {"name": "Night photos show a planted lamp", "state": "pass" if power else "fail", "need": "at least half found at some power",
         "got": f"{pct(li['recall'][power])} at {int(power):,} W" if power else "no power reached half",
         "source": "results/practice/lights.json"},
        {"name": "Heat scans show a planted hot spot",
         "state": "pass" if any(p["area_m2_at_50pct"].get("400") for p in he["by_phase"].values()) else "fail",
         "need": "at least half found at some size",
         "got": f"reached at {he['by_phase']['LAMO']['area_m2_at_50pct']['400']:.0f} m² for a 127 °C spot, from low orbit",
         "source": "results/practice/heat.json"},
        {"name": "Gamma-ray background is understood", "state": "pass" if ga["phases"]["CSH"]["chi2_dof"] <= 1.5 else "fail",
         "need": "mismatch score of 1.5 or lower (1 is perfect)", "got": f"{ga['phases']['CSH']['chi2_dof']:.2f}",
         "source": "results/practice/gamma.json"},
        {"name": "Radio images show the planets", "state": "pass" if (planets["snr"] >= 10).sum() >= 3 else "fail",
         "need": "3 of 4 planet images", "got": f"all {len(planets)} planet images from the VLASS survey"
         if (planets["snr"] >= 10).all() else f"{int((planets['snr'] >= 10).sum())} of {len(planets)}",
         "then": "The same check on the ASKAP images waits for the CASDA login.", "source": "results/radio_vlass_measured.csv"},
    ]
    if exists("results/practice/dryrun.json"):
        r = load_json("results/practice/dryrun.json")
        out.append({"name": "Full rehearsal from photo to candidate list", "state": "pass" if r["passed"] else "fail",
                    "need": "at least 10 of 20 planted blocks", "got": f"{r['reached_tier_b_or_better']} of {r['setup']['planted']}",
                    "source": "results/practice/dryrun.json"})
    else:
        out.append({"name": "Full rehearsal from photo to candidate list", "state": "open", "need": "at least 10 of 20 planted blocks",
                    "got": "still running", "source": "preregistration.md, section 7"})
    return out


def phases(gates: list[dict]) -> list[dict]:
    """Phase list of STATUS.md with states taken from evidence, because STATUS.md lags the notebook."""
    names = re.findall(r"^\| (\d+) ([^|]+?) \| ([^|]+?) \|", allowed("STATUS.md").read_text(), re.M)
    man = pd.concat([load_csv(f"data/manifests/{n}.csv") for n in ("frames", "index", "static")])
    shift = doc_value("docs/lab_notebook.md", r"Phase 0 gate\.\*\* DTM summit at [^,]+, [^,]+, ([\d.]+) km from the gazetteer")
    doc_value("docs/prior_work.md", r"Gate verdict \(Phase 1 gate\)\s+\*\*No\.\*\*")
    n = {s: sum(g["state"] == s for g in gates) for s in ("pass", "fail", "open")}
    froze = frozen()
    plain = {"0": "Set up the tools", "1": "Read what others have done", "2": "Download the data", "3": "Build the search and practise",
             "4": "Freeze the rules", "5": "Search Ahuna Mons and Occator", "6": "Measure what the search would miss",
             "7": "Review without knowing which shapes are planted", "8": "Decide on the three claims", "9": "Repeat the key numbers independently",
             "10": "Write it up"}
    done = {
        "0": ("done", f"Ahuna's summit was found {shift[1]} km from its official centre.", "docs/lab_notebook.md"),
        "1": ("done", "Nobody has published a search like this one.", "docs/prior_work.md"),
        "2": ("done" if (man["status"] == "ok").all() else "in progress",
              f"{int((man['status'] == 'ok').sum()):,} of {len(man):,} listed camera, map and index files are in place.", "data/manifests"),
        "3": ("done" if froze else "in progress",
              f"{n['pass']} checks passed, {n['fail']} failed" + (f", {n['open']} still running." if n["open"] else "."), "results/practice"),
        "4": ("done" if froze else "next", "The rules are fixed." if froze else "Until then the rules may still change, so nobody may look at the results.",
              "preregistration.md"),
    }
    out = []
    for key, title, state in names:
        s, text, src = done.get(key, ("waiting" if state == "pending" else state, "", "STATUS.md"))
        if key == "10" and state == "pending" and (ROOT / "paper/main.typ").exists():
            s, text, src = "started", "A draft of the paper exists.", "paper/main.typ"
        out.append({"n": int(key), "name": plain.get(key, title), "state": s, "text": text, "source": src})
    return out


def structure_tests() -> dict:
    d = load_json("results/practice/structures_diagnostics.json")["practice"]
    df = load_csv("results/practice/structures_recall_practice.csv")
    pn = load_json("results/paper_numbers.json")["reviewers"]
    names = {"block": "Block", "grid": "Grid of blocks", "lshape": "L-shape", "pad": "Flat disk", "road": "Straight road"}
    m_px = 35
    df = df[(df["contrast"].abs() - 0.3).abs() < 1e-6]
    detector = [{"name": label, "cells": [{"size": f"{int(s) * m_px:,} m", "found": round(float((g["recall_any"] * g["n"]).sum())),
                                          "of": int(g["n"].sum())} for s, g in df[df["type"] == t].groupby("long_side")]}
                for t, label in names.items()]
    reviewers = [{"name": label, "both": pn["round2_both"]["by_type"][t], "a": pn["R4"]["by_type_counts"][t],
                  "b": pn["R5"]["by_type_counts"][t]} for t, label in names.items()]
    b1, b2 = pn["round1_both"], pn["round2_both"]
    return {"detector": detector, "need": 0.5, "got": d["frac_0.0022"]["gate_recall"], "loose": d["frac_0.05"]["gate_recall"],
            "loose_tiles": d["frac_0.05"]["real_tiles_passing"], "tiles": d["n_real"], "reviewers": reviewers,
            "both": [{"found": b["fakes_found"], "fakes": b["fakes"], "wrong": b["random_real_flagged"], "real": b["random_real"]} for b in (b1, b2)],
            "source_detector": "results/practice/structures_recall_practice.csv", "source_gate": "results/practice/structures_diagnostics.json",
            "source_reviewers": "results/paper_numbers.json"}


def limits() -> dict:
    li, he, ga = (load_json(f"results/practice/{n}.json") for n in ("lights", "heat", "gamma"))
    labels = {"<50": "sharper than 50 m per pixel", "50-150": "50 to 150 m per pixel", "150-400": "150 to 400 m per pixel",
              ">400": "coarser than 400 m per pixel"}
    lamps = [{"name": labels[k], "photos": li["recall_by_class"]["m_px"][k]["frames"],
              "curve": [[float(p), v] for p, v in li["recall_by_class"]["m_px"][k].items() if p != "frames"]}
             for k in labels if k in li["recall_by_class"]["m_px"]]
    for lamp in lamps:
        lamp["half"] = next((p for p, v in lamp["curve"] if v >= 0.5), None)
    heat = []
    tier = he.get("tier_a", {})
    rep = tier.get("by_temperature", tier.get("haulani", {}).get("by_temperature", {}))
    for t in ("300", "400", "600", "1000"):
        row = {"celsius": int(t) - 273, "once_m2": he["by_phase"]["LAMO"]["area_m2_at_50pct"].get(t)}
        cells = [(float(a.removesuffix(" m2")), v["recall"]) for a, v in rep.get(t, {}).items()]
        row["twice_m2"] = next((a for a, r in cells if r >= 0.5), None)
        heat.append(row)
    out = {"lamps": lamps, "lamps_all": [[float(p), v] for p, v in li["recall"].items()], "lamp_photos": li["status"]["ok"],
           "lamps_source": "results/practice/lights.json", "heat": heat, "heat_scans": he["cubes_used"],
           "heat_source": "results/practice/heat.json",
           "gamma": [[x["amplitude_cps_at_385km"], x["recovered_fraction"]] for x in ga["fakes"]],
           "gamma_background": ga["phases"]["CSH"]["mean_rate_cps"], "gamma_source": "results/practice/gamma.json"}
    if exists("results/practice/phase6_selftest_gamma.json"):
        p6 = load_json("results/practice/phase6_selftest_gamma.json")
        out["gamma_scan"] = [[f["amplitude_cps_at_385km"], f["recovered"]["recall"]] for f in p6["scan"]["fakes"]]
        out["gamma_fixed"] = [[f["amplitude_cps_at_385km"], f["targeted"]["recall"]] for f in p6["fixed_point"]["fakes"]]
        out["gamma_fixed_place"] = p6["point"]["name"]
        out["gamma_p6_source"] = "results/practice/phase6_selftest_gamma.json"
    areas = {k: v for k, v in li.get("tier_a", {}).get("areas", {}).items() if k == "practice"}
    if exists("results/practice/stack_sensitivity_haulani.csv"):
        s = load_csv("results/practice/stack_sensitivity_haulani.csv")
        s = s[(s["kind"] == "change") & (s["factor"] == 1) & s["contrast"].abs().isin([0.05, 0.15, 0.3])]
        share = s.groupby(["size_px", s["contrast"].abs()])["recovered"].mean().unstack()
        out["changes"] = [{"metres": int(size) * 32, "found": [round(float(v), 3) for v in row]} for size, row in share.iterrows()]
        out["changes_steps"] = [float(c) for c in share.columns]
        out["changes_source"] = "results/practice/stack_sensitivity_haulani.csv"
    if areas:
        out["lamps_repeat"] = [[float(p), v["recall"]] for p, v in areas["practice"]["by_power"].items()]
    return out


def claims() -> dict:
    c = load_json("results/practice/claims_validation.json")
    n = load_json("results/practice/claims_c2_controls.json")
    out = {"pyramids": [c["pyramids"]["flagged"], c["pyramids"]["n"]], "domes": [c["domes"]["flagged"], c["domes"]["n"]],
           "controls": n["n_valid"], "source": "results/practice/claims_validation.json",
           "controls_source": "results/practice/claims_c2_controls.json"}
    if unsealed:
        out["verdicts"] = claim_verdicts()
    return out


def radio() -> dict:
    from radio import TYPICAL_RMS_MJY, eirp_w, thermal_mjy
    from radio_public import vlass_limit

    s = load_csv("results/radio_snapshots.csv")
    s = s[s["target"] == "Ceres"]
    v = load_csv("results/radio_vlass_snapshots.csv")
    v = v[v["target"] == "Ceres"]
    m = load_csv("results/radio_vlass_measured.csv")
    control = m[m["target"] != "Ceres"]
    rms, band = float(control["rms_mjy"].median()), float(control["band_mhz"].median())
    found = set(load_json("results/radio_catalogue_completeness.json"))
    rows = []
    images = load_csv("results/radio_images.csv") if unsealed and exists("results/radio_images.csv") else None
    for r in s.itertuples():
        noise = TYPICAL_RMS_MJY[r.freq_mhz]
        flux = max(5 * noise - thermal_mjy(r.delta_au, r.freq_mhz), 0)
        row = {"survey": r.survey, "date": r.mid_utc, "mhz": r.freq_mhz, "au": round(r.delta_au, 2),
               "watts": float(f"{eirp_w(r.delta_au, flux, r.bandwidth_mhz * 1e6):.3g}"), "measured": False, "login": True,
               "note": "A public source list also covers this one." if str(r.sbid) in found or r.sbid == 21383 else ""}
        if images is not None and "image_eirp_lim_w" in images:
            hit = images[(images["target"] == "Ceres") & (images["sbid"] == r.sbid)]["image_eirp_lim_w"].dropna()
            if len(hit):
                row |= {"watts": float(hit.iloc[0]), "measured": True, "login": False}
        rows.append(row)
    for r in v.itertuples():
        row = {"survey": "VLASS", "date": r.mid_utc, "mhz": 3000.0, "au": round(r.delta_au, 2),
               "watts": vlass_limit(r.delta_au, rms, band)["eirp_lim_w"], "measured": False, "login": False, "note": ""}
        if unsealed and "eirp_lim_w" in m:
            hit = m[(m["target"] == "Ceres") & (m["obs_id"] == r.obs_id)]["eirp_lim_w"].dropna()
            if len(hit):
                row |= {"watts": float(hit.iloc[0]), "measured": True}
        rows.append(row)
    planets = control[control["target"].isin(["Saturn", "Mars", "Uranus", "Neptune"])]
    others = control[~control["target"].isin(["Saturn", "Mars", "Uranus", "Neptune"])]
    return {"rows": sorted(rows, key=lambda r: r["date"]), "vlass_noise_mjy": round(rms, 3),
            "planets_found": int((planets["snr"] >= 10).sum()), "planets": int(len(planets)),
            "planet_snr": [round(float(planets["snr"].min())), round(float(planets["snr"].max()))],
            "empty_found": int((others["snr"] >= 5).sum()), "empty": int(len(others)),
            "source": "results/radio_snapshots.csv, results/radio_vlass_snapshots.csv, results/radio_vlass_measured.csv"}


def study_areas() -> list[dict]:
    from frames import AHUNA_LATLON, AREAS, OCCATOR_BOX, REGION_KM

    seal = not unsealed
    why = ("Results here stay closed until the search rules are frozen. If we looked first, we could bend the rules, "
           "even without meaning to, until something turned up.")
    box = [("Ahuna Mons box", AREAS["ahuna"], seal, "The main target. Every map tile here will be looked at."),
           ("Occator box", OCCATOR_BOX, seal, "The second target: the crater with the bright spots."),
           ("Haulani box", AREAS["haulani"], False, "Practice ground. The tools were tried out here."),
           ("Ikapati box", AREAS["ikapati"], False, "Practice ground for the heat search.")]
    out = [{"name": n, "box": list(b), "sealed": s, "text": t + (" " + why if s else ""), "source": "src/frames.py"} for n, b, s, t in box]
    out.append({"name": "Ahuna region", "circle": [*AHUNA_LATLON, REGION_KM], "sealed": seal, "source": "src/frames.py",
                "text": f"Everything within {REGION_KM:.0f} km of Ahuna Mons." + (" " + why if seal else "")})
    return out


def check_layers(layers: list[dict]) -> int:
    """Refuse to write a result layer with a point inside a sealed area. Returns the number checked."""
    n = 0
    for lay in layers:
        if lay["group"] != "practice" and lay["id"] != "controls":
            continue
        p = np.array([[q[1], q[0]] for q in lay["points"]], float).reshape(-1, 2)
        if not unsealed and is_sealed(p[:, 0], p[:, 1]).any():
            raise RuntimeError(f"layer {lay['id']} holds a point in a sealed area")
        n += len(p)
    return n



def practice_tiles() -> dict:
    """The scored practice tiles for the Tiles tab. Practice tiles are a salted-hash 5% sample of global
    tiles and exclude the sealed areas by construction; this also asserts that none is sealed, and drops
    any that is. Sealed-area tiles are only counted, never listed."""
    def keep(rel, cols):
        if not exists(rel):
            return None
        t = load_csv(rel)
        return t[[c for c in cols if c in t.columns]] if cols else t

    sc = keep("data/scores/practice.csv", ["tile_id", "lat_c", "lon_c", "d1_z", "d2_z", "d3_z"])
    if sc is None:
        return {}
    tab = keep("data/tiles/tiles_global.csv", ["tile_id", "practice", "source"])
    if tab is not None:
        tab["practice"] = tab["practice"].astype(str).str.lower() == "true"
        tab = tab[tab["practice"]]
        sc = sc.merge(tab, on="tile_id", how="inner")
    n_all = len(sc)
    sc = drop_sealed(sc.rename(columns={"lat_c": "lat", "lon_c": "lon"}))
    dropped = n_all - len(sc)  # centres within 300 km of the summit but outside the gazetteer-centre radius
    assert not is_sealed(sc["lat"], sc["lon"]).any(), "a sealed practice tile survived the filter"

    rev: dict[str, list[str]] = {}
    for key, fs in (("key_round1", ("practice_r1", "practice_r3")), ("key_round2", ("practice2_r4", "practice2_r5"))):
        k = load_csv(f"results/practice/reviews/{key}.csv")[["blind_id", "tile_id"]]
        for f in fs:
            r = load_csv(f"results/practice/reviews/{f}.csv").rename(columns={"tile_id": "blind_id"})[["blind_id", "class"]]
            for row in k.merge(r, on="blind_id").itertuples():
                rev.setdefault(row.tile_id, []).append(f"{f}: {row._3}")

    fakes: dict[str, str] = {}
    fk = keep("data/fakes/practice.csv", None)
    if fk is not None and len(fk) and "tile_id" in fk.columns:
        pass  # only used for tiles already in the sealed-free scored set
        for tid, g in fk.groupby("tile_id"):
            parts = []
            for col in ("type", "size", "contrast"):
                if col in g.columns:
                    parts.append(f"{col}: " + ", ".join(str(v) for v in g[col].unique()[:4]))
            fakes[str(tid)] = f"{len(g)} planted (" + "; ".join(parts) + ")"

    rows = []
    for t in sc.itertuples():
        rows.append({
            "id": t.tile_id, "lat": round(float(t.lat), 3), "lon": round(float(t.lon), 3),
            "r1": round(float(t.d1_z), 2) if pd.notna(t.d1_z) else None,
            "r2": round(float(t.d2_z), 2) if pd.notna(t.d2_z) else None,
            "r3": round(float(t.d3_z), 2) if pd.notna(t.d3_z) else None})
    df = pd.DataFrame(rows)
    for src_c, dst in (("r1", "d1"), ("r2", "d2"), ("r3", "d3")):
        df[dst] = df[src_c]
        df[src_c] = df[src_c].rank(pct=True).round(4)
    df["hlat"] = 256 / 2 / 234.372785
    df["hlon"] = df["hlat"] / np.cos(np.radians(df["lat"].clip(-80, 80)))
    df["hlat"] = df["hlat"].round(4)
    df["hlon"] = df["hlon"].clip(upper=5).round(4)
    out_rows = []
    for r in df.itertuples():
        d = {"id": r.id, "lat": r.lat, "lon": r.lon, "d1": r.d1, "d2": r.d2, "d3": r.d3,
             "r1": float(r.r1) if pd.notna(r.r1) else None, "r2": float(r.r2) if pd.notna(r.r2) else None,
             "r3": float(r.r3) if pd.notna(r.r3) else None, "hlat": float(r.hlat), "hlon": float(r.hlon)}
        if r.id in rev:
            d["reviews"] = ";".join(rev[r.id])
        if r.id in fakes:
            d["fakes"] = fakes[r.id]
        out_rows.append(d)
    sealed_counts = []
    for rel, name, box in (("data/tiles/tiles_ahuna.csv", "Ahuna Mons box", None), ("data/tiles/tiles_occator.csv", "Occator box", (15.0, 25.0, 235.0, 245.0))):
        if exists(rel):
            t = load_csv(rel)
            if box:
                t = t[t["lat_c"].between(box[0], box[1]) & t["lon_c"].between(box[2], box[3])]
            sealed_counts.append({"name": name, "tiles": int(len(t))})
    if tab is not None:
        sealed_counts.append({"name": "Ahuna region (300 km)", "tiles": 3262, "source": "preregistration.md section 10 (3,262 review tiles)"})
    return {"rows": out_rows, "shown": len(out_rows), "sealed_count": 0, "dropped": dropped, "sealed_counts": sealed_counts,
            "source": "data/scores/practice.csv, data/tiles/tiles_global.csv"}

def export_data(maps: dict) -> None:
    layers = map_layers()
    photos, registration, coverage = photo_layer()
    layers.append(photos)
    layers += practice_layers()
    if unsealed:
        layers += main_layers()
    n = check_layers(layers)
    gates = checks()
    data = {
        "maps": maps, "areas": study_areas(), "layers": layers, "coverage": coverage, "registration": registration,
        "checks": gates, "phases": phases(gates), "structures": structure_tests(), "limits": limits(), "claims": claims(),
        "radio": radio(), "sealed": not unsealed, "tiles": practice_tiles(),
        "practice_label": PRACTICE,
    }
    git = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()  # noqa: E731
    newest = max((t for r, t in used.items() if r.startswith(("results/", "docs/", "data/proj", "data/lights", "data/vir"))))
    iso = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")  # noqa: E731
    data["export"] = {"made": iso(datetime.now(timezone.utc).timestamp()), "newest_data": iso(newest), "commit": git("rev-parse", "--short", "HEAD"),
                      "inputs": {k: iso(v) for k, v in sorted(used.items())}}
    write_js("data", "CERES_DATA", data)
    print(f"{n} result points checked, none in a sealed area" if not unsealed else f"{n} result points, unsealed")


def main() -> None:
    global unsealed
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-only", action="store_true", help="keep the exported maps, refresh layers and findings")
    ap.add_argument("--unseal", action="store_true", help=f"include the main results (needs the tag {FREEZE_TAG})")
    args = ap.parse_args()
    if args.unseal and not frozen():
        ap.error(f"the tag {FREEZE_TAG} does not exist: the main results stay sealed")
    unsealed = args.unseal
    meta = OUT / "maps.json"
    export_data(json.loads(meta.read_text()) if args.data_only and meta.exists() else export_maps())


if __name__ == "__main__":
    main()
