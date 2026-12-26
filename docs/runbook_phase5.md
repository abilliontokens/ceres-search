# Runbook: Phase 5 main runs

What to run, in what order, the moment the tag `prereg-freeze-v1` exists. One script does it:
`src/run_phase5.sh`. Everything here is on the server (`ubuntu-shared:~/et-study/ceres-search`).
Commands are the frozen ones of `preregistration.md` §14; flags were checked against `--help`
(appendix). Phase 6 sensitivity, the blind review by people, verdicts and Phase 9 are separate
and are listed at the end, not run by the script.

## Before you start

1. The rules are frozen and the tag is on the server: `git fetch --tags && git tag -l prereg-freeze-v1`.
2. The server checkout holds the tagged code with no edits: `git status --short src/` prints
   nothing and `git diff prereg-freeze-v1 -- src/` prints nothing. (On 2026-12-26 the server
   checkout could not be pulled: a staged edit to `src/stack.py`, edited files under
   `results/practice/` and 13 untracked `results/practice/stack_*` files that now exist in the
   repo. Whoever owns those fixes them first; the script below refuses, correctly, until then.)
3. Look at what else is running: `tmux ls`, `free -g`, `src/jobs.sh status`. The server has
   46 GB of RAM (43 GB free when idle, `free -g` 2026-12-26), 24 CPUs and 91 GB of free disk
   (`df -h ~`, same day). At most 2 of these jobs run at once, so at most about 16 GB is taken.
4. Inputs are all there. The script checks for: `data/proj/ahuna/index.csv` and
   `data/proj/occator/index.csv` (the 693 accepted Ahuna frames and the 214 accepted Occator
   frames, `preregistration.md` §6.1; projection was already done before the freeze, so there
   is no `isis_map.py` step here), `results/practice/stack_colour_thresholds.json`,
   `results/practice/stack_bars.json`, `results/practice/heat.json`, `results/practice/gamma.json`,
   `results/practice/claims_c2_controls.json`, `data/claims/c2_control_fields.npz`,
   `data/scores/practice.csv`, `data/manifests/frames.csv`.
5. No CASDA login exists on the server (no `.env` with `CASDA_USER`/`CASDA_PASSWORD`,
   checked 2026-12-26), so the ASKAP image route is skipped; see 5G.

## Start

```sh
cd ~/et-study/ceres-search
tmux new-session -d -s phase5 'cd ~/et-study/ceres-search && src/run_phase5.sh >> logs/phase5.log 2>&1'
```

Follow it with `tail -f logs/phase5.log`, `src/run_phase5.sh status` and `src/jobs.sh status`.
`src/run_phase5.sh graph` prints the 33 steps, their memory caps, what each waits for and the
launch waves, without the tag check and without running or opening anything.
Do **not** use `src/jobs.sh stop all`: it stops every `cs-` session. Stop one step by name, or
stop the script by killing the `phase5` tmux session (the running jobs keep going; restart the
script and it picks them up).

What the script does:

- Refuses without the tag, or if `src/` differs from the tag in any way (edited, staged or extra
  file, `__pycache__` excepted), or if one of the inputs above is missing. Nothing is unsealed
  before those checks pass.
- Runs the tests on the exact tagged code first. If they fail, no main run starts.
- Launches every step through `src/jobs.sh run <name> <mem> -- ...` (tmux session `cs-<name>`,
  systemd scope with that memory cap, log `logs/<name>.console`), at most 2 at a time, waiting
  while `MemAvailable < 8 GB`, and only after every step it waits for finished **and passed its
  check** (`logs/phase5/<name>.ok`). A waits-for entry written `?step` is optional: that step only
  has to have finished, passed or not: passed, failed on both attempts, or blocked for good because
  a step it needs failed on both attempts (`status` shows it as `dead`). Only `caradio` uses this,
  for the three Ceres radio routes, any of which can fail for reasons outside the study (no CASDA
  login, a remote service down). A failed optional step still shows in the final `INCOMPLETE` list
  and the script exits 2, even though everything that waited on it ran.
- A job killed for outgrowing its cap leaves its tmux session and a console log with no `exit=` line;
  the script counts that as a failure and retries the unfinished steps once. Every job is
  resumable (per-frame/per-cube/per-batch files), so a retry only redoes what was in flight.
- Everything frozen runs with `nice -n 15` and `OMP_NUM_THREADS=1` except gamma
  (`OMP_NUM_THREADS=4`, as its author ran it, `preregistration.md` §14).

