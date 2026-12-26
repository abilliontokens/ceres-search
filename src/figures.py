"""Paper figures that need only practice results or metadata (no main-sample output, no images).

Usage (on the server, from the repo root):
    .venv/bin/python src/figures.py [--only map,recall,power,gamma]

Writes paper/figures/<name>.pdf and .png, and results/paper_numbers.json with every count the
figures compute, so that numbers quoted in the paper can be traced to a file.

Inputs:
    map     frame geometry indexes (data/index, footprints only) and the tile tables (IDs only)
    recall  results/practice/structures_recall_{practice,haulani}.csv and results/practice/reviews/
    power   results/practice/lights.json, results/practice/heat.json
    gamma   results/practice/gamma.json
No mosaic, DTM or frame pixels are read, so nothing from the Ahuna box is seen.
"""
from __future__ import annotations

import argparse
import json
import re

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from frames import AHUNA_LATLON, AREAS, CRATER_B, REGION_KM, overlaps, select_all, select_night  # noqa: E402
from pds import R_KM, ROOT  # noqa: E402

FIG = ROOT / "paper" / "figures"
PRACTICE = ROOT / "results" / "practice"
NUMBERS = ROOT / "results" / "paper_numbers.json"
OCCATOR_BOX = (15.0, 25.0, 235.0, 245.0)  # crater box of the tile tables (tiles.OCCATOR_BOX)

# Okabe-Ito, colour-blind safe (as in palomar-now).
BLUE, ORANGE, GREEN, RED, PURPLE, SKY, GREY, YELLOW = (
    "#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7", "#56B4E9", "#777777", "#F0E442")
TYPE_COLOUR = {"block": BLUE, "pad": ORANGE, "road": GREEN, "grid": RED, "lshape": PURPLE, "glint": GREY}
TYPE_NAME = {"block": "block", "pad": "disk (pad)", "road": "road", "grid": "grid", "lshape": "L-shape", "glint": "glint"}

plt.rcParams.update({
    "font.size": 8, "axes.titlesize": 8.5, "axes.labelsize": 8, "xtick.labelsize": 7.5, "ytick.labelsize": 7.5,
    "legend.fontsize": 7, "legend.frameon": False, "axes.spines.top": False, "axes.spines.right": False,
    "axes.linewidth": 0.7, "lines.linewidth": 1.2, "figure.dpi": 150, "savefig.dpi": 300, "pdf.fonttype": 42,
})


def save(fig, name: str) -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    for ext in ("pdf", "png"):
        fig.savefig(FIG / f"{name}.{ext}", bbox_inches="tight")
    plt.close(fig)
    print("wrote", FIG / f"{name}.pdf")


# ---------------------------------------------------------------- map of areas and frame coverage

def region_outline(n: int = 361) -> tuple[np.ndarray, np.ndarray]:
    """Points 300 km (great circle on the 470 km sphere) from the Ahuna gazetteer centre."""
    lat0, lon0 = np.radians(AHUNA_LATLON)
    d = REGION_KM / R_KM
    az = np.linspace(0, 2 * np.pi, n)
    lat = np.arcsin(np.sin(lat0) * np.cos(d) + np.cos(lat0) * np.sin(d) * np.cos(az))
    lon = lon0 + np.arctan2(np.sin(az) * np.sin(d) * np.cos(lat0), np.cos(d) - np.sin(lat0) * np.sin(lat))
    return np.degrees(lat), np.degrees(lon) % 360.0


def box_xy(box) -> tuple[list[float], list[float]]:
    lat0, lat1, w, e = box
    return [w, e, e, w, w], [lat0, lat0, lat1, lat1, lat0]


def coverage(frames: pd.DataFrame, lat_edges: np.ndarray, lon_edges: np.ndarray) -> np.ndarray:
    """Number of footprint boxes (index bounding boxes) that contain each cell centre."""
    lat_c = (lat_edges[:-1] + lat_edges[1:]) / 2
    lon_c = (lon_edges[:-1] + lon_edges[1:]) / 2
    count = np.zeros((lat_c.size, lon_c.size), int)
    for r in frames.itertuples():
        rows = (lat_c >= r.lat_min) & (lat_c <= r.lat_max)
        width = (r.lon_e - r.lon_w) % 360.0
        cols = ((lon_c - r.lon_w) % 360.0) <= width
        count[np.ix_(rows, cols)] += 1
    return count


