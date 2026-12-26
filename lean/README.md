# Lean proofs of the study's formulas

Lean 4 v4.37.1 with Mathlib v4.37.1 (the same pin as `palomar-now/lean`). Lean checks that each
statement follows from its stated hypotheses. It does not check the data, the code, the measured
inputs (noise levels, recall, thresholds) or whether the physical assumptions hold; each file says
in its header what it does not cover.

## Build and audit

On `ubuntu-shared`, with elan in `~/.elan`:

```
cd ~/et-study/ceres-search/lean
~/.elan/bin/lake exe cache get   # first time only: Mathlib build cache
~/.elan/bin/lake build
~/.elan/bin/lake env lean Axioms.lean
grep -rnE "sorry|^axiom|native_decide" CeresSearch CeresSearch.lean
```

`Axioms.lean` prints the axioms of every theorem below; each must list only `propext`,
`Classical.choice` and `Quot.sound`. `.lake/` (Mathlib and build products) is git-ignored.

## Theorems

Section numbers are those of the study plan (Plan 26, carried into `preregistration.md` at the
freeze); the paper in `paper/` will quote these formulas.

| Theorem | File | Formula | Where used |
|---|---|---|---|
| `height_of_ray` | Shadow | right triangle: a ray from the top `(0, h)` along `(cos e, −sin e)` lands at `(ℓ, 0)` ⇒ `h = ℓ tan e` | 3.7 |
| `shadow_height` | Shadow | `h = L × s × tan e` | 3.7, `src/stack.py` `shadow_height` |
| `shadow_length_iff` | Shadow | `h = L s tan e ⇔ L = h / (s tan e)` (s > 0, 0 < e < 90°) | 3.5 fakes, `src/fakes.py` `shadow_length_px` |
| `shadow_height_pos`, `shadow_height_strictMono` | Shadow | `h > 0` for `L, s > 0`; `h` increases with `L` | 3.7 |
| `fake_block_shadow` | Shadow | 202 m at 35 m/px under a 30° Sun: 9.99 < L < 10 px | Verification (fakes test) |
| `eirp_of_flux` | Radio | `S = P / (4π d² B) ⇔ P = 4π d² S B` | 5G `EIRP_lim`, `src/radio.py` `eirp_w` |
| `eirp_mono_dist`, `eirp_mono_flux`, `eirp_mono_band` | Radio | EIRP is monotone in `d` (d ≥ 0), `S` and `B` (other factors ≥ 0) | 5G: a flux limit gives a power limit |
| `eirp_check` | Radio | 3.55 AU, 1.25 mJy, 288 MHz: 12,750 < EIRP < 12,770 W | Verification (radio test, 1.28 × 10⁴ W) |
| `thermal_flux_eq` | Radio | `2kTΩ/λ²` with `Ω = π(R/d)²` equals `2πkT (R/(dλ))²` | 5G thermal model, `src/radio.py` `thermal_mjy` |
| `thermal_flux_pos` | Radio | the thermal flux is positive | 5G |
| `thermal_check` | Radio | 470 km, 1.96 AU, 1655.5 MHz, 180 K: 0.1215 < S < 0.1225 mJy | Verification (radio test, 0.122 mJy) |
| `solid_angle_small_angle` | Radio | `πx² ≤ 2π(1 − √(1 − x²)) ≤ πx² × 2/(2 − x²)`, `x = R/d` | 5G small-angle `Ω` |
| `poisson_zero` | PoissonLimit | `P(N = 0) = exp(−r)` for Mathlib's Poisson distribution | Phase 6 |
| `zero_detection_iff`, `zero_detection_poisson` | PoissonLimit | `exp(−με) ≤ 0.05 ⇔ μ ≥ ln 20 / ε` | Phase 6 |
| `log_twenty_bounds` | PoissonLimit | `2.995 < ln 20 < 2.996` | Phase 6 |
| `three_over_recall` | PoissonLimit | every `μ ≥ 3/ε` is excluded; `ln 20/ε < 3/ε < 1.002 × ln 20/ε` | Phase 6 "3.0 / recall" |
| `exp_neg_three_lt` | PoissonLimit | `exp(−3) < 0.05` | Phase 6 |
| `lampRadiance_eq` | Lamp | `P/(2π) / (A cos θ) / Δ = P / (2π A cos θ Δ)` | 3.8 fake lamps |
| `lamp_code_form` | Lamp | the code's `P/(2π)/r²/Δ` equals it when `r² = A cos θ` | `src/lights.py` `lamp_radiance` |
| `visible_iff` | Lamp | radiance ≥ `L_min` ⇔ `P ≥ 2π A cos θ Δ L_min` (A, Δ > 0, abs(θ) < 90°) | 3.8 light limits |
| `minPower_scale`, `minPower_double_side`, `minPower_mono_area` | Lamp | `P_min` is proportional to pixel area; double the side, four times the power | 3.8, 6 |
| `pvalue_bounds` | PValue | `0 < (1+k)/(1+n) ≤ 1` and `≥ 1/(1+n)` for `k ≤ n` | 3.12 C2, 8 |
| `pvalue_of_scores` | PValue | the same with `k` the number of controls scoring `≥` the object | `src/claims.py` C2 and C3 p values |
| `min_pvalue_le_iff` | PValue | `1/(1+n) ≤ 0.05 ⇔ n ≥ 19` | 8: C2 can reach "unusual" only with ≥ 19 controls |

## What the proofs do not cover

- Shadow: flat, level ground; a vertical object; a point Sun (no penumbra); `L` measured along the
  sun azimuth without foreshortening; `e` as the local solar elevation; no measurement error.
- EIRP: flat emission across the band; antenna gain folded into EIRP (a beam aimed elsewhere is
  not seen); no propagation losses; the transmitter on during the snapshot; only in-band emission
  that interference flagging kept. `S_lim` comes from the data.
- Thermal: Rayleigh–Jeans limit; one disk-averaged brightness temperature with emissivity folded in
  (the 180 K value is an upper bound at decimetre wavelengths); an unresolved disk.
- Poisson limit: structures as a Poisson process found independently with one recall (thinning is
  assumed); recall known exactly; fakes representative of real structures; zero Tier A detections.
- Lamp: emission even over the half sphere; all power in band; the lamp within one pixel (PSF
  spreading is measured by the injected fakes); a flat pixel; `L_min` from the measured night noise.
- p value: exchangeability of object and controls under the null, which makes `P(p ≤ α) ≤ α`, is
  not proved.
