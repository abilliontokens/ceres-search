"""Phase 7: candidate checks, tiers and cut-flows for every stream.

Streams and their inputs (practice set without --open-main, main set with it):
    structures  merged reviewer file from `sheets.py merge` (--reviews)
    lights      data/lights/candidates_<set>.csv and results/<set>/lights.json
    heat        data/vir/candidates_<set>.csv
    glints      results/<set>/stack_glint_<area>.csv       (stack.py glint)
    change      results/<set>/stack_change_<area>.csv      (stack.py change)
    colour      results/<set>/stack_colour_<area>.csv      (stack.py colour)
    gamma       results/gamma/main.json; practice: the HAMO scan, split into its two time halves
    radio       results/radio_images.csv, radio_*_catalogue.csv, radio_vlass_measured.csv and
                radio_racsmid_*.csv (whichever are present); practice: the placebo asteroids

Tiers (plan Phase 7 as decided for the freeze, with the reviewer-gate fallback of the lab notebook):
    A  structures: candidate only when both reviewers say 'artificial-looking'; then artificial-looking in
       >= 2 usable frames whose sun azimuths differ by >= MIN_AZ_DIFF, shadow heights from those frames within
       30%, seam check agrees, size >= 3 px, adjudicator (third agent, third model) 'artificial-looking'.
       Usable frame: registered within 1 px, feature >= 4 camera px long, local incidence < 75 deg and
       >= 90% valid pixels at the spot. Labels in other frames are 'seen, not counted', for and against.
       lights: PSF-like at the same DTM ground point in 2 frames both <= 60 m/px, or in 3 frames all
       <= 150 m/px (each pair matched, not sunlit); other repeats are Tier B. heat: flagged in >= 2 cubes
       from different dates. gamma: above the global threshold and >= 2 sigma in both halves. radio: >= 5
       sigma at Ceres and < 3 sigma in every reference epoch (at least one); routes without reference
       epochs (catalogue, RACS-mid) are limit-only and never reach Tier A.
       change and glints (Main's rule; stack.py computes every test, this script only reads its columns):
       change: (1) confirmed in a third frame, (2) step test over all usable frames (>= 2 dates before
       and >= 2 after, the normalised values do not overlap), (3) not relief (abs Spearman of the residual
       with the angles <= 0.6, not within 2 px of a strong DTM slope break). glints: (1) point-like in the
       raw frame in >= 2 frames at one ground point, (2) not a permanent bright spot (other frames within
       2 sigma), (3) detector positions >= 3 px apart. Both: (4) score above the strongest Haulani item
       passing (1)-(3) (results/practice/stack_bars.json); passing (1)-(3) only is 'B, as strong as the
       practice background'. A test that lacks frames gives 'B, not testable'. On Haulani itself the Tier A
       count of both streams is zero by construction (nothing beats its own maximum); the informative
       practice numbers are the counts passing (1)-(3). For the background these items are merged into
       places (single linkage within 1 km, same on both sides; item counts are printed next to place
       counts). The expected number of places in a main area is the Haulani place count scaled by searched
       ground and by exposure (pairs/frames times km2); both are printed and the Poisson probability uses
       the larger. Glint rows and dossiers also give the number of independent frame pairs (no shared
       date) in which their place passed (1)-(3), as a description only. Change dossiers are written only
       for places passing (1) and (2), plus step-untestable ones; the rest stay table rows (counted in the
       cut-flow).
    B  the same evidence seen once (one usable frame), smaller than 3 px, heights not measurable,
       adjudicator 'unclear' or missing, or a check that could not be done. Structures seen in sharp
       (<= 40 m/px) usable frames of >= 2 dates under one Sun, with no usable frame under another Sun,
       are 'B, lighting-limited'.
    C  explained: the dossier's lookalike_verdict (docs/lookalikes.md) or artifact_verdict is filled in,
       the adjudicator gives a natural class, or (structures) the feature is marked not visible in a usable
       frame where >= 90% of 20 planted copies nearby are found by the matched filter and the real spot
       stays below the threshold. Otherwise that frame is 'absent but not testable' and changes nothing.
Tiles flagged by one reviewer only are listed in the cut-flow ('one reviewer only'), never candidates.
In main runs, items from practice frames or cubes leave the chain and go to practice_items_<stream>.csv,
never above Tier B.

Repeats match when the ground distance is at most
    radius_km + radius_px * (pixel of the coarser item) + height_km * (tan e1 + tan e2)
(the last term: parallax of positions computed on the ellipsoid), and, for one camera, the two
detector positions are at least min_det_sep_px apart. The expected number of chance repeats comes from
shifting every frame's items by its own random offset (TRIALS times) and counting again.

Each candidate gets a dossier folder in data/dossiers/<set>/<area>/<stream>/<id>/: covering frames from
the index with the sun azimuth at the point, stack.py cutouts where frames are projected, mosaic and DTM
relief, shadow heights and the single-frame seam check (structures), colour clusters, VIR cubes and the
spectrum of a 1 km spot against its surroundings (spectra.py, --max-spectra budget), and verdict.txt,
which a reviewer fills in and this script never overwrites.

Usage (on the server, from the repo root):
    .venv/bin/python src/candidates.py lights --area global
    .venv/bin/python src/candidates.py structures --area haulani --reviews data/review_keys/dryrun_merged.csv
    .venv/bin/python src/candidates.py all --area ahuna --open-main --reviews data/review_keys/ahuna_merged.csv
Output: results/<set>/candidates/<area>/cutflow_<stream>.csv, tiers_<stream>.csv, summary.json.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from frames import AHUNA_LATLON, AREAS, REGION_KM
from pds import DATA, R_KM, ROOT, gc_km

STREAMS = ("structures", "lights", "heat", "glints", "change", "colour", "gamma", "radio")
AREA_CHOICES = ("haulani", "ahuna", "region", "occator", "global")
CLOSED = ("ahuna", "region", "occator")  # blind until the freeze (region: within 300 km of Ahuna)
OCCATOR_CRATER = (15.0, 25.0, 235.0, 245.0)  # tiles.OCCATOR_BOX
TRIALS = 200
SEED = 20261226
MIN_AZ_DIFF = 20.0        # degrees between the sun azimuths of two frames that count as different
HEIGHT_TOL = 0.30         # plan 3.7
SEAM_AZ = 30.0            # frames lit within this azimuth of the mosaic are used for the seam check
SEAM_R = 0.5              # high-passed mosaic and frame must correlate this well around the feature
SHADOW_Z = -2.0           # shadow pixel: this many robust sigma below the crop median
NIGHT_INC = 100.0         # plan 3.8: local incidence on the HAMO DTM
# Lights Tier A (AuditPower, from practice false-source densities): the same DTM point in 2 frames both
# <= LIGHT_FINE_M or 3 frames all <= LIGHT_MID_M; expected chance Tier A over the main frames 0.10 at k = 4 (0.16 at k = 5).
# A plain 2-frame rule over all frames would expect 577 chance pairs (543 from XMO3 at 711 m/px).
LIGHT_FINE_M = 60.0
LIGHT_MID_M = 150.0
COVER_MAX_M_PX = 1000.0   # covering frames listed in a dossier
FRAME_MAX_M_PX = 40.0     # "sharp" frame for structures (as the Ahuna review sheets)
USABLE_PX = 4.0           # usable frame: the feature is at least this many camera px long there,
USABLE_MAX_INC = 75.0     # local incidence at the spot below this,
USABLE_VALID = 0.90       # and this share of valid pixels in a SPOT_WIN window around it (residual <= 1 px too)
SPOT_WIN = 17             # grid px (32 m) around the feature for the valid-pixel share
# Absence test (a usable frame marked visible = n): copies of the feature planted at ABSENCE_SPOTS nearby
# spots of the same frame, at camera resolution, found by a matched filter at MF_Z (z of the filter response
# against the crop's own response distribution). Absence is evidence only when >= ABSENCE_RECALL of the
# copies are found and the real spot stays below MF_Z.
MF_Z = 5.0                # Haulani practice, 110 frames, 1,793 spots: false alarms 0.42% (worst template 0.67%)
ABSENCE_SPOTS = 20
ABSENCE_RECALL = 0.90
CROP_PX = 81              # camera px, side of the crop around the spot
SPOT_RING = (10, 35)      # camera px from the real spot to the planted copies
HP_SIGMA = 4.0            # camera px, background removed before the matched filter
NATURAL = {"crater", "crater chain or pits", "boulder or block", "fracture, graben or ridge", "mass wasting",
           "bright deposit", "dark deposit", "dome, mound or hill", "smooth plain", "image artifact", "shadow effect"}
VERDICT_KEYS = ("lookalike_verdict", "artifact_verdict", "feature_px", "size_px", "contrast", "height_m",
                "adjudicator_class")


@dataclass(frozen=True)
class Match:
    """Ground-distance limit of two items of different frames (see the module docstring)."""
    radius_km: float = 0.0
    radius_px: float = 0.0
    height_km: float = 0.0
    min_det_sep_px: float = 0.0


# Defaults from measured position errors. FC: relative SPICE error of two unregistered frames (Haulani
# registration shifts, 818 frames, AuditPower) in coarser-frame px: p95 2.80, p99 3.53, p99.9 4.29, max 5.6,
# plus about 0.5 px peak-pixel rounding; Main fixed k = 4. lights.py ground points on the HAMO DTM agree with ISIS
# phocube-on-DTM to 6 m (median); items without a DTM point stay on the ellipsoid (1.7 km median off at
# night) and get height_km x tan(emission). Two detections at one detector spot (< 3 px) in one camera
# are a hot pixel, not a repeat (FC21B0101119/0101121). VIR is scaled from FC by the angular pixel
# (250 vs 93 microrad); VIR-to-FC alignment is not measured. Stack outputs are registered
# (residual <= 0.57 grid px), positions in reduced px.
MATCH = {
    "lights": Match(radius_px=4.0, height_km=2.0, min_det_sep_px=3.0),
    "heat": Match(radius_px=2.0),
    "glints": Match(),  # stack.py already merges detections into ground spots
    "change": Match(),  # and blobs into places
    "colour": Match(radius_px=2.0),
}


# --- cut-flow ---------------------------------------------------------------------------------------

class CutFlow:
    """Rows of (step, n_in, removed, n_out, reason). kind: start, cut, group, note, tier."""

    def __init__(self, stream: str):
        self.stream, self.rows = stream, []

    def _add(self, kind, step, n_in, removed, n_out, reason=""):
        self.rows.append({"stream": self.stream, "kind": kind, "step": step, "n_in": n_in, "removed": removed,
                          "n_out": n_out, "reason": reason})

    def start(self, step: str, n: int, reason: str = "") -> None:
        self._add("start", step, n, 0, n, reason)

    def upstream(self, step: str, removed: int, reason: str) -> None:
        """A cut the producing script already made; only its count is known."""
        n = self.rows[-1]["n_out"]
        self._add("cut", step, n, removed, n - removed, reason)

    def cut(self, df: pd.DataFrame, keep, step: str, reason: str) -> pd.DataFrame:
        keep = np.asarray(keep, bool)
        self._add("cut", step, len(df), int((~keep).sum()), int(keep.sum()), reason)
        return df[keep].reset_index(drop=True)

    def group(self, n_in: int, n_out: int, step: str, reason: str) -> None:
        self._add("group", step, n_in, n_in - n_out, n_out, reason)

    def note(self, step: str, n, reason: str) -> None:
        self._add("note", step, None, None, n, reason)

    def tiers(self, tiers: pd.Series) -> None:
        n, first = len(tiers), tiers.astype(str).str[0]
        for t in "ABC":
            self._add("tier", f"Tier {t}", n, None, int((first == t).sum()), "")
        why = {"B, lighting-limited": "seen in sharp frames under one Sun only; frames under another Sun show it below 4 px",
               "B, not testable": "a test of the rule lacks frames",
               "B, as strong as the practice background": "passes (1)-(3), score not above the Haulani bar"}
        for sub, reason in why.items():
            if (tiers == sub).any():
                self.note(f"of Tier B: {sub[3:]}", int((tiers == sub).sum()), reason)

    def frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.rows, columns=["stream", "kind", "step", "n_in", "removed", "n_out", "reason"])


def cutflow_consistent(cf: pd.DataFrame) -> bool:
    """Each step starts where the previous one ended, removals add up, tiers add up to the last count."""
    chain = cf[cf["kind"].isin(["start", "cut", "group"])].reset_index(drop=True)
    if chain.empty or chain.loc[0, "kind"] != "start":
        return False
    ok = all(chain.loc[i, "n_in"] == chain.loc[i - 1, "n_out"] for i in range(1, len(chain)))
    ok &= bool((chain["n_in"] - chain["removed"] == chain["n_out"]).all())
    tiers = cf[cf["kind"] == "tier"]
    return ok and (tiers.empty or int(tiers["n_out"].sum()) == int(chain["n_out"].iloc[-1]))


# --- places -----------------------------------------------------------------------------------------

def in_box(lat, lon, box) -> np.ndarray:
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    return (lat >= box[0]) & (lat <= box[1]) & ((lon - box[2]) % 360.0 <= box[3] - box[2])


def zone(lat, lon) -> np.ndarray:
    """'ahuna box', 'ahuna region', 'occator', 'haulani' or 'global' per point (NaN position: global)."""
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    out = np.full(lat.shape, "global", object)
    out[in_box(lat, lon, AREAS["haulani"])] = "haulani"
    out[in_box(lat, lon, OCCATOR_CRATER)] = "occator"
    out[gc_km(lat, lon, *AHUNA_LATLON) <= REGION_KM] = "ahuna region"
    out[in_box(lat, lon, AREAS["ahuna"])] = "ahuna box"
    return out


def closed(lat, lon) -> np.ndarray:
    from lights import blind_mask

    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    return blind_mask(lat, lon) | in_box(lat, lon, OCCATOR_CRATER)


def area_cuts(df: pd.DataFrame, cf: CutFlow, area: str, open_main: bool) -> pd.DataFrame:
    z = zone(df["lat"], df["lon"]) if len(df) else np.array([], object)
    df = df.assign(zone=z)
    if area == "region":
        df = cf.cut(df, df["zone"] == "ahuna region", "area region",
                    "outside the Ahuna region (300 km around the summit, outside the Ahuna box)")
    elif area != "global":
        df = cf.cut(df, df["zone"].str.startswith(area), f"area {area}",
                    "outside the area" + (" (Ahuna box and the 300 km region)" if area == "ahuna" else ""))
    if not open_main:
        df = cf.cut(df, ~closed(df["lat"], df["lon"]), "blind areas", "Ahuna region/box or Occator: closed until the freeze")
    return df


def unit(lat, lon) -> np.ndarray:
    a, b = np.radians(np.asarray(lat, float)), np.radians(np.asarray(lon, float))
    return np.stack([np.cos(a) * np.cos(b), np.cos(a) * np.sin(b), np.sin(a)], -1)


def latlon(v: np.ndarray) -> tuple[float, float]:
    v = v / np.linalg.norm(v)
    return float(np.degrees(np.arcsin(np.clip(v[2], -1, 1)))), float(np.degrees(np.arctan2(v[1], v[0])) % 360.0)


def offset(lat, lon, dist_km, bearing_rad):
    """Destination points on the sphere."""
    p, d = np.radians(lat), np.asarray(dist_km) / R_KM
    q = np.arcsin(np.sin(p) * np.cos(d) + np.cos(p) * np.sin(d) * np.cos(bearing_rad))
    dl = np.arctan2(np.sin(bearing_rad) * np.sin(d) * np.cos(p), np.cos(d) - np.sin(p) * np.sin(q))
    return np.degrees(q), (np.asarray(lon) + np.degrees(dl)) % 360.0


def sun_az_el(lat, lon, sun_lat, sun_lon):
    """Azimuth towards the Sun (clockwise from north) and elevation, sphere model, vectorised."""
    a, b = np.radians(lat), np.radians(sun_lat)
    d = np.radians(np.asarray(sun_lon) - lon)
    az = np.degrees(np.arctan2(np.sin(d) * np.cos(b), np.cos(a) * np.sin(b) - np.sin(a) * np.cos(b) * np.cos(d))) % 360
    el = np.degrees(np.arcsin(np.clip(np.sin(a) * np.sin(b) + np.cos(a) * np.cos(b) * np.cos(d), -1, 1)))
    return az, el


def az_diff(a, b):
    return np.abs((np.asarray(a) - np.asarray(b) + 180.0) % 360.0 - 180.0)


# --- matching -----------------------------------------------------------------------------------------

def limits_km(df: pd.DataFrame, i, j, m: Match) -> np.ndarray:
    res = df["res_m"].to_numpy(float) / 1000.0
    lim = m.radius_km + m.radius_px * np.maximum(res[i], res[j])
    if m.height_km:  # parallax_emi: emission angle of items still on the ellipsoid, 0 for DTM ground points
        t = np.tan(np.radians(df["parallax_emi" if "parallax_emi" in df else "emi"].to_numpy(float)))
        lim = lim + m.height_km * (t[i] + t[j])
    return lim


def match_pairs(df: pd.DataFrame, m: Match, lat=None, lon=None) -> tuple[np.ndarray, np.ndarray]:
    """Index pairs (i < j) of items of different frames within the limit."""
    if len(df) < 2:
        return np.empty(0, int), np.empty(0, int)
    lat = df["lat"].to_numpy(float) if lat is None else lat
    lon = df["lon"].to_numpy(float) if lon is None else lon
    xyz = unit(lat, lon) * R_KM
    res = df["res_m"].to_numpy(float) / 1000.0
    reach = m.radius_km + m.radius_px * res.max()
    if m.height_km:
        reach += 2 * m.height_km * np.tan(np.radians(df["emi"].to_numpy(float))).max()
    pairs = cKDTree(xyz).query_pairs(reach, output_type="ndarray")
    if not len(pairs):
        return np.empty(0, int), np.empty(0, int)
    i, j = pairs[:, 0], pairs[:, 1]
    d = np.linalg.norm(xyz[i] - xyz[j], axis=1)
    frame = df["frame"].to_numpy()
    ok = (d <= limits_km(df, i, j, m)) & (frame[i] != frame[j])
    if m.min_det_sep_px and {"camera", "line", "samp"} <= set(df.columns):
        cam, ln, sm = df["camera"].to_numpy(), df["line"].to_numpy(float), df["samp"].to_numpy(float)
        same_spot = (cam[i] == cam[j]) & (np.hypot(ln[i] - ln[j], sm[i] - sm[j]) < m.min_det_sep_px)
        ok &= ~same_spot
    return i[ok], j[ok]


def groups_of(df: pd.DataFrame, m: Match, lat=None, lon=None) -> np.ndarray:
    i, j = match_pairs(df, m, lat, lon)
    g = coo_matrix((np.ones(len(i)), (i, j)), shape=(len(df), len(df)))
    return connected_components(g, directed=False)[1]


def count_repeats(df: pd.DataFrame, g: np.ndarray, repeat, m: Match) -> int:
    """Groups that satisfy the stream's repeat rule (only groups of two or more items can)."""
    multi = np.bincount(g)[g] >= 2
    return int(sum(bool(repeat(x, m)) for _, x in df[multi].groupby(g[multi])))


