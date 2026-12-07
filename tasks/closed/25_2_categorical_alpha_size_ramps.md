# Categorical alpha and size ramps

**Status**: complete
**Phase**: 25
**Version target**: v0.8.5
**Dependencies**: `25_1_alpha_normalization_docs` (closed)

## Description

Point-style layers expose `size` and `alpha` channels (`GeomPoint`,
`GeomSitePoint`, and template point layers such as `triaxis`,
`boxplot_with_points`, and the hydrogeochemical family), so users naturally bind
categorical columns there (e.g. water type, marker class).
Today neither channel accepts that input:

- `resolve_alpha_values` raises `ValueError` ("alpha values must be numeric")
  for a categorical column, so `alpha` only accepts numeric data.
- `size` has no resolver at all: `render_point` / `render_site_point` pass the
  raw column to matplotlib's `s` kwarg, so categorical strings reach
  `scatter`/`set_sizes` and fail.

Add categorical support to both channels: non-numeric values resolve to a
linear ramp instead of raising.

Design decisions:

- Unique non-missing values are ranked in **first-occurrence order** (the same
  ordering `resolve_marker_values` / `resolve_style_values` already use) and
  assigned evenly spaced ramp values, `n` values → `np.linspace(low, high, n)`.
- `alpha` ramps across `0.1..1.0` (a non-zero start keeps the first category
  visible); `size` ramps across `20..200` marker-area points² (a module constant
  `SIZE_RAMP = (20.0, 200.0)`).
- A single unique category maps to the ramp maximum (`alpha=1.0`, `size=200.0`)
  so a lone category never becomes invisible or vanishes.
- Missing values match the numeric rules: `alpha` missing → `1.0` (opaque),
  `size` missing → `NaN` (caller default).
- Numeric input keeps today's behavior: `alpha` in-range pass-through and
  out-of-range min-max normalization; `size` passes through as marker areas.
- A non-numeric **scalar** constant still raises `ValueError`; only array/column
  input gets the categorical ramp, so a typo in a constant stays an error.
- `GeomText`'s `size` channel is a font size, not marker area, and is out of
  scope: it stays numeric-only with no ramp.
- Resolution stays in the handlers/legend (the spec's `visual_mapping` keeps the
  raw values), so serialization and dashboard payloads are unchanged.
- `size` remains non-selectable in legends (existing `ValueError`); the `alpha:
  <column>` continuous block keeps sampling the resolved ramp, so plot and
  legend agree.

Scope/non-goals: no new settings or per-call ramp-range parameters (fixed module
constants), no ordered-Categorical/sorted-priority handling, no size legend
blocks, no change to numeric alpha normalization, no template changes.

## Files to modify

- `src/geofig_engine/core/channels.py` — add `SIZE_RAMP` and
  `resolve_size_values(values, ramp=SIZE_RAMP)`; extend `resolve_alpha_values`
  with the categorical branch while keeping the numeric normalization, scalar
  validation, and missing handling; export both in `__all__`; update docstrings.
- `src/geofig_engine/renderers/matplotlib/handlers.py` — resolve `size` through
  `resolve_size_values` in `render_point` (before the marker-group split and the
  final `s`) and in `render_site_point`; leave `render_text` on its numeric path.
- `tests/test_channels.py` — unit tests for the categorical alpha/size ramps,
  the single-category and missing-value rules, preserved numeric behavior, and
  the scalar `ValueError`s; replace `TestResolveAlphaValues.test_non_numeric_raises`.
- `tests/test_renderers.py` — `point` / `site_point` render tests for categorical
  `size` and `alpha` columns (artist sizes/alphas match the ramps); existing
  numeric and constant-column tests stay unchanged.
- `tests/test_pipeline_templates.py` — template-level test (e.g. `triaxis`) that
  categorical `size` / `alpha` mappings render the ramp values.
- `tests/test_legend.py` — the `alpha: <column>` block for a categorical alpha
  column samples the resolved ramp and no categorical group is emitted.