Expected total: about 8 to 10 hours of wall clock for the two slots together (the times in the
tables added up per slot). The long poles are the lights run (about 3 h) and the reference
domes (1 to 2 h).

## Run order

`p5tests` first. Then the script takes the next ready step in this order, two at a time: claims,
Ahuna stack, Occator stack, sheets, lights, heat, gamma, radio, candidates. A candidates step
starts only when the step that made its input passed.

### 5A Global

**No command.** The detector gate failed in practice (12 px blocks at ±30%: 3.8% recall,
`preregistration.md` §7), so there is no global structure run and no global structure limit
(`preregistration.md` §8, §12 item 1). The global tile table is used only by C2 and C3 (D2
scores, from the practice file `data/scores/practice.csv`) and by the Ahuna-region review set.
`src/run_structures.py score --area global --open-main` exists but is **not** run: its command
would rank the main sample with detectors that have no measured recall, which the frozen rules
do not ask for.

### Claims and reference domes (5B, 5C)

| Step | Command | RAM | Time, and where it comes from |
|---|---|---|---|
| `c1` | `python src/claims.py c1 --open-main` | 8G | 10 to 20 min (`preregistration.md` §14) |
| `c2` | `python src/claims.py c2 --open-main` | 8G | about 5 min (§14); the practice control run measured 50 s of work for the control craters in one file (401 valid since the lon 0/360 wrap fix, `2542f85`; 393 when timed) and 246 s in a later log (`results/practice/claims_c2_controls.json`, `logs/claims-c2ctl.console`) |
| `domes` | `python src/claims.py domes --open-main` | 8G | 1 to 2 h (§14) |
| `c3` | `python src/claims.py c3 --open-main` | 8G | about 30 min (§14); the Haulani trial of the same frame test took under a minute of wall clock for 215 frames with cached projections (`logs/claims-c3trial.console`) |

- **Needs:** tests passed. `c1` the DLR Ahuna DTM and the HAMO DTM in `data/maps/`. `c2` also
  `data/claims/c2_control_fields.npz`, `results/practice/claims_c2_controls.json` and
  `data/scores/practice.csv`. `domes` the HAMO DTM and the gazetteer. `c3` `docs/occator_square.csv`,
  `data/scores/practice.csv`, the Occator frames (`select_all()` in `src/frames.py`, 375 on disk) and
  `data/proj/occator/`. All read their maps from `data/maps/`, filled by `src/fetch.py` in Phase 2.
- **Workers:** `--workers 4` is the code default (`claims.py c1 --help`), so the frozen command is
  unchanged and 4 is used.
- **Writes:** `results/claims/{c1,c2,domes,c3}.json`; `c3` also `data/claims/c3_occator/`.
- **Check:** exit 0, the file was written in this run, and it holds the `verdict` key (`c1`, `c3`),
  `verdict` and `p_value` (`c2`), or `domes` (`domes`). The plain-language verdict is also the last
  line of `logs/<step>.console` (`dome`/`pyramid-like`, `unusual`/`not unusual`,
  `geometric outlier`/`not an outlier`).

### Frame stacks (5B Ahuna, 5C Occator)

