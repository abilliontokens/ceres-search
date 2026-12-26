import Mathlib

/-!
# Lamp radiance and the smallest visible lamp (plan 3.8)

A lamp of in-band power `P` shines evenly into the half sphere above the ground, `2 π` sr, so its
radiant intensity is `P / (2 π)` W/sr in every upward direction. The camera sees it inside a pixel of
ground area `A` at emission angle `θ`; the pixel's area seen from the camera is `A cos θ`. Averaged
over the pixel, the lamp adds radiance `P / (2 π A cos θ)`, and per unit of filter bandwidth `Δ`,
`P / (2 π A cos θ Δ)`. If the search sees a pixel when the added radiance reaches a threshold
`L_min`, the smallest visible lamp is `P_min = 2 π A cos θ Δ L_min`, proportional to the pixel area:
twice the pixel side means four times the power.

`src/lights.py` `lamp_radiance` divides by `r²`, with `r` the ISIS pixel resolution. `lamp_code_form`
shows the two agree when `r² = A cos θ`, which is what a resolution measured across the line of sight
(slant distance times the angular size of a pixel) gives for a flat pixel.

Not covered (physics assumptions): emission spread evenly over the half sphere (a real lamp has a
beam pattern; one aimed away from the camera can be far brighter and still unseen); all the power
inside the filter band; the whole lamp inside one pixel (the code spreads it with the PSF, which
lowers the peak and is handled by the injected fakes, not here); a flat pixel with `θ` from its
normal; no shadowing or terrain blocking the line of sight; the threshold `L_min` itself, which comes
from the night-side noise measured in the data.
-/

namespace CeresSearch

open Real

/-- Radiance per unit bandwidth added to a pixel of ground area `A`, seen at emission angle `θ`, by a
lamp of in-band power `P` shining evenly into `2 π` sr, with filter bandwidth `Δ`. -/
noncomputable def lampRadiance (P A θ Δ : ℝ) : ℝ := P / (2 * π) / (A * cos θ) / Δ

/-- Plan 3.8: `P / (2 π A cos θ Δ)`. -/
theorem lampRadiance_eq (P A θ Δ : ℝ) :
    lampRadiance P A θ Δ = P / (2 * π * A * cos θ * Δ) := by
  unfold lampRadiance
  rw [div_div, div_div]
  ring

/-- The code's form `P / (2 π) / r² / Δ` is the same when `r² = A cos θ`. -/
theorem lamp_code_form {P A θ Δ r : ℝ} (h : r ^ 2 = A * cos θ) :
    P / (2 * π) / r ^ 2 / Δ = lampRadiance P A θ Δ := by
  rw [h, lampRadiance]

/-- The smallest lamp power whose radiance reaches `L_min`. -/
noncomputable def minPower (A θ Δ Lmin : ℝ) : ℝ := 2 * π * A * cos θ * Δ * Lmin

/-- A lamp is visible (radiance at least `L_min`) exactly when its power is at least `minPower`,
for a pixel of positive area seen at an emission angle below 90 degrees. -/
theorem visible_iff {P A θ Δ Lmin : ℝ} (hA : 0 < A) (hθ : |θ| < π / 2) (hΔ : 0 < Δ) :
    Lmin ≤ lampRadiance P A θ Δ ↔ minPower A θ Δ Lmin ≤ P := by
  have hc : 0 < cos θ := cos_pos_of_mem_Ioo ⟨by linarith [neg_abs_le θ], by linarith [le_abs_self θ]⟩
  have hd : 0 < 2 * π * A * cos θ * Δ := by positivity
  rw [lampRadiance_eq, le_div_iff₀ hd, minPower]
  constructor <;> intro h <;> linarith

/-- The smallest visible lamp scales with pixel area: `c` times the area needs `c` times the power. -/
theorem minPower_scale (c A θ Δ Lmin : ℝ) :
    minPower (c * A) θ Δ Lmin = c * minPower A θ Δ Lmin := by
  unfold minPower
  ring

/-- Square pixels of side `s`: doubling the side quadruples the smallest visible lamp. -/
theorem minPower_double_side (s θ Δ Lmin : ℝ) :
    minPower ((2 * s) ^ 2) θ Δ Lmin = 4 * minPower (s ^ 2) θ Δ Lmin := by
  unfold minPower
  ring

/-- Larger pixels never make a smaller lamp visible. -/
theorem minPower_mono_area {θ Δ Lmin : ℝ} (hc : 0 ≤ cos θ) (hΔ : 0 ≤ Δ) (hL : 0 ≤ Lmin) :
    Monotone fun A => minPower A θ Δ Lmin := by
  intro a b hab
  simp only [minPower]
  have h1 : 2 * π * a ≤ 2 * π * b := mul_le_mul_of_nonneg_left hab (by positivity)
  have h2 := mul_le_mul_of_nonneg_right h1 hc
  have h3 := mul_le_mul_of_nonneg_right h2 hΔ
  exact mul_le_mul_of_nonneg_right h3 hL

end CeresSearch
