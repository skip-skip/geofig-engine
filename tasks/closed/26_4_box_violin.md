# Bokeh box and violin composition

**Status**: complete
**Phase**: 26
**Version target**: v0.9.0
**Dependencies**: `26_3_facets_legends.md`

## Description

Add `GeomBox` and `GeomViolin` to the Bokeh handler table. Bokeh has no
statistical box or violin glyph, so both are composed from primitive glyphs,
mirroring the matplotlib `render_box` / `render_violin` semantics:

- box body → `Rect` (`figure.rect`), whiskers and caps → `Segment`, medians →
  `Segment`, means → `Scatter`, fliers → `Scatter`, `show_n` labels →
  `Text`;
- violin body → `Patch` polygons from a Gaussian KDE, median line → `Segment`,
  optional mean/fliers/`show_n` → the same primitives as the box.

The statistical rules must match the matplotlib path:

- quartiles via `np.percentile` (linear), whiskers at the most extreme values
  within `1.5 * IQR`, values beyond the whiskers are fliers;
- `min_box_n` drops groups with too few observations (and, in dodged mode,
  individual series with too few observations);
- `showmeans`, `showfliers`, and `show_n` produce the same annotations;
- `sort_mode` / `smush` use the same group ordering as the violin path;
- `is_horizontal` is declared on `GeomBox` but not consumed by the matplotlib
  handler today; the Bokeh handler mirrors that (orientation support is a
  separate ticket);
- dodge positions and widths come from the shared `dodge_positions` helper and
  the geom's `box_width` (85% of the series slot).

Violin KDE parity: matplotlib's `violinplot` evaluates a Gaussian KDE with
Scott's factor on 100 points over
`[min - 0.5 * bw, max + 0.5 * bw]`, where `bw = scott * std`. Implement the
same evaluation in the Bokeh package (numpy only) so violin widths are close to
the matplotlib output without importing `matplotlib.mlab`.

Design decisions:

- `dodge_positions` moves to a renderer-free `core/position.py`; the matplotlib
  module re-exports it so existing imports and tests keep working.
- `_sort_and_filter_groups` moves to `core/channels.py` as
  `resolve_group_order(x_series, sort_mode, smush, y_series=None)`; the
  matplotlib handler delegates. Both backends then share one ordering rule.
- Box and violin layer grouping still splits by a bound `color` column into one
  glyph set per series, so native legends from 26_3 work unchanged.
- `boxplot_with_points` renders with both layers (`box` and the jittered
  `point` layer) in a single Bokeh figure, with the point layer on top.
- Per-box `alpha` and `width` channels apply to the body and edge; a constant
  channel applies to every box, a column-bound one is sampled per group exactly
  like `_first_in_mask`.

Scope/non-goals: no new statistical geom, no change to `GeomBox` /
`GeomViolin` fields, no matplotlib output change, no image-comparison tests, and
no per-call KDE bandwidth/scale knobs (fixed Scott factor, matching
matplotlib).

## Files to modify

- `src/geofig_engine/core/position.py` *(new)* — `dodge_positions` moved
  verbatim.
- `src/geofig_engine/renderers/matplotlib/position.py` — re-export
  `dodge_positions` from `core.position` (keep the module path valid).
- `src/geofig_engine/core/channels.py` — add `resolve_group_order` (moved
  `_sort_and_filter_groups`) and export it.
- `src/geofig_engine/renderers/matplotlib/handlers.py` — import
  `resolve_group_order` from `core.channels` and `dodge_positions` from the
  re-export; delete the local copies; behavior unchanged.
- `src/geofig_engine/renderers/bokeh/stats.py` *(new)* — quartile/whisker/flier
  summary, the Gaussian KDE sampler, and the per-group dodge layout.
- `src/geofig_engine/renderers/bokeh/handlers.py` — `render_box` and
  `render_violin` composing the primitive glyphs; register both in
  `_GEOM_HANDLERS`.
- `src/geofig_engine/renderers/bokeh/renderer.py` — include `box`/`violin` in
  `supports` and the dispatch table.
- `tests/test_position.py` — keep the existing `dodge_positions` tests green
  through the re-export; add a `core.position` import test.
- `tests/test_channels.py` — `resolve_group_order` unit tests for `none` /
  `forward` / `reverse` / `value_forward` / `value_reverse`, `smush`, and empty
  input.
- `tests/test_renderer_bokeh.py` — model-level box and violin tests.
- `tests/test_pipeline_templates.py` — `boxplot_with_points` renders with
  `renderer_name="bokeh"` and contains both glyph sets.

## Changes

- Move the helpers exactly as described; no behavior change in matplotlib.
- `render_box` (Bokeh):
  - group by `x` labels (stringified when non-string) and, when `color` is a
    series, by colour series in first-occurrence order;
  - apply `min_box_n` and `smush` exactly as `render_box`;
  - compute the five-number summary and fliers per box;
  - draw `rect` bodies at the dodged position with `width` from the channel or
    `box_width`, `segment` whiskers/caps/median, `scatter` fliers/means, and
    `text` for `show_n` (`n=N` above the box at the group maximum, font size 7);
  - mirror `render_box` exactly, including its current behavior of not reading
    `geom.is_horizontal`.
- `render_violin` (Bokeh):
  - same grouping/dodge/`sort_mode`/`smush` rules;
  - evaluate the KDE per group on the shared grid and emit a closed `Patch`
    polygon per side; the maximum half-width is `widths / 2` where `widths` is
    `total_width / n_series` in dodged mode and matplotlib's default `0.5`
    otherwise;
  - draw the median (and mean/fliers when enabled) with the same primitives.
- Do not change the matplotlib handlers' drawing behavior; only the helper
  imports move.

## Acceptance criteria

- [ ] `boxplot_with_points` renders with `renderer_name="bokeh"`: one box layer
      set and one point layer per figure, and the point glyphs sit on top.
- [ ] Box bodies are `Rect` glyphs; whiskers, caps, and medians are `Segment`;
      fliers and means are `Scatter`; `show_n` adds one `Text` label per box.
- [ ] Quartiles and whiskers match `np.percentile`/1.5-IQR rules for a known
      sample; values beyond the whiskers appear only as fliers.
- [ ] `min_box_n` and `smush` drop the same groups as the matplotlib path;
      `sort_mode` variants order boxes identically via `resolve_group_order`.
- [ ] `is_horizontal=True` leaves the layout unchanged, matching the current
      matplotlib handler (orientation support is out of scope).
- [ ] A bound `color` column produces dodged boxes with the same
      positions/widths as `dodge_positions` (`85%` of the series slot) and one
      series per first-occurrence colour value.
- [ ] Per-box `alpha` and `width` channels apply to the body and edge; a
      constant channel applies to every box.
- [ ] `violin` renders one closed `Patch` per group with the KDE half-width on
      the dodge slot (`widths / 2`), plus the median line; `show_medians`
      controls the median; `sort_mode`/`smush` match the box behavior.
- [ ] `boxplot_with_points` with `renderer_name="bokeh"` and `savedir` writes an
      HTML file.
- [ ] Matplotlib box/violin tests, `tests/test_position.py`, and the shared
      helper tests are green with no output change.
- [ ] `PYTHONPATH=src pytest` is green with no new skips.
