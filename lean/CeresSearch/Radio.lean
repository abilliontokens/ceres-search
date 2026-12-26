import Mathlib

/-!
# Radio: transmitter power and Ceres' own thermal glow (plan 3.11, 5G)

**EIRP.** A transmitter whose power, referred to an isotropic antenna, is `P` (the equivalent
isotropic radiated power) and which spreads that power evenly over a bandwidth `B` puts, at distance
`d`, a flux density `S = P / (4 π d² B)` on the receiver: the power crosses a sphere of area
`4 π d²`. So `EIRP = 4 π d² S B`, and a flux-density limit `S_lim` becomes a power limit.

Not covered (physics assumptions): emission spread evenly across the band (a narrow line counts
only through its band-averaged flux density); the beam of a real antenna pointing at Earth (EIRP
already folds the antenna gain in, so a beamed transmitter of lower power can give the same EIRP and
one beamed elsewhere is not seen at all); no absorption or scattering on the way; the snapshot
catching the transmitter while it was on; the limit holding only for in-band emission that
interference flagging did not remove. The value of `S_lim` itself (5 times the local rms) comes from
the data, not from Lean.

**Thermal flux.** In the Rayleigh–Jeans limit a body at brightness temperature `T` has specific
intensity `2 k T / λ²`. A uniform disk subtending solid angle `Ω` gives `S = 2 k T Ω / λ²`, and a
sphere of radius `R` at distance `d` subtends `Ω = π (R/d)²` in the small-angle limit, so
`S = 2 π k T (R / (d λ))²`.

Not covered (physics assumptions): the Rayleigh–Jeans approximation (`h ν ≪ k T`; at 1.7 GHz and
180 K, `h ν / k T` is about 4.4e-4); a single disk-averaged brightness temperature with emissivity
folded into it (the 180 K value is measured at 1 mm and is only an upper bound at decimetre
wavelengths); an unresolved source; the small-angle solid angle (bounded below in
`solid_angle_small_angle`).
-/

namespace CeresSearch

open Real

/-- Equivalent isotropic radiated power for distance `d`, flux density `S`, bandwidth `B`. -/
noncomputable def eirp (d S B : ℝ) : ℝ := 4 * π * d ^ 2 * S * B

/-- Isotropic flux over a sphere times bandwidth: `S = P / (4 π d² B)` exactly when `P = 4 π d² S B`. -/
theorem eirp_of_flux {P S d B : ℝ} (hd : 0 < d) (hB : 0 < B) :
    S = P / (4 * π * d ^ 2 * B) ↔ P = eirp d S B := by
  have hp : 0 < 4 * π * d ^ 2 * B := by positivity
  unfold eirp
  constructor
  · rintro rfl
    field_simp
  · rintro rfl
    field_simp

/-- More distance means a higher power limit (for `d ≥ 0`). -/
theorem eirp_mono_dist {S B : ℝ} (hS : 0 ≤ S) (hB : 0 ≤ B) :
    MonotoneOn (fun d => eirp d S B) (Set.Ici 0) := by
  intro a ha b _ hab
  simp only [Set.mem_Ici] at ha
  simp only [eirp]
  have : a ^ 2 ≤ b ^ 2 := pow_le_pow_left₀ ha hab 2
  have h4 : 0 ≤ 4 * π := by positivity
  have := mul_le_mul_of_nonneg_left this h4
  have := mul_le_mul_of_nonneg_right this hS
  exact mul_le_mul_of_nonneg_right this hB

/-- A larger flux-density limit means a larger power limit. -/
theorem eirp_mono_flux {d B : ℝ} (hB : 0 ≤ B) : Monotone fun S => eirp d S B := by
  intro a b hab
  simp only [eirp]
  have h : 0 ≤ 4 * π * d ^ 2 := by positivity
  exact mul_le_mul_of_nonneg_right (mul_le_mul_of_nonneg_left hab h) hB

