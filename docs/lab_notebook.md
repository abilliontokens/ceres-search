# Lab notebook

## 2026-12-26

- **Frame counts.** The XMO1 and HAMO geometry indexes list every image twice (FITS and IMG), and frames that straddle longitude 0 are listed as 0 to 360 degrees. After removing both effects the Ahuna box has 792 frames, not the 1,930 in the plan, and Haulani 868. Night frames past the terminator at Ahuna number 15 in XMO1, not 30.
- **Phase 0 gate.** DTM summit at -10.332, 316.055, 1.7 km from the gazetteer centre. LAMO frame FC21B0052858 needs a shift of 0.9 px and correlates at 0.93 with the DLR mosaic.
- **Angles.** Computed from the DTM and the index instead of ISIS phocube (40 s per frame). Against phocube on one frame the local incidence differs by -0.03 degree in the median and 1.2 degrees at the 95th percentile.
- **Occator square located** at 20.079 N, 242.042 E, about 470 m across, by matching PIA21925 to the DLR mosaic (r = 0.82).
- **The Occator square was looked at before the freeze.** The owner asked for the blurred parts of PIA21925 to be repaired. Seen: the square in PIA21925, in the 32 m mosaic and in three close-up frames. The C3 rules were already written in the plan and are not changed because of it. No C3 number was computed.
- **PIA21925 blur.** The smooth patches are 35 m per pixel fill between close-up frames, not motion blur. `src/vinalia.py` replaces them with other close-up frames aligned to the mosaic. In the published figure of the square, the bright strip along its lower side (the parts labelled 1 and 5) lies on such a fill strip. The strip is absent in single frames FC21B0095309 (2018-07-06, 5.4 m per pixel) and FC21B0096166 (2018-07-13, 7.7 m per pixel); the four-sided bright patch itself is present in both. Both have nearly the same sun angle, so they are not independent tests of the shape.
