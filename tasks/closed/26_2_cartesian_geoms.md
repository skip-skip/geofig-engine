# Bokeh cartesian geom handlers and channel parity

**Status**: complete
**Phase**: 26
**Version target**: v0.9.0
**Dependencies**: `26_1_bokeh_foundation.md`

## Description

Implement the cartesian drawing path of `BokehRenderer`: one
`ColumnDataSource` per rendered layer/group, glyph handlers for the supported
`Geom` classes, `AxisFormat`-driven axis mapping, and native hover tooltips.
Colour normalisation moves to a renderer-free resolver in `core/channels.py` so
matplotlib and Bokeh map the same categories to the same colours; matplotlib
output must not change.

Supported coords: `CoordCartesian`, `CoordFlipped`, `CoordFixed` (ratio 1.0
only). Supported geoms: `point`, `line`, `step_line`, `bar`, `area`, `ribbon`,
`polygon`, `text`, `errorbar`, `abline`, `hspan`, `vspan`, `rect`,
`function_line`. `box` / `violin` are 26_4.

Design decisions:

- **One source per layer/group.** A layer whose `color`, `marker`, or `style`
  channel is bound to a column splits into one `GlyphRenderer` per unique value
  (first-occurrence order) so each group can carry its own source and legend
  item. Otherwise a layer emits a single glyph renderer.
- **Projected values only.** `LayerSpec.visual_mapping` already holds resolved,
  coord-transformed series; handlers copy the arrays into the source and never
  re-resolve data columns. `x` / `y` stay under those names; other source
  columns are sanitised (`[^0-9A-Za-z_]` → `_`) with the original label kept in
  the tooltip.
- **Categorical `x`.** A non-numeric positional series becomes a
  `FactorRange` of first-occurrence labels and the glyph coordinates are the
  factor strings, so Bokeh renders and labels the axis natively.
- **Cursor/line widths.** matplotlib widths are points, Bokeh widths are
  screen units: multiply by `96/72` (`PT_TO_PX`). matplotlib marker `s` is an
  area in points²; Bokeh `size` is a screen diameter in pixels:
  `size_px = 2 * sqrt(s / pi) * PT_TO_PX`. Both formulas live in one helper and
  are documented in 26_5.
- **Size/alpha ramps.** `alpha`, `width`, `size`, `marker`, and `style` go
  through the existing core resolvers (`resolve_alpha_values`,
  `resolve_width_values`, `resolve_marker_values`, `resolve_style_values`, and
  25_2's `resolve_size_values`), so Phase 25 ramp behavior applies to Bokeh too.
- **Varying lines.** When `alpha`, `width`, or `style` resolve to per-row
  arrays, the line handler emits `Segment` glyphs carrying the per-segment
  width/dash/alpha instead of a single `Line`.
- **Marker/style tables.** `BOKEH_MARKERS` maps every `MARKER_STYLES` entry to
  a distinct Bokeh marker name (Bokeh 3.4 has no left/right triangle, pentagon,
  or octagon marker, so those degrade to the nearest triangle-family/polygon
  marker) and `BOKEH_LINESTYLES` maps `LINESTYLES` to
  `solid`/`dashed`/`dashdot`/`dotted`; a test asserts every mapped name is in
  Bokeh's `MarkerType` and that the mapping stays one-to-one.
- **Axes.** Title/labels, `xlim`/`ylim` (with `CoordFlipped` swapping labels
  and limits), log/datetime axis types, categorical `FactorRange`, grid
  visibility, and font sizes come from `AxisFormat`. `CoordFixed(ratio=1.0)`
  sets `match_aspect=True`; any other ratio raises `NotImplementedError`.
  Tick steps, `tick_labels`, `abs_ticks`, arrow/policy styling, and secondary
  scales stay matplotlib-only (documented in 26_5).
- **Hover.** On by default: one `HoverTool` per figure whose tooltips list the
  bound channels (`color`, `marker`, `size`, `alpha`, `width`, `style`,
  `label`) present on the layer. `settings={"bokeh": {"hover": False}}`
  disables it; `settings["bokeh"]["hover"]` may also be a list of tooltip
  field names.
- **Backend settings.** `settings["bokeh"]` namespace: `width`, `height`,
  `tools`, `hover`, `sizing_mode`. Figure pixel size defaults to
  `settings["figsize"]` (default `(10, 6)` inches) × 96 dpi, and explicit
  `width`/`height` win.
- **Unsupported surface.** Polar/ternary/geo coords, `spec.children` /
  link transforms, and geoms outside the supported set raise
  `NotImplementedError` naming the feature; `supports(spec)` returns the same
  truth without raising.

Scope/non-goals: no facets (26_3), no legends (26_3), no box/violin (26_4), no
new `Geom` fields, no spec/serializer changes, no image-comparison tests.

## Files to modify

- `src/geofig_engine/core/channels.py` — add
  `resolve_color_values(color_data, palette, *, is_color_like,
  extended_sampler=None)` implementing today's matplotlib rules (scalar
  pass-through for valid colours, preserved valid-colour arrays, categorical
  mapping in first-occurrence order, extended sampling when the category count
  exceeds the palette); export it in `__all__`.
