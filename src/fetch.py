"""Download the study's data. Resumable: finished files are recorded with size and MD5.

    python src/fetch.py index|static|frames|all [--workers 4]
    python src/fetch.py check            # gate: every manifest row present with the listed size

One manifest per group in data/manifests/<group>.csv: url, path, bytes, md5, status.
Night frames and VIR archives are downloaded in rolling batches by lights.py and vir_heat.py.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import sys
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from diskguard import ensure_room
from frames import FC_VOLUMES, select_all
from pds import DATA

BASE = "https://sbnarchive.psi.edu/pds3/dawn"
MANIFESTS = DATA / "manifests"
ASTRO = "https://astrogeology.usgs.gov/ckan/dataset/6c684fc5-91e2-4381-9d72-15dd5e02cdcf/resource"
CRATERS = f"{ASTRO}/9ffe7225-0d7c-42db-ac3b-bb2a2320d67b/download/ceres_dawn_fc2_craterdatabase_zeilnhofer_2020_v2.zip"
GAZETTEER = "https://asc-planetarynames-data.s3.us-west-2.amazonaws.com/CERES_nomenclature_center_pts.kmz"
FIELDS = ["url", "path", "bytes", "md5", "status"]


def static_items() -> list[dict]:
    items = []

    def add(url, path, md5=""):
        items.append({"url": url, "path": path, "md5": md5})

    for vol, names in {
        "DWNCLCFC2_2": ["CE_LAMO_G_00N_180E_EQU_CLR", "CE_LAMO_G_90N_000E_STE_CLR", "CE_LAMO_G_90S_000E_STE_CLR"],
        "DWNCHSPG_2": ["CE_HAMO_G_00N_180E_EQU_DTM", "CE_HAMO_G_90N_000E_STE_DTM", "CE_HAMO_G_90S_000E_STE_DTM"],
    }.items():
        sums = volume_md5(f"fc/{vol}")
        for n in names:
            add(f"{BASE}/fc/{vol}/DATA/{n}.IMG", f"maps/{n}.IMG", sums.get(f"DATA/{n}.IMG", ""))
    sums = volume_md5("fc/DWNCLSPG_2")
    for region in ("AHUNAMONS", "HAULANI", "IKAPATI", "OCCATOR"):
        for sub, kind in (("DTM", "DTM"), ("MOSAIC", "CLR")):
            n = f"CE_LAMO_L_{region}_EQU_{kind}.IMG"
            add(f"{BASE}/fc/DWNCLSPG_2/DATA/{sub}/{n}", f"maps/{n}", sums.get(f"DATA/{sub}/{n}", ""))
    for n in ("DWNCGRD_1B_v3_190607.zip", "DWNCGRD_2_171115.zip"):
        add(f"{BASE}/grand/{n}", f"grand/{n}")
    add(CRATERS, "tables/craters.zip")
    add(GAZETTEER, "tables/CERES_nomenclature_center_pts.kmz")
    return items


def index_items() -> list[dict]:
    out = []
    for v in FC_VOLUMES:
        out += [{"url": f"{BASE}/fc/{v}/INDEX/GEOM_INDEX.TAB", "path": f"index/{v}.TAB", "md5": ""},
                {"url": f"{BASE}/fc/{v}/MD5_CHECKSUM.TXT", "path": f"index/{v}.md5", "md5": ""}]
    return out


_md5_cache: dict[str, dict[str, str]] = {}


def volume_md5(vol: str) -> dict[str, str]:
    """{path in volume: md5} from the volume's MD5_CHECKSUM.TXT (empty if it has none)."""
    if vol not in _md5_cache:
        local = DATA / "index" / f"{vol.split('/')[-1]}.md5"
        if local.exists():
            text = local.read_text("latin-1")
        else:
            r = session().get(f"{BASE}/{vol}/MD5_CHECKSUM.TXT", timeout=120)
            text = r.text if r.ok else ""
        rows = (ln.split(None, 1) for ln in text.splitlines() if ln.strip())
        _md5_cache[vol] = {p[1].strip().lstrip("*").replace("\\", "/").removeprefix("./"): p[0].lower()
                           for p in rows if len(p) == 2}
    return _md5_cache[vol]


_local = threading.local()


def session() -> requests.Session:
    if not hasattr(_local, "s"):
        _local.s = requests.Session()
    return _local.s