def chance_repeats(df: pd.DataFrame, m: Match, repeat, trials: int = TRIALS, seed: int = SEED) -> dict:
    """Repeat groups after shifting every frame's items by its own random offset (uniform over an annulus
    of 3 to 30 times the median match limit, so true repeats separate and the local density is kept)."""
    if len(df) < 2:
        return {"expected": 0.0, "p95": 0.0, "trials": trials, "offset_km": None}
    k = np.arange(len(df))
    r_in = 3.0 * float(np.median(limits_km(df, k, k, m)))
    r_out = 10.0 * r_in
    rng = np.random.default_rng(seed)
    frames, inv = np.unique(df["frame"].to_numpy(), return_inverse=True)
    counts = []
    for _ in range(trials):
        dist = np.sqrt(rng.uniform(r_in**2, r_out**2, len(frames)))[inv]
        bearing = rng.uniform(0, 2 * np.pi, len(frames))[inv]
        lat, lon = offset(df["lat"].to_numpy(float), df["lon"].to_numpy(float), dist, bearing)
        counts.append(count_repeats(df.assign(lat=lat, lon=lon), groups_of(df, m, lat, lon), repeat, m))
    return {"expected": round(float(np.mean(counts)), 2), "p95": float(np.percentile(counts, 95)),
            "trials": trials, "offset_km": [round(r_in, 2), round(r_out, 2)]}


def n_frames(g: pd.DataFrame) -> int:
    return int(g["frame"].nunique())


def heat_dates(g: pd.DataFrame) -> int:
    return int(pd.to_datetime(g["time"]).dt.date.nunique())



def light_repeat(g: pd.DataFrame, m: Match) -> str | None:
    """Tier A repeat of a light: two directly matched sources in frames both <= LIGHT_FINE_M, or three
    sources in three frames all <= LIGHT_MID_M, each pair matched. Only sources with a DTM ground point
    count (no DTM point: grazing view or DTM gap, the position is not trusted; such matches stay Tier B)."""
    if "on_dtm" in g:
        g = g[g["on_dtm"].astype(bool)]
    fine = g[g["res_m"] <= LIGHT_FINE_M].reset_index(drop=True)
    if len(match_pairs(fine, m)[0]):
        return f"same ground point in 2 frames <= {LIGHT_FINE_M:g} m/px"
    mid = g[g["res_m"] <= LIGHT_MID_M].reset_index(drop=True)
    i, j = match_pairs(mid, m)
    adj = {(a, b) for a, b in zip(i, j)} | {(b, a) for a, b in zip(i, j)}
    for a, b in zip(i, j):
        if any((a, c) in adj and (b, c) in adj for c in range(len(mid))):
            return f"same ground point in 3 frames <= {LIGHT_MID_M:g} m/px"
    return None


REPEAT = {
    "lights": lambda g, m: light_repeat(g, m) is not None,
    "heat": lambda g, m: heat_dates(g) >= 2,
}

# Practice background of the change and glint rules: Haulani items passing tests (1)-(3), scaled by the
# searched ground area.
BAR_FILE = ROOT / "results" / "practice" / "stack_bars.json"


def stack_bar(stream: str) -> float:
    """Test (4): the score of the strongest Haulani item passing (1)-(3), written by stack.py."""
    return float(json.loads(BAR_FILE.read_text())[{"glints": "glint"}.get(stream, stream)])


STACK_STEPS = {
    "change": [("pass_third", "(1) confirmed in a third frame"),
               ("pass_step", "(2) step test over all usable frames (>= 2 dates before and after, no overlap)"),
               ("pass_relief", "(3) not relief (abs Spearman <= 0.6, no DTM slope break within 2 px)")],
    "glints": [("pass_repeat", "(1) point-like in the raw frame in >= 2 frames"),
               ("pass_background", "(2) not a permanent bright spot (other frames within 2 sigma)"),
               ("pass_detector", "(3) detector positions >= 3 px apart")],
}


def stack_step_notes(stream: str, items: pd.DataFrame, cf: CutFlow) -> None:
    """Counts left after each test of the rule, in order (the items stay: failures are tiered B or C)."""
    keep = np.ones(len(items), bool)
    for col, label in STACK_STEPS[stream]:
        keep &= items[col].astype(str).str.lower().isin(["true", "1"]).to_numpy()
        cf.note(f"passing {label}", int(keep.sum()), "items stay in the table; failures are tiered B or C")
    bar = stack_bar(stream)
    cf.note("passing (4) score above the Haulani bar", int((keep & (items["score"].to_numpy(float) > bar)).sum()),
            f"bar {bar:.3g} = strongest Haulani item passing (1)-(3); on Haulani itself this count is zero "
            "by construction, so the informative practice number is the count passing (1)-(3)")


def stack_tier(stream: str, r: dict, bar: float) -> tuple[str, str]:
    """Tests (1)-(4) of the change and glint rules from stack.py's columns (one row per place/spot)."""
    yes = lambda k: str(r[k]).strip().lower() in ("true", "1")
    if stream == "change":
        if not yes("pass_third"):
            return "B", f"not confirmed in a third frame ({r['status']})"
        if not yes("step_testable"):
            return "B, not testable", "step test: too few dates before or after"
        if not yes("pass_step"):
            return "B", "step test: before and after values overlap"
        if not yes("pass_relief"):
            return "C", (f"follows the relief (abs Spearman {float(r['relief_rho']):.2f} with the angles"
                         + (", at a DTM slope break)" if yes("slope_break") else ")"))
    else:
        if not yes("pass_repeat"):
            return "B", f"point-like in {int(r['n_point_like'])} raw frame(s)"
        if not yes("background_testable"):
            return "B, not testable", "no other usable frame of the spot"
        if not yes("pass_background"):
            return "C", (f"natural bright spot: {float(r['other_median_z']):.1f} sigma over its surroundings "
                         f"in {int(r['n_other'])} other frames")
        if not yes("pass_detector"):
            return "B", "same detector position (< 3 px apart)"
    assert yes("pass_all"), f"{stream}: tests (1)-(3) pass but pass_all is false"
    if float(r["score"]) > bar:
        return "A", f"tests (1)-(3) pass, score {float(r['score']):.2f} > Haulani bar {bar:.2f}"
    return "B, as strong as the practice background", f"score {float(r['score']):.2f} <= Haulani bar {bar:.2f}"


def scale_background(n_bg: int, obs: int, area_bg: float, area_tgt: float,
                     exposure_bg: float | None, exposure_tgt: float | None) -> dict:
    """Expected count in the target from n_bg background items, scaled by searched ground (km2) and by
    exposure (sum over used pairs/frames of searched km2). The Poisson probability of at least obs uses
    the larger expectation. With no background cases (n_bg = 0) the expectation is 0 and the probability
    is not defined (None), never 0. This is the exact computation of the main run; the practice self-test
    below runs it on two halves of Haulani."""
    from scipy.stats import poisson

    by_area = n_bg * area_tgt / area_bg
    by_exposure = None if (exposure_bg is None or exposure_tgt is None or not exposure_bg) \
        else n_bg * exposure_tgt / exposure_bg
    exp = max(v for v in (by_area, by_exposure) if v is not None)
    return {"observed": obs, "background_count": n_bg, "expected_by_area": round(by_area, 2),
            "expected_by_exposure": None if by_exposure is None else round(by_exposure, 2),
            "expected_background": round(exp, 2),
            "expected_from": "the larger of area and exposure" if by_exposure is not None
            else "area only (exposure_km2 missing in stack.py cut-flow)",
            "poisson_p_at_least": None if n_bg == 0 else float(poisson.sf(obs - 1, exp)),
            "poisson_p_note": "not defined (no practice cases)" if n_bg == 0 else ""}