- `docs/api/core.md` — update the `resolve_alpha_values` resolver row, add a
  `resolve_size_values` row and `SIZE_RAMP`, and note the categorical rule in the
  geom channel note.
- `docs/api/renderers.md` — add `size` to the column-bound channel intro, table,
  and notes, documenting the categorical ramp and the fixed size range.
- `docs/api/templates.md` — note categorical `size` / `alpha` ramps on point
  layers in the mapping-contract summary.
- `CHANGELOG.md` — entry for the addition (under the target release section).
- `INSTALL.md`, `ROADMAP.md` — record the new test baseline and Phase 25 WP at
  closeout.

## Changes

- In `channels.py`, add a shared helper (e.g. `_categorical_ramp(series, low,
  high, missing)`) that: takes `pd.Series(values)`; collects `series.dropna()
  .unique()` in first-occurrence order; builds `np.linspace(low, high, n)`
  (`n == 1` → `high`); maps values through it; `alpha` fills missing with `1.0`
  and `size` leaves missing `NaN`.
- `resolve_alpha_values`: keep the scalar path exactly as today (numeric
  validation/clipping, non-numeric scalar → `ValueError`). For array input, try
  the numeric coercion; if non-missing values fail conversion, return
  `_categorical_ramp(series, 0.1, 1.0, 1.0)` instead of raising. Numeric
  conversion failures caused only by `NaN`/`None` stay on the numeric path. Use non-zero 
  ramp start to avoid full transparency
- `resolve_size_values`: scalar path coerces to float, leaves `NaN` alone, and
  raises `ValueError` for negative values / non-numeric scalars. Array path
  coerces numeric input (missing stays `NaN`, negative → `ValueError`) and falls
  back to `_categorical_ramp(series, *ramp, missing=NaN)` when values are
  non-numeric.
- In `render_point`, replace the raw `size.values` assignment with
  `resolve_size_values(size)` (convert to a numpy array where an array is
  required) and keep the per-marker-group mask slicing for `s`. Apply the same
  resolution in `render_site_point`. Do not route `size` through
  `_channel_value` / `_requires_constant`, and do not touch `render_text`'s
  `fontsize` handling.
- Do not resolve channels at spec-build time and do not add legend channels or
  serializer fields.

## Acceptance criteria

- [ ] `resolve_alpha_values(pd.Series(["low", "mid", "high"]))` returns
      `[0.1, 0.55, 1.0]` in first-occurrence order; a reordered column reorders
      the ramp; a single unique value returns `1.0`; missing values stay `1.0`.
- [ ] `resolve_size_values(pd.Series(["small", "large"]))` returns
      `[20.0, 200.0]` (`SIZE_RAMP`); a single unique value returns `200.0`;
      missing values stay `NaN`.
- [ ] Numeric behavior is unchanged: in-range alpha passes through, out-of-range
      alpha is min-max normalized, an out-of-range alpha constant clips, numeric
      `size` passes through, and a negative numeric `size` raises `ValueError`.
- [ ] Non-numeric scalar constants for `alpha` and `size` still raise
      `ValueError`.
- [ ] `GeomText`'s `size` channel behavior is unchanged (numeric-only, no ramp).
- [ ] `render_point` and `render_site_point` render categorical `size` as the
      ramp areas and categorical `alpha` as the ramp alphas; the marker-group
      split still applies the right size per group.
- [ ] A template-level case (e.g. `triaxis`) with categorical `size` / `alpha`
      mapping renders without error and the artists expose the ramp values.
- [ ] The `alpha: <column>` legend block for a categorical alpha column samples
      the resolved ramp, and `size` remains a non-selectable legend channel
      (`ValueError`).
- [ ] `docs/api/core.md`, `docs/api/renderers.md`, and `docs/api/templates.md`
      document the categorical ramp rules, ordering, ranges, and single-category
      / missing-value handling; `CHANGELOG.md` records the addition.
- [ ] `PYTHONPATH=src pytest` is green with no new skips; `INSTALL.md` and
      `ROADMAP.md` record the new baseline and Phase 25 WP at closeout.
