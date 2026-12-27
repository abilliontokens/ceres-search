"""Raw (camera-geometry) cutouts of change_-03.4564_309.1055 in the frames of the step and their neighbours.

Locates the ground point in each raw L1B frame with the repo's ISIS route (stack.raw_positions: dawnfc2isis,
spiceinit on the Ahuna DLR DTM, campt), after undoing that frame's registration shift as stack.raw_verify_task
does. Writes raw_cutouts.png and raw_cutouts.csv next to this file. Run with the repo's .venv python from the
repo root.
"""
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path.home() / "et-study/ceres-search"
sys.path.insert(0, str(REPO / "src"))
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from isis import isis  # noqa: E402
from pds import read_label  # noqa: E402
from stack import grid_of, raw_positions  # noqa: E402

OUT = Path(__file__).resolve().parent
LINE, SAMP = 116.83, 282.0          # grid px of the place (results/main/stack_change_ahuna.csv, spot 876)
FRAMES = ["FC21B0053310_16025011843F1E", "FC21B0053311_16025012103F1E",   # 2 min apart, views NE / SW
          "FC21B0056735_16045021841F1C", "FC21B0056736_16045022101F1C",   # 2 min apart, views NE / S
          "FC21B0070026_16165081900F1C", "FC21B0070027_16165082100F1C",   # early frame and its partner
          "FC21B0074264_16187154728F1E", "FC21B0074265_16187154948F1E",   # last 'before' date
          "FC21B0074523_16189221217F1E", "FC21B0074524_16189221437F1E",   # first 'after' date
          "FC21B0078823_16212053955F1I", "FC21B0078824_16212054215F1I"]   # late frame and its partner
HALF = 20


def one(product: str, shift: tuple[float, float]) -> dict:
    work = Path(tempfile.mkdtemp(prefix="raw_", dir=OUT / "work"))
    try:
        lat, lon = grid_of("ahuna").to_latlon(np.array([LINE - shift[0]]), np.array([SAMP - shift[1]]))
        cub, pos = raw_positions("ahuna", product, lat, lon, work)
        if pos[0] is None:
            return {"product": product, "located": False}
        raw = work / "full.raw"
        isis("isis2raw", from_=cub, to=raw, bittype="32bit", endian="lsb", storageorder="bsq", stretch="none", cwd=work)
        img = np.fromfile(raw, "<f4").reshape(1024, 1024)
        img = np.where(np.abs(img) < 1e30, img, np.nan)
        s, l = pos[0]
        y, x = int(round(l - 1)), int(round(s - 1))
        crop = np.pad(img, HALF + 1, constant_values=np.nan)[y + 1:y + 2 * HALF + 2, x + 1:x + 2 * HALF + 2]
        np.save(work.parent / f"{product}_crop.npy", crop)
        lab = read_label(REPO / "data/fc" / f"{product}.IMG")
        c3 = img[y - 1:y + 2, x - 1:x + 2]
        return {"product": product, "located": True, "det_line": y, "det_samp": x,
                "north_azimuth": float(lab["NORTH_AZIMUTH"].value), "exp_ms": float(lab["EXPOSURE_DURATION"].value),
                "spot_3x3_mean": float(np.nanmean(c3)), "crop_median": float(np.nanmedian(crop)),
                "spot_over_crop_median": float(np.nanmean(c3) / np.nanmedian(crop)),
                "crop_max_over_median": float(np.nanmax(crop) / np.nanmedian(crop))}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main() -> None:
    (OUT / "work").mkdir(exist_ok=True)
    idx = pd.read_csv(REPO / "data/proj/ahuna/index.csv").drop_duplicates("product", keep="last").set_index("product")
    rows = [one(p, (idx.loc[p, "dl"], idx.loc[p, "ds"])) for p in FRAMES]
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "raw_cutouts.csv", index=False)
    print(df.to_string())
    fig, axes = plt.subplots(2, 6, figsize=(18, 6.6))
    for ax, r in zip(axes.ravel(), rows):
        ax.set_xticks([]), ax.set_yticks([])
        f = OUT / "work" / f"{r['product']}_crop.npy"
        if not r.get("located") or not f.exists():
            ax.set_title(f"{r['product'][:12]}: not located", fontsize=8)
            continue
        crop = np.load(f)
        lo, hi = np.nanpercentile(crop, [1, 99])
        ax.imshow(crop, cmap="gray", vmin=lo, vmax=hi, interpolation="nearest")
        ax.plot(HALF, HALF, "r+", ms=12)
        az = np.radians(r["north_azimuth"])
        # NORTH_AZIMUTH: clockwise from the image 'up' (line direction reversed for display) to north
        ax.annotate("N", xy=(34 + 5 * np.sin(az), 6 - 5 * np.cos(az)), xytext=(34, 6), color="yellow",
                    arrowprops=dict(arrowstyle="<-", color="yellow"), fontsize=7)
        ax.set_title(f"{r['product'][:12]} det ({r['det_line']},{r['det_samp']})\n"
                     f"3x3/median {r['spot_over_crop_median']:.2f}, max/median {r['crop_max_over_median']:.2f}", fontsize=8)
    fig.suptitle("Raw L1B frames at camera resolution (41 x 41 px, ~35 m/px, camera orientation), red + = the place", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT / "raw_cutouts.png", dpi=90)
    for f in (OUT / "work").glob("*_crop.npy"):
        f.unlink()


if __name__ == "__main__":
    main()