# Items passing (1)-(3) are counted as places for the background: single-linkage merge within this
# great-circle distance (a chain of items each within it is one place). Chosen after seeing the Haulani
# spots; any radius from 0.7 to 2.8 km gives the same practice counts (glint 4 items -> 2 places,
# change 6 -> 6). Tiers, bar and dossiers stay per item.
PLACE_MERGE_KM = 1.0


def passing_1_3(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["pass_all"].astype(str).str.lower().isin(["true", "1"]).to_numpy()]


def merge_places(lat, lon, radius_km: float = PLACE_MERGE_KM) -> np.ndarray:
    """Single-linkage place labels: items within radius_km great-circle distance share a place,
    chains included."""
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    if not len(lat):
        return np.zeros(0, int)
    chord = 2 * R_KM * np.sin(radius_km / (2 * R_KM))
    pairs = cKDTree(unit(lat, lon) * R_KM).query_pairs(chord, output_type="ndarray")
    g = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(len(lat), len(lat)))
    return connected_components(g, directed=False)[1]


def count_1_3(df: pd.DataFrame) -> dict:
    """Items passing (1)-(3) and the places they form (PLACE_MERGE_KM)."""
    p = passing_1_3(df)
    return {"items": len(p), "places": int(len(np.unique(merge_places(p["lat"], p["lon"]))))}


def frame_date(product: str) -> str:
    """yyDDD from an FC product name (FC21B0062828_16112173245F1B -> 16112)."""
    return product.split("_")[1][:5]


def independent_pairs(products) -> int:
    """Number of frame pairs, among the given ';'-joined pairs, that share no date with each other
    (greedy). A description for the reviewer, not a rule."""
    pairs = sorted({frozenset(frame_date(p) for p in str(s).split(";")) for s in products}, key=sorted)
    used, n = set(), 0
    for pr in pairs:
        if not pr & used:
            used |= pr
            n += 1
    return n


def place_table(stream: str, items: pd.DataFrame) -> pd.DataFrame:
    """Places of the items passing (1)-(3): position, items and, for glints, independent frame pairs."""
    p = passing_1_3(items).reset_index()
    lab = merge_places(p["lat"], p["lon"])
    rows = []
    for u in np.unique(lab):
        g = p[lab == u]
        lat, lon = latlon(unit(g["lat"], g["lon"]).sum(0))
        row = {"place": int(u), "lat": round(lat, 5), "lon": round(lon, 5), "items": len(g), "index": list(g["index"])}
        if stream == "glints":
            row["independent_pairs"] = independent_pairs(g["products"])
        rows.append(row)
    return pd.DataFrame(rows, columns=["place", "lat", "lon", "items", "index"] +
                        (["independent_pairs"] if stream == "glints" else []))


def stack_key(files: list[Path], key: str) -> float | None:
    """Sum of one number over stack.py's cut-flow JSONs; None when any file lacks the key."""
    vals = [json.loads(p.with_name(p.stem + "_cutflow.json").read_text()).get(key) for p in files]
    return None if any(v is None for v in vals) else float(sum(vals))


def stack_background(stream: str, items: pd.DataFrame, area: str, open_main: bool) -> dict:
    """Places passing (1)-(3) here against the Haulani places, scaled by scale_background. Item counts
    are reported next to the place counts."""
    kind = {"glints": "glint"}.get(stream, stream)
    here = [p for p in stack_file(kind, area, open_main) if p.exists()]
    c = count_1_3(items)
    out = {"pass_1_3_items": c["items"], "pass_1_3_places": c["places"], "place_merge_km": PLACE_MERGE_KM,
           "searched_km2": round(stack_key(here, "searched_km2"), 1), "exposure_km2": stack_key(here, "exposure_km2")}
    if open_main:
        prac = [p for p in stack_file(kind, "haulani", False) if p.exists()]
        h = count_1_3(pd.concat([pd.read_csv(p) for p in prac], ignore_index=True))
        out |= {"haulani_pass_1_3_items": h["items"], "haulani_pass_1_3_places": h["places"], **scale_background(
            h["places"], c["places"], stack_key(prac, "searched_km2"), out["searched_km2"],
            stack_key(prac, "exposure_km2"), out["exposure_km2"])}
    return out


def background_selftest() -> dict:
    """Practice check of the main-run scaling, without main data: Haulani split at one third of its
    longitude width (west third against east two thirds, and back). Searched area and exposure are split
    in the same thirds, which assumes the searched share is the same in both parts. Writes
    results/practice/background_selftest.json."""
    lon0, lon1 = AREAS["haulani"][2], AREAS["haulani"][3]
    split = lon0 + (lon1 - lon0) / 3
    out = {"split_lon": split, "note": "searched km2 and exposure split in the same thirds as the box"}
    for stream in ("change", "glints"):
        items = load_stack(stream, "haulani", False, CutFlow(stream))
        files = [p for p in stack_file({"glints": "glint"}.get(stream, stream), "haulani", False) if p.exists()]
        area, exposure = stack_key(files, "searched_km2"), stack_key(files, "exposure_km2")
        west, east = items["lon"] < split, items["lon"] >= split
        c = {"west_third": count_1_3(items[west]), "east_two_thirds": count_1_3(items[east])}
        n = {k: v["places"] for k, v in c.items()}
        frac = {"west_third": 1 / 3, "east_two_thirds": 2 / 3}
        row = {"items": {"west_third": int(west.sum()), "east_two_thirds": int(east.sum())},
               "pass_1_3_items": {k: v["items"] for k, v in c.items()}, "pass_1_3_places": n,
               "place_merge_km": PLACE_MERGE_KM}
        for bg, tgt in (("west_third", "east_two_thirds"), ("east_two_thirds", "west_third")):
            row[f"{bg}_as_background"] = scale_background(
                n[bg], n[tgt], area * frac[bg], area * frac[tgt],
                None if exposure is None else exposure * frac[bg],
                None if exposure is None else exposure * frac[tgt])
        out[stream] = row
    path = ROOT / "results" / "practice" / "background_selftest.json"
    path.write_text(json.dumps(out, indent=1))
    return out


def change_dossier(r) -> bool:
    """A change place gets a dossier only when it passes steps (1) and (2), or its step test cannot run
    (the other thousands of places stay table rows with tier and reason)."""
    yes = lambda k: str(r[k]).strip().lower() in ("true", "1")
    return yes("pass_third") and (yes("pass_step") or not yes("step_testable"))


# --- tiers --------------------------------------------------------------------------------------------

def cand_id(stream: str, lat: float, lon: float) -> str:
    return f"{stream}_{lat:+08.4f}_{lon:08.4f}"


def explained(v: dict) -> str | None:
    """The recorded explanation of a dossier verdict, if any."""
    look = (v.get("lookalike_verdict") or "").strip()
    if look and look.lower() != "none":
        return f"look-alike: {look}"
    art = (v.get("artifact_verdict") or "").strip()
    if art.lower().startswith("artifact"):
        return art
    return None


def tier_point(stream: str, g: pd.DataFrame, v: dict, m: Match) -> tuple[str, str]:
    if (why := explained(v)):
        return "C", why
    if stream == "lights":
        if (rep := light_repeat(g, m)):
            return "A", rep
        n = n_frames(g)
        return "B", (f"seen in {n} frames, not a Tier A repeat (needs 2 frames <= {LIGHT_FINE_M:g} m/px "
                     f"or 3 frames <= {LIGHT_MID_M:g} m/px)") if n >= 2 else "seen in one frame"
    if stream in ("glints", "change"):
        return stack_tier(stream, g.iloc[0].to_dict(), stack_bar(stream))
    if stream == "heat":
        n = heat_dates(g)
        return ("A", f"flagged on {n} dates") if n >= 2 else ("B", f"{g['frame'].nunique()} cube(s) from one date")
    if stream == "colour":
        return "B", "the plan has no Tier A rule for colour"
    raise ValueError(stream)


def tier_gamma(r: dict, halves: tuple[str, str], v: dict) -> tuple[str, str]:
    if (why := explained(v)):
        return "C", why
    s = [r[f"sigma_{h}"] for h in halves]
    if min(s) >= 2:
        return "A", f"above the global threshold, {s[0]:.1f} and {s[1]:.1f} sigma in the two halves"
    return "B", f"{s[0]:.1f} and {s[1]:.1f} sigma in the two halves"



def tier_gamma_targeted(t: dict) -> tuple[str, str] | None:
    """Fixed-position test (gamma.py 'ahuna', passes_ts_9): TS >= 9 gives at most Tier B, never Tier A.
    Below 9 there is no candidate row; the cut-flow still reports the test."""
    if not t["passes_ts_9"]:
        return None
    return "B", f"targeted excess at {t['name']}: TS {t['ts']:.1f} >= 9 at the fixed position (Tier B at most)"

def tier_radio(r: dict, v: dict) -> tuple[str, str]:
    if (why := explained(v)):
        return "C", why
    if r["route"] not in ("image", "vlass"):
        return "B", f"limit-only ({r['route']} route: no reference-epoch fluxes)"
    if not r.get("reference_epochs"):
        return "B", "no reference epoch"
    if r["reference_max_snr"] < 3:
        return "A", f"{r['snr']:.1f} sigma, reference epochs below 3 sigma"
    return "B", f"reference epoch at {r['reference_max_snr']:.1f} sigma"


def yes(s: pd.Series) -> pd.Series:
    return s.astype(str).str.strip().str.lower().str.startswith("y")


def no(s: pd.Series) -> pd.Series:
    return s.astype(str).str.strip().str.lower().str.startswith("n")


def max_az_pair(f: pd.DataFrame) -> tuple[float, list[str]]:
    """Largest sun-azimuth difference between two of the frames, and their products."""
    if len(f) < 2:
        return math.nan, []
    az = f["sun_az"].to_numpy(float)
    d = az_diff(az[:, None], az[None, :])
    i, j = np.unravel_index(np.argmax(d), d.shape)
    return float(d[i, j]), [f["product"].iloc[i], f["product"].iloc[j]]


def lighting(frames: pd.DataFrame, size_px: float) -> pd.DataFrame:
    """Adds obj_px (the feature's long side in camera pixels of each frame), usable (registered within 1 px,
    feature >= USABLE_PX long, local incidence < USABLE_MAX_INC and >= USABLE_VALID valid pixels at the
    spot) and counted: 'counted' for an artificial-looking label in a usable frame, 'seen, not counted'
    for one in an unusable frame."""
    f = frames.copy()
    f["obj_px"] = (size_px * f["grid_m"].astype(float) / f["m_px"].astype(float)).round(2)
    f["usable"] = ((f["residual_px"].astype(float) <= 1.0) & (f["obj_px"] >= USABLE_PX)
                   & (f["spot_inc"].astype(float) < USABLE_MAX_INC) & (f["valid_frac"].astype(float) >= USABLE_VALID))
    seen = yes(f["artificial"]) & ~no(f["visible"])
    f["counted"] = np.where(seen & f["usable"], "counted", np.where(seen, "seen, not counted", ""))
    return f


def lighting_summary(frames: pd.DataFrame) -> dict:
    """Largest azimuth difference over all frames and over usable frames, with the feature size there."""
    out = {}
    for key, f in (("all", frames), ("usable", frames[frames["usable"]] if "usable" in frames else frames.iloc[:0])):
        d, pair = max_az_pair(f)
        out[f"max_az_diff_{key}"] = round(d, 1) if np.isfinite(d) else None
        out[f"obj_px_at_max_az_{key}"] = [float(frames.set_index("product").loc[p, "obj_px"]) for p in pair] \
            if pair and "obj_px" in frames else []
    return out


def tier_structure(r: dict, frames: pd.DataFrame, v: dict) -> tuple[str, str]:
    """frames: one row per projected clear frame (product, time, m_px, grid_m, residual_px, spot_inc,
    valid_frac, sun_az, height_m, the reviewer's visible / artificial y/n, and absence: the result of the
    planted-copy test for usable frames marked not visible). Only usable frames count, for and against."""
    if (why := explained(v)):
        return "C", why
    adj = (v.get("adjudicator_class") or "").strip()
    if adj in NATURAL:
        return "C", f"adjudicator: {adj}"
    size = (v.get("size_px") or "").strip()
    if not size:
        return "B", "size not measured"
    f = lighting(frames, float(size))
    absent = f[f["usable"] & no(f["visible"])]
    test = absent["absence"].astype(str) if "absence" in absent else pd.Series("", absent.index)
    gone = absent[test == "evidence"]
    if len(gone):
        return "C", (f"absent in {len(gone)} usable frame(s) where planted copies were found: "
                     + ", ".join(f"{p} ({n:.1f} px)" for p, n in zip(gone["product"], gone["obj_px"])))
    why = []
    if float(size) < 3:
        why.append("smaller than 3 px")
    art = f[f["counted"] == "counted"]
    d_art = max_az_pair(art)[0]
    limited = False
    if len(art) < 2:
        why.append(f"artificial-looking in {len(art)} usable frame(s)")
    elif not d_art >= MIN_AZ_DIFF:
        sharp = art[art["m_px"].astype(float) <= FRAME_MAX_M_PX]
        other = f[f["usable"] & (az_diff(f["sun_az"].to_numpy(float)[:, None],
                                         sharp["sun_az"].to_numpy(float)[None, :]).min(1, initial=360.0) >= MIN_AZ_DIFF)]
        limited = pd.to_datetime(sharp["time"]).dt.date.nunique() >= 2 and other.empty
        why.append("lighting-limited: seen in sharp usable frames of different dates under one Sun; no usable "
                   f"frame under another Sun" if limited else
                   f"usable frames showing it differ by less than {MIN_AZ_DIFF:g} deg in sun azimuth")
    if len(art) >= 2:
        from stack import heights_consistent

        if not heights_consistent(art["height_m"].tolist(), HEIGHT_TOL):
            why.append("heights not measurable or not within 30%")
    if r.get("seam") != "agrees" and (v.get("artifact_verdict") or "").strip().lower() != "none":
        why.append(f"seam check: {r.get('seam')}")
    if not adj:
        why.append("no adjudicator label")
    elif adj != "artificial-looking":
        why.append(f"adjudicator: {adj}")
    notes = []
    if len(absent) > len(gone):
        notes.append(f"absent but not testable in {len(absent) - len(gone)} usable frame(s)")
    if (f["counted"] == "seen, not counted").any():
        notes.append(f"seen, not counted in {int((f['counted'] == 'seen, not counted').sum())} unusable frame(s)")
    tier = "B, lighting-limited" if limited else ("B" if why else "A")
    return tier, "; ".join(why + notes) or "all structure checks pass"