- `src/geofig_engine/renderers/matplotlib/util.py` — make
  `resolve_color_series` delegate to `resolve_color_values` with
  `DEFAULT_PALETTE`, `matplotlib.colors.is_color_like`, and a `gist_rainbow`
  sampler that reproduces the current `i / remaining` sampling exactly; keep the
  public one-argument signature.
- `src/geofig_engine/renderers/bokeh/util.py` *(new)* — `PT_TO_PX`,
  `to_screen_size`, `to_screen_width`, `BOKEH_MARKERS`, `BOKEH_LINESTYLES`,
  `bokeh_is_color_like`, `bokeh_extended_sampler`, the source/field sanitiser,
  and the hover-tool builder.
- `src/geofig_engine/renderers/bokeh/handlers.py` *(new)* — one handler per
  supported geom; handler signature mirrors matplotlib (`figure`, `LayerSpec`,
  `order`, `coord`) and returns the glyph renderers it added.
- `src/geofig_engine/renderers/bokeh/renderer.py` — implement `render`:
  validate coord/children/geom, build the figure (size, tools, hover, axis
  types), dispatch through `_GEOM_HANDLERS`, and apply `AxisFormat`
  labels/limits/grid/fonts; keep `supports` in sync with the handler table.
- `tests/test_channels.py` — unit tests for `resolve_color_values`:
  scalar/array pass-through, categorical palette mapping, extended sampling,
  and `None`.
- `tests/test_renderers.py` — matplotlib parity for the shared resolver (a
  categorical colour layer keeps its exact hex output) and Bokeh-only cases
  skipped when Bokeh is absent.
- `tests/test_renderer_bokeh.py` — glyph-level assertions per geom, source
  contents, categorical/split sources, axis types/limits, hover default and
  opt-out, size/width conversion, and `NotImplementedError`/`supports` for the
  unsupported surface.
- `tests/test_engine_new_api.py` — `render_template(..., renderer_name="bokeh")`
  smoke test (bivariate + savedir) with `pytest.importorskip("bokeh")`.

## Changes

- `resolve_color_values` keeps the current branching but takes the palette,
  predicate, and extended sampler as parameters. `renderers/matplotlib/util.py`
  passes `DEFAULT_PALETTE` (identical to `plt.get_cmap("tab10").colors` as hex)
  and `_gist_rainbow(n) = [to_hex(plt.get_cmap("gist_rainbow")(i / n)) for i in
  range(n)]`. `renderers/bokeh/util.py` passes a hex/name predicate and an HSV
  sampler; colours agree for the first ten categories, while extended palettes
  are backend-specific.
- `BOKEH_MARKERS` (all names must be in `bokeh.core.enums.MarkerType`):

  | mpl | Bokeh | mpl | Bokeh |
  | --- | --- | --- | --- |
  | `o` | `circle` | `P` | `plus` |
  | `s` | `square` | `*` | `asterisk` |
  | `D` | `diamond` | `X` | `x` |
  | `^` | `triangle` | `p` | `hex` |
  | `v` | `inverted_triangle` | `h` | `hex_dot` |
  | `<` | `triangle_pin` | `H` | `square_pin` |
  | `>` | `triangle_dot` | `d` | `diamond_dot` |
  |  |  | `8` | `circle_dot` |
