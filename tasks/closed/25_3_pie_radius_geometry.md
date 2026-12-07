# Pie genuine-radius geometry (Riemann midpoint slices)

**Status**: complete
**Phase**: 25
**Version target**: v0.8.5
**Dependencies**: `25_2_categorical_alpha_size_ramps` (categorical `alpha`
grouping; numeric `alpha` needs no prerequisite)

## Description

The current `pie` template (`GeomBar` + `StatSum`,
`coord=CoordPolar(theta="x")`) treats `x` as a category and `y` as the value:
`StatSum` sums `y` per `x`, derives `width = y / total * 2π` and
`x = cumulative_width + width / 2`, then `pie_builder` hardcodes the layer's
`y` to `1.0`. Every wedge has unit radius, `y` only controls angle, and the
"Radius (r)" metadata is inaccurate.

Redefine the template so the mapped radius is the genuine polar radius and the
angles are derived from theta values:

- Each slice has weight `S_i` (theta sum, or a count for categorical theta).
- Width: `w_i = 2π · S_i / Σ S_j`.
- Center: `θ_i* = Σ_{j<i} w_j + w_i / 2` (derived width centers).
- Radius: `r_i` from the radius mapping, sampled for that slice.
- Rendered area: `½ · r_i² · w_i`, a midpoint-rule Riemann approximation of
  `∫ ½ r(θ)² dθ`.

This is a deliberate breaking change to `pie` (pre-1.0). No new template key
and no opt-in setting; the existing `pie` key is updated and the change is
recorded in `CHANGELOG.md`.

## Design decisions (confirmed)

- **Slice category = composite visual key.** One slice per unique combination
  of all column-bound visual mappings, plus `theta` itself when categorical.
  Order follows the legend's channel precedence: `color` → `marker`/`style` →
  `alpha` → `width` (see `LEGEND_CHANNELS` / `CONTINUOUS_CHANNELS`); for
  `GeomBar` only `color` and `alpha` apply. Constants decorate but never
  group.
- **Radius aggregation = theta-weighted mean.** When a slice contains several
  rows, `r_i = Σ(theta_j · r_j) / Σ(theta_j)` over non-null radius values.
  With categorical theta (or a zero theta total) fall back to the plain mean of
  the non-null radius values.
- **No key columns** (numeric theta, no column-bound visual mappings) → a
  single full-disk slice: `w = 2π`, `x = π`, `y` = the aggregated radius.
- **Radius is optional** (`r`/`y`); with no radius mapping `y = 1.0`, so the
  classic unit-radius pie still works.

## Semantics

### Slice key

- Start with `theta` when it is categorical.
- Append each column-bound visual mapping source in precedence order
  (`color`, then `alpha` for `GeomBar`); dedupe repeated columns.
- Rows with a missing key value are dropped.
- Ordering is first-occurrence (legend parity). `sort=True` (optional stat
  param, default `False`) reorders by weight descending after aggregation.
- If the resulting key is empty, emit one slice for the whole frame.

### Weight and count

- Numeric `theta`: `S_i = Σ theta_j` over non-null values. Theta must be
  finite and non-negative; a non-positive total raises `ValueError`.
- Categorical `theta`: `S_i` = number of non-null `theta` entries in the slice.
- `show_count` uses the non-null entry count; `show_percent` uses
  `S_i / Σ S`.

### Radius

- Use non-null `radius` values inside the slice and the theta-weighted mean
  above.
- If the slice has no non-null radius value, or no radius mapping is supplied,
  use `1.0`.
- The radius mapping is never used to form the slice key.

### Labels

- Category text joins the key values with `" / "` in key order.
- `show_name` includes the text, `show_count` appends `n=N`, `show_percent`
  appends `NN.N%` (same flat settings/kwargs as the current pie).

### Visual channels

- The stat emits the grouping columns under their original names so the layer
  can bind `color`/`alpha` directly.
- `color`: column-bound → bind that column (and group by it); constant → use
  the constant; absent → keep today's `color="label"` palette-per-slice
  behaviour.
- `alpha`: column-bound → bind that column (and group by it); constant → use
  the constant.
- `width` stays reserved for the derived angular width and is not user
  mappable. A grouping column named `x`, `y`, `width`, or `label` collides
  with a stat output and raises a clear `ValueError`.

## Files to modify

- `src/geofig_engine/core/stat.py` — add `StatPie` (name `"pie"`) implementing
  the semantics above. Keep `StatSum` unchanged for previously serialized
  specs.
- `src/geofig_engine/serialize/converters.py` — register `"pie"` in
  `stat_from_dict`.
