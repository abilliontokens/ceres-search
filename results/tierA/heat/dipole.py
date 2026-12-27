"""Cold neighbours of each Tier A spot pixel: minimum dT within +-2 lines and +-3 samples, against the same
statistic at random usable pixels of the same cube. Writes dipole.csv."""
import numpy as np, pandas as pd
from common import OUT, cube

def nmin(dt, l, s):
    w = dt[max(l - 2, 0):l + 3, max(s - 3, 0):s + 4]
    return np.nanmin(w) if np.isfinite(w).any() else np.nan

it = pd.read_csv(OUT / "items_cubes.csv")
rng = np.random.default_rng(0)
rows = []
for r in it.to_dict("records"):
    c = cube(r["product"]); dt = c["dt"]
    own = nmin(dt, r["line"], r["samp"])
    li, si = np.nonzero(c["use"]); k = rng.choice(len(li), 2000, replace=False)
    ref = np.array([nmin(dt, a, b) for a, b in zip(li[k], si[k])])
    rows.append({"id": r["id"], "product": r["product"], "line": r["line"], "samp": r["samp"],
                 "min_dT_near_spot": round(float(own), 1), "random_pixels_median_min_dT": round(float(np.nanmedian(ref)), 1),
                 "random_share_at_or_below": round(float(np.nanmean(ref <= own)), 3)})
d = pd.DataFrame(rows); d.to_csv(OUT / "dipole.csv", index=False)
print(d.to_string()); print("spots with a neighbour <= -10 K:", int((d.min_dT_near_spot <= -10).sum()), "of", len(d),
      "; median random-pixel share at or below:", d.random_share_at_or_below.median())
