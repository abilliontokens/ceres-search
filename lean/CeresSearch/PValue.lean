import Mathlib

/-!
# The permutation p value (plan 3.12 C2, Phase 8)

With `n` controls of which `k` score at least as high as the tested object, the p value is
`p = (1 + k) / (1 + n)` (`src/claims.py`: `(1 + np.sum(ss >= s)) / (1 + len(ss))`). It lies in
`(0, 1]`, is never below `1 / (1 + n)`, and so can reach 0.05 only with at least 19 controls.

Not covered (statistical assumptions): that under the null hypothesis the tested object and the
controls are exchangeable (the controls are drawn from the same population and measured the same
way), which is what makes `P(p ≤ α) ≤ α`; that is not proved here. Ties count against the tested
object (`≥`), which only makes `p` larger.
-/

namespace CeresSearch

/-- `0 < p ≤ 1` and `p ≥ 1 / (1 + n)` for `k ≤ n`. -/
theorem pvalue_bounds {k n : ℕ} (hk : k ≤ n) :
    0 < ((1 + k : ℝ) / (1 + n)) ∧ ((1 + k : ℝ) / (1 + n)) ≤ 1 ∧
      1 / (1 + n : ℝ) ≤ (1 + k) / (1 + n) := by
  have hn : (0 : ℝ) < 1 + n := by positivity
  have hkn : (k : ℝ) ≤ n := by exact_mod_cast hk
  refine ⟨by positivity, (div_le_one hn).2 (by linarith), ?_⟩
  exact div_le_div_of_nonneg_right (by linarith [Nat.cast_nonneg (α := ℝ) k]) hn.le

/-- The count in the code is a sub-count of the controls, so the bounds hold for it. -/
theorem pvalue_of_scores {ι : Type*} (controls : Finset ι) (score : ι → ℝ) (s : ℝ) :
    let k := (controls.filter fun i => s ≤ score i).card
    let p : ℝ := (1 + k) / (1 + controls.card)
    0 < p ∧ p ≤ 1 ∧ 1 / (1 + controls.card : ℝ) ≤ p :=
  pvalue_bounds (Finset.card_filter_le _ _)

/-- The smallest possible p value, `1 / (1 + n)`, is at most 0.05 exactly when `n ≥ 19`. -/
theorem min_pvalue_le_iff (n : ℕ) : 1 / (1 + n : ℝ) ≤ 0.05 ↔ 19 ≤ n := by
  have hn : (0 : ℝ) < 1 + n := by positivity
  rw [div_le_iff₀ hn]
  constructor
  · intro h
    have : (19 : ℝ) ≤ n := by linarith
    exact_mod_cast this
  · intro h
    have : (19 : ℝ) ≤ n := by exact_mod_cast h
    linarith

end CeresSearch