/-- A wider band means a larger power limit. -/
theorem eirp_mono_band {d S : ℝ} (hS : 0 ≤ S) : Monotone fun B => eirp d S B := by
  intro a b hab
  simp only [eirp]
  have h : 0 ≤ 4 * π * d ^ 2 * S := by positivity
  exact mul_le_mul_of_nonneg_left hab h

/-- The plan's test case: 3.55 AU, 1.25 mJy, 288 MHz give 1.28e4 W (12,750 to 12,770 W). Units: m,
W m⁻² Hz⁻¹ (1 mJy = 1e-29), Hz; 1 AU = 1.495978707e11 m. -/
theorem eirp_check :
    12750 < eirp (3.55 * 1.495978707e11) (1.25 * 1e-29) 288e6 ∧
      eirp (3.55 * 1.495978707e11) (1.25 * 1e-29) 288e6 < 12770 := by
  have p1 := pi_gt_d6
  have p2 := pi_lt_d6
  simp only [eirp]
  norm_num
  constructor <;> nlinarith

/-- Rayleigh–Jeans flux with `Ω = π (R/d)²` equals `2 π k T (R / (d λ))²`. -/
theorem thermal_flux_eq {k T R d l : ℝ} (hd : d ≠ 0) (hl : l ≠ 0) :
    2 * k * T * (π * (R / d) ^ 2) / l ^ 2 = 2 * π * k * T * (R / (d * l)) ^ 2 := by
  field_simp

/-- The thermal flux is positive. -/
theorem thermal_flux_pos {k T R d l : ℝ} (hk : 0 < k) (hT : 0 < T) (hR : 0 < R) (hd : 0 < d)
    (hl : 0 < l) : 0 < 2 * π * k * T * (R / (d * l)) ^ 2 := by
  positivity

/-- The plan's test case: 470 km at 1.96 AU, 1655.5 MHz (`λ = c / ν`), 180 K give 0.122 mJy
(0.1215 to 0.1225 mJy). `k = 1.380649e-23 J/K`, `c = 299792458 m/s`. -/
theorem thermal_check :
    0.1215e-29 < 2 * π * 1.380649e-23 * 180 *
        (470e3 / (1.96 * 1.495978707e11 * (299792458 / 1655.5e6))) ^ 2 ∧
      2 * π * 1.380649e-23 * 180 *
        (470e3 / (1.96 * 1.495978707e11 * (299792458 / 1655.5e6))) ^ 2 < 0.1225e-29 := by
  have p1 := pi_gt_d6
  have p2 := pi_lt_d6
  norm_num
  constructor <;> nlinarith

/-- The small-angle solid angle `π x²` (`x = R / d`) against the exact cap `2 π (1 - √(1 - x²))`:
the approximation is never larger, and the exact value is at most `2 / (2 - x²)` times it. For
Ceres at 2 AU, `x²` is about 2.5e-12, so the two agree to about 1e-12. -/
theorem solid_angle_small_angle {x : ℝ} (hx : 0 ≤ x) (hx1 : x ≤ 1) :
    π * x ^ 2 ≤ 2 * π * (1 - √(1 - x ^ 2)) ∧
      2 * π * (1 - √(1 - x ^ 2)) ≤ π * x ^ 2 * (2 / (2 - x ^ 2)) := by
  have hu : 0 ≤ 1 - x ^ 2 := by nlinarith
  set y := √(1 - x ^ 2) with hy
  have hy0 : 0 ≤ y := Real.sqrt_nonneg _
  have hy2 : y ^ 2 = 1 - x ^ 2 := Real.sq_sqrt hu
  have hπ := pi_pos
  have h2 : 0 < 2 - x ^ 2 := by nlinarith
  constructor
  · have : x ^ 2 ≤ 2 * (1 - y) := by nlinarith [sq_nonneg (1 - y)]
    nlinarith
  · rw [mul_div_assoc', le_div_iff₀ h2]
    have : 2 * (1 - y) * (2 - x ^ 2) ≤ 2 * x ^ 2 := by
      nlinarith [mul_nonneg hy0 (sq_nonneg (1 - y))]
    nlinarith

end CeresSearch