# --- verdict files ------------------------------------------------------------------------------------

VERDICT_TEMPLATE = """# Verdict for {cid}. Fill in after looking at this folder; candidates.py reads it and never overwrites it.
# lookalike_verdict: the row of docs/lookalikes.md that explains the item, or none.
lookalike_verdict:
# artifact_verdict: 'artifact: <reason>' when single frames show a mosaic seam or image artifact, else none.
artifact_verdict:
# spectra.json is evidence only: it never raises a tier, and it supports a look-alike above only together
# with a natural spectrum below 3.2 um (never the 3.95 um band alone).
# Structures only. feature_px: line,samp of the feature in the mosaic tile when the automatic pick (checks.json) is wrong.
feature_px:
# size_px: long side of the feature in mosaic pixels. adjudicator_class: the adjudicator's rubric class.
size_px:
adjudicator_class:
# contrast, height_m: of the feature, for the absence test (empty: contrast from the mosaic, height from the
# counted frames' shadows, else 0).
contrast:
height_m:
# Also for structures, in frames.csv: 'visible' y/n and 'artificial' y/n per frame, 'shadow_px' where the
# automatic length is wrong. visible = n in a usable frame runs the planted-copy absence test (column absence);
# only 'evidence' there makes it Tier C. Labels in unusable frames are listed as 'seen, not counted'.
"""


def read_verdict(folder: Path | None) -> dict:
    p = folder / "verdict.txt" if folder else None
    if not p or not p.exists():
        return {}
    out = {}
    for line in p.read_text().splitlines():
        key, sep, val = line.partition(":")
        if sep and not line.startswith("#") and key.strip() in VERDICT_KEYS:
            out[key.strip()] = val.strip()
    return out


# --- stream loaders -------------------------------------------------------------------------------------

def set_name(open_main: bool) -> str:
    return "main" if open_main else "practice"


def load_lights(open_main: bool, cf: CutFlow) -> pd.DataFrame:
    """lights.py sources; in the main set, also the sources of frames labelled practice (flagged). Positions
    are the HAMO DTM ground points where lights.py found one, else the ellipsoid points."""
    kind = set_name(open_main)
    summary = json.loads((ROOT / "results" / kind / "lights.json").read_text())
    parts = [(summary, DATA / "lights" / f"candidates_{kind}.csv", False)]
    if open_main:
        parts.append((summary["practice_frames"], DATA / "lights" / "candidates_main_practice_frames.csv", True))
    found = sum(int(s["sources"]) + int(s["sources_dropped_hot"]) for s, _, _ in parts)
    hot = sum(int(s["sources_dropped_hot"]) for s, _, _ in parts)
    df = pd.concat([pd.read_csv(p).assign(practice=flag) for _, p, flag in parts], ignore_index=True)
    cf.start("sources found by lights.py", found, "5 sigma, FWHM 0.8-3 px, centre <= 70% of 3x3")
    cf.upstream("detector hot pixel", hot, "within 1 px of a pixel above 5 sigma in >= 3 practice frames")
    assert cf.rows[-1]["n_out"] == len(df), "lights.json and the candidate tables disagree"
    dtm = np.isfinite(df["lat_dtm"]) if "lat_dtm" in df else pd.Series(False, df.index)
    df = df.assign(lat_ellipsoid=df["lat"], lon_ellipsoid=df["lon"], frame=df["product"],
                   camera=df["product"].str[:3], res_m=df["res"], on_dtm=dtm,
                   parallax_emi=np.where(dtm, 0.0, df["emi"]))
    if dtm.any():
        df.loc[dtm, "lat"], df.loc[dtm, "lon"] = df.loc[dtm, "lat_dtm"], df.loc[dtm, "lon_dtm"]
    cf.note("ground points on the HAMO DTM", int(dtm.sum()),
            "the rest stay on the ellipsoid and match with the height_km parallax term")
    return df


def dtm_local_incidence(lat, lon, res_m, sun_lat, sun_lon) -> np.ndarray:
    """Local incidence (degrees) at ground points on the HAMO DTM: the DTM is box-smoothed over the point's
    pixel (res_m) before the normal is taken; the Sun is the direction of the sub-solar point. NaN where the
    DTM has gaps. Importable: the same rule is applied to found sources, planted lamps and coverage."""
    from geometry import surface
    from tiles import Maps, _window_wrap

    lat, lon, res_m, sun_lat, sun_lon = np.broadcast_arrays(*(np.asarray(x, float) for x in
                                                              (lat, lon, res_m, sun_lat, sun_lon)))
    maps = Maps()
    out = np.full(lat.shape, np.nan)
    for k in np.ndindex(lat.shape):
        source = "global_equ" if abs(lat[k]) <= 60 else ("global_north" if lat[k] > 0 else "global_south")
        dtm = maps[source][1]
        g = dtm.grid
        line, samp = (int(round(float(v))) for v in g.to_pix(lat[k], lon[k]))
        h = max(1, int(round(res_m[k] / g.m_per_px / 2)))
        n = h + 2
        l0, s0 = line - n, samp - n
        win = _window_wrap(dtm, l0, l0 + 2 * n + 1, s0, s0 + 2 * n + 1) if g.kind == "equ" \
            else dtm.window(l0, l0 + 2 * n + 1, s0, s0 + 2 * n + 1)
        if not np.isfinite(win).all():
            continue
        win = ndimage.uniform_filter(win, 2 * h + 1, mode="nearest")
        _, nrm = surface(win, g, l0, s0)
        out[k] = float(np.degrees(np.arccos(np.clip(nrm[n, n] @ unit(sun_lat[k], sun_lon[k]), -1, 1))))
    return out


def night_rule(lat, lon, res_m, sun_lat, sun_lon) -> np.ndarray:
    """Plan 3.8 at the DTM point: True where local incidence on the HAMO DTM > NIGHT_INC (or a DTM gap)."""
    return ~(dtm_local_incidence(lat, lon, res_m, sun_lat, sun_lon) <= NIGHT_INC)


def cut_lights(df: pd.DataFrame, cf: CutFlow) -> pd.DataFrame:
    from frames import index

    if "sunlit" in df:
        lit = df["sunlit"].astype(str).str.lower().eq("true").to_numpy()
        df = cf.cut(df, ~lit, "sunlit terrain (shadow ray)",
                    "lights.py: nothing on the HAMO DTM blocks the Sun from the ground point")
    sun = index().drop_duplicates("product").set_index("product").loc[df["product"], ["sun_lat", "sun_lon"]]
    inc = dtm_local_incidence(df["lat"], df["lon"], df["res_m"], sun["sun_lat"], sun["sun_lon"]) \
        if len(df) else np.array([])
    df = df.assign(dtm_inc=inc)
    return cf.cut(df, ~(inc <= NIGHT_INC), "night rule (local incidence on the DTM)",
                  f"local incidence on the HAMO DTM <= {NIGHT_INC:g} deg at the DTM point (plan 3.8; "
                  "lights.py masks on the ellipsoid)")


def vir_times() -> pd.Series:
    from vir_heat import VOLUMES, cube_list

    return pd.concat([cube_list(v) for v in VOLUMES]).drop_duplicates("product").set_index("product")["time"]


def load_heat(open_main: bool, cf: CutFlow) -> pd.DataFrame:
    """vir_heat.py flagged pixels; in the main set, also those of cubes labelled practice (flagged)."""
    parts = [(DATA / "vir" / f"candidates_{set_name(open_main)}.csv", False)]
    if open_main:
        parts.append((DATA / "vir" / "candidates_main_practice_cubes.csv", True))
    df = pd.concat([pd.read_csv(p).assign(practice=flag) for p, flag in parts], ignore_index=True)
    cf.start("flagged pixels", len(df), "dT above the 99.99th percentile in >= 2 touching pixels, or the 99.999th")
    return df.assign(frame=df["product"], time=df["product"].map(vir_times()))


def spots_heat(df: pd.DataFrame, cf: CutFlow) -> pd.DataFrame:
    """Touching flagged pixels of one cube become one spot, at its hottest pixel."""
    out = []
    for _, g in df.groupby("product"):
        ln, sm = g["line"].to_numpy(), g["samp"].to_numpy()
        img = np.zeros((ln.max() - ln.min() + 1, sm.max() - sm.min() + 1), bool)
        img[ln - ln.min(), sm - sm.min()] = True
        lab = ndimage.label(img, structure=np.ones((3, 3)))[0][ln - ln.min(), sm - sm.min()]
        for u in np.unique(lab):
            s = g[lab == u]
            best = s.loc[s["dT"].idxmax()]
            out.append(best.to_dict() | {"n_pix": len(s)})
    spots = pd.DataFrame(out, columns=list(df.columns) + ["n_pix"])
    cf.group(len(df), len(spots), "pixels to spots", "touching pixels of one cube")
    return spots


def stack_file(kind: str, area: str, open_main: bool) -> list[Path]:
    areas = ["haulani"] if not open_main else ["ahuna", "occator"]
    if area != "global":
        areas = [a for a in areas if a == area]
    return [ROOT / "results" / set_name(open_main) / f"stack_{kind}_{a}.csv" for a in areas]


def load_stack(stream: str, area: str, open_main: bool, cf: CutFlow) -> pd.DataFrame | None:
    from stack import grid_of

    files = [p for p in stack_file({"glints": "glint"}.get(stream, stream), area, open_main) if p.exists()]
    if not files:
        return None
    df = pd.concat([pd.read_csv(p).assign(stack_area=p.stem.rsplit("_", 1)[1]) for p in files], ignore_index=True)
    m = {a: grid_of(a).m_per_px for a in df["stack_area"].unique()}
    if "factor" in df:
        df["res_m"] = df["factor"] * df["stack_area"].map(m)
    if stream in ("glints", "change"):
        # Stack's table leaves out some classes; their counts are in stack_<kind>_<area>_cutflow.json.
        key = "raw" if stream == "glints" else "status"
        counts: dict[str, int] = {}
        for p in files:
            for k, n in json.loads(p.with_name(p.stem + "_cutflow.json").read_text())[key].items():
                counts[k] = counts.get(k, 0) + int(n)
        if stream == "glints":
            det = pd.concat([pd.read_csv(p.with_name(p.name.replace("stack_glint_", "stack_glint_detections_")))
                             for p in files], ignore_index=True)
            kept = set(det["raw"].astype(str))
            cf.start("excesses over the stack fit (z >= 8, <= 16 px)", sum(counts.values()), "stack.py glint")
        else:
            kept = set(df["status"].astype(str))
            cf.start("change places (blobs merged across pairs)", sum(counts.values()), "stack.py change")
        for k, n in counts.items():
            if k not in kept and not k.startswith("error"):
                cf.upstream(f"stack.py: {k}", n, f"left out of the stack table ({key} = {k})")
        if stream == "glints":
            assert cf.rows[-1]["n_out"] == len(det), "glints: detection table and its cut-flow disagree"
            cf.group(len(det), len(df), "ground spots (stack.py)", "detections of one ground spot merged")
            df["frame"] = df.index.astype(str)  # one row per spot; its frames are in 'products'
            return cf.cut(df, df["n_point_like"] >= 1, "raw-frame rule",
                          "no detection point-like in the raw frame (lights.py rule: cosmic ray or extended)")
        assert cf.rows[-1]["n_out"] == len(df), "change: stack table and its cut-flow disagree"
        df["frame"] = df.index.astype(str)  # one row per place already; no further grouping
        return cf.cut(df, df["status"] != "refuted", "further frames", "refuted by further frames")
    df["frame"] = df["set"]
    cf.start("colour clusters", len(df), ">= 4 px above the Haulani 99.99th percentile of the distance")
    return df


def group_points(stream: str, df: pd.DataFrame, cf: CutFlow, m: Match) -> list[pd.DataFrame]:
    g = groups_of(df, m)
    parts = [df[g == u] for u in np.unique(g)] if len(df) else []
    cf.group(len(df), len(parts), "same ground point",
             f"items of different frames within {m.radius_km:g} km + {m.radius_px:g} px"
             + (f" + {m.height_km:g} km x (tan e1 + tan e2)" if m.height_km else "")
             + (f", detector positions >= {m.min_det_sep_px:g} px apart" if m.min_det_sep_px else ""))
    return parts