| Step | Command | RAM | Time |
|---|---|---|---|
| `stcache` | `python src/stack.py cache --area ahuna --open-main` | 8G | Haulani 100 s (Stack's report, `history://Stack`) |
| `stchange` | `python src/stack.py change --area ahuna --open-main` | 8G | Haulani 344 s, same source |
| `stglint` | `python src/stack.py glint --area ahuna --open-main` | 8G | Haulani 252 s |
| `stcolour` | `python src/stack.py colour --area ahuna --open-main` | 8G | Haulani 64 s |
| `stcacheo`, `stchangeo`, `stglinto` | the same commands with `--area occator` (no `colour`: Occator's salt is strongly coloured by nature, and `stack.py` refuses it) | 8G | no measurement; scaled by frame count (214 Occator frames against 819 Haulani ones) about 3 min for the three together — an estimate, the pair counts do not scale exactly with frames |

All four Ahuna steps together: Stack's own estimate is about 15 to 20 min for the 792 frames
(`history://Stack`, main runs). §14 lists 6G for these steps and Stack's report asks for 8G; the
script uses 8G, the safer of the two. The steps are chained (`cache` → `change` → `glint` →
`colour`) so a failure stops that chain and each step gets its own check; Stack's report gives
the same four commands as one `for` loop under one 8G job (`stah`), which is the manual fallback.

- **Needs:** `data/proj/<area>/` from the pre-freeze projection, plus
  `results/practice/stack_colour_thresholds.json` (Haulani colour thresholds, HAMO 11.55 and
  XMO1 20.47; XMO6 sets are skipped, commit `4a09cf1`) and `results/practice/stack_bars.json`.
- **Writes:** `data/stackcache/<area>/`, then `results/main/stack_change_<area>.csv` and
  `stack_change_<area>_cutflow.json`, the same pair for `glint`, and
  `results/main/stack_colour_ahuna.csv`.
- **Check:** exit 0 and those files written in this run. The change step's console line gives the
  number of places searched (`logs/stchange.console`); the gate of §8 needs every pair either
  searched or listed with a reason, which lives in the cut-flow file.

### Review sheets (5B, 5C)

| Step | Command | RAM | Time |
|---|---|---|---|
| `shahuna` | `python src/sheets.py review --area ahuna --open-main` | 6G | no direct measurement; see below |
| `shregion` | `python src/sheets.py review --area region --open-main` | 6G | the same |
| `shocc` | `python src/sheets.py review --area occator --open-main` | 6G | the same |

The dry run built 20 two-panel sheets of 160 tiles in about 4 min (`phase5`-independent:
systemd scope `cs-dryprep`, 09:28–09:34 on 2026-12-26), i.e. about 1.5 s per tile. On that rate:
Ahuna box 944 tiles about 25 min, region 3,422 single-panel tiles about 1 h (no second panels, so
probably faster), Occator 464 tiles about 12 min. These are estimates from one practice run.

- **Needs:** the tile tables (`data/tiles/`, through `run_structures.area_table`), the mosaics in
  `data/maps/`, and for the second panels `data/proj/<area>/index.csv`. Tiles whose Sun direction
  is weak are filled from their neighbours by `sheets.with_sun`; no detector scores are used.
- **Writes:** `review/sheets/<area>/` (git-ignored) and the blind key `data/review_keys/<area>.csv`.
  The key must never sit next to the sheets that a reviewer sees.
- **Check:** exit 0, the key was written in this run, and the sheet count is exactly the planned
  one: 118 (Ahuna box), 214 (region), 58 (Occator). `python src/sheets.py plan --area <area>`
  prints those counts without drawing anything (checked on the server with the current code at
  `d2f2472`: ahuna 784 tiles + 160 fakes = 118 sheets, region 3,262 + 160 = 214, occator 400 + 64 = 58).
- The review itself (two reviewers, adjudicator, `sheets.py merge`) is Phase 7, done by agents
  reading the sheets; the script stops after building them.

### 5D Lights

| Step | Command | RAM | Time |
|---|---|---|---|
| `lightsmain` | `python src/lights.py run --open-main` | 8G | about 3 h, below |

Practice: 175 frames took 13.4 min at 4 workers (systemd scope `cs-lights-practice`,
08:08–08:22 on 2026-12-26, `logs/lights-practice.console`), and the two 2-worker audit re-runs
took 13.8 and 12.5 min (`cs-lightsaudit`, `cs-lightsaudit3`). The main run covers all 2,063 night
frames at 1 km/px or finer (`preregistration.md` §12 item 4), 11.8 times the practice set, so
about 2.5 h of processing plus the download of about 1,900 frames in batches of 500 (the raw file
of each batch is deleted after use, except the frames listed in `data/manifests/frames.csv`).
Download time is not measured anywhere, so allow about 3 h.

- **Needs:** `data/manifests/frames.csv` (to know which frames to keep), the frame indexes under
  `data/` that `frames.select_night` reads, the HAMO DTM, network access to the PDS archive, and
  ISIS for the per-frame geometry. Practice thresholds come from the 175 practice frames it
  processes again and labels.
- **Writes:** one JSON per frame in `data/lights/main/`, `data/lights/planted_main.csv`,
  `results/main/lights.json`, `data/lights/candidates_main.csv` (and
  `candidates_main_practice_frames.csv`).
- **Check:** exit 0 and `results/main/lights.json` written in this run. `lights.py run` prints
  `N frames, M to do` at the start and one line per 50 frames; a frame that fails is recorded in
  its own JSON with a status, so the §8 "processed or listed as missing" count is
  `len(data/lights/main/*.json)` against the frame count in the first console line.

### 5E Heat

| Step | Command | RAM | Time |
|---|---|---|---|
| `heatmain` | `python src/vir_heat.py run --open-main` | 8G | about 1 to 1.5 h, below |

Practice: 111 cubes in 5.3 min and 3.7 min in the two practice runs (`cs-heat-practice`,
08:24–08:30 and 08:32–08:36 on 2026-12-26). The main run is about 1,538 IR cubes
(`preregistration.md` §4), 13.9 times as many: about 74 min on the slower rate, plus the
download of each cube (each is fetched into a temporary folder and deleted; no VIR archive is
kept whole, which is why this fits in the 91 GB of free disk).

- **Needs:** network access to the PDS archive, ISIS (`dawnvir2isis`, `spiceinit` with the local
  Dawn kernels), the HAMO DTM as the shape model, and `results/practice/heat.json` for the
  frozen thresholds.
- **Writes:** `data/vir/geo/<product>.npz` per cube, `data/vir/errors_main.json`,
  `results/main/heat.json`, `results/main/heat_ahuna_dT.csv`, `data/vir/candidates_main.csv`.
- **Check:** exit 0, `results/main/heat.json` and the Ahuna ΔT map written in this run, and
  `data/vir/errors_main.json` lists every cube that failed (the §8 missing list).

### 5F Gamma

| Step | Command | RAM | Time |
|---|---|---|---|
| `gammamain` | `python src/gamma.py main --open-main` (through `src/jobs.sh run gammamain 4G`, the same command and cap as `src/jobs.sh start gamma`) | 4G | about 20 to 30 min, below |

Practice (one phase, CSH, 11,134 spectra) took about 1.5 min in three of its four runs
(`cs-gamma-practice`/`cs-gammaaudit*`, 08:04–10:38 on 2026-12-26). The main run uses CSL
(115,056 spectra) and CXL (44,396) — 159,452 rows, counted in
`data/grand/l1b/DWNCGRD_1B/DATA/*-BGOC.TAB` — 14.3 times the practice rows, so about 21 min at
the same rate; the scan works in blocks of 500 grid points (`gamma.py` `CHUNK`), so the 4G cap
that the practice run used still holds. The fix at Ahuna and the neutron-map residual are part of
the same run.

- **Needs:** `data/grand/l1b/.../DATA/*-BGOC.TAB` and the `-EPG.TAB` pointing table, and
  `data/grand/l2/.../GRD_TPE_NEUTRON_COUNTS_MAP.TAB` for the neutron residual.
- **Writes:** `results/gamma/main.json` (background fit, threshold TS, candidates, the targeted
  Ahuna test, the neutron residual, and the fake-recovery table of 200 fakes per amplitude).
- **Check:** exit 0, the file written in this run, and it holds `ahuna` and `threshold_ts`.

### 5G Radio

| Step | Command | RAM | Time |
|---|---|---|---|
| `rsearch` | `python src/radio.py search` | 2G | minutes; network queries (no recorded run) |
| `rcat` | `python src/radio.py catalogue --open-main` | 2G | minutes; the practice (controls-only) run produced `results/radio_controls_catalogue.csv`, no timing recorded |
| `rvsearch` | `python src/radio_public.py vlass-search` | 2G | minutes; network queries |
| `rvmeasure` | `python src/radio_public.py vlass-measure --open-main` | 2G | practice (controls only) 11.9 and 12.4 min for 15 planet snapshots plus the asteroid placebos (`cs-vlassm` 09:35–09:47, 09:55–10:07 on 2026-12-26, only 35 s of CPU: it waits on the CADC cutout service); 4 Ceres snapshots add about 5 min |
| `rtable` | `curl -L --fail -C - -o /tmp/racs_mid_td.fits https://data.csiro.au/dap/ws/v2/collections/60982/data/67386675` | 2G | the 1.82 GB download of `preregistration.md` §14 (`-C -` resumes an earlier partial file) |
| `rracsmid` | `python src/radio_public.py racsmid --table /tmp/racs_mid_td.fits --open-main` | 2G | no recorded run |

- **Needs:** network access (CASDA ObsCore and JPL Horizons for `rsearch`, CADC for the VLASS
  routes, CSIRO DAP for the table). The two searches are re-run first on purpose, to pick up
  newer VAST and VLASS epochs (`preregistration.md` §14); they do not unseal anything.
- **Writes:** `results/radio_snapshots.csv`, `results/radio_ceres_catalogue.csv`,
  `results/radio_controls_catalogue.csv`, `results/radio_catalogue_completeness.json`,
  `results/radio_vlass_snapshots.csv`, `results/radio_vlass_measured.csv` (Ceres rows added),
  `results/radio_racsmid_all.csv`.
- **Check:** each file written in this run; for the VLASS and RACS-mid1 routes the output must hold
  Ceres rows (the script greps for them), which separates a real Ceres run from a controls-only one.
- **Missing on purpose:** the ASKAP image route (`src/radio.py measure --open-main`, job `radio`)
  needs a CASDA login that is not on the server. It is the one Phase 5 stream with no runnable
  command until the user puts `CASDA_USER` and `CASDA_PASSWORD` in `~/et-study/ceres-search/.env`.
  Practice showed the catalogue route finds Saturn at 53 to 93σ in 5 of 5 snapshots
  (`preregistration.md` §7), so 5G still reports catalogue limits for the 11 snapshots, VLASS limits
  for its 4, and a RACS-mid1 catalogue limit for snapshot 2. If the login appears later, run
  `src/jobs.sh start radio` and then `candidates.py radio --area global --open-main` again.
- **Tiering of all routes:** `candidates.py radio` reads `results/radio_images.csv`,
  `results/radio_ceres_catalogue.csv`, `results/radio_vlass_measured.csv` and
  `results/radio_racsmid_all.csv` (Candidates, commit `a836ee7`), whichever exist. So `caradio`
  waits until `rcat`, `rvmeasure` and `rracsmid` have all finished, passed or not (failed twice, or
  blocked because `rsearch`, `rvsearch` or `rtable` failed twice): a failed catalogue route
  (expected without the login) does not stop the VLASS route, the only Ceres route that can reach
  Tier A without CASDA, from being tiered. No other step reads an ASKAP image output, so no other
  step needs this rule.

### Candidates and cut-flows

| Step | Command | Waits for |
|---|---|---|
| `calights` | `python src/candidates.py lights --area global --open-main` | `lightsmain` |
| `caheat` | `python src/candidates.py heat --area global --open-main` | `heatmain` |
| `cagamma` | `python src/candidates.py gamma --area global --open-main` | `gammamain` |
| `caradio` | `python src/candidates.py radio --area global --open-main` | `?rcat`, `?rvmeasure`, `?rracsmid` (each passed, failed twice, or dead) |
| `cachange`, `caglint`, `cacolour` | `python src/candidates.py change|glints|colour --area ahuna --open-main` | `stchange`, `stglint`, `stcolour` respectively |
| `cachangeo`, `caglinto` | `python src/candidates.py change|glints --area occator --open-main` | `stchangeo`, `stglinto` respectively |

Any of these may overlap, streams of one area included: `candidates.py` merges each stream into
`summary.json` under a lock (commits `4f1ca40`, `bd2dbca`), so each step waits only for the run
that writes its own input. (The `stack.py` steps stay chained, for their own reason above.) The `caradio`
check additionally requires `cutflow_radio.csv` to name every Ceres route file that exists
(`radio_images.csv`, `radio_ceres_catalogue.csv`, `radio_vlass_measured.csv`,
`radio_racsmid_all.csv`) and at least one, and logs which routes the tiers were built from.

All at 6G. Times from practice, all on 2026-12-26: heat 1.8 and 1.9 min (`cs-candheat`),
gamma 0.2 min with 2.5 min of CPU (`cs-candgamma`), change 10.4 min with 29 min of CPU
(`cs-candchange2`), and full practice passes of 26 and 35 min (`cs-candprac`, `cs-candprac3`).
The dossier step costs about 45 s per stack cutout and 25 s per VIR spectrum, up to 40 of each
per run (`candidates.py --help`), so one step can add about 45 min when it has that many
candidates. For the main run, lights and heat run `--area global`, which reports every zone
(Ahuna box, region, Occator box, elsewhere) in one table; the stack streams run per area.

- **Needs:** the file of its own stream (table above), `results/practice/stack_bars.json`,
  `results/practice/gamma.json` (the practice threshold), the tile tables, `data/proj/` and, for
  dossiers, `stack.py` cutouts and `spectra.py` (the script keeps the default budgets).
- **Writes:** `results/main/candidates/<area>/tiers_<stream>.csv`,
  `cutflow_<stream>.csv` and `summary.json`, plus one dossier folder per candidate under
  `data/dossiers/main/<area>/<stream>/` (never opened by anyone checking that the run worked).
- **Check:** exit 0 is not enough: a missing input is caught inside and written as
  `{"status": "input missing: ..."}` in `summary.json` with exit 0. The script therefore also
  requires fresh `tiers_<stream>.csv` and `cutflow_<stream>.csv` and no `status` in that stream's
  part of `summary.json`. The cut-flow rows must add up or the step asserts and exits non-zero.
- **Structures are not here.** They need finished reviews
  (`--reviews data/review_keys/<area>_merged.csv`), which exist only after Phase 7. The Ahuna
  region is its own area there (`--area region`, Candidates commit `a836ee7`), so the box and
  region sets write separate tables.

## After the run

1. `src/run_phase5.sh status` shows every step `done`. Anything `failed` twice is named in
   `logs/phase5.log` with its console log.
2. Copy back to the PC and commit: `results/claims/`, `results/main/` (without opening any
   candidate file before its tier is decided), `results/gamma/main.json`, the refreshed
   `results/radio*.csv`/`*.json`, `logs/phase5.log`. `review/sheets/` and `data/` stay on the
   server (git-ignored), and `data/review_keys/` stays away from the reviewers.
3. The Phase 5 gate (`preregistration.md` §8): every tile, frame, cube, GRaND row and snapshot
   either processed or listed as missing with a reason. The counts to quote are in the console
   logs and in `results/main/candidates/<area>/cutflow_*.csv`, `data/vir/errors_main.json` and
   `results/gamma/main.json`.
4. Then, separately: Phase 6 sensitivity (`stack.py sensitivity --area ahuna|occator --open-main`,
   steady-lamp and steady-spot planting for lights and heat, `src/limits.py`), Phase 7 blind
   review of the 118 + 214 + 58 sheets and the structures candidate run, Phase 8 reading the
   three verdicts, Phase 9 the independent re-implementation. None of those is in
   `src/run_phase5.sh`.

## Appendix: flags checked against `--help`

Collected on the server at commit `d2f2472` (`.venv/bin/python src/<module>.py --help`, never with
`--open-main`). Every command in the tables uses only these flags.

```
usage: claims.py [-h] {synth,c2-controls,c3-trial,c1,c2,c3,domes} ...
usage: claims.py c1 [-h] [--open-main] [--out OUT] [--workers WORKERS]
usage: claims.py c2 [-h] [--open-main] [--out OUT] [--fields FIELDS] [--controls CONTROLS] [--d2-scores D2_SCORES]
usage: claims.py c3 [-h] [--open-main] [--out OUT] [--workers WORKERS] [--d2-scores D2_SCORES]
usage: claims.py domes [-h] [--open-main] [--out OUT] [--workers WORKERS]
usage: stack.py [-h] --area {haulani,ahuna,occator} [--open-main] [--lat LAT] [--lon LON]
                {register-summary,pairs,cache,change,glint,colour,cutout,sensitivity}
usage: sheets.py [-h] [--area AREA] [--open-main] [--key KEY] [--reviews REVIEWS]
                 {practice,practice2,trial,plan,review,merge}
usage: lights.py [-h] [--open-main] [--workers WORKERS] [--batch BATCH] {run,report,coverage}
usage: vir_heat.py [-h] [--open-main] [--workers WORKERS] {run,report}
usage: gamma.py [-h] [--open-main] {practice,main}
usage: radio.py [-h] [--open-main] {search,catalogue,measure}
usage: radio_public.py [-h] [--open-main] [--table TABLE] {vlass-search,vlass-measure,racsmid}
usage: candidates.py [-h] --area {haulani,ahuna,occator,global} [--open-main] [--reviews REVIEWS]
                     [--adjudication ADJUDICATION] [--with-fakes] [--radius-km RADIUS_KM]
                     [--radius-px RADIUS_PX] [--height-km HEIGHT_KM] [--min-det-sep-px MIN_DET_SEP_PX]
                     [--no-dossiers] [--max-cutouts MAX_CUTOUTS] [--max-spectra MAX_SPECTRA]
                     [--set-name SET_NAME]
                     {structures,lights,heat,glints,change,colour,gamma,radio,all,absence-calibration,background-selftest}
usage: isis_map.py [-h] --area {ahuna,haulani,occator,occatorbox} [--workers WORKERS] [--only ONLY]
```

Defaults that the runbook relies on: `lights.py --workers 4 --batch 500`, `vir_heat.py --workers 4`,
`claims.py c1|c3|domes --workers 4`, `claims.py c2|c3 --d2-scores data/scores/practice.csv`,
`candidates.py --max-cutouts 40 --max-spectra 40` (about 45 s and 25 s each). Stream names differ
between the two frame-stack tools: `stack.py glint|colour` but `candidates.py glints|colour`, and
`--area` comes before the subcommand in `stack.py`, after it in `candidates.py`.
