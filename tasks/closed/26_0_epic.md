# Phase 26: Interactive Bokeh renderer backend

**Status**: complete
**Phase**: 26
**Version target**: v0.9.0 (MINOR — new renderer backend, additive; no removals)
**Dependencies**: `25_2_categorical_alpha_size_ramps.md`,
`25_3_pie_radius_geometry.md`

## Description

`geofig_engine` has one production renderer, `MatplotlibRenderer`, which
returns static Matplotlib figures. The next interoperability step is a
browser-rendered backend so callers can embed figures in a Panel/Bokeh
application and get native pan/zoom, hover tooltips, and clickable legends.

This phase adds a second backend, `BokehRenderer`, that consumes the same
resolved `FigureSpec` / `LayerSpec` contract and returns Bokeh models. The
boundary is deliberately narrow: the engine ships the renderer and HTML
persistence, not a dashboard, app toolkit, or widget layer. Panel is a
downstream consumer of the returned models and is never imported by this
package.

The first release covers the cartesian core plus facets, because that is where
the shared channel resolvers, coord transforms, and legend model already exist.
Polar, ternary, geo, and linked children compose through coordinate systems and
child frames that Bokeh has no native equivalent for; they stay on matplotlib
until a follow-up phase projects those coordinates in Python.

## Decisions locked (with the requester)

- **Renderer only.** `BokehRenderer.render(spec)` returns Bokeh models
  (`Figure`, or `GridPlot` for facets). No Panel app, no widgets, no dashboard
  assembly, no server.
- **Cartesian core + facets first.** Polar/pie/radar, ternary/piper/stiff,
  geo/site-map, linked children, contour/image-inset/particle overlays, and
  Panel interaction beyond hover/legend are follow-up work.
- **Interactivity = hover + native legend.** Every figure gets a `HoverTool`
  for the bound channels by default (opt out with
  `settings={"bokeh": {"hover": False}}`); categorical layers get native
  legends with click-to-mute (configurable to `hide`/`none`).
- **Input is `FigureSpec`.** No parallel Bokeh spec path and no serializer
  change: the renderer mirrors the matplotlib renderer's use of already-resolved
  `LayerSpec.visual_mapping` values.
- **Dispatch by name.** `render_template(..., renderer_name="bokeh")` returns
  `list[Any]` of Bokeh models through a lazy renderer registry; `matplotlib`
  keeps working exactly as today.
- **Separate optional extras.** `[bokeh]` and `[panel]` extras keep the core
  install matplotlib-only. The engine never imports Panel.
- **HTML persistence.** `savedir` writes `NNN[_context].html` through Bokeh's
  `file_html` with CDN resources; there is no PNG/Selenium requirement and no
  separate `legend.*` artifact (the legend is native in the figure).
- **Shared channel resolution.** Colour normalisation moves to a renderer-free
  `core.channels` resolver so both backends produce identical categorical
  colours; marker/style/size/width conversion tables live in the Bokeh package.

## Files to modify

- All WPs listed below.
- `ROADMAP.md`, `CHANGELOG.md`, `INSTALL.md` — Phase 26 entry, v0.9.0 change
  note, `[bokeh]` / `[panel]` extras, and the updated passing-test baseline
  (26_5).

## Acceptance criteria

- [x] `render_template(data, template=..., renderer_name="bokeh")` renders
      cartesian specs to Bokeh models (`Figure`, `GridPlot` for facets) and
      returns them in the same deterministic order as the matplotlib path.
- [x] A core install never imports `bokeh`: importing `geofig_engine` and
      `geofig_engine.renderers` succeeds without Bokeh installed, and
      `renderer_name="bokeh"` raises an error naming the `[bokeh]` extra.
- [x] The matplotlib path is unchanged: existing figure/legend output, PNG
      `savedir` naming, and the full suite stay green.
- [x] `savedir` with the Bokeh renderer writes one HTML file per spec using the
      legacy `NNN[_context]` naming and no separate legend file.
- [x] Cartesian geoms, cartesian coords, and facets behave per the WP tickets;
      polar, ternary, geo, linked-child, and excluded geoms raise
      `NotImplementedError` naming the unsupported feature, and `supports()`
      agrees.
- [x] Hover tooltips are on by default and configurable; categorical legends
      are native and default to click-to-mute.
- [x] `docs/api/renderers.md`, `docs/api/engine.md`, `INSTALL.md`,
      `ARCHITECTURE.md`, `ROADMAP.md`, and `CHANGELOG.md` document the backend,
      extras, settings, supported surface, and v0.9.0 release.
- [x] No upstream `geodata` / `geochemmodel` imports and no Panel import.
- [x] `PYTHONPATH=src pytest` is green with no new skips beyond the existing
      optional-dependency gates.

## Work packages

1. `26_1_bokeh_foundation.md` — Bokeh package, lazy renderer registry,
   `render_template` dispatch, save/legend hooks, extras, HTML persistence.
2. `26_2_cartesian_geoms.md` — cartesian glyph handlers, data sources, shared
   colour resolution, axis/settings mapping, hover, unsupported-feature errors.
