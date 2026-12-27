"""Per-cube and per-detector-sample statistics of the frozen heat residuals over every processed IR cube.

Writes scan_cubes.csv (one row per cube) and scan_samples.npz (per phase and set: usable pixels, pixels above
17.08 K, flagged pixels, sum and sum of squares of dT, saturated-code pixels, by detector sample 0..255).
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
from scipy import ndimage

from common import HI, LO, OUT, index, vh


def one(product: str):
    r = index().loc[product].to_dict() | {"product": product}
    c = vh.residuals(r, False)
    if c is None:
        return None
    f = vh.flag(c["dt"], LO, HI)
    use, dt, sat = c["use"], c["dt"], c["sat"]
    n_spots = ndimage.label(f, structure=np.ones((3, 3)))[1]
    near_sat = ndimage.binary_dilation(sat, np.ones((3, 3))) & ~sat
    s = np.arange(dt.shape[1])
    per = {
        "use": use.sum(0), "over": (np.nan_to_num(dt, nan=-np.inf) > LO).sum(0), "flag": f.sum(0),
        "sum": np.where(use, dt, 0).sum(0), "sum2": np.where(use, dt**2, 0).sum(0),
        "sat_day": (sat & c["day"]).sum(0),
    }
    dtu = dt[use]
    rec = {
        "product": product, "volume": r["volume"], "phase": c["phase"], "practice": bool(r["practice"]),
        "time": r["time"], "lines": dt.shape[0], "samples": dt.shape[1], "n_use": int(use.sum()),
        "sigma_mad": float(1.4826 * np.median(np.abs(dtu - np.median(dtu)))),
        "p9999": float(np.percentile(dtu, 99.99)), "n_over_lo": int((dtu > LO).sum()),
        "n_flag": int(f.sum()), "n_spots": int(n_spots), "a": c["a"], "b": c["b"], "share": float(c["share"]),
        "T_med": float(np.median(c["t"][use])), "res_med_m": float(np.median(c["res"][use])),
        "inc_med": float(np.median(c["inc"][use])), "emi_med": float(np.median(c["emi"][use])),
        "has_sat_array": "sat" in np.load(vh.VIR / "geo" / f"{product}.npz").files,
        "n_sat_day": int((sat & c["day"]).sum()), "n_sat_use": int((sat & use).sum()),
        "n_use_next_to_sat": int((near_sat & use).sum()), "n_flag_next_to_sat": int((near_sat & f).sum()),
        "n_flag_edge8": int(f[:, (s < 8) | (s >= dt.shape[1] - 8)].sum()),
        "n_flag_s192": int(f[:, s >= 192].sum()), "n_use_s192": int(use[:, s >= 192].sum()),
    }
    return rec, per


def main() -> None:
    products = list(index().index)
    recs, acc = [], {}
    with ProcessPoolExecutor(4) as ex:
        for out in ex.map(one, products, chunksize=8):
            if out is None:
                continue
            rec, per = out
            recs.append(rec)
            key = f"{rec['phase']}_{'practice' if rec['practice'] else 'main'}"
            for k, v in per.items():
                a = acc.setdefault(f"{key}__{k}", np.zeros(256))
                a[: len(v)] += v
    pd.DataFrame(recs).to_csv(OUT / "scan_cubes.csv", index=False)
    np.savez(OUT / "scan_samples.npz", **acc)
    print(len(recs), "cubes")


if __name__ == "__main__":
    main()