def download(url: str, dest: Path, md5: str = "", tries: int = 5) -> int:
    """Fetch url to dest (resuming dest.part), verify size and MD5, return the size."""
    part = dest.with_name(dest.name + ".part")
    dest.parent.mkdir(parents=True, exist_ok=True)
    err: Exception | None = None
    for k in range(tries):
        try:
            have = part.stat().st_size if part.exists() else 0
            headers = {"Accept-Encoding": "identity"}
            if have:
                headers["Range"] = f"bytes={have}-"
            with session().get(url, headers=headers, stream=True,
                               timeout=(30, 120)) as r:
                if r.status_code == 404:
                    raise FileNotFoundError(url)
                if r.status_code == 416:
                    part.unlink()
                    raise OSError("stale partial file")
                r.raise_for_status()
                if have and r.status_code != 206:
                    have = 0
                # Text files come chunked without a length; their size is whatever arrives.
                n = r.headers.get("Content-Length")
                total = have + int(n) if n else None
                ensure_free(int(n or 0))
                with open(part, "ab" if have else "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
            size = part.stat().st_size
            if total is not None and size != total:
                raise OSError(f"{size} of {total} bytes")
            if md5:
                h = hashlib.md5()
                with open(part, "rb") as f:
                    while b := f.read(1 << 22):
                        h.update(b)
                if h.hexdigest() != md5:
                    part.unlink()
                    raise OSError("MD5 mismatch")
            part.replace(dest)
            return size
        except FileNotFoundError:
            raise
        except (requests.RequestException, OSError) as e:
            err = e
            time.sleep(5 * 2**k)
    raise RuntimeError(f"{url}: {err}")


_room = {"left": 0, "lock": threading.Lock()}


def ensure_free(n: int) -> None:
    """diskguard check for every file; the folder is re-walked only when the known headroom runs low."""
    with _room["lock"]:
        if _room["left"] < n + 5 * 1024**3:
            _room["left"] = ensure_room(n) + n
        _room["left"] -= n


def run(group: str, items: list[dict], workers: int) -> int:
    MANIFESTS.mkdir(parents=True, exist_ok=True)
    mf = MANIFESTS / f"{group}.csv"
    done = {}
    if mf.exists():
        with open(mf, newline="") as f:
            done = {r["path"]: r for r in csv.DictReader(f)}
    rows = {i["path"]: {**i, "bytes": "", "status": "pending"} for i in items}
    todo = []
    for p, r in rows.items():
        d = done.get(p)
        f = DATA / p
        if d and d["status"] in ("ok", "extracted") and f.exists() and f.stat().st_size == int(d["bytes"]):
            rows[p] = d
        else:
            todo.append(r)
    lock = threading.Lock()

    def save():
        tmp = mf.with_suffix(".tmp")
        with open(tmp, "w", newline="") as f:
            w = csv.DictWriter(f, FIELDS)
            w.writeheader()
            w.writerows({k: r[k] for k in FIELDS} for r in rows.values())
        tmp.replace(mf)

    def one(r):
        try:
            r["bytes"] = download(r["url"], DATA / r["path"], r["md5"])
            r["status"] = "ok"
        except FileNotFoundError:
            r["status"] = "missing (404)"
        except Exception as e:  # recorded in the manifest and reported by the exit code
            r["status"] = f"error: {e}"[:200]
        with lock:
            n = sum(x["status"] != "pending" for x in rows.values())
            if n % 50 == 0 or not str(r["status"]).startswith("ok"):
                print(time.strftime("%H:%M:%S"), group, n, "/", len(rows), r["path"], r["status"], flush=True)
                save()

    save()
    with ThreadPoolExecutor(workers) as ex:
        list(ex.map(one, todo))
    save()
    bad = [r for r in rows.values() if r["status"] != "ok"]
    print(f"{group}: {len(rows) - len(bad)} ok, {len(bad)} not ok", flush=True)
    return len(bad)


def frame_items() -> list[dict]:
    df = select_all()
    out = []
    for vol, g in df.groupby("volume"):
        sums = volume_md5(f"fc/{vol}")
        out += [{"url": f"{BASE}/fc/{vol}/{p}", "path": f"fc/{n}.IMG", "md5": sums.get(p, "")}
                for p, n in zip(g["path"], g["product"])]
    return out


def check() -> int:
    bad = 0
    for mf in sorted(MANIFESTS.glob("*.csv")):
        with open(mf, newline="") as f:
            rows = list(csv.DictReader(f))
        miss = [r["path"] for r in rows
                if r["status"] != "ok" or not (DATA / r["path"]).exists()
                or (DATA / r["path"]).stat().st_size != int(r["bytes"])]
        nomd5 = sum(not r["md5"] for r in rows)
        gb = sum(int(r["bytes"] or 0) for r in rows) / 1e9
        print(f"{mf.stem}: {len(rows)} files, {gb:.2f} GB, {len(miss)} bad, {nomd5} without a published MD5", miss[:5])
        bad += len(miss)
    return bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["index", "static", "frames", "all", "check"])
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    if a.what == "check":
        return int(check() > 0)
    bad = 0
    if a.what in ("index", "all"):
        bad += run("index", index_items(), a.workers)
    if a.what in ("static", "all"):
        bad += run("static", static_items(), a.workers)
        for z, sub in (("tables/craters.zip", "tables"), ("grand/DWNCGRD_1B_v3_190607.zip", "grand/l1b"),
                       ("grand/DWNCGRD_2_171115.zip", "grand/l2")):
            zp = DATA / z
            if zp.exists() and not (DATA / sub / f".{zp.stem}").exists():
                with zipfile.ZipFile(zp) as f:
                    f.extractall(DATA / sub)
                (DATA / sub / f".{zp.stem}").touch()
    if a.what in ("frames", "all"):
        bad += run("frames", frame_items(), a.workers)
    return int(bad > 0)


if __name__ == "__main__":
    sys.exit(main())
