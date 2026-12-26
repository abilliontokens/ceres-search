# Review rubric (plan 3.6)

You see contact sheets of surface image tiles. Each tile shows a random 6-character ID.
There are no scores. North is up. A white bar at the bottom left is 1 km long.

For every ID, choose exactly one class and a confidence of 1, 2 or 3
(1 = guessing, 2 = fairly sure, 3 = certain). Write one CSV row per tile:

```
tile_id,class,confidence,note
ABC123,crater,2,round rim with shadow
```

`tile_id` above is the 6-character ID printed on the sheet. `note` is optional short text.
Use the class names exactly as written below.

## Classes

- `crater` - a round depression with a raised rim. Shadows fall inside the rim.
- `crater chain or pits` - a line of small round pits, or one irregular pit cluster.
- `boulder or block` - a compact angular lump, usually with a short shadow. No straight man-made outline.
- `fracture, graben or ridge` - long straight cracks, troughs or raised ridges crossing the tile.
- `mass wasting` - material that slid downhill: streaks, lobes or piles at a slope base.
- `bright deposit` - an unusually bright patch with no raised shape of its own.
- `dark deposit` - an unusually dark patch with no depression of its own.
- `dome, mound or hill` - a smooth broad rise, brighter on the sun side, shaded on the other.
- `smooth plain` - flat, even ground with no strong features.
- `image artifact` - a seam between image pieces, noise, saturation, compression blocks or missing data (black or empty areas).
- `shadow effect` - the odd look comes mainly from shadow and light, not from the shape of the ground.
- `artificial-looking` - straight edges meeting at right angles, a regular repeating pattern, or a compact object that fits none of the natural classes above. Small size alone is not enough: an odd natural rock is `boulder or block`, not artificial.
- `unclear` - you cannot tell what it is, or two classes fit equally well.

## Notes

- Judge only what is in the tile. Do not guess where the tile is.
- A straight edge by itself is common in fractured ground; look for right angles, repeated identical blocks, or a regular grid before using `artificial-looking`.
- If part of the tile is missing data, judge the rest. Use `image artifact` only when the artifact is the main thing you see.
- A tile's class is its most noteworthy feature: if anything in it meets the `artificial-looking` rule, use that class even when craters are present.
- Open one sheet, write its CSV, then open the next. Copy every ID from the sheet; if you cannot read one, say so. Never fill in rows for a sheet you have not seen.
- Keep notes short and factual ("straight edge, right angle, short shadow", "two bright squares in a row").
