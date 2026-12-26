"""Thin wrapper around USGS ISIS 9.0.0 (its own conda environment) and the shape models it needs."""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np

from pds import DATA, Grid, read_map

ENV = Path(os.environ.get("CS_ISIS_ENV", Path.home() / "miniforge3/envs/isis9.0.0"))
ISISDATA = Path.home() / "isisdata"
SHAPES = DATA / "shapes"
NULL = -1e30  # anything at or below this in an ISIS float raster is a special pixel


class IsisError(RuntimeError):
    pass


def isis(app: str, *flags: str, cwd: Path | None = None, tries: int = 1, **params) -> str:
    """Run one ISIS app (`from_` stands for `from`); returns stdout, raises IsisError on failure."""
    env = os.environ | {"ISISROOT": str(ENV), "ISISDATA": str(ISISDATA), "OMP_NUM_THREADS": "1",
                        "PATH": f"{ENV / 'bin'}:{os.environ['PATH']}", "PROJ_DATA": str(ENV / "share/proj")}
    cmd = [str(ENV / "bin" / app), *flags, *(f"{k.rstrip('_')}={v}" for k, v in params.items())]
    for k in range(tries):
        r = subprocess.run(cmd, cwd=cwd or tempfile.gettempdir(), env=env, capture_output=True, text=True)
        if r.returncode == 0:
            return r.stdout
        if k + 1 < tries:
            time.sleep(5 * 3**k)
    raise IsisError(f"{app}: {(r.stderr or r.stdout).strip()[:600]}")


def write_cube(arr: np.ndarray, out: Path, grid: Grid) -> Path:
    """float32 array on an equirectangular grid -> ISIS cube with its map projection. NaN becomes NULL."""
    assert grid.kind == "equ" and arr.shape == grid.shape
    raw = out.with_suffix(".raw")
    np.where(np.isfinite(arr), arr, -1e32).astype("<f4").tofile(raw)
    isis("raw2isis", from_=raw, to=out, samples=arr.shape[1], lines=arr.shape[0], bands=1, bittype="real",
         byteorder="lsb", setnullrange="yes", nullmin=-1.1e32, nullmax=-0.9e32)
    raw.unlink()
    mp = map_file(grid, out.with_suffix(".map"))
    # maplab places the grid by one reference pixel (1-based) with known projection coordinates.
    mres = grid.m_per_px
    x = -grid.samp0 * mres
    y = grid.line0 * mres
    isis("maplab", from_=out, map=mp, sample=0.5, line=0.5, coordinates="xy", x=x - 0.5 * mres, y=y + 0.5 * mres)
    return out


def map_file(grid: Grid, path: Path, window: tuple[int, int, int, int] | None = None) -> Path:
    """Map template for the grid, optionally limited to (line0, line1, samp0, samp1)."""
    l0, l1, s0, s1 = window or (0, 0, 0, 0)
    la1, lo0 = grid.to_latlon(l0 - 0.5, s0 - 0.5)
    la0, lo1 = grid.to_latlon(l1 - 0.5, s1 - 0.5)
    rng = (f"  MinimumLatitude = {float(la0)}\n  MaximumLatitude = {float(la1)}\n"
           f"  MinimumLongitude = {float(lo0)}\n  MaximumLongitude = {float(lo1)}\n") if window else ""
    path.write_text(
        "Group = Mapping\n  ProjectionName = SimpleCylindrical\n"
        f"  CenterLongitude = {grid.lon0}\n  TargetName = Ceres\n"
        "  EquatorialRadius = 470000.0 <meters>\n  PolarRadius = 470000.0 <meters>\n"
        "  LatitudeType = Planetocentric\n  LongitudeDirection = PositiveEast\n  LongitudeDomain = 360\n"
        f"{rng}  PixelResolution = {grid.m_per_px} <meters/pixel>\n  Scale = {grid.ppd} <pixels/degree>\n"
        "EndGroup\nEnd\n")
    return path


def shape_model(name: str, stride: int = 1) -> Path:
    """Radius cube (metres) from a DTM product name such as CE_LAMO_L_AHUNAMONS_EQU_DTM, prepared with demprep."""
    SHAPES.mkdir(parents=True, exist_ok=True)
    out = SHAPES / f"{name}.cub"
    if not out.exists():
        p = read_map(DATA / "maps" / f"{name}.IMG")
        tmp = SHAPES / f"{name}.tmp.cub"
        write_cube(p.window(0, p.grid.shape[0], 0, p.grid.shape[1]) + 470000.0, tmp, p.grid)
        isis("demprep", from_=tmp, to=out)
        tmp.unlink()
    return out


def read_cube(path: Path) -> tuple[np.ndarray, dict]:
    """All bands as float32 (NaN for special pixels) plus the corner coordinates of a projected cube."""
    raw = path.with_name(path.stem + "_out.raw")  # isis2raw always writes a .raw file
    isis("isis2raw", from_=path, to=raw, bittype="32bit", endian="lsb", storageorder="bsq", stretch="none")
    text = isis("catlab", from_=path)
    dims = [int(re.search(rf"\b{k}\s*=\s*(\d+)", text).group(1)) for k in ("Bands", "Lines", "Samples")]
    a = np.fromfile(raw, "<f4").reshape(dims)
    raw.unlink()
    a[(a <= NULL) | (np.abs(a) > 1e30)] = np.nan
    info = {}
    for k in ("UpperLeftCornerX", "UpperLeftCornerY", "PixelResolution"):
        if m := re.search(rf"{k}\s*=\s*([-+\d.eE]+)", text):
            info[k] = float(m.group(1))
    return a, info


def offset_on(grid: Grid, info: dict) -> tuple[int, int]:
    """(line, sample) of a projected cube's first pixel, rounded to the grid.

    ISIS starts maps on whole multiples of the pixel size, the DLR grids on half pixels, so the
    rounding leaves up to half a pixel for the registration step to remove."""
    m = grid.m_per_px
    line = grid.line0 - (info["UpperLeftCornerY"] / m - 0.5)
    samp = grid.samp0 + info["UpperLeftCornerX"] / m + 0.5
    return round(line), round(samp)