- `src/geofig_engine/templates/pie.py` — build `StatPie`, map `x`/`y`/`width`/
  `label` to stat outputs, bind `color`/`alpha`, update `template_metadata`
  fields (labels, accepted types, optional `y`, new `color`/`alpha`).
- `tests/test_stat.py` — `StatPie` unit tests (keys, sums/counts, widths,
  midpoints, radius aggregation, labels, validation, single full-disk slice).
- `tests/test_templates.py` — pie layer/stat/mapping/metadata assertions.
- `tests/test_pipeline_templates.py` — proxy/canonical parity, composite
  grouping, categorical theta counts, rendering geometry.
- `tests/test_renderers.py` — bar heights equal radius, widths equal theta
  shares, x equals midpoints (area identity).
- `tests/test_serialize.py` — `StatPie` round-trip.
- `tests/test_template_descriptions.py` — pie field/proxy catalog updates.
- `docs/api/templates.md`, `docs/api/core.md` — pie semantics, `StatPie`,
  radius/grouping rules.
- `CHANGELOG.md`, `INSTALL.md`, `ROADMAP.md` — breaking-change note, new test
  baseline, Phase 25 WP entry.

## Changes

- Add `StatPie` to `core/stat.py`:
  - params: `theta`, `radius=None`, `groups=()`, `sort=False`,
    `show_percent=False`, `show_count=False`, `show_name=True`;
  - group by `[theta if categorical] + groups` (deduped), preserving
    first-occurrence order; drop missing keys;
  - compute weight, count, radius, width, cumulative midpoint (`x`), and
    label; return `x`, `y`, `width`, `label`, and each grouping column;
  - validate numeric theta (finite, non-negative, positive total) with clear
    `ValueError`s.
- In `pie.py`:
  - read the raw user mapping (`theta`/`x`, `r`/`y`, `color`, `alpha`);
  - pass column-bound `color`/`alpha` sources into `StatPie.groups` in legend
    precedence order;
  - map layer `"x": "x"`, `"y": "y"`, `"width": "width"`, `"label": "label"`,
    plus `color`/`alpha` bindings;
  - update `mapping_field`s: `x` accepts `number`/`category` with the theta
    description; `y` becomes optional (no default) with the radius
    description; add `color` and `alpha` (`column_or_value`).
- In `serialize/converters.py`: `elif name == "pie": return StatPie(**params)`
  with `groups` normalized to a tuple.
- Do not change `radar`, the legend channel model, or the separate `25_2`
  categorical ramp behaviour.

## Acceptance criteria

- [ ] Numeric theta + `color` grouping: one slice per colour value, `width`
      proportional to summed theta, `x` at the derived width midpoint, `y`
      equal to the theta-weighted mean radius; rendered bar heights/widths
      match those values; `width.sum() == 2π`.
- [ ] Categorical theta: one slice per theta value, weight equals the count of
      non-null entries, `y` equals the plain mean radius.
- [ ] Composite `color` + `alpha`: one slice per unique `(color, alpha)` pair;
      each slice carries its colour and alpha values.
- [ ] Numeric theta with no visual grouping: one slice spanning `2π` with
      `x == π` and the aggregated radius.
- [ ] No `r`/`y` mapping: every slice has `y == 1.0` (classic pie shape).
- [ ] A slice with missing radius values uses the non-null mean; an all-missing
      slice falls back to `1.0`.
- [ ] Negative/non-finite numeric theta or a non-positive theta total raises a
      clear `ValueError`; rows with missing keys are dropped.
- [ ] `show_percent`, `show_count`, and `show_name` produce the documented
      labels; a grouping column named `x`/`y`/`width`/`label` raises.
- [ ] `describe_template("pie")` exposes required `x` (`theta` proxy),
      optional `y` (`r` proxy), `color`, and `alpha`; `allow_additional`
      remains `False`.
- [ ] `StatPie` round-trips through `stat_to_dict`/`stat_from_dict`.
- [ ] `radar`, `StatSum` serialization, and existing unrelated template tests
      remain unchanged and green.
- [ ] `docs/api/templates.md` and `docs/api/core.md` document the new theta/
      radius/grouping/aggregation rules; `CHANGELOG.md` records the breaking
      pie change.
- [ ] `PYTHONPATH=src pytest` is green with no new skips; `INSTALL.md` and
      `ROADMAP.md` record the new baseline and Phase 25 WP at closeout.

## Non-goals

- No new template key or compatibility setting; `pie` changes in place.
- No change to `radar`, `StatPieLabels`, or the legend channel model.
- No marker/style/size mapping on `GeomBar`; only `color` and `alpha` join the
  slice key.
- No per-call ramp/aggregation knobs beyond the documented weighted mean.
