"""Operator look at one Occator-box candidate: the mosaic and every projected occatorbox frame
that covers it, 81x81 mosaic pixels around a point, each with its date, scale and Sun.
usage: .venv/bin/python ops/box_frames.py LINE SAMP OUT.png   (regional_occator grid pixels)"""
import sys

sys.path.insert(0, "src")
import numpy as np
from PIL import Image, ImageDraw

from candidates import sun_az_el
from isis_map import load
from stack import index_of
from tiles import Maps

H = 40


def norm(a: np.ndarray) -> Image.Image:
    a = a.astype(float)
    lo, hi = np.nanpercentile(a, [1, 99])
    a = np.clip((a - lo) / (hi - lo + 1e-9), 0, 1)
    return Image.fromarray((np.nan_to_num(a) * 255).astype(np.uint8)).resize((320, 320), Image.NEAREST)


def main() -> None:
    line, samp, out = float(sys.argv[1]), float(sys.argv[2]), sys.argv[3]
    maps = Maps()
    g = maps["regional_occator"][0].grid
    lat, lon = (float(x) for x in g.to_latlon(line, samp))
    L, S = int(round(line)), int(round(samp))
    panels = [("mosaic", norm(maps["regional_occator"][0].window(L - H, L + H + 1, S - H, S + H + 1)))]
    for f in index_of("occatorbox").to_dict("records"):
        if not (f["line0"] <= L - H and f["line0"] + f["h"] > L + H and f["samp0"] <= S - H and f["samp0"] + f["w"] > S + H):
            continue
        dn = load("occatorbox", f["product"], with_angles=False)
        y, x = L - int(dn["line0"]), S - int(dn["samp0"])
        az, el = sun_az_el(lat, lon, f["sun_lat"], f["sun_lon"])
        label = f"{str(f['time'])[:10]} {f['m_px']:.0f} m/px Sun az {float(az):.0f} el {float(el):.0f}"
        panels.append((label, norm(dn["dn"][y - H:y + H + 1, x - H:x + H + 1])))
    sheet = Image.new("RGB", (330 * len(panels), 360), "white")
    d = ImageDraw.Draw(sheet)
    for i, (t, p) in enumerate(panels):
        sheet.paste(p.convert("RGB"), (i * 330, 30))
        d.text((i * 330 + 4, 8), t, fill="black")
    sheet.save(out)
    print(f"{lat:.4f} {lon:.4f}: {len(panels) - 1} frames -> {out}")


if __name__ == "__main__":
    main()