def fig_map(numbers: dict) -> None:
    day = select_all()
    night = select_night()
    in_ahuna_night = overlaps(night, AREAS["ahuna"])
    numbers["frames"] = {
        "day_le_200m_by_area": day.groupby("area").size().to_dict(),
        "day_le_200m_by_area_volume": {a: g.groupby("volume").size().to_dict() for a, g in day.groupby("area")},
        "night_le_1km": int(len(night)),
        "night_practice": int(night["practice"].sum()),
        "night_touching_ahuna_box": int(in_ahuna_night.sum()),
    }
    try:
        import tiles

        g = tiles.load_table("global")
        numbers["tiles"] = {
            "global_table_rows": int(len(g)),
            "global_by_area": g.groupby("area").size().to_dict() if "area" in g else None,
            "global_practice": int(g["practice"].sum()) if "practice" in g else None,
            **{f"{a}_regional": int(len(tiles.load_table(a))) for a in ("haulani", "ikapati", "ahuna", "occator")
               if (tiles.TILE_DIR / f"tiles_{a}.csv").exists()},
        }
    except FileNotFoundError as e:
        numbers["tiles"] = f"tile tables missing: {e}"

    fig = plt.figure(figsize=(7.2, 6.4))
    gs = fig.add_gridspec(2, 2, height_ratios=[1.15, 1], hspace=0.6, wspace=0.28)

    # (a) global: night-frame coverage and the study areas
    ax = fig.add_subplot(gs[0, :])
    lat_e, lon_e = np.arange(-90, 91, 2.0), np.arange(0, 361, 2.0)
    cov = coverage(night, lat_e, lon_e)
    im = ax.pcolormesh(lon_e, lat_e, np.ma.masked_equal(cov, 0), cmap="Greys", vmin=0,
                       vmax=max(1, np.percentile(cov[cov > 0], 98)) if (cov > 0).any() else 1, rasterized=True)
    cb = fig.colorbar(im, ax=ax, pad=0.01, fraction=0.03)
    cb.set_label("night frames per 2° cell")
    for y in (-60, 60):
        ax.axhline(y, color=GREY, lw=0.6, ls=":")
    ax.text(2, 61.5, "polar mosaics", color=GREY, fontsize=6.5)
    rl, rn = region_outline()
    jump = np.where(np.abs(np.diff(rn)) > 180)[0]
    for seg in np.split(np.arange(rn.size), jump + 1):
        ax.plot(rn[seg], rl[seg], color=ORANGE, lw=1.0)
    for name, box, col in (("Ahuna box", AREAS["ahuna"], RED), ("Haulani (practice)", AREAS["haulani"], BLUE),
                           ("Ikapati (practice)", AREAS["ikapati"], SKY), ("Occator", OCCATOR_BOX, GREEN)):
        x, y = box_xy(box)
        ax.plot(x, y, color=col, lw=1.1, label=name)
    ax.plot([], [], color=ORANGE, lw=1.0, label="Ahuna region (300 km)")
    ax.set_xlim(0, 360)
    ax.set_ylim(-90, 90)
    ax.set_xticks(np.arange(0, 361, 60))
    ax.set_yticks(np.arange(-90, 91, 30))
    ax.set_xlabel("longitude (° E)")
    ax.set_ylabel("latitude (°)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=5, fontsize=6.5)
    ax.set_title("(a) Study areas, and night frames finer than 1 km per pixel (footprint boxes)", loc="left")

    # (b), (c): day frames finer than 200 m per pixel over the Ahuna and Haulani boxes
    for k, (area, title) in enumerate((("ahuna", "(b) Ahuna box"), ("haulani", "(c) Haulani box (practice)"))):
        ax = fig.add_subplot(gs[1, k])
        lat0, lat1, w, e = AREAS[area]
        pad = 2.0
        lat_e = np.arange(lat0 - pad, lat1 + pad + 1e-9, 0.1)
        lon_e = np.arange(w - pad, e + pad + 1e-9, 0.1)
        sub = day[day["area"] == area]
        cov = coverage(sub, lat_e, lon_e)  # footprints are compared modulo 360, so -2 E works
        im = ax.pcolormesh(lon_e, lat_e, cov, cmap="viridis", vmin=0, rasterized=True)
        x, y = box_xy(AREAS[area])
        ax.plot(x, y, color="white", lw=1.0)
        if area == "ahuna":
            ax.plot(AHUNA_LATLON[1], AHUNA_LATLON[0], "+", color="white", ms=7, mew=1.2)
            ax.plot(CRATER_B[1], CRATER_B[0], "x", color="white", ms=5, mew=1.0)
        cb = fig.colorbar(im, ax=ax, pad=0.02, fraction=0.05)
        cb.set_label("frames ≤ 200 m/px")
        ax.set_xlabel("longitude (° E)")
        ax.set_ylabel("latitude (°)")
        ax.set_aspect(1.0 / np.cos(np.radians((lat0 + lat1) / 2)))
        ax.set_title(f"{title}: {len(sub)} frames", loc="left")
    save(fig, "map_coverage")


# ---------------------------------------------------------------- recall by fake type

def _reviews() -> tuple[dict, pd.DataFrame]:
    """Per-reviewer and per-type recall from the committed practice keys and reviewer files."""
    from sheets import merge_reviews

    rev_dir = PRACTICE / "reviews"
    rounds = {1: ("key_round1.csv", {"R1": "practice_r1.csv", "R3": "practice_r3.csv"}),
              2: ("key_round2.csv", {"R4": "practice2_r4.csv", "R5": "practice2_r5.csv"})}
    summary, rows = {}, []
    for rnd, (key_name, files) in rounds.items():
        key = pd.read_csv(rev_dir / key_name, dtype={"blind_id": str})
        revs = {}
        for name, f in files.items():
            df = pd.read_csv(rev_dir / f, dtype={"tile_id": str})
            df["tile_id"] = df["tile_id"].str.strip().str.upper()
            revs[name] = df
        merged, s = merge_reviews(key, revs)
        art = merged.assign(art=merged["class"].eq("artificial-looking"))
        both = art.groupby("blind_id")["art"].all()
        k = key.set_index("blind_id").assign(both=both)
        fake, real = k[k["kind"] == "fake"], k[(k["kind"] == "real") & (k["pick"] == "random")]
        s[f"round{rnd}_both"] = {
            "fakes_found": int(fake["both"].sum()), "fakes": int(len(fake)),
            "random_real_flagged": int(real["both"].sum()), "random_real": int(len(real)),
            "by_type": {t: f"{int(g['both'].sum())}/{len(g)}" for t, g in fake.groupby("fake_type")},
        }
        for name in files:
            m = art[(art["reviewer"] == name)]
            f_ = m[m["kind"] == "fake"]
            r_ = m[(m["kind"] == "real") & (m["pick"] == "random")]
            s[name].update({"round": rnd, "fakes_found": int(f_["art"].sum()), "fakes": int(len(f_)),
                            "random_real_flagged": int(r_["art"].sum()), "random_real": int(len(r_)),
                            "by_type_counts": {t: f"{int(g['art'].sum())}/{len(g)}" for t, g in f_.groupby("fake_type")}})
            for t, g in f_.groupby("fake_type"):
                rows.append({"who": name, "round": rnd, "type": t, "found": int(g["art"].sum()), "n": len(g)})
        for t, g in fake.groupby("fake_type"):
            rows.append({"who": f"R{list(files)[0][1:]}+R{list(files)[1][1:]} agree", "round": rnd, "type": t,
                         "found": int(g["both"].sum()), "n": len(g)})
        summary.update(s)
    return summary, pd.DataFrame(rows)


def _detector_at(rec: pd.DataFrame, key: pd.DataFrame) -> dict:
    """Detector recall for the same mix of (type, long side, contrast) as the reviewer fakes."""
    fakes = key[key["kind"] == "fake"]
    out = {}
    for t, g in fakes.groupby("fake_type"):
        hits = n = 0.0
        for (ls, c), gg in g.groupby(["fake_long_side", "fake_contrast"]):
            m = rec[(rec["type"] == t) & np.isclose(rec["long_side"], ls) & np.isclose(rec["contrast"], c)]
            if len(m):
                hits += len(gg) * float((m["recall_any"] * m["n"]).sum() / m["n"].sum())
                n += len(gg)
        out[t] = hits / n if n else np.nan
    return out


def fig_recall(numbers: dict) -> None:
    rec_g = pd.read_csv(PRACTICE / "structures_recall_practice.csv")
    rec_h = pd.read_csv(PRACTICE / "structures_recall_haulani.csv")
    summary, rev = _reviews()
    numbers["reviewers"] = summary
    key1 = pd.read_csv(PRACTICE / "reviews" / "key_round1.csv", dtype={"blind_id": str})
    det_same = _detector_at(rec_g, key1)
    numbers["detector_recall_on_reviewer_fake_mix_global_practice"] = {k: round(v, 4) for k, v in det_same.items()}

    def gate(rec):
        m = rec[(rec["type"] == "block") & (rec["long_side"] == 12) & (rec["contrast"].abs() == 0.3)]
        return round(float((m["recall_any"] * m["n"]).sum() / m["n"].sum()), 4)

    numbers["detector_gate_recall_12px_block_30pct"] = {"global_practice": gate(rec_g), "haulani": gate(rec_h)}

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.2, 2.9), gridspec_kw={"width_ratios": [1, 1.25], "wspace": 0.3})
    for rec, ls, lab in ((rec_g, "-", "global practice"), (rec_h, "--", "Haulani")):
        sel = rec[(rec["contrast"].abs() == 0.3) & (rec["type"] != "glint")]
        for t, g in sel.groupby("type"):
            r = g.groupby("long_side").apply(lambda x: (x["recall_any"] * x["n"]).sum() / x["n"].sum())
            a1.plot(r.index, 100 * r.values, ls, marker="o", ms=2.5, color=TYPE_COLOUR[t],
                    label=TYPE_NAME[t] if ls == "-" else None)
    a1.plot([], [], "k-", label="global practice")
    a1.plot([], [], "k--", label="Haulani")
    a1.axhline(50, color=GREY, lw=0.6, ls=":")
    a1.plot([12], [50], marker="v", color=RED, ms=5)
    a1.text(13, 53, "gate: 12 px block", fontsize=6.5, color=RED)
    a1.set_xscale("log")
    a1.set_xticks([2, 4, 8, 16, 32, 64, 150])
    a1.set_xticklabels(["2", "4", "8", "16", "32", "64", "150"])
    a1.set_ylim(0, 100)
    a1.set_xlabel("long side of the fake (px; 35 m global, 32 m Haulani)")
    a1.set_ylabel("recall at the review cut (%)")
    a1.set_title("(a) Detectors, contrast ±30%", loc="left")
    a1.legend(fontsize=6, ncol=2, loc="upper left")

    types = ["block", "pad", "road", "grid", "lshape"]
    who = ["detectors", "R1", "R3", "R1+R3 agree", "R4", "R5", "R4+R5 agree"]
    cols = [GREY, SKY, BLUE, "#003f63", YELLOW, ORANGE, RED]
    width = 0.8 / len(who)
    for i, (w, c) in enumerate(zip(who, cols)):
        if w == "detectors":
            vals = [100 * det_same.get(t, np.nan) for t in types]
        else:
            g = rev[rev["who"] == w].set_index("type")
            vals = [100 * g.loc[t, "found"] / g.loc[t, "n"] if t in g.index else np.nan for t in types]
        a2.bar(np.arange(len(types)) + (i - (len(who) - 1) / 2) * width, vals, width, color=c, label=w)
    a2.axhline(80, color=GREY, lw=0.6, ls=":")
    a2.set_xticks(np.arange(len(types)))
    n_by_type = rev[rev["who"] == "R1"].set_index("type")["n"]
    a2.set_xticklabels([f"{TYPE_NAME[t]}\n(n = {n_by_type.get(t, 0)})" for t in types])
    a2.set_ylim(0, 105)
    a2.set_ylabel("labelled artificial-looking (%)")
    a2.set_title("(b) Same fakes (≥ 8 px, ±30%): detectors and reviewers", loc="left")
    a2.legend(fontsize=6, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.22))
    save(fig, "recall_by_type")