def gamma_items(open_main: bool, cf: CutFlow) -> tuple[pd.DataFrame, tuple[str, str], float, dict | None]:
    if open_main:
        from frames import AHUNA_LATLON

        res = json.loads((ROOT / "results" / "gamma" / "main.json").read_text())
        thr = res["threshold_ts"]
        peaks = pd.DataFrame(res.get("candidates", []))
        cf.start("peaks above the global threshold", len(peaks), f"TS > {thr} (99th percentile of 200 time shifts)")
        t = res.get("ahuna")
        targeted = None if t is None else {"name": "Ahuna", "lat": AHUNA_LATLON[0], "lon": AHUNA_LATLON[1],
                                            "ts": t["ts"], "passes_ts_9": bool(t["passes_ts_9"])}
        return peaks.rename(columns={"lon_e": "lon"}), ("CSL", "CXL"), thr, targeted
    return gamma_practice(cf)


def gamma_practice(cf: CutFlow) -> tuple[pd.DataFrame, tuple[str, str], float, dict]:
    """Practice analogue of the LAMO/XMO1 halves: the HAMO scan against its own threshold, with the
    two halves in time as the independent sets. Closed areas are masked before peaks are picked.
    The fixed-position test runs at Haulani's centre as the Ahuna stand-in."""
    import gamma as G

    thr = json.loads((ROOT / "results" / "practice" / "gamma.json").read_text())["threshold_ts"]
    phases, _, mus, _ = G.prepare(["CSH"], G.read_epg())
    lat, lon = G.grid()
    V = [(ph.live * (ph.y - mu) / mu)[:, None] for ph, mu in zip(phases, mus)]
    U, info = G.score(phases, mus, V, lat, lon)
    ts, a = (x[:, 0] for x in G.to_ts(U, info.sum(axis=0)))
    ts[closed(lat, lon)] = 0.0
    ph = phases[0]
    h = len(ph.y) // 2
    halves = [replace(ph, name=f"CSH{k + 1}", y=ph.y[s], live=ph.live[s], moving=ph.moving[s], fixed=ph.fixed[s],
                      lat=ph.lat[s], lon=ph.lon[s], dist=ph.dist[s])
              for k, s in enumerate((slice(0, h), slice(h, None)))]
    peaks = pd.DataFrame(G.candidates(lat, lon, ts, a, thr, halves))
    cf.start("peaks above the practice threshold", len(peaks),
             f"HAMO scan outside the closed areas, TS > {thr} (practice shuffles); highest TS {ts.max():.1f}")
    t, _, _ = G.exact_ts(phases, 5.76, 10.77)  # Haulani gazetteer centre, the Ahuna stand-in
    targeted = {"name": "Haulani (stand-in)", "lat": 5.76, "lon": 10.77, "ts": t, "passes_ts_9": t >= 9}
    return peaks.rename(columns={"lon_e": "lon"}), ("CSH1", "CSH2"), thr, targeted


def radio_items(open_main: bool, cf: CutFlow) -> pd.DataFrame:
    """Snapshot measurements from every radio route whose file is present: ASKAP images and catalogue
    (radio.py), VLASS measured cutouts and the RACS-mid1 catalogue route (radio_public.py). Only the
    image and VLASS routes carry reference epochs and can reach Tier A; catalogue routes are limit-only."""
    res = ROOT / "results"
    targets = ["Ceres"] if open_main else ["Vesta", "Pallas", "Hygiea"]
    routes = [  # (file, route, id column, snr column, status column)
        ("radio_images.csv", "image", "sbid", "snr", "status"),
        ("radio_ceres_catalogue.csv" if open_main else "radio_controls_catalogue.csv", "catalogue", "sbid",
         "catalogue_snr", "catalogue_status"),
        ("radio_vlass_measured.csv", "vlass", "obs_id", "snr", "status"),
        ("radio_racsmid_all.csv" if open_main else "radio_racsmid_controls.csv", "racsmid", "sbid", "snr",
         "status"),
    ]
    rows, present = [], []
    for name, route, id_col, snr_col, status_col in routes:
        if not (res / name).exists():
            continue
        present.append(name)
        d = pd.read_csv(res / name)
        for r in d[d["target"].isin(targets)].to_dict("records"):
            rows.append(r | {"route": route, "sbid": r.get(id_col), "snr": r.get(snr_col),
                             "measured": r.get(status_col) == "used"})
    df = pd.DataFrame(rows, columns=["target", "sbid", "field", "mid_utc", "route", "measured", "snr",
                                     "reference_epochs", "reference_max_snr"])
    cf.start("snapshot measurements", len(df),
             f"{', '.join(targets)}; inputs present: {', '.join(present) if present else 'none'}")
    df = cf.cut(df, df["measured"].astype(bool), "measured", "no image (CASDA login) or no usable catalogue")
    return cf.cut(df, pd.to_numeric(df["snr"], errors="coerce") >= 5, "5 sigma", "below 5 sigma at the target")


def structure_items(reviews: Path, with_fakes: bool, cf: CutFlow, one_out: Path) -> pd.DataFrame:
    m = pd.read_csv(reviews, dtype={"blind_id": str})
    names = sorted(m["reviewer"].unique())
    if len(names) != 2:
        raise SystemExit(f"{reviews}: expected two reviewers, found {names}")
    flag = m.assign(art=m["class"].eq("artificial-looking"), cand=m["class"].isin(["artificial-looking", "unclear"]))
    per = flag.groupby("blind_id").agg(tile_id=("tile_id", "first"), kind=("kind", "first"), pick=("pick", "first"),
                                       n_art=("art", "sum"), n_cand=("cand", "sum"),
                                       classes=("class", lambda s: " | ".join(s.astype(str))),
                                       notes=("note", lambda s: " | ".join(s.fillna("").astype(str)))).reset_index()
    cf.start("reviewed tiles", len(per), f"reviewers {names[0]} and {names[1]}")
    if not with_fakes:
        per = cf.cut(per, per["kind"] == "real", "fakes", "planted fakes measure recall; they are not candidates")
    one = per[(per["n_cand"] >= 1) & (per["n_art"] < 2)]
    one.to_csv(one_out, index=False)
    cf.note("one reviewer only", len(one),
            f"artificial-looking or unclear by one reviewer, or unclear by both; listed in {one_out.name}, "
            "never candidates (the plan's either-reviewer rule is replaced)")
    per = cf.cut(per, per["n_art"] == 2, "both reviewers artificial-looking",
                 "gate fallback (lab notebook 2026-12-26): both reviewers must label it artificial-looking")
    return per


def tile_rows(tile_ids) -> pd.DataFrame:
    tables = [pd.read_csv(p) for p in sorted((DATA / "tiles").glob("tiles_*.csv"))]
    t = pd.concat(tables, ignore_index=True).drop_duplicates("tile_id")
    return t[t["tile_id"].isin(set(tile_ids))].set_index("tile_id")


# --- dossiers -------------------------------------------------------------------------------------------

