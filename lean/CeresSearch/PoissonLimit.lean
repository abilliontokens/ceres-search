import Mathlib

/-!
# The 95% upper limit with zero detections (plan Phase 6)

Let `μ` be the expected number of real structures of a given kind in the searched area and `ε` the
overall recall (detector recall times reviewer recall). If each real structure is found
independently with probability `ε`, the number found is Poisson with mean `μ ε`, so the chance of
finding none is `exp (-(μ ε))`. A value of `μ` is excluded at 95% when that chance is at most 0.05,
which holds exactly when `μ ≥ ln 20 / ε`. Since `2.995 < ln 20 < 2.996`, the plan's `3.0 / recall`
is a valid 95% limit and at most 0.2% larger (more conservative) than the exact one.

Not covered (physics and statistics assumptions): that real structures occur as a Poisson process
and are found independently of each other with one common recall (the thinning step is assumed,
not proved here); that the measured recall is exact (its own uncertainty from a finite number of
fakes is not propagated); that the fakes stand for the real structures being limited; that zero
Tier A detections were in fact made. The statement is a one-sided frequentist limit on `μ`.
-/

namespace CeresSearch

open Real ProbabilityTheory
open scoped NNReal

/-- Mathlib's Poisson distribution gives `P(N = 0) = exp (-r)`. -/
theorem poisson_zero (r : ℝ≥0) : (poissonMeasure r).real {0} = exp (-(r : ℝ)) := by
  rw [poissonMeasure_real_singleton]
  simp

/-- Zero detections exclude `μ` at 95% exactly when `μ ≥ ln 20 / ε`. -/
theorem zero_detection_iff {μ ε : ℝ} (hε : 0 < ε) :
    exp (-(μ * ε)) ≤ 0.05 ↔ log 20 / ε ≤ μ := by
  rw [div_le_iff₀ hε]
  have h : (0.05 : ℝ) = exp (-log 20) := by
    rw [exp_neg, exp_log (by norm_num)]
    norm_num
  rw [h, exp_le_exp]
  constructor <;> intro h <;> linarith

/-- The same, stated with Mathlib's Poisson distribution of mean `μ ε`. -/
theorem zero_detection_poisson {μ ε : ℝ≥0} (hε : 0 < ε) :
    (poissonMeasure (μ * ε)).real {0} ≤ 0.05 ↔ log 20 / ε ≤ μ := by
  rw [poisson_zero, NNReal.coe_mul]
  exact zero_detection_iff (by exact_mod_cast hε)

/-- `2.995 < ln 20 < 2.996`. -/
theorem log_twenty_bounds : 2.995 < log 20 ∧ log 20 < 2.996 := by
  have e1 := exp_one_gt_d9
  have e2 := exp_one_lt_d9
  have h3 : exp 3 = exp 1 ^ 3 := by
    rw [← exp_natCast_mul]
    norm_num
  have up : exp 3 < 20.0856 := by
    rw [h3]
    calc exp 1 ^ 3 < (2.7182818286 : ℝ) ^ 3 := by gcongr
      _ < 20.0856 := by norm_num
  have lo : 20.0855 < exp 3 := by
    rw [h3]
    calc (20.0855 : ℝ) < 2.7182818283 ^ 3 := by norm_num
      _ < exp 1 ^ 3 := by gcongr
  constructor
  · rw [lt_log_iff_exp_lt (by norm_num)]
    have a := add_one_le_exp (0.005 : ℝ)
    have s : exp 2.995 * exp 0.005 = exp 3 := by
      rw [← exp_add]
      norm_num
    have := mul_le_mul_of_nonneg_left a (exp_pos 2.995).le
    nlinarith [exp_pos 2.995]
  · rw [log_lt_iff_lt_exp (by norm_num)]
    have a := add_one_le_exp (-0.004 : ℝ)
    have s : exp 3 * exp (-0.004) = exp 2.996 := by
      rw [← exp_add]
      norm_num
    have := mul_le_mul_of_nonneg_left a (exp_pos 3).le
    nlinarith [exp_pos 3]

/-- `3.0 / recall` is a valid 95% limit: every `μ ≥ 3 / ε` is excluded by zero detections; it lies
above the exact limit `ln 20 / ε` by less than 0.2%. -/
theorem three_over_recall {ε : ℝ} (hε : 0 < ε) :
    (∀ μ, 3 / ε ≤ μ → exp (-(μ * ε)) ≤ 0.05) ∧
      log 20 / ε < 3 / ε ∧ 3 / ε < 1.002 * (log 20 / ε) := by
  obtain ⟨l1, l2⟩ := log_twenty_bounds
  refine ⟨fun μ h => (zero_detection_iff hε).2 ?_, ?_, ?_⟩
  · exact le_trans (div_le_div_of_nonneg_right (by linarith) hε.le) h
  · exact div_lt_div_of_pos_right (by linarith) hε
  · rw [mul_div_assoc']
    exact div_lt_div_of_pos_right (by linarith) hε

/-- `exp (-3) < 0.05`: the chance of zero detections at `μ = 3 / ε` is under 5%. -/
theorem exp_neg_three_lt : exp (-3) < 0.05 := by
  have h : (0.05 : ℝ) = exp (-log 20) := by
    rw [exp_neg, exp_log (by norm_num)]
    norm_num
  rw [h, exp_lt_exp]
  linarith [log_twenty_bounds.2]

end CeresSearch
