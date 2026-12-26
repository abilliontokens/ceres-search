import Mathlib

/-!
# Height from a shadow (plan 3.5 fakes, 3.7 heights)

A vertical object of height `h` stands on flat, level ground. The Sun is a point at elevation `e`
above the horizon. The ray that grazes the top of the object travels in direction `(cos e, -sin e)`
(horizontal, vertical) and meets the ground at the tip of the shadow. The object, the shadow and
that ray form a right triangle with the right angle at the foot of the object, so the shadow length
`ℓ` and the height obey `h = ℓ tan e`. In an image the shadow is `L` pixels of size `s` metres.

Not covered (physics assumptions): the ground is taken as flat and level (a slope along the sun
azimuth changes the relation); the object is vertical with a sharp top edge; the Sun is a point
(no penumbra, about 0.6 arcmin wide at Ceres' distance); `L` is the shadow length measured along the
sun azimuth on the ground, with no foreshortening from a non-zero emission angle; `e` is the
elevation above the local horizontal, not the frame-centre incidence; `s` is the ground pixel size at
the shadow. Measurement error in `L`, `s` or `e` is not treated.
-/

namespace CeresSearch

open Real

/-- The right triangle: the grazing ray leaves the top `(0, h)` in direction `(cos e, -sin e)`, runs
a distance `t` and reaches the ground `(ℓ, 0)`. Then `h = ℓ tan e`. -/
theorem height_of_ray {h ℓ t e : ℝ} (he : 0 < e) (he' : e < π / 2)
    (hx : t * cos e = ℓ) (hy : h - t * sin e = 0) : h = ℓ * tan e := by
  have hc : cos e ≠ 0 := (cos_pos_of_mem_Ioo ⟨by linarith [pi_pos], he'⟩).ne'
  have hh : h = t * sin e := by linarith
  rw [hh, tan_eq_sin_div_cos, ← hx]
  field_simp

/-- Plan 3.7 and `src/stack.py` `shadow_height`: `h = L * s * tan e`, with the shadow `L` pixels of
size `s` long. -/
theorem shadow_height {h L s t e : ℝ} (he : 0 < e) (he' : e < π / 2)
    (hx : t * cos e = L * s) (hy : h - t * sin e = 0) : h = L * s * tan e :=
  height_of_ray he he' hx hy

/-- The inverse, used by `src/fakes.py` `shadow_length_px` to draw fake shadows: an object of height `h`
casts a shadow `L = h / (s tan e)` pixels long. -/
theorem shadow_length_iff {h L s e : ℝ} (hs : 0 < s) (he : 0 < e) (he' : e < π / 2) :
    h = L * s * tan e ↔ L = h / (s * tan e) := by
  have ht := tan_pos_of_pos_of_lt_pi_div_two he he'
  constructor
  · rintro rfl
    field_simp
  · rintro rfl
    field_simp

/-- A shadow of positive length means a positive height, for a Sun above the horizon. -/
theorem shadow_height_pos {L s e : ℝ} (hL : 0 < L) (hs : 0 < s) (he : 0 < e) (he' : e < π / 2) :
    0 < L * s * tan e :=
  mul_pos (mul_pos hL hs) (tan_pos_of_pos_of_lt_pi_div_two he he')

/-- A longer shadow under the same Sun means a taller object. -/
theorem shadow_height_strictMono {s e : ℝ} (hs : 0 < s) (he : 0 < e) (he' : e < π / 2) :
    StrictMono fun L : ℝ => L * s * tan e := fun _ _ h =>
  mul_lt_mul_of_pos_right (mul_lt_mul_of_pos_right h hs) (tan_pos_of_pos_of_lt_pi_div_two he he')

/-- The plan's test case: a block 202 m high at 35 m/px under a 30 degree Sun casts a 10 px shadow
(9.99 to 10 px). -/
theorem fake_block_shadow :
    9.99 < 202 / (35 * tan (π / 6)) ∧ 202 / (35 * tan (π / 6)) < 10 := by
  have h0 : (0 : ℝ) < √3 := by positivity
  have h3 : 202 / (35 * tan (π / 6)) = 202 * √3 / 35 := by
    rw [tan_pi_div_six]
    field_simp
  have a : (1.732 : ℝ) < √3 := by
    rw [Real.lt_sqrt (by norm_num)]
    norm_num
  have b : √3 < 1.7321 := by
    rw [Real.sqrt_lt' (by norm_num)]
    norm_num
  rw [h3]
  constructor <;> linarith

end CeresSearch
