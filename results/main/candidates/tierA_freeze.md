# Tier A freeze, 2026-12-27

Step 1 of the plan's "If anything reaches Tier A": code, data lists and logs frozen before anyone looks harder at these items.

24 items reached Tier A under the frozen rules (`src/candidates.py`):

- 23 heat places flagged on two dates (`global/tiers_heat.csv`, tier A); 0.84 such repeats expected by chance (`global/summary.json`).
- 1 change place in the Ahuna box, change_-03.4564_309.1055 (`ahuna/tiers_change.csv`).

Each has a tag `candidate-<id>` on this commit. Code and the data lists (tier tables, cut-flows, covering frame and cube lists) are the files in this commit. The server logs (`logs/`, git-ignored) and the 24 dossiers (`data/dossiers/main/...`, git-ignored) are in `tierA_freeze.tar.gz`, attached to the GitHub release `candidate-tierA-2026-12-27`:

sha256 `0e4281082f1cdec757a5196f1abe658168478b7ad096a20b5c9351754b39168a`

Tier A here means only that an item passed the frozen automatic tests. Until the explain-away review (step 2) and the search of all other coverage (step 3) are done, each is "an unexplained feature", and natural causes and instrument effects remain the default explanation.
