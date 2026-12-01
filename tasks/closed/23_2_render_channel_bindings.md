# Render column-bound alpha, width, and style channels

**Status**: complete
**Phase**: 23
**Version target**: v0.8.1
**Dependencies**: `23_1_legend_channels.md`

## Description

Declarative templates advertise `alpha` (number), `width` (number), and `style`
(category) as `column_or_value` mapping bindings, but the matplotlib handlers
only accept scalars for most geoms. Binding a column therefore crashes inside
pandas/matplotlib instead of plotting or raising a clear error.

Reproduced on the current tree (chart rendering only, no legend involved):

| Binding | Geom | Current result |
| --- | --- | --- |
| `alpha` column | `point` / `site_point` | `TypeError: cannot convert the series to <class 'float'>` |
| `alpha` column | `bar` | same `TypeError` |
| `alpha` column | `box` (no colour grouping) | silently ignored |
| `alpha` column | `box` (with colour) | `TypeError` |
| `alpha` column | `violin` | `TypeError` |
| `alpha` column | `area` / `ribbon` | `TypeError` |
| `alpha` column | `line` / `step_line` | `TypeError` |
| `alpha` column | `errorbar`, `polygon`, spans, `rect`, boundary, `abline`, `function_line` | `TypeError` |
| `width` column | `bar` | works (per-bar array) |
| `width` column | `line` / `step_line` | `TypeError` |
| `width` column | `box` (template declares it) | silently ignored; `geom.box_width` always wins |
| `width` column | `errorbar` | `ValueError: truth value of a Series is ambiguous` |
| `style` column | `line` / `step_line` / `abline` / `function_line` | `ValueError: truth value of a Series is ambiguous` |
| `style` column | `box` (template declares it) | renderer ignores it |
| `style` constant | `line` | `KeyError '--'` |

Template/geom contract mismatches behind these failures:

- `timeseries` declares `style`, `width`, and `alpha` on its line layer, yet
  `render_line` handles constants only (and even then `style` fails).
- `boxplot_with_points` declares `style` and `width` on the box layer, but
  `GeomBox.optional_channels` is only `("color", "alpha")` and `render_box`
  ignores both.

Matplotlib 3.8.4 capabilities verified: scatter accepts an alpha array, bar
accepts per-patch `set_alpha` and a width array, box accepts `widths=` arrays
and per-box linestyles, violin accepts per-body alpha, `fill_between` accepts an
alpha array, and `LineCollection` supports per-segment linewidths, linestyles,
alphas, and colours. `plot()` rejects array linewidths and colours, so varying
line channels need `LineCollection`.

The visual-channel resolvers from `23_1_legend_channels.md`
(`resolve_alpha_values`, `resolve_width_values`, `resolve_style_values`) are the
single source of validation for this ticket: plot and legend must agree.

Out of scope: `boxplot_with_points` cannot jitter a categorical `x`
(`handlers.py` adds floats to the x series). That is a separate pre-existing
limitation pinned by `tests/test_pipeline_templates.py` and is left untouched.

## Files to modify

- `src/geofig_engine/renderers/matplotlib/handlers.py` - per-element channel
  support matrix below, plus precise errors where a geom can only draw one
  artist.
- `src/geofig_engine/renderers/matplotlib/util.py` - shared per-segment helper
  for varying line channels (split by colour, then build `LineCollection`
  segments) if it does not fit cleanly in `handlers.py`.
- `src/geofig_engine/core/geom.py` - `GeomBox.optional_channels` gains `style`
  and `width`, matching what `boxplot_with_points` already declares.
- `tests/test_renderers.py` - per-geom binding matrix, including constant paths
  staying on `Line2D` and single-artist errors.
- `tests/test_pipeline_templates.py` - `render_template` coverage for `alpha`
  (`bivariate`, `histogram`, `boxplot_with_points`), `style` / `width`
  (`timeseries`, `boxplot_with_points`), and `piper` alpha.
- `docs/api/renderers.md`, `docs/api/core.md`, `docs/api/templates.md` -
  per-geom channel-binding matrix, `GeomBox` channel contract, template notes.
- `CHANGELOG.md`, `INSTALL.md`, `ROADMAP.md` - fixed/added entries and the new
  test baseline.

## Changes

Binding matrix (column-bound values):