class Dossier:
    """Writes the evidence folder of one candidate."""

    def __init__(self, root: Path, open_main: bool, max_cutouts: int, max_spectra: int = 40):
        from tiles import Maps

        self.root, self.open_main, self.maps = root, open_main, Maps()
        self.cutouts_left = max_cutouts
        self.spectra_left = max_spectra
        self._index = self._vir = self._resid = None
        self._colour: dict[str, pd.DataFrame] = {}

    # covering frames
    def frames_at(self, lat: float, lon: float) -> pd.DataFrame:
        from frames import index, overlaps

        if self._index is None:
            self._index = index().drop_duplicates("product")
        df = self._index[overlaps(self._index, (lat, lat, lon, lon)) & (self._index["m_px"] <= COVER_MAX_M_PX)]
        az, el = sun_az_el(lat, lon, df["sun_lat"].to_numpy(), df["sun_lon"].to_numpy())
        return df.assign(sun_az=np.round(az, 1), sun_el=np.round(el, 1))[
            ["product", "volume", "time", "filter", "m_px", "inc", "emi", "pha", "sun_az", "sun_el"]
        ].sort_values(["m_px", "time"]).reset_index(drop=True)

    def regional(self, lat: float, lon: float) -> str | None:
        """Regional DLR map containing the point and allowed in this set."""
        from tiles import REGIONAL_NAMES

        for a in REGIONAL_NAMES:
            if a in CLOSED and not self.open_main:
                continue
            g = self.maps[f"regional_{a}"][0].grid
            line, samp = (float(v) for v in g.to_pix(lat, lon))
            if 0 <= line < g.shape[0] and 0 <= samp < g.shape[1]:
                return a
        return None

    def context(self, folder: Path, lat: float, lon: float, size_km: float = 4.0) -> dict:
        """Mosaic and DTM around the point (regional DLR maps where present, else the global maps)."""
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from tiles import _cut

        reg = self.regional(lat, lon)
        source = f"regional_{reg}" if reg else ("global_equ" if abs(lat) <= 60 else
                                                ("global_north" if lat > 0 else "global_south"))
        mos, dtm = self.maps[source]
        row = {"lat_c": lat, "lon_c": lon}
        px = 128
        img, hgt = _cut(mos, row, px, size_km * 1000 / px), _cut(dtm, row, px, size_km * 1000 / px)
        out = {"maps": source}
        if np.isfinite(hgt).any():
            c = hgt[px // 2 - 2:px // 2 + 2, px // 2 - 2:px // 2 + 2]
            yy, xx = np.mgrid[:px, :px] - (px - 1) / 2
            ring = hgt[(np.hypot(yy, xx) > px * 0.25) & (np.hypot(yy, xx) <= px * 0.5)]
            gy, gx = np.gradient(hgt, size_km * 1000 / px)
            out |= {"height_m_above_470km": round(float(np.nanmean(c)), 1),
                    "relief_m_in_window": round(float(np.nanmax(hgt) - np.nanmin(hgt)), 1),
                    "height_above_ring_m": round(float(np.nanmean(c) - np.nanmedian(ring)), 1),
                    "slope_deg": round(float(np.degrees(np.arctan(np.nanmean(np.hypot(gx, gy)[px // 2 - 2:px // 2 + 2,
                                                                                         px // 2 - 2:px // 2 + 2])))), 1),
                    "dtm_m_per_px": round(dtm.grid.m_per_px, 1)}
        fig, ax = plt.subplots(1, 2, figsize=(8, 4.2))
        for a_, arr, cmap, title in ((ax[0], img, "gray", "mosaic"), (ax[1], hgt, "terrain", "DTM height (m)")):
            if np.isfinite(arr).any():
                lo, hi = np.nanpercentile(arr, [1, 99])
                im = a_.imshow(arr, cmap=cmap, vmin=lo, vmax=hi, interpolation="nearest")
                if cmap != "gray":
                    fig.colorbar(im, ax=a_, fraction=0.046)
            a_.plot(px / 2 - 0.5, px / 2 - 0.5, "r+", ms=12)
            a_.set_title(f"{title}, {size_km:g} km, north up", fontsize=8)
            a_.set_axis_off()
        fig.suptitle(f"{lat:.4f}, {lon:.4f} ({source})", fontsize=9)
        fig.tight_layout()
        fig.savefig(folder / "context.png", dpi=100)
        plt.close(fig)
        return out

    def cutout(self, folder: Path, lat: float, lon: float, size_km: float = 4.0) -> str:
        """All projected frames covering the point, through stack.py's cutout tool."""
        area = self.regional(lat, lon)
        if area is None or area == "ikapati" or not (DATA / "proj" / area / "index.csv").exists():
            return "no projected frames here"
        if self.cutouts_left <= 0:
            return f"skipped (--max-cutouts reached): stack.py cutout --area {area} --lat {lat:.5f} --lon {lon:.5f}"
        self.cutouts_left -= 1
        cmd = [sys.executable, str(ROOT / "src" / "stack.py"), "cutout", "--area", area, "--lat", f"{lat:.6f}",
               "--lon", f"{lon:.6f}", "--size-km", f"{size_km:g}", "--out", str(folder / "cutouts.png")]
        if area in CLOSED:
            cmd.append("--open-main")
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, env=os.environ | {"OMP_NUM_THREADS": "1"})
        return p.stdout.strip().splitlines()[-1] if p.returncode == 0 and p.stdout.strip() else \
            f"stack.py cutout failed: {(p.stderr or p.stdout).strip().splitlines()[-1:]}"

    def colour(self, lat: float, lon: float, area: str | None, km: float = 1.0) -> list[dict]:
        if area is None:
            return []
        if area not in self._colour:
            p = ROOT / "results" / ("practice" if area == "haulani" else "main") / f"stack_colour_{area}.csv"
            self._colour[area] = pd.read_csv(p) if p.exists() else pd.DataFrame(columns=["lat", "lon"])
        c = self._colour[area]
        near = c[gc_km(lat, lon, c["lat"].to_numpy(float), c["lon"].to_numpy(float)) <= km] if len(c) else c
        return near.to_dict("records")

    def vir(self, lat: float, lon: float) -> pd.DataFrame:
        """VIR IR cubes whose footprint box holds the point; dT at the nearest pixel where processed."""
        from frames import overlaps
        from vir_heat import VIR, VOLUMES, cube_list, residuals

        if self._vir is None:
            self._vir = pd.concat([cube_list(v) for v in VOLUMES], ignore_index=True)
            self._resid = {}
        df = self._vir[overlaps(self._vir, (lat, lat, lon, lon))]
        rows = []
        for r in df.to_dict("records"):
            out = {"product": r["product"], "volume": r["volume"], "time": r["time"]}
            if (VIR / "geo" / f"{r['product']}.npz").exists():
                if r["product"] not in self._resid:
                    c = residuals(r, not self.open_main)
                    self._resid[r["product"]] = None if c is None else \
                        {k: c[k] for k in ("lat", "lon", "dt", "t", "res", "use")}
                c = self._resid[r["product"]]
                if c is not None:
                    d = np.where(c["use"], gc_km(lat, lon, c["lat"], c["lon"]), np.inf)
                    k = np.unravel_index(np.argmin(d), d.shape)
                    if d[k] <= 2 * c["res"][k] / 1000:
                        out |= {"distance_km": round(float(d[k]), 3), "T_b": round(float(c["t"][k]), 2),
                                "dT": round(float(c["dt"][k]), 2), "pixel_m": round(float(c["res"][k]))}
            rows.append(out)
        return pd.DataFrame(rows, columns=["product", "volume", "time", "distance_km", "T_b", "dT", "pixel_m"])

    def spectra(self, folder: Path, lat: float, lon: float, items: pd.DataFrame,
                radius_km: float = 1.0) -> dict | str:
        """VIR spectrum of a 1 km spot against its surroundings (spectra.py), written to spectra.json.
        Descriptive evidence only: it never changes a tier. It may support a natural explanation (Tier C)
        only through a verdict.txt look-alike, and never through the 3.95 um band or anything beyond
        3.2 um alone. Spectra itself refuses blind points unless this run is --open-main.
        'Spectrally unusual': flagged cubes out of flag-tested cubes (XMO7 has no flag) with binomial
        probability < 0.01 at the measured chance rate of 0.42% per cube."""
        cmd = f"spectra.py spot {lat:.5f} {lon:.5f} {radius_km:g}" + (" --open-main" if self.open_main else "")
        if self.spectra_left <= 0:
            return f"skipped (--max-spectra reached): {cmd}"
        self.spectra_left -= 1
        from spectra import spot

        try:
            out = spot(lat, lon, radius_km, open_main=self.open_main)
        except (Exception, SystemExit) as e:  # a failed spectrum never changes a tier; the reason is recorded
            return f"spectra.py failed: {e}"
        (folder / "spectra.json").write_text(json.dumps(out, indent=1, default=str))
        from scipy.stats import binom

        cubes = out["cubes"]
        tested = [c for c in cubes if c.get("flag") is not None]
        n_flag = sum(bool(c["flag"]) for c in tested)
        p = float(binom.sf(n_flag - 1, len(tested), 0.0042)) if tested else None
        masked = max((c["masked_fraction_spot"] for c in cubes), default=None)
        ifov = [c["pixel_m"]["ifov_m"] for c in cubes if c.get("pixel_m", {}).get("ifov_m")]
        line = [c["pixel_m"]["line_step_m"] for c in cubes if c.get("pixel_m", {}).get("line_step_m")]
        diam = None
        if {"npix", "res_m"} <= set(items):
            d = 2 * np.sqrt(pd.to_numeric(items["npix"], errors="coerce") / np.pi) * items["res_m"].astype(float)
            diam = float(d.median()) if d.notna().any() else None
        return {"radius_km": radius_km, "cubes_measured": out["cubes_measured"], "cubes_flagged": n_flag,
                "cubes_with_flag_test": len(tested), "binomial_p_at_0.42pct_per_cube": p,
                "spectrally_unusual": None if p is None else bool(p < 0.01),
                "masked_fraction_spot_max": masked,
                "masked_over_20pct_check_by_hand": None if masked is None else bool(masked > 0.20),
                "vir_pixel_m_median": float(np.median(ifov)) if ifov else None,
                "vir_line_step_m_max": max(line) if line else None,
                "object_diameter_m_est": diam,
                "object_under_one_vir_pixel_diluted": None if (diam is None or not ifov)
                else bool(diam < float(np.median(ifov))),
                "by_phase": out["by_phase"]}

    def write(self, stream: str, cid: str, lat: float, lon: float, items: pd.DataFrame) -> Path:
        folder = self.root / stream / cid
        folder.mkdir(parents=True, exist_ok=True)
        items.to_csv(folder / "items.csv", index=False)
        info = {"id": cid, "stream": stream, "lat": lat, "lon": lon}
        if "place_independent_pairs" in items:  # glints: description for the reviewer, not a rule
            info["place_independent_pairs"] = int(items["place_independent_pairs"].max())
        if np.isfinite(lat):
            self.frames_at(lat, lon).to_csv(folder / "covering_frames.csv", index=False)
            info |= {"context": self.context(folder, lat, lon), "cutouts": self.cutout(folder, lat, lon),
                     "colour_clusters_within_1km": self.colour(lat, lon, self.regional(lat, lon))}
            v = self.vir(lat, lon)
            v.to_csv(folder / "vir_cubes.csv", index=False)
            info["vir"] = {"cubes": len(v), "with_dT": int(v["dT"].notna().sum()),
                           "dT_max": None if v["dT"].isna().all() else float(v["dT"].max())}
            info["spectra"] = self.spectra(folder, lat, lon, items)
        (folder / "dossier.json").write_text(json.dumps(info, indent=1, default=str))
        if not (folder / "verdict.txt").exists():
            (folder / "verdict.txt").write_text(VERDICT_TEMPLATE.format(cid=cid))
        return folder


# --- structure checks -------------------------------------------------------------------------------------

def strongest_blob(tile: np.ndarray) -> tuple[int, int]:
    """Pixel of the strongest scale-normalised LoG response (sigma 1-3 px), 8 px from the edges."""
    a = np.where(np.isfinite(tile), tile, np.nanmedian(tile)).astype(np.float64)
    best = np.zeros_like(a)
    for s in (1.0, 1.5, 2.0, 3.0):
        best = np.maximum(best, np.abs(s * s * ndimage.gaussian_laplace(a, s)))
    best[:8], best[-8:], best[:, :8], best[:, -8:] = 0, 0, 0, 0
    return tuple(int(v) for v in np.unravel_index(np.argmax(best), best.shape))


def shadow_px(crop: np.ndarray, sun_az: float, max_px: int = 15) -> float:
    """Length of the dark run that starts within 3 px of the centre and runs away from the Sun."""
    ok = np.isfinite(crop)
    if ok.mean() < 0.8:
        return math.nan
    med = np.median(crop[ok])
    sig = 1.4826 * np.median(np.abs(crop[ok] - med))
    if not sig > 0:
        return math.nan
    c = (crop.shape[0] - 1) / 2
    away = math.radians(sun_az + 180.0)
    t = np.arange(0, max_px + 1)
    ln, sm = c - t * math.cos(away), c + t * math.sin(away)
    z = (ndimage.map_coordinates(np.where(ok, crop, med), [ln, sm], order=1) - med) / sig
    dark = z < SHADOW_Z
    start = next((k for k in range(4) if dark[k]), None)
    if start is None:
        return 0.0
    end = start
    while end + 1 < len(dark) and dark[end + 1]:
        end += 1
    return float(end - start + 1)


def structure_checks(d: Dossier, folder: Path, r: dict, v: dict) -> tuple[pd.DataFrame, dict]:
    """Feature point, and per projected clear frame: Sun, registration, local incidence and valid share at
    the spot, automatic shadow length and height, seam correlation."""
    from isis_map import frame_angles, frame_rows, load
    from stack import index_of
    from tiles import get_tile, tile_sun

    tile = get_tile(r, d.maps)
    sun_az_mosaic, _, _ = tile_sun(r, tile, d.maps)
    fl, fs = strongest_blob(tile)
    if (v.get("feature_px") or "").strip():
        fl, fs = (int(x) for x in v["feature_px"].split(","))
    n = tile.shape[0]
    info = {"feature_px": f"{fl},{fs}", "mosaic_sun_az": sun_az_mosaic}
    if r["source"].startswith("regional"):
        g = d.maps[r["source"]][0].grid
        lat, lon = (float(x) for x in g.to_latlon(r["line0"] + fl, r["samp0"] + fs))
    else:
        m = r["m_per_px"] / 1000.0
        lat = r["lat_c"] - (fl - (n - 1) / 2) * m / R_KM * 180 / math.pi
        lon = (r["lon_c"] + (fs - (n - 1) / 2) * m / (R_KM * math.cos(math.radians(r["lat_c"]))) * 180 / math.pi) % 360
    info |= {"feature_lat": lat, "feature_lon": lon}
    area = d.regional(lat, lon)
    cols = ["product", "time", "m_px", "residual_px", "spot_inc", "valid_frac", "sun_az", "sun_el", "grid_m",
            "shadow_px_auto", "height_m_auto", "seam_r", "visible", "artificial", "shadow_px", "height_m"]
    if area is None or area == "ikapati" or not (DATA / "proj" / area / "index.csv").exists():
        info["seam"] = "not done: no projected frames here"
        return pd.DataFrame(columns=cols), info
    grid = d.maps[f"regional_{area}"][0].grid
    line, samp = (int(round(float(x))) for x in grid.to_pix(lat, lon))
    info |= {"area": area, "grid_line": line, "grid_samp": samp}
    mos = d.maps[f"regional_{area}"][0].window(line - 16, line + 17, samp - 16, samp + 17)
    idx = index_of(area)
    idx = idx[(idx["filter"] == 1) & (idx["line0"] <= line - 16) & (idx["line0"] + idx["h"] > line + 16)
              & (idx["samp0"] <= samp - 16) & (idx["samp0"] + idx["w"] > samp + 16)]
    geo = frame_rows()
    half = SPOT_WIN // 2

    def hp(a):
        a = np.where(np.isfinite(a), a, np.nanmedian(a))
        return (a - ndimage.gaussian_filter(a, 2.0)).ravel()

    rows = []
    for f in idx.to_dict("records"):
        dn = load(area, f["product"], with_angles=False)
        y, x = line - int(dn["line0"]), samp - int(dn["samp0"])
        crop = dn["dn"][y - 16:y + 17, x - 16:x + 17].astype(np.float64)
        if crop.shape != (33, 33) or not np.isfinite(crop[16, 16]):
            continue
        az, el = sun_az_el(lat, lon, f["sun_lat"], f["sun_lon"])
        inc = frame_angles(area, geo.loc[f["product"]], line - 1, samp - 1, (3, 3))["local_incidence"][1, 1]
        L = shadow_px(crop, float(az))
        seam_r = float(np.corrcoef(hp(mos), hp(crop))[0, 1]) if az_diff(az, sun_az_mosaic) <= SEAM_AZ else math.nan
        rows.append({"product": f["product"], "time": f["time"], "m_px": f["m_px"], "residual_px": f["residual_px"],
                     "spot_inc": round(float(inc), 1),
                     "valid_frac": round(float(np.isfinite(crop[16 - half:17 + half, 16 - half:17 + half]).mean()), 3),
                     "sun_az": round(float(az), 1), "sun_el": round(float(el), 1), "grid_m": grid.m_per_px,
                     "shadow_px_auto": L,
                     "height_m_auto": round(L * grid.m_per_px * math.tan(math.radians(float(el))), 1) if L > 0 else math.nan,
                     "seam_r": round(seam_r, 3), "visible": "", "artificial": "", "shadow_px": "", "height_m": math.nan})
    fr = pd.DataFrame(rows, columns=cols)
    best = fr["seam_r"].max() if fr["seam_r"].notna().any() else math.nan
    info["seam"] = ("agrees" if best >= SEAM_R else f"disagrees (best r {best:.2f} < {SEAM_R})") if np.isfinite(best) \
        else f"no frame lit within {SEAM_AZ:g} deg of the mosaic"
    info["projected_clear_frames"] = len(fr)
    return fr, info


# --- absence test -----------------------------------------------------------------------------------------

def plant(img: np.ndarray, cy: float, cx: float, size: float, contrast: float, height_m: float,
          sun_az: float, sun_el: float, m_px: float) -> np.ndarray:
    """A square block of side `size` camera px, drawn as fakes.render_fake draws one (coverage, shadow
    sweep, PSF), with the measured height instead of the default one."""
    from fakes import MIN_SUN_EL, SHADOW_FACTOR, SIGMA_PSF, _coverage, _sweep, shadow_length_px

    ok = np.isfinite(img)
    base = np.where(ok, img, np.median(img[ok])).astype(np.float64)
    c = {"type": "block", "size": size, "aspect": 1.0}
    cov = _coverage(img.shape, c, cy, cx, 0.0)
    local = float(np.median(base[max(int(cy) - 24, 0):int(cy) + 24, max(int(cx) - 24, 0):int(cx) + 24]))
    delta = cov * (local * (1.0 + contrast) - base)
    if height_m > 0:
        shade = _sweep(cov >= 0.5, shadow_length_px(height_m, max(sun_el, MIN_SUN_EL), m_px), sun_az)
        delta[shade] += (1.0 - cov[shade]) * (SHADOW_FACTOR - 1.0) * base[shade]
    return np.where(ok, base + ndimage.gaussian_filter(delta, SIGMA_PSF), np.nan)


def mf_highpass(a: np.ndarray) -> np.ndarray:
    ok = np.isfinite(a)
    a = np.where(ok, a, np.median(a[ok]) if ok.any() else 0.0)
    return a - ndimage.gaussian_filter(a, HP_SIGMA)


def mf_template(size: float, contrast: float, height_m: float, sun_az: float, sun_el: float, m_px: float) -> np.ndarray:
    """The feature on a flat unit background, high-passed, zero mean, unit norm."""
    from fakes import MIN_SUN_EL, shadow_length_px

    reach = size + (shadow_length_px(height_m, max(sun_el, MIN_SUN_EL), m_px) if height_m > 0 else 0.0)
    n = 2 * int(math.ceil(reach)) + 9
    t = mf_highpass(plant(np.ones((n, n)), n // 2, n // 2, size, contrast, height_m, sun_az, sun_el, m_px) - 1.0)
    t -= t.mean()
    return t / max(np.linalg.norm(t), 1e-12)


def mf_z(crop: np.ndarray, t: np.ndarray, stats: tuple[float, float] | None = None) -> tuple[np.ndarray, tuple]:
    """Matched-filter z map of a crop; stats (median, robust sigma) of the response over valid pixels."""
    resp = ndimage.correlate(mf_highpass(crop), t, mode="reflect")
    if stats is None:
        v = resp[np.isfinite(crop)]
        med = float(np.median(v))
        stats = (med, float(1.4826 * np.median(np.abs(v - med))))
    return (resp - stats[0]) / max(stats[1], 1e-12), stats


def z_at(z: np.ndarray, y: int, x: int) -> float:
    return float(z[y - 1:y + 2, x - 1:x + 2].max())


def absence_test(crop: np.ndarray, inc: np.ndarray, size: float, contrast: float, height_m: float,
                 sun_az: float, sun_el: float, m_px: float, rng) -> dict:
    """crop, inc: camera-resolution image and local incidence, the real spot at the centre.
    verdict 'evidence' when the spot is testable, >= ABSENCE_RECALL of planted copies are found and the
    real spot shows nothing; else 'absent but not testable: <reason>'."""
    c = crop.shape[0] // 2
    w = int(math.ceil(size)) + 3

    def spot_ok(y, x):
        win = crop[y - w:y + w + 1, x - w:x + w + 1]
        return (win.size and np.isfinite(win).mean() >= USABLE_VALID and inc[y, x] < USABLE_MAX_INC)

    t = mf_template(size, contrast, height_m, sun_az, sun_el, m_px)
    z, stats = mf_z(crop, t)
    out = {"spot_z": round(z_at(z, c, c), 2), "copies": 0, "found": 0}
    if not spot_ok(c, c):
        return out | {"verdict": "absent but not testable: spot incidence or valid pixels"}
    spots = []
    for _ in range(40 * ABSENCE_SPOTS):
        r, a = rng.uniform(*SPOT_RING), rng.uniform(0, 2 * math.pi)
        y, x = int(round(c + r * math.sin(a))), int(round(c + r * math.cos(a)))
        if w + 1 <= y < crop.shape[0] - w - 1 and w + 1 <= x < crop.shape[1] - w - 1 and spot_ok(y, x):
            spots.append((y, x))
            if len(spots) == ABSENCE_SPOTS:
                break
    found = sum(z_at(mf_z(plant(crop, y, x, size, contrast, height_m, sun_az, sun_el, m_px), t, stats)[0], y, x) >= MF_Z
                for y, x in spots)
    out |= {"copies": len(spots), "found": int(found)}
    if len(spots) < ABSENCE_SPOTS:
        return out | {"verdict": f"absent but not testable: only {len(spots)} testable nearby spots"}
    if found < ABSENCE_RECALL * ABSENCE_SPOTS:
        return out | {"verdict": f"absent but not testable: {found}/{len(spots)} planted copies found"}
    if out["spot_z"] >= MF_Z:
        return out | {"verdict": "absent but not testable: the filter finds something at the spot"}
    return out | {"verdict": "evidence"}


def camera_crop(area: str, product: str, line: int, samp: int, f: int,
                d: dict | None = None) -> tuple[np.ndarray, np.ndarray]:
    """CROP_PX x CROP_PX crop (grid block means of f x f, about one camera pixel) of a projected frame and its
    local incidence, centred on grid pixel (line, samp). d: the frame from isis_map.load, if already loaded.
    The incidence is computed only when the crop has the USABLE_VALID share of valid pixels."""
    from isis_map import block_mean, frame_angles, frame_rows, load

    d = d or load(area, product, with_angles=False)
    h = CROP_PX * f
    l0, s0 = line - h // 2, samp - h // 2
    win = np.full((h, h), np.nan, np.float32)
    y0, x0 = l0 - int(d["line0"]), s0 - int(d["samp0"])
    src = d["dn"][max(y0, 0):y0 + h, max(x0, 0):x0 + h]
    win[max(-y0, 0):max(-y0, 0) + src.shape[0], max(-x0, 0):max(-x0, 0) + src.shape[1]] = src
    crop = block_mean(win, f)
    if np.isfinite(crop).mean() < USABLE_VALID:
        return crop, np.full(crop.shape, np.nan, np.float32)
    return crop, block_mean(frame_angles(area, frame_rows().loc[product], l0, s0, (h, h))["local_incidence"], f)


def mosaic_contrast(d: Dossier, area: str, line: int, samp: int, size_px: float) -> float:
    """(mean over the feature's box) / (median of the ring 1.5 to 3 sizes out) - 1, on the mosaic."""
    s = max(1, int(round(size_px)))
    m = d.maps[f"regional_{area}"][0].window(line - 3 * s, line + 3 * s + 1, samp - 3 * s, samp + 3 * s + 1)
    yy, xx = np.mgrid[-3 * s:3 * s + 1, -3 * s:3 * s + 1]
    box = (np.abs(yy) <= s / 2) & (np.abs(xx) <= s / 2)
    ring = (np.maximum(np.abs(yy), np.abs(xx)) >= 1.5 * s)
    return float(np.nanmean(m[box]) / np.nanmedian(m[ring]) - 1.0)


def run_absence(d: Dossier, info: dict, frames: pd.DataFrame, size_px: float, v: dict) -> pd.DataFrame:
    """Absence test on every usable frame marked visible = n."""
    todo = frames.index[frames["usable"] & no(frames["visible"])]
    if not len(todo):
        return frames
    area, line, samp = info["area"], info["grid_line"], info["grid_samp"]
    contrast = float(v["contrast"]) if (v.get("contrast") or "").strip() else mosaic_contrast(d, area, line, samp, size_px)
    counted = frames.loc[frames["counted"] == "counted", "height_m"].astype(float)
    height = float(v["height_m"]) if (v.get("height_m") or "").strip() else \
        (float(counted.median()) if counted.notna().any() else 0.0)
    info |= {"absence_contrast": round(contrast, 3), "absence_height_m": round(height, 1)}
    frames = frames.assign(absence="", absence_found="", spot_z=np.nan)
    for i in todo:
        r = frames.loc[i]
        f = max(1, int(round(float(r["m_px"]) / float(r["grid_m"]))))
        crop, inc = camera_crop(area, r["product"], line, samp, f)
        res = absence_test(crop, inc, size_px * float(r["grid_m"]) / float(r["m_px"]), contrast, height,
                           float(r["sun_az"]), float(r["sun_el"]), float(r["m_px"]),
                           np.random.default_rng(SEED + int(i)))
        frames.loc[i, ["absence", "absence_found", "spot_z"]] = res["verdict"], f"{res['found']}/{res['copies']}", res["spot_z"]
    return frames


def merge_reviewer_columns(new: pd.DataFrame, path: Path) -> pd.DataFrame:
    """Keep 'artificial' and 'shadow_px' typed in by a reviewer; height from shadow_px where given,
    else from the automatic length."""
    if not len(new):
        return new
    if path.exists():
        old = pd.read_csv(path, dtype={"visible": str, "artificial": str, "shadow_px": str}).set_index("product")
        for c in ("visible", "artificial", "shadow_px"):
            if c in old:
                new[c] = new["product"].map(old[c]).fillna("")
    length = pd.to_numeric(new["shadow_px"], errors="coerce").fillna(new["shadow_px_auto"])
    new["height_m"] = np.where(length > 0, length * new["grid_m"] * np.tan(np.radians(new["sun_el"])), np.nan).round(1)
    return new


# --- per-stream runners -------------------------------------------------------------------------------

def finish(stream: str, cands: list[dict], cf: CutFlow, out: Path) -> pd.DataFrame:
    t = pd.DataFrame(cands)
    if t.empty:
        t = pd.DataFrame(columns=["id", "stream", "zone", "lat", "lon", "tier", "reason"])
    else:
        dup = t["id"].duplicated(keep=False)
        t.loc[dup, "id"] = t.loc[dup, "id"] + "_" + t[dup].groupby("id").cumcount().astype(str)
    cf.tiers(t["tier"])
    t.to_csv(out / f"tiers_{stream}.csv", index=False)
    flow = cf.frame()
    flow.to_csv(out / f"cutflow_{stream}.csv", index=False)
    assert cutflow_consistent(flow), f"{stream}: cut-flow does not add up"
    return t


def tier_groups(stream: str, parts: list[pd.DataFrame], verdict_of, m: Match, practice: bool = False) -> list[dict]:
    cands = []
    for g in parts:
        lat, lon = latlon(unit(g["lat"], g["lon"]).sum(0))
        cid = cand_id(stream, lat, lon)
        tier, why = tier_point(stream, g, verdict_of(stream, cid), m)
        if practice and tier == "A":
            tier, why = "B", f"{why}; practice frames or cubes cannot reach Tier A"
        frames = (sorted(set(";".join(g["products"].astype(str)).split(";"))) if "products" in g
                  else sorted(g["frame"].astype(str).unique()))
        cands.append({"id": cid, "stream": stream, "zone": g["zone"].iloc[0], "lat": round(lat, 5),
                      "lon": round(lon, 5), "n_items": len(g), "n_frames": len(frames), "frames": ";".join(frames),
                      "first": str(g["time"].min()) if "time" in g else "", "tier": tier, "reason": why,
                      **({"place_independent_pairs": int(g["place_independent_pairs"].max())}
                         if "place_independent_pairs" in g else {}),
                      "_items": g})
    return cands


def run_points(stream: str, items: pd.DataFrame, cf: CutFlow, area: str, open_main: bool, m: Match,
               verdict_of, extra_cuts=None) -> tuple[list[dict], dict, list[dict]]:
    """Area and blind cuts, stream cuts, grouping, chance repeats and tiers for point items.
    In the main set, items from practice frames or cubes leave the chain and are tiered on their own
    (third return value), never above Tier B."""
    items = area_cuts(items, cf, area, open_main)
    if extra_cuts is not None:
        items = extra_cuts(items, cf)
    practice = []
    if open_main and "practice" in items:
        is_p = items["practice"].astype(bool).to_numpy()
        side = items[is_p].reset_index(drop=True)
        items = cf.cut(items, ~is_p, "practice frames or cubes",
                       f"reported separately in practice_items_{stream}.csv, cannot reach Tier A")
        practice = tier_groups(stream, [side[g == u] for g in [groups_of(side, m)] for u in np.unique(g)]
                               if len(side) else [], verdict_of, m, practice=True)
    if stream == "glints":  # description for the reviewer, carried into the tier rows and dossiers
        items = items.assign(place_independent_pairs=0)
        for r in place_table(stream, items).to_dict("records"):
            items.loc[r["index"], "place_independent_pairs"] = r["independent_pairs"]
    parts = group_points(stream, items, cf, m)
    stats = {}
    if stream in STACK_STEPS:
        stack_step_notes(stream, items, cf)
        stats = stack_background(stream, items, area, open_main)
        cf.note(f"places passing (1)-(3), single-linkage merge within {PLACE_MERGE_KM:g} km",
                stats["pass_1_3_places"], f"from {stats['pass_1_3_items']} items; the merge is used only for "
                "the background count (tiers, bar and dossiers stay per item)")
        stats["places_1_3"] = place_table(stream, items).drop(columns="index").to_dict("records")
        if open_main:
            p = stats["poisson_p_at_least"]
            cf.note("expected background places passing (1)-(3)", stats["expected_background"],
                    f"Haulani {stats['haulani_pass_1_3_places']} places ({stats['haulani_pass_1_3_items']} items) "
                    f"scaled by area ({stats['expected_by_area']}) and by exposure ({stats['expected_by_exposure']}); "
                    f"Poisson P(at least {stats['pass_1_3_places']} places) = "
                    + (stats["poisson_p_note"] if p is None else f"{p:.3g} at the larger expectation"))
    if stream in REPEAT:
        obs = int(sum(REPEAT[stream](g, m) for g in parts))
        stats = {"repeat_groups_observed": obs, **{f"chance_{k}": v for k, v in
                                                     chance_repeats(items, m, REPEAT[stream]).items()}}
        cf.note("Tier A repeats at one ground point", obs,
                f"expected by chance {stats['chance_expected']} (95th percentile {stats['chance_p95']}, "
                f"{stats['chance_trials']} random shifts of {stats['chance_offset_km']} km per frame)")
    return tier_groups(stream, parts, verdict_of, m), stats, practice


def main_run(stream: str, a, out: Path, dossier: Dossier | None) -> dict:
    cf = CutFlow(stream)
    verdict = (lambda s, cid: read_verdict(dossier.root / s / cid)) if dossier else (lambda s, cid: {})
    stats: dict = {}
    if stream in ("lights", "heat", "glints", "change", "colour"):
        m = MATCH[stream]
        if a.stream != "all":
            m = Match(*(getattr(a, k) if getattr(a, k) is not None else getattr(m, k)
                        for k in ("radius_km", "radius_px", "height_km", "min_det_sep_px")))
        if stream == "lights":
            items, extra = load_lights(a.open_main, cf), cut_lights
        elif stream == "heat":
            items, extra = load_heat(a.open_main, cf), spots_heat
        else:
            items, extra = load_stack(stream, a.area, a.open_main, cf), None
            if items is None:
                return {"status": "no stack.py output for this area"}
        cands, stats, practice = run_points(stream, items, cf, a.area, a.open_main, m, verdict, extra)
        stats["match"] = m.__dict__
        if dossier:
            order = {"A": 0, "B": 1, "C": 2}
            skipped = 0
            for c in sorted(cands, key=lambda c: order[c["tier"][0]]) + practice:
                if stream == "change" and not change_dossier(c["_items"].iloc[0]):
                    c["dossier"], skipped = "", skipped + 1
                    continue
                dossier.write(stream, c["id"], c["lat"], c["lon"], c["_items"])
                c["dossier"] = os.path.relpath(dossier.root / stream / c["id"], ROOT)
            if skipped:
                cf.note("candidates without a dossier", skipped,
                        "change: dossiers only for places passing steps (1) and (2), plus step-untestable ones")
        if a.open_main:
            pd.DataFrame([{k: v for k, v in c.items() if k != "_items"} for c in practice]).to_csv(
                out / f"practice_items_{stream}.csv", index=False)
            stats["practice_items"] = pd.Series([c["tier"] for c in practice], dtype=object).value_counts().to_dict()
    elif stream == "gamma":
        if a.area != "global" and not a.open_main:
            return {"status": "practice gamma runs Ceres-wide only (--area global)"}
        items, halves, thr, targeted = gamma_items(a.open_main, cf)
        items = area_cuts(items, cf, a.area, a.open_main) if len(items) else items.assign(zone=[])
        cands = []
        for r in items.to_dict("records"):
            cid = cand_id(stream, r["lat"], r["lon"])
            tier, why = tier_gamma(r, halves, verdict(stream, cid))
            cands.append({"id": cid, "stream": stream, "kind": "global scan peak", "zone": r["zone"],
                          "lat": r["lat"], "lon": r["lon"], "ts": r["ts"],
                          **{f"sigma_{h}": r[f"sigma_{h}"] for h in halves}, "tier": tier, "reason": why})
        stats = {"threshold_ts": thr, "halves": list(halves)}
        if targeted is not None:
            cf.note(f"targeted excess at {targeted['name']}", int(targeted["passes_ts_9"]),
                    f"fixed position TS {targeted['ts']:.1f} (TS >= 9 gives Tier B at most, never Tier A)")
            stats["targeted"] = targeted
            if (tr := tier_gamma_targeted(targeted)):
                cands.append({"id": f"gamma_targeted_{targeted['name'].split()[0].lower()}", "stream": stream,
                              "kind": f"targeted excess at {targeted['name']}", "zone": a.area,
                              "lat": targeted["lat"], "lon": targeted["lon"], "ts": targeted["ts"],
                              "tier": tr[0], "reason": tr[1]})
    elif stream == "radio":
        if a.area != "global":
            return {"status": "radio has no ground position: --area global only"}
        items = radio_items(a.open_main, cf)
        cands = []
        for r in items.to_dict("records"):
            cid = f"radio_{r['target']}_{r['sbid']}_{r['route']}"
            tier, why = tier_radio(r, verdict(stream, cid))
            cands.append({"id": cid, "stream": stream, "zone": "global", "lat": math.nan, "lon": math.nan,
                          "target": r["target"], "snr": r["snr"], "tier": tier, "reason": why})
    else:
        if not a.reviews:
            return {"status": "needs --reviews (merged file from sheets.py merge)"}
        per = structure_items(Path(a.reviews), a.with_fakes, cf, out / "one_reviewer_structures.csv")
        t = tile_rows(per["tile_id"])
        missing = ~per["tile_id"].isin(t.index)
        if missing.any():
            raise SystemExit(f"tiles not in data/tiles: {per.loc[missing, 'tile_id'].tolist()[:5]}")
        per = per.assign(lat=per["tile_id"].map(t["lat_c"]), lon=per["tile_id"].map(t["lon_c"]))
        per = area_cuts(per, cf, a.area, a.open_main)
        adj = {}
        if a.adjudication:
            j = pd.read_csv(a.adjudication, dtype=str)
            adj = dict(zip(j.iloc[:, 0].str.upper(), j["class"]))
        cands = []
        for r in per.to_dict("records"):
            cid = f"structures_{r['tile_id']}"
            folder = dossier.root / stream / cid if dossier else None
            v = read_verdict(folder)
            if r["blind_id"] in adj and not v.get("adjudicator_class"):
                v["adjudicator_class"] = adj[r["blind_id"]]
            row = t.loc[r["tile_id"]].to_dict() | {"tile_id": r["tile_id"]}
            frames = pd.DataFrame(columns=["product", "time", "m_px", "residual_px", "spot_inc", "valid_frac", "grid_m",
                                           "sun_az", "height_m", "visible", "artificial"])
            info = {"seam": "not done"}
            if dossier:
                folder = dossier.write(stream, cid, r["lat"], r["lon"], pd.DataFrame([r]))
                frames, info = structure_checks(dossier, folder, row, v)
                frames = merge_reviewer_columns(frames, folder / "frames.csv")
            size = (v.get("size_px") or "").strip()
            if size and len(frames):
                frames = lighting(frames, float(size))
                if dossier:
                    frames = run_absence(dossier, info, frames, float(size), v)
            light = lighting_summary(frames) if len(frames) else {}
            if dossier:
                frames.to_csv(folder / "frames.csv", index=False)
                (folder / "checks.json").write_text(json.dumps(info | light, indent=1, default=str))
            tier, why = tier_structure(info, frames, v)
            cands.append({"id": cid, "stream": stream, "zone": r["zone"], "lat": r["lat"], "lon": r["lon"],
                          "blind_id": r["blind_id"], "kind": r["kind"], "classes": r["classes"], "notes": r["notes"],
                          "seam": info.get("seam"), "frames_projected": len(frames), "size_px": size, **light,
                          "tier": tier, "reason": why, "dossier": os.path.relpath(folder, ROOT) if dossier else ""})
    t = finish(stream, [{k: v for k, v in c.items() if k != "_items"} for c in cands], cf, out)
    return {"candidates": len(t), "tiers": t["tier"].astype(str).str[0].value_counts().reindex(
                list("ABC"), fill_value=0).to_dict(), **({"lighting_limited": int((t["tier"] == "B, lighting-limited").sum())}
                                                      if stream == "structures" else {}),
            **stats}


def calibrate_absence(frames_per_volume: int = 40, spots: int = 25, seed: int = SEED) -> dict:
    """Matched-filter z at random spots of Haulani practice frames (no plant: false alarms) and with a planted
    block (recovery), per template: side 4 and 6 camera px, contrast -0.3 and +0.3, no height or a
    block as tall as half its side. The threshold is the smallest multiple of 0.5 at which no template
    has more than 1% false alarms."""
    from isis_map import frame_rows, load
    from stack import grid_of, index_of, sun_azimuth_elev

    rng = np.random.default_rng(seed)
    idx = index_of("haulani")
    idx = idx[(idx["filter"] == 1) & (idx["residual_px"] <= 1.0)]
    grid = grid_of("haulani")
    geo = frame_rows()
    templates = [(s, k, h) for s in (4.0, 6.0) for k in (-0.3, 0.3) for h in (0.0, 0.5)]
    rows = []
    for vol, g in idx.groupby("volume"):
        for r in g.sample(min(frames_per_volume, len(g)), random_state=seed).to_dict("records"):
            f = max(1, int(round(r["m_px"] / grid.m_per_px)))
            d = load("haulani", r["product"], with_angles=False)
            for _ in range(spots):
                line = int(rng.integers(r["line0"] + CROP_PX * f // 2, r["line0"] + r["h"] - CROP_PX * f // 2)) \
                    if r["h"] > CROP_PX * f else None
                samp = int(rng.integers(r["samp0"] + CROP_PX * f // 2, r["samp0"] + r["w"] - CROP_PX * f // 2)) \
                    if r["w"] > CROP_PX * f else None
                if line is None or samp is None:
                    break
                crop, inc = camera_crop("haulani", r["product"], line, samp, f, d)
                c = CROP_PX // 2
                if not (np.isfinite(crop).mean() >= USABLE_VALID and inc[c, c] < USABLE_MAX_INC):
                    continue
                lat, lon = grid.to_latlon(line, samp)
                az, el = sun_azimuth_elev(float(lat), float(lon), *geo.loc[r["product"], ["sun_lat", "sun_lon"]])
                for s, k, h in templates:
                    hm = h * s * r["m_px"]
                    t = mf_template(s, k, hm, az, el, r["m_px"])
                    z, stats = mf_z(crop, t)
                    zp = mf_z(plant(crop, c, c, s, k, hm, az, el, r["m_px"]), t, stats)[0]
                    rows.append({"volume": vol, "product": r["product"], "size": s, "contrast": k, "height": h,
                                 "z_empty": z_at(z, c, c),
                                 "z_planted": z_at(zp, c, c)})
    df = pd.DataFrame(rows)
    grid_z = np.arange(2.0, 10.01, 0.5)
    fa = {float(t): float(df.groupby(["size", "contrast", "height"])["z_empty"].apply(lambda v: (v >= t).mean()).max())
          for t in grid_z}
    chosen = float(next(t for t in grid_z if fa[float(t)] <= 0.01))
    per = df.groupby(["volume", "size", "contrast", "height"]).apply(
        lambda g: pd.Series({"spots": len(g), "false_alarm": (g["z_empty"] >= chosen).mean(),
                             "recovered": (g["z_planted"] >= chosen).mean()})).reset_index()
    out = {"threshold_z": chosen, "worst_template_false_alarm_at_threshold": fa[chosen],
           "false_alarm_all_spots_at_threshold": float((df["z_empty"] >= chosen).mean()),
           "worst_template_false_alarm_by_z": fa, "spots": int(len(df) // len(templates)),
           "frames": int(df["product"].nunique()),
           "per_template": per.round(3).to_dict("records")}
    path = ROOT / "results" / "practice" / "absence_calibration.json"
    path.write_text(json.dumps(out, indent=1))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stream", choices=STREAMS + ("all", "absence-calibration", "background-selftest"))
    ap.add_argument("--area", required=True, choices=AREA_CHOICES)
    ap.add_argument("--open-main", action="store_true", help="main outputs (only after the freeze)")
    ap.add_argument("--reviews", help="structures: merged reviewer file from sheets.py merge")
    ap.add_argument("--adjudication", help="structures: CSV of blind_id,class from the adjudicator")
    ap.add_argument("--with-fakes", action="store_true", help="structures: let planted fakes flow as candidates (dry run)")
    ap.add_argument("--radius-km", type=float, help="match limit, fixed part (single stream only)")
    ap.add_argument("--radius-px", type=float, help="match limit, times the coarser item's pixel")
    ap.add_argument("--height-km", type=float, help="match limit, terrain height times (tan e1 + tan e2)")
    ap.add_argument("--min-det-sep-px", type=float, help="same camera: detector positions at least this far apart")
    ap.add_argument("--no-dossiers", action="store_true")
    ap.add_argument("--max-cutouts", type=int, default=40,
                    help="stack.py cutouts per run (about 45 s each), Tier A first; the rest get the command")
    ap.add_argument("--max-spectra", type=int, default=40,
                    help="VIR spot spectra per run (about 25 s each), Tier A first; the rest get the command")
    ap.add_argument("--set-name", help="output folder name instead of practice/main (e.g. dryrun)")
    a = ap.parse_args()
    if a.area in CLOSED and not a.open_main:
        ap.error(f"{a.area} is blind until the freeze: pass --open-main")
    if a.stream == "absence-calibration":
        if a.area != "haulani":
            ap.error("absence-calibration runs on the Haulani practice frames: --area haulani")
        print(json.dumps({k: v for k, v in calibrate_absence().items() if k != "per_template"}, indent=1))
        return
    if a.stream == "background-selftest":
        if a.area != "haulani" or a.open_main:
            ap.error("background-selftest runs on Haulani practice data only: --area haulani, no --open-main")
        print(json.dumps(background_selftest(), indent=1))
        return
    if a.stream == "all" and any(getattr(a, k) is not None for k in ("radius_km", "radius_px", "height_km", "min_det_sep_px")):
        ap.error("match overrides apply to one stream at a time")
    kind = a.set_name or set_name(a.open_main)
    out = ROOT / "results" / kind / "candidates" / a.area
    out.mkdir(parents=True, exist_ok=True)
    dossier = None if a.no_dossiers else Dossier(DATA / "dossiers" / kind / a.area, a.open_main, a.max_cutouts,
                                                  a.max_spectra)
    summary_path = out / "summary.json"
    for stream in (STREAMS if a.stream == "all" else (a.stream,)):
        try:
            result = main_run(stream, a, out, dossier)
        except FileNotFoundError as e:
            result = {"status": f"input missing: {e.filename}"}
        print(stream, json.dumps(result, default=str), flush=True)
        update_summary(summary_path, stream, result)


def update_summary(path: Path, stream: str, result: dict) -> None:
    """Merge one stream's entry into the area's summary.json under an exclusive lock, re-reading the
    file first, so runs of different streams of one area may overlap without losing entries. The lock
    file lives under data/locks (git-ignored)."""
    import fcntl
    import hashlib

    locks = DATA / "locks"
    locks.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(str(path.resolve()).encode()).hexdigest()[:16]
    with open(locks / f"summary_{key}.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        summary = json.loads(path.read_text()) if path.exists() else {}
        summary[stream] = result
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(summary, indent=1, default=str))
        tmp.replace(path)


if __name__ == "__main__":
    main()