- Handlers per geom, matching the matplotlib semantics:
  - `point` → `figure.scatter` with resolved marker/size/color/alpha and
    per-group sources; no edge stroke unless the geom sets one.
  - `line` → `figure.line` with `line_dash`, `line_width` (px), `line_alpha`,
    grouped by categorical colour; varying width/style/alpha → `figure.segment`
    with per-segment properties.
  - `step_line` → `figure.step` with `GeomStepLine.where` mapped onto Bokeh's
    `mode` (a coordinate parity test pins the mapping; `mid` is composed from
    step runs if Bokeh has no native equivalent).
  - `bar` → `figure.vbar` (`position="identity"`), stacked `top`/`bottom` from
    the same cumulative rule as `_stack_values` (`position="stack"`), and
    normalised to 1 (`position="fill"`); `width` from the channel (default
    0.8), per-bar colour/alpha.
  - `area` → `figure.patch` (closed to the baseline) or `figure.varea` where
    the baseline is constant, matching `render_area`.
  - `ribbon` → `figure.varea(x=..., y1=ymin, y2=ymax)` with the layer
    colour/alpha (Bokeh 3.4 has no band glyph method).
  - `polygon` → `figure.patch` with `edgecolor`/`edgealpha`/`edgewidth`/
    `edgestyle` from the geom; NaN-separated multiparts split into one patch per
    part.
  - `text` → `figure.text` with `text_font_size=f"{size}pt"`, the layer's
    `angle` converted from degrees (matplotlib `rotation`) to radians, and
    `bbox` mapped to `background_fill_*`/`border_line_*` when it is a dict;
    unsupported bbox keys are ignored.
  - `errorbar` → `figure.segment` for the bar plus cap segments.
  - `abline` → `figure.line` from `slope`/`intercept` or `x1`/`y1` over the
    current x range; `function_line` → `figure.line` sampled from the
    registered function.
  - `hspan`/`vspan` → `figure.hspan`/`figure.vspan`; `rect` → `figure.rect`.
- `BokehRenderer.render` raises `NotImplementedError` for `spec.children`,
  non-cartesian coords, `CoordFixed(ratio != 1.0)`, and unknown geom names,
  naming the feature in the message.
- Do not change matplotlib handlers, resolvers' numeric behavior, or the
  `FigureSpec` contract.

## Acceptance criteria

- [ ] `resolve_color_values` maps a categorical column to the same hex colours
      as the current matplotlib path for the first ten categories (including
      `#1f77b4` first) and samples additional colours for larger sets; valid
      colour arrays pass through unchanged; `None` returns `None`.
- [ ] Matplotlib categorical colour output is byte-identical to the pre-change
      behavior (existing renderer/legend tests unchanged and green).
- [ ] `point` renders a Bokeh `Scatter` glyph with the resolved marker name,
      size converted by `2 * sqrt(s / pi) * (96/72)`, fill colour/alpha from the
      channels; a categorical colour column produces one `GlyphRenderer` and
      one `ColumnDataSource` per group with the correct row counts; every
      `BOKEH_MARKERS` value is in `MarkerType` and the 15-entry mapping is
      one-to-one.
- [ ] `line` renders `Line` with mapped `line_dash`/`line_width`/`line_alpha`;
      per-row width/alpha/style renders `Segment` glyphs with per-segment
      properties instead of a single line.
- [ ] `step_line`, `area`, `ribbon`, `polygon`, `text`, `errorbar`, `abline`,
      `function_line`, `hspan`, `vspan`, and `rect` each render their expected
      Bokeh glyph class with the channel values from the layer.
- [ ] `bar` renders `VBar`; `position="stack"` produces cumulative
      `top`/`bottom` per x, `position="fill"` normalises each x group to 1, and
      the `width` channel and per-bar colour/alpha are applied.
- [ ] A categorical `x` axis uses a `FactorRange` with first-occurrence
      factors and the glyph coordinates are those factors; a log scale sets the
      axis type to `"log"`, a datetime axis to `"datetime"`.
- [ ] Axis title/xlabel/ylabel, `xlim`/`ylim`, grid visibility, and font sizes
      come from `AxisFormat`; `CoordFlipped` swaps labels and limits;
      `CoordFixed(ratio=1.0)` sets `match_aspect=True`.
- [ ] A `HoverTool` is present by default with tooltips for the bound channels
      and is absent when `settings={"bokeh": {"hover": False}}`;
      `settings["bokeh"]["width"]`/`height` override the `figsize`-derived
      pixel size.
- [ ] `figsize=(10, 6)` yields a `960 × 576` px figure; `pt` widths convert with
      `96/72`.
- [ ] Polar, ternary, geo, linked children, and excluded geoms raise
      `NotImplementedError` naming the feature and `supports()` returns `False`
      for them, `True` for a supported cartesian spec.
- [ ] `render_template(frame, "bivariate", renderer_name="bokeh")` returns a
      Bokeh `Figure`; the same call with `savedir` writes an HTML file.
- [ ] `PYTHONPATH=src pytest` is green with no new skips.
