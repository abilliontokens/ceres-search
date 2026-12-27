"""Flag rate of the frozen heat rule against local geometry, per phase, over all main cubes.

Per usable pixel: local incidence (phocube on the HAMO DTM), ellipsoid incidence (index sub-solar point),
their difference (positive = the DTM tilts the pixel away from the Sun), local solar time.
Writes geom_rates.csv and fig/geom_rates.png.
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from common import HI, LO, OUT, index, local_time, unit, vh  # noqa: E402

BINS = {"inc_local": np.arange(0, 75, 5.0), "inc_minus_ell": np.arange(-40, 45, 5.0),
        "local_time_h": np.arange(6, 18.5, 0.5)}


def one(product):
    r = index().loc[product].to_dict() | {"product": product}
    if r["practice"]:
        return None
    c = vh.residuals(r, False)
    if c is None:
        return None
    use = c["use"]
    f = vh.flag(c["dt"], LO, HI)[use]
    lat, lon = c["lat"][use], c["lon"][use]
    ell = np.degrees(np.arccos(np.clip(unit(lat, lon) @ unit(r["sun_lat"], r["sun_lon"]), -1, 1)))
    vals = {"inc_local": c["inc"][use], "inc_minus_ell": c["inc"][use] - ell,
            "local_time_h": local_time(lon, r["sun_lon"])}
    out = {}
    for k, b in BINS.items():
        out[k] = (np.histogram(vals[k], b)[0], np.histogram(vals[k][f], b)[0])
    return c["phase"], out


def main():
    acc = {}
    with ProcessPoolExecutor(4) as ex:
        for res in ex.map(one, list(index().index), chunksize=8):
            if res is None:
                continue
            ph, out = res
            for k, (n, fl) in out.items():
                a = acc.setdefault((ph, k), [np.zeros(len(BINS[k]) - 1), np.zeros(len(BINS[k]) - 1)])
                a[0] += n
                a[1] += fl
    rows = []
    for (ph, k), (n, fl) in acc.items():
        b = BINS[k]
        for i in range(len(n)):
            rows.append({"phase": ph, "variable": k, "lo": b[i], "hi": b[i + 1], "pixels": int(n[i]), "flagged": int(fl[i]),
                         "rate_per_1e4": round(fl[i] / n[i] * 1e4, 3) if n[i] else np.nan})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "geom_rates.csv", index=False)
    fig, axs = plt.subplots(1, 3, figsize=(13, 3.8))
    for ax, k in zip(axs, BINS):
        for ph, g in df[df.variable == k].groupby("phase"):
            g = g[g.pixels > 2000]
            ax.semilogy(0.5 * (g.lo + g.hi), g.rate_per_1e4.replace(0, np.nan), "o-", ms=3, label=ph)
        ax.set_xlabel({"inc_local": "local incidence, DTM (deg)", "inc_minus_ell": "local minus ellipsoid incidence (deg)",
                       "local_time_h": "local solar time (h)"}[k])
        ax.set_ylabel("flagged pixels per 10^4 usable")
    axs[0].legend(fontsize=7)
    fig.suptitle("Frozen heat flag rate against geometry, main cubes (bins with > 2000 pixels)", fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT / "fig/geom_rates.png", dpi=110)


if __name__ == "__main__":
    main()