# ---------------------------------------------------------------- lamp power and hot-spot area

def _area_key(k: str) -> float:
    return float(re.match(r"([0-9.e+]+)", k).group(1))


def fig_power(numbers: dict) -> None:
    lights = json.loads((PRACTICE / "lights.json").read_text())
    heat = json.loads((PRACTICE / "heat.json").read_text())
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.2, 2.8), gridspec_kw={"wspace": 0.28})
    p = [float(x) for x in lights["recall"]]
    a1.plot(p, [100 * v for v in lights["recall"].values()], "k-o", ms=3, lw=1.6,
            label=f"all {lights['status']['ok']} searched frames")
    for (cls, lab), c in zip((("<50", "< 50 m/px"), ("50-150", "50-150 m/px"), ("150-400", "150-400 m/px"),
                              (">400", "> 400 m/px")), (GREEN, BLUE, ORANGE, RED)):
        d = lights["recall_by_class"]["m_px"][cls]
        a1.plot(p, [100 * d[str(int(x))] for x in p], "-o", ms=2, lw=0.9, color=c, label=f"{lab} ({d['frames']})")
    a1.axhline(50, color=GREY, lw=0.6, ls=":")
    a1.set_xscale("log")
    a1.set_ylim(0, 102)
    a1.set_xlabel("in-band lamp power (W into 2π sr)")
    a1.set_ylabel("fake lamps recovered (%)")
    a1.set_title("(a) Night lights, practice frames", loc="left")
    a1.legend(fontsize=6, loc="upper left")

    styles = {"LAMO": "-", "HAMO": "--", "XMO6": ":"}
    for phase, ls in styles.items():
        d = heat["by_phase"][phase]
        for t, c in zip(("300", "400", "600", "1000"), (BLUE, GREEN, ORANGE, RED)):
            r = d["recall"][t]
            xs = [_area_key(k) for k in r]
            a2.plot(xs, [100 * v for v in r.values()], ls, color=c, lw=1.0,
                    label=f"{t} K" if phase == "LAMO" else None)
    for phase, ls in styles.items():
        d = heat["by_phase"][phase]
        a2.plot([], [], ls, color="k", lw=1.0, label=f"{phase} ({d['cubes']} cubes, {d['pixel_area_m2']:,} m² px)")
    a2.axhline(50, color=GREY, lw=0.6, ls=":")
    a2.set_xscale("log")
    a2.set_ylim(0, 102)
    a2.set_xlabel("hot area (m²)")
    a2.set_ylabel("fake hot spots recovered (%)")
    a2.set_title("(b) Daylight heat at 5 µm, practice cubes", loc="left")
    a2.legend(fontsize=6, ncol=2, loc="upper center", bbox_to_anchor=(0.5, -0.2))
    save(fig, "power_recall")