| Geom | `alpha` | `width` | `style` |
| --- | --- | --- | --- |
| `point` / `site_point` | per-point scatter array | not a channel | not a channel |
| `bar` | per-patch `set_alpha` (incl. stack/fill) | per-bar array (already supported) | not a channel |
| `box` | per-box patch alpha | per-box `widths=` array, replacing `geom.box_width` for that box with the existing dodge scaling | per-box box/median/whisker/cap linestyles |
| `violin` | per-body alpha | not a channel | not a channel |
| `area` / `ribbon` | `fill_between(alpha=array)` | not a channel | not a channel |
| `line` / `step_line` | per-segment via `LineCollection` | per-segment via `LineCollection` | per-segment linestyle via `LineCollection` |
| `text` | per-text (already) | not a channel | not a channel |
| `polygon`, boundary, spans, `rect`, `errorbar`, `abline`, `function_line`, `density`-style single artists | constant only | constant only | constant only |

- **Line family:** keep the existing `Line2D` path when `alpha` / `width` /
  `style` are constant so current output and `ax.lines` counts are unchanged.
  When any of them varies, split by colour as today and draw each colour group
  as a `LineCollection` with per-segment `linewidths`, `linestyles`, and
  `alpha`. `step_line` expands step vertices first; polar coordinates transform
  the vertices before segment construction. A segment between points *i* and
  *i+1* uses point *i*'s channel value; segments touching NaN are skipped.
- **Box:** a per-box channel value comes from the first non-NA row of that box's
  subset. `width` overrides `geom.box_width` for that box only; `style` applies
  to the box, median, whisker, and cap artists; `alpha` applies to the patch.
- **Bar:** alpha applies per patch after creation. Do not pass an alpha list to
  `ax.bar`.
- **Single-artist geoms:** when a bound channel varies per row, raise a precise
  `ValueError`, e.g. `"'alpha' cannot vary per row for GeomPolygon; supply a
  constant (e.g. 0.5) or use a geom that supports per-element alpha"`. Never
  let `float(Series)`, ambiguous truth values, or raw category labels escape.
- **No global channel/geom validation:** layers in one template may share a
  mapping across geoms that support different channels (e.g.
  `boxplot_with_points` binds `width` for the box layer and the point layer
  simply ignores it). Handlers only validate the channels they consume.
- **Constant values:** `style` constants are validated against
  `core.channels.LINESTYLES` (plus matplotlib's `"none"` / `" "` forms);
  `alpha` constants reject non-numeric / out-of-range values; `width` constants
  reject negatives. Invalid constants raise the same clear `ValueError`s.
- Legend interaction: once `GeomBox` declares `style`, the `23_1` extractor
  starts emitting a box `style` group, matching the drawn linestyles.

## Acceptance criteria

- [ ] `bivariate`, `isotope`, `npr_nnp`, `anp_agp`, and `nagph_nag` render with
      an `alpha` column and with an `alpha` constant.
- [ ] `timeseries` renders with `style`, `width`, and `alpha` columns; each
      series is drawn with per-segment width/alpha/linestyle matching
      `resolve_width_values` / `resolve_alpha_values` /
      `resolve_style_values`, and a constant-channel layer still produces
      `Line2D` objects with unchanged output.
- [ ] `boxplot_with_points` renders with `style`, `width`, and `alpha` columns;
      box width honours the per-box `width` channel, linestyles honour
      `style`, and the jittered points keep their own per-point alpha.
- [ ] `histogram` and `bar` render with an `alpha` column; bar width still
      works.
- [ ] `violin`, `area`, and `ribbon` render with an `alpha` column.
- [ ] `GeomBox.optional_channels` includes `style` and `width`, and
      `describe_templates()` output and schema are unchanged for seeded keys.
- [ ] Single-artist geoms (`polygon`, boundary, spans, `rect`, `errorbar`,
      `abline`, `function_line`) raise the precise `ValueError` for varying
      channels and keep working with constants; no `float(Series)` /
      ambiguous-truth / raw-linestyle exceptions remain reachable.
- [ ] Constant `style` values (e.g. `"--"`) work for `line` / `step_line`
      instead of raising `KeyError`.
- [ ] No global "channel unsupported by geom" rejection is introduced;
      `boxplot_with_points` still binds one shared mapping across its box and
      point layers.
- [ ] `boxplot_with_points` categorical-`x` jitter limitation is unchanged and
      still documented by its existing test.
- [ ] No upstream `geodata` / `geochemmodel` imports, no new dependencies, and
      no renderer import in `core.channels` / `core.legend`.
- [ ] `PYTHONPATH=src pytest` stays green with no new skips; `INSTALL.md`
      baseline is updated.
