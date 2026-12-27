"""Does the 5 um excess follow the sunlight the pixel actually reflects?

For the 37 cubes holding Tier A spots (cached in data/vir/qub): apparent I/F from the median radiance over
1.2-2.4 um divided by the solar irradiance (spectra.solar(), label Sun distance), i.e. albedo x illumination as
seen. Three per-cube models of the 5 um brightness temperature T (usable pixels, same robust fit as vir_heat):
  frozen:  T = a + b cos(i_DTM)^(1/4)                     (vir_heat, local incidence from the HAMO DTM)
  refl:    T = a + b (I/F)^(1/4)                          (illumination taken from the reflected light)
  both:    T = a + b cos(i_DTM)^(1/4) + c (I/F)^(1/4)
Writes refl_model.csv (per item spot) and refl_model_cubes.csv (per cube), fig/refl_<product>.png.
"""
from __future__ import annotations

import warnings

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import ndimage  # noqa: E402

from common import HI, LO, OUT, cube, vh  # noqa: E402
import spectra  # noqa: E402

warnings.simplefilter("ignore", RuntimeWarning)
SUN = spectra.solar()


def robust(x: np.ndarray, t: np.ndarray) -> np.ndarray:
    """Residual of t against the columns of x, 5 rounds of 3-sigma clipping (as vir_heat.fit_residual)."""
    use = np.ones(len(t), bool)
    for _ in range(5):
        coef = np.linalg.lstsq(x[use], t[use], rcond=None)[0]
        d = t - x @ coef
        use = np.abs(d - np.median(d)) < 3 * 1.4826 * np.median(np.abs(d - np.median(d))) + 1e-9
    return d


def iof(product):
    lab = spectra.CACHE / product / f"{product}.LBL"
    rad, wl, au = vh.read_qube(lab, lab.with_suffix(".QUB"))
    e = SUN / (np.pi * au**2)
    w = (wl >= 1.2) & (wl <= 2.4)
    return np.nanmedian(rad[..., w] / e[w], -1)


def main():
    it = pd.read_csv(OUT / "items_cubes.csv")
    rows, crow = [], []
    for p, g in it.groupby("product"):
        c = cube(p)
        use = c["use"]
        q = iof(p)
        ok = use & (q > 0)
        t = c["t"][ok]
        cos4 = np.cos(np.radians(c["inc"][ok])) ** 0.25
        q4 = q[ok] ** 0.25
        one = np.ones_like(t)
        maps = {}
        for name, x in {"frozen": np.c_[one, cos4], "refl": np.c_[one, q4], "both": np.c_[one, cos4, q4]}.items():
            m = np.full(use.shape, np.nan)
            m[ok] = robust(x, t)
            maps[name] = m
        rec = {"product": p, "phase": c["phase"], "usable": int(ok.sum())}
        for name, m in maps.items():
            f = vh.flag(m, LO, HI)
            rec |= {f"sigma_{name}": round(float(1.4826 * np.nanmedian(np.abs(m[ok] - np.nanmedian(m[ok])))), 2),
                    f"flag_px_{name}": int(f.sum()),
                    f"spots_{name}": int(ndimage.label(f, structure=np.ones((3, 3)))[1])}
        rec["corr_T_iof"] = round(float(np.corrcoef(t, q4)[0, 1]), 3)
        rec["corr_T_cosDTM"] = round(float(np.corrcoef(t, cos4)[0, 1]), 3)
        crow.append(rec)
        for r in g.to_dict("records"):
            ln, sm = int(r["line"]), int(r["samp"])
            pct = float((q[ok] < q[ln, sm]).mean() * 100)
            same_inc = ok & (np.abs(c["inc"] - c["inc"][ln, sm]) <= 2.5)
            rows.append({"id": r["id"], "product": p, "line": ln, "samp": sm, "phase": c["phase"],
                         "inc_local": r["inc_local"], "iof": round(float(q[ln, sm]), 4),
                         "iof_percentile_in_cube": round(pct, 1),
                         "iof_percentile_at_same_inc": round(float((q[same_inc] < q[ln, sm]).mean() * 100), 1),
                         "dT_frozen": round(float(maps["frozen"][ln, sm]), 2), "dT_refl": round(float(maps["refl"][ln, sm]), 2),
                         "dT_both": round(float(maps["both"][ln, sm]), 2),
                         "flag_refl": bool(vh.flag(maps["refl"], LO, HI)[ln, sm]),
                         "flag_both": bool(vh.flag(maps["both"], LO, HI)[ln, sm])})
        # figure: T against cos(i_DTM)^(1/4) and against (I/F)^(1/4), the cube's Tier A spots in red
        fig, axs = plt.subplots(1, 2, figsize=(9, 3.6), sharey=True)
        for ax, x, lab_ in ((axs[0], cos4, "cos(local incidence, DTM)^(1/4)"), (axs[1], q4, "(apparent I/F 1.2-2.4 um)^(1/4)")):
            ax.scatter(x, t, s=1, c="0.7", rasterized=True)
            ax.set_xlabel(lab_)
        for r in g.to_dict("records"):
            ln, sm = int(r["line"]), int(r["samp"])
            axs[0].plot(np.cos(np.radians(c["inc"][ln, sm])) ** 0.25, c["t"][ln, sm], "r*", ms=9)
            axs[1].plot(q[ln, sm] ** 0.25, c["t"][ln, sm], "r*", ms=9)
        axs[0].set_ylabel("T_b at 4.90-5.00 um (K)")
        fig.suptitle(f"{p} ({c['phase']}): usable pixels (grey), Tier A spot(s) (red)", fontsize=9)
        fig.tight_layout()
        fig.savefig(OUT / f"fig/refl_{p}.png", dpi=100)
        plt.close(fig)
        print(p, flush=True)
    pd.DataFrame(rows).to_csv(OUT / "refl_model.csv", index=False)
    pd.DataFrame(crow).to_csv(OUT / "refl_model_cubes.csv", index=False)


if __name__ == "__main__":
    main()
