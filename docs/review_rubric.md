# Review rubric (version 2.1: version 2 plus a section on two-picture sheets; the classes are unchanged)

You see contact sheets of surface image tiles. Each tile shows a random 6-character ID. There are no
scores. North is up. A white bar at the bottom left of each tile is 1 km long.

Work on one sheet at a time. For each sheet open its four enlarged quarters (`sheetNNN_q1.png` to
`_q4.png`: top left, top right, bottom left, bottom right), scan each tile twice (first the overall
ground, then a slow pass for small shapes, from corner to corner), and write that sheet's CSV before
opening the next. Copy every ID from the sheet. Never write a row for a tile you have not seen; if you
cannot see an image or read an ID, say so.

For every ID, choose exactly one class and a confidence of 1, 2 or 3 (1 = guessing, 2 = fairly sure,
3 = certain). Quote class names that contain a comma. `note` is optional short text.

```
tile_id,class,confidence,note
ABC234,crater,2,round rim with shadow
```

## Which class

First ask: does ANY shape in the tile, however small, meet the `artificial-looking` rule? If yes, use
that class, whatever else is in the tile. If not, choose the natural class of the most noteworthy feature.

`artificial-looking` needs a shape you can describe, at least 3 pixels of the original image across
(about 100 m, a tenth of the scale bar), of one of these kinds:

- straight sides meeting at corners: a box, bar, L or similar, with or without a dark cast shadow;
- a regular pattern: equal marks at equal spacing in a row or grid;
- a disk or patch of one even shade with a clean edge that ignores the light: no bright side and dark
  side, no rim, and neighbouring texture stops at its edge (craters and mounds always have a side
  facing the Sun and a side facing away);
- a line of constant width and even shade that runs straight across different ground.

It does NOT include: single bright or dark dots smaller than 3 pixels, a ragged bright patch, a line
that bends, fades or changes width, rows of craters with rims, blocky edges of missing data, and
large black areas. Name those by their natural class or `image artifact`.

## Natural and image classes

- `crater` - a round depression with a raised rim. Shadows fall inside the rim.
- `crater chain or pits` - a line of small round pits, or many small pits and craters with none standing out.
- `boulder or block` - a compact irregular lump, usually with a short shadow.
- `fracture, graben or ridge` - long cracks, troughs or raised ridges crossing the tile.
- `mass wasting` - material that slid downhill: streaks, lobes or piles at a slope base.
- `bright deposit` - an unusually bright patch or speck with no raised shape of its own.
- `dark deposit` - an unusually dark patch with no depression of its own.
- `dome, mound or hill` - a smooth broad rise, brighter on the sun side, shaded on the other.
- `smooth plain` - flat, even ground with no strong features.
- `image artifact` - a seam between image pieces, noise, saturation, compression blocks or missing data.
- `shadow effect` - the odd look comes mainly from shadow and light, not from the shape of the ground.
- `unclear` - something is odd and you cannot tell what it is, or two classes fit equally well.

## Sheets with two pictures per tile

Some sheets show two pictures side by side under one ID: the same ground, the left one from a map made of
many photos, the right one from a single photo taken at another time, usually with the Sun in a different
direction. The right one may be blurrier, partly missing, or absent. Then:

- Give ONE row for the ID, not one per picture. Scan both pictures.
- Shadows, and bright and dark sides, are expected to change between the pictures. That is no sign of
  anything by itself.
- If a shape in either picture meets the `artificial-looking` rule, use that class, even when the other
  picture does not show it. Start the note with `both:`, `left only:` or `right only:`, then describe
  the shape and where it is in the tile. If the right picture is blurred or missing at that place, add
  `right unusable`.
- Lower the confidence to 1 when the other picture shows the same place clearly and the shape is not there.
- If neither picture has such a shape, choose the natural class from the clearer picture.

Judge only what is in the tile. Do not guess where the tile is, and do not aim for any share of a class.