def fig_gamma(numbers: dict) -> None:
    g = json.loads((PRACTICE / "gamma.json").read_text())
    f = pd.DataFrame(g["fakes"])
    fig, ax = plt.subplots(figsize=(3.5, 2.6))
    ax.plot(f["amplitude_cps_at_385km"], 100 * f["recovered_fraction"], "k-o", ms=3)
    ax.axhline(50, color=GREY, lw=0.6, ls=":")
    ax.set_xlabel("point-source amplitude (counts/s at 385 km)")
    ax.set_ylabel("fakes recovered (%)")
    ax.set_ylim(-2, 102)
    top = ax.secondary_xaxis("top", functions=(lambda x: x / g["typical_sigma_a_cps"],
                                                lambda s: s * g["typical_sigma_a_cps"]))
    top.set_xlabel("amplitude / typical error")
    ax.text(0.02, 0.95, f"TS ≥ {g['threshold_ts']:.1f}, {g['shuffles']} shuffles", transform=ax.transAxes, fontsize=7,
            va="top")
    save(fig, "gamma_recall")


FIGS = {"map": fig_map, "recall": fig_recall, "power": fig_power, "gamma": fig_gamma}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", default=",".join(FIGS))
    a = ap.parse_args()
    numbers = json.loads(NUMBERS.read_text()) if NUMBERS.exists() else {}
    for name in a.only.split(","):
        FIGS[name](numbers)
    NUMBERS.write_text(json.dumps(numbers, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)) + "\n")
    print("wrote", NUMBERS)


if __name__ == "__main__":
    main()
