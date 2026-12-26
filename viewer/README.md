# Ceres viewer

Double-click `index.html`. It opens in the browser with no server and nothing to install, and works offline.

The page is a 3-D map of Ceres (photos, heights, named places, study areas and whatever result layers the
exporter had) next to the findings from `results/` and the lab notebook.

## How the page gets its data

WebGL will not load images or data from a page opened by double-click, so everything lives in plain text
files, mostly in `viewer/assets/`:

- `vendor/three.min.js` — the 3-D library, and `public-sans.woff2` — the text font. Both ship with the repo.
- `assets/data.js` — layers, checks, limits, radio rows and text, written by `src/viewer_export.py`.
- `assets/globe.js` — the whole-planet photo and heights.
- `assets/area_ahuna.js`, `area_haulani.js`, `area_ikapati.js`, `area_occator.js` — close-ups, each loaded only
  when you go there.

`viewer/assets/` is not in the repository (about 40–80 MB). A fresh clone shows a message instead of a map
until the exporter has been run.

## Refreshing it

The maps and heights come from `data/maps`, which is not in the repository either.

1. On the server (`ubuntu-shared`, checkout `~/et-study/ceres-search`): `git pull --ff-only`, then run the
   exporter. It reads the big images in place and takes about five minutes, mostly writing about 40 MB of
   text. Findings and layers alone take seconds.

   ```sh
   cd ~/et-study/ceres-search
   src/jobs.sh run viewer 6G -- nice -n 15 env OMP_NUM_THREADS=1 .venv/bin/python src/viewer_export.py
   ```

   `--data-only` keeps the exported maps and only refreshes the layers and findings.

2. Copy the result onto the PC:

   ```sh
   scp 'ubuntu-shared:~/et-study/ceres-search/viewer/assets/*' C:/ET_Study/ceres-search/viewer/assets/
   ```

The exporter only reads files on an explicit list (`ALLOWED` in `src/viewer_export.py`). Until the study is
frozen, point results inside the Ahuna box, within 300 km of Ahuna Mons, and inside the Occator box are
removed, and the exporter refuses to include them. After the freeze tag `prereg-freeze-v1` exists,
`--unseal` adds the main results.