3. `26_3_facets_legends.md` — `GridPlot` facets with shared/free ranges, native
   legends, click policy, legend-channel selection parity.
4. `26_4_box_violin.md` — box and violin glyph composition and
   `boxplot_with_points`.
5. `26_5_docs_release.md` — documentation, changelog, roadmap/architecture/
   install updates, and the v0.9.0 release.

## Non-goals (phase-level)

- No Panel import, dashboard assembly, widgets, or Bokeh server.
- No new template keys and no change to the `FigureSpec` / `LayerSpec` contract.
- No polar, ternary, geo, linked-child, contour, image-inset, or particle
  overlay support.
- No PNG/PDF export from Bokeh and no Selenium/WebDriver dependency.
- No renderer-neutral rewrite of the matplotlib drawing code; only the shared
  helpers named in 26_2, 26_3, and 26_4 move to `core`.

## Review outcome (epic review)

All five work packages are closed (`26_1_bokeh_foundation`,
`26_2_cartesian_geoms`, `26_3_facets_legends`, `26_4_box_violin`,
`26_5_docs_release`; commits `2ac4760`, `86138c6`, `eb3e780`, `c02d1a4`,
`46820dd`). Every phase-level acceptance criterion was walked against the
repository state at `46820dd`:

- **Dispatch and return order** — `render_template(..., renderer_name="bokeh")`
  resolves through the lazy registry (`available_renderers()` →
  `["matplotlib", "bokeh"]`), renders the same spec list the matplotlib path
  builds, and returns `bokeh.plotting.figure.Figure` (or a
  `bokeh.layouts.GridPlot` for facet specs) in iterator order
  (`tests/test_engine_new_api.py::test_render_template_dispatches_bokeh_renderer`,
  `...::test_render_template_faceted_bokeh_returns_gridplot`).
- **Core install stays matplotlib-only** — importing `geofig_engine` and
  `geofig_engine.renderers` loads no Bokeh (verified in-process and by the
  subprocess test `test_package_imports_without_bokeh`); with Bokeh blocked,
  `get_renderer("bokeh")` raises `ImportError` naming
  `pip install geofig-engine[bokeh]` (`test_bokeh_import_failure_hints_extra`).
- **Matplotlib path unchanged** — full suite green; existing
  figure/legend/PNG-`savedir` tests untouched; the only `pyproject.toml`
  changes since v0.8.4 are the additive `bokeh` / `panel` extras plus
  `bokeh>=3.4` in `dev` / `full`, so the required dependency set is unchanged.
- **HTML persistence** — `BokehRenderer.default_suffix == "html"`; `savedir`
  writes `001.html` with the legacy `NNN[_context]` naming and no `legend.*`
  artifact (`tests/test_engine_new_api.py::
  test_render_template_saves_with_renderer_suffix_and_skips_missing_legend`,
  `...::test_render_template_with_real_bokeh_renderer_and_savedir`).
- **Supported surface and errors** — cartesian coords, the 26_2 geom table,
  box/violin, and facet wrap/grid are covered in `tests/test_renderer_bokeh.py`;
  polar/ternary/geo, linked children, and excluded geoms raise
  `NotImplementedError` naming the feature, and `supports()` agrees
  (`test_unsupported_coords_raise_and_report_unsupported`,
  `test_excluded_geom_raises_naming_geom`,
  `test_linked_children_raise_naming_children`).
- **Hover and legend defaults** — hover is on by default with bound-channel
  tooltips (opt out with `settings={"bokeh": {"hover": False}}`); native legends
  default to click-to-mute with `hide` / `none` configurable and invalid
  policies raising `ValueError`.
- **Documentation** — `docs/api/renderers.md`, `docs/api/engine.md`,
  `docs/api/core.md`, `README.md`, `INSTALL.md`, `ARCHITECTURE.md`,
  `ROADMAP.md`, and `CHANGELOG.md` document the backend, extras, settings,
  supported surface, conversions, limitations, and the v0.9.0 baseline (26_5,
  `46820dd`).
- **Contracts** — no `geodata` / `geochemmodel` imports and no `panel` import in
  `src/`; the Bokeh code paths are import-gated so a core install never needs
  them.
- **Suite** — `PYTHONPATH=src pytest` → **2205 passed / 8 skipped / 6 warnings**
  (88s). The 8 skips are the pre-existing `[geo]` / `geomodeler` gates, not
  warning-policy skips.

**Release step (not part of this review commit):** per `ARCHITECTURE.md`
`## Versioning`, bump `pyproject.toml` / `constraints.txt` to `0.9.0`, finalize
the `CHANGELOG.md` v0.9.0 date, commit `release: geofig-engine v0.9.0`, and tag
`geofig-engine-v0.9.0`. This closeout leaves the version at `0.8.4`.

**Observed follow-ups (out of scope):** continuous `alpha:` / `width:` legend
blocks, polar/ternary/geo, linked children, contour/image-inset/particle
overlays, and the matplotlib-only tick/annotation policies remain matplotlib
work for a follow-up phase; `INSTALL.md` wheel/offline examples still cite
`0.8.4` and belong to the release flow.
