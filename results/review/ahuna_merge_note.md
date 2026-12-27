# Ahuna box review merge (2026-12-26)

- 118 sheets, both slots. Slot A named css/claude-opus-5-5, slot B muse-code/muse-ember-1.1.
- Slot A sheets 021-025, 036-040, 046-050, 056-060, 091-095 were redone on anthropic/claude-sonnet-5-6 (agent type reviewer) after repeated Opus session-check flags (rule_breach / not_ended), by operator order.
- Sheets 026-030: the original Opus batch ahuna-A006 had been flagged not_ended only because its session file was copied before omp wrote session_exit; on the later copy its session check is clean (Opus only, no fallback, 25 images). Its Sonnet redo ahuna-A006-r4 is also clean. The merge refuses two batches for one sheet, so A006-r4 was left out by a rule fixed before looking at any merged result: keep the run on the slot model that was named for the slot.
- The board merge line was used with ahuna-A006-r4 removed; ahuna_models.csv is data/review_ops/ahuna/models.csv without the A006-r4 rows.
