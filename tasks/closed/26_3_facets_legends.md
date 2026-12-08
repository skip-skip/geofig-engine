# Bokeh facets and native legends

**Status**: complete
**Phase**: 26
**Version target**: v0.9.0
**Dependencies**: `26_2_cartesian_geoms.md`

## Description

Add facet layout and native legends to `BokehRenderer`.

Facets: `FacetWrap` / `FacetGrid` become a `bokeh.models.GridPlot` of
`Figure` panels, one per facet group, using the same panel split and ordering
as the matplotlib renderer. The split logic currently lives in
`renderers/matplotlib/renderer.py::_facet_panels`; extract it into
`core/facet.py` as `facet_panels(facet, data)` and have both renderers use it so
the backends cannot drift.

Legends: categorical `color` / `marker` / `style` channels produce native
Bokeh legends. Because 26_2 already splits a categorical layer into one glyph
renderer per value, each renderer becomes one legend item; a `Legend` per
column, titled with the column name, groups the items in first-occurrence order.
`Legend.click_policy` defaults to `"mute"`, configurable through
`settings["bokeh"]["legend_click"]` to `"hide"` or `"none"`.

Design decisions:

- Panel split: `facet_panels` keeps the matplotlib behavior exactly —
  `FacetNull`/no matching column → one panel; empty data → one empty panel;
  otherwise `groupby(list(facet.by), sort=True)` in sorted key order.
- `FacetWrap`: `ncol` from `facet.params` or `min(n, 3)`, `nrow` from
  `facet.params` or `ceil(n / ncol)`; empty grid cells are `None` in the
  `GridPlot` grid.
- `FacetGrid`: rows/cols are the sorted unique values of the row/col keys; the
  panel is placed at its `(row, col)` cell and missing cells stay empty.
- Panel titles use the matplotlib string `", ".join(f"{k}={v}")` and the
  `facet_title` font size.
- Range sharing follows `facet.scales`, using the same axis mapping as
  matplotlib: `fixed` shares both, `free_y` shares x, `free_x` shares y, `free`
  shares neither. Shared panels receive the same `Range1d` / `FactorRange`
  object; explicit `xlim`/`ylim` still apply.
- `GridPlot` is returned as the figure model for faceted specs (the
  `render_template` return type stays `list[Any]`). `merge_tools` is `True` so
  one toolbar drives the grid; `settings["bokeh"]["sizing_mode"]` passes
  through.
- Legends are only built for channels selected by
  `resolve_legend_channels(spec.settings.get("legend"))` (default: `color`,
  `marker`, `style`). Rendering still splits by category when the channel is not
  selected; it just contributes no legend items.
- Legend labels are the first-occurrence category values (`str(value)`). A
  column with a `marker` channel uses the marker glyph item, `style` uses the
  dash item, and `color` uses the fill colour item.
- Continuous `alpha` / `width` scale blocks remain matplotlib-only in v1 and
  are documented as a Bokeh limitation in 26_5.
- `BokehRenderer.render_legend` stays `None`: the legend is native in each
  figure, so `savedir` writes no separate legend artifact.

Scope/non-goals: no Panel/Bokeh widget interactions beyond hover and legend
click; no linked-axis children (`spec.children` still raises); no legend figure
image; no matplotlib legend change.

## Files to modify

- `src/geofig_engine/core/facet.py` — add module-level
  `facet_panels(facet, data) -> list[tuple[pd.DataFrame, dict[str, Any]]]`
  with the current `_facet_panels` semantics; no `Facet` class changes.
- `src/geofig_engine/renderers/matplotlib/renderer.py` — delete
  `_facet_panels` and delegate to `core.facet.facet_panels`; behavior
  unchanged.
- `src/geofig_engine/renderers/bokeh/renderer.py` — facet branch: build panels,
  layout, shared/per-panel ranges, panel titles, `GridPlot` assembly; legend
  wiring after glyph dispatch.
- `src/geofig_engine/renderers/bokeh/legend.py` *(new)* — build `Legend` models
  from the spec's categorical groups (reusing `core.legend` helpers), apply
  selection/ordering and the click policy; map legend glyph details through
  `renderers/bokeh/util.py`.
- `src/geofig_engine/renderers/bokeh/handlers.py` — give split glyph renderers a
  stable `name` and return the per-column group mapping the legend builder
  consumes.
- `tests/test_facet.py` — `facet_panels` unit tests (null, wrap, grid, empty,
  missing-column fallback).
- `tests/test_renderer_bokeh.py` — facet layout/panel counts/titles/shared
  ranges and legend items/ordering/click policy.
- `tests/test_renderers.py` — matplotlib facet behavior unchanged after the
  extraction.
- `tests/test_engine_new_api.py` — faceted `renderer_name="bokeh"` smoke test
  returning a `GridPlot`.

## Changes

- Move the body of `_facet_panels` into `core/facet.py::facet_panels`; import
  it in the matplotlib renderer and replace the private call sites. Keep the
  empty-frame fallback and the "no matching column" fallback.
- In the Bokeh renderer, after per-panel glyph dispatch:
  - `FacetWrap`: `gridplot([[panel, ...], ...], merge_tools=True, ...)`.
  - `FacetGrid`: same grid with row/col placement.
  - Assign shared ranges by object identity for the axes `scales` shares;
    create fresh ranges for the axes it does not.
  - Set each figure's title to `", ".join(f"{k}={v}" ...)` with the facet
    title font size.
- Legend builder:
  - read the selection with `resolve_legend_channels`;
  - group split renderers by channel column, preserving first-occurrence order;
  - create one `Legend(items=[(label, [renderer]) ...], title=column,
    click_policy=...)`;
  - `settings["bokeh"]["legend_click"]` accepts `"mute"`, `"hide"`, `"none"`;
    anything else raises `ValueError` naming the accepted values;
  - place legends at the location used by the matplotlib path (right side,
    outside the plot).
- Do not change `FigureSpec`, `LayerSpec`, or the legend data model.

## Acceptance criteria

- [ ] `facet_panels` returns `[(data, {})]` for `FacetNull`, for a facet whose
      `by` columns are absent, and for empty data; it returns one panel per
      sorted group for `FacetWrap` and `FacetGrid`, with the same order as
      before the extraction.
- [ ] `FacetWrap(by="group")` renders a `GridPlot` whose grid dimensions follow
      `ncol`/`nrow` (defaults `min(n, 3)` and `ceil(n / ncol)`), with one panel
      per group and empty cells filled with `None`.
- [ ] `FacetGrid(row=..., col=...)` places panels at the sorted row/col cells
      and leaves missing cells empty.
- [ ] Each panel title is `", ".join(f"{k}={v}")` over the facet context.
- [ ] `scales="fixed"` shares the same `Range1d`/`FactorRange` objects across
      panels; `free_x` shares y only; `free_y` shares x only; `free` shares
      neither.
- [ ] A categorical `color` layer produces one native `Legend` titled with the
      column, with items in first-occurrence order and one glyph renderer per
      value.
- [ ] `Legend.click_policy` defaults to `"mute"` and honours
      `settings["bokeh"]["legend_click"]` = `"hide"` / `"none"`; an invalid
      value raises `ValueError`.
- [ ] `settings["legend"]` selection controls which columns get a native
      legend (`False` → none); rendering still splits the categorical layer.
- [ ] No separate legend artifact is produced for Bokeh (`render_legend`
      returns `None` and `savedir` writes only the HTML figure files).
- [ ] Matplotlib facet and legend tests remain green and unchanged.
- [ ] `PYTHONPATH=src pytest` is green with no new skips.
