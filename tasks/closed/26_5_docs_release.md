# Bokeh backend documentation and v0.9.0 release prep

**Status**: complete
**Phase**: 26
**Version target**: v0.9.0
**Dependencies**: `26_4_box_violin.md`

## Description

Document the Bokeh backend across the API reference, install guide,
architecture notes, roadmap, and changelog, and prepare the v0.9.0 release.
No code behavior changes beyond the release metadata; the version bump itself is
its own `release: geofig-engine v0.9.0` commit with tag
`geofig-engine-v0.9.0` (per `AGENTS.md` / `ARCHITECTURE.md` versioning).

The documentation must be explicit about what the backend does and does not do:

- it renders `FigureSpec` models; Panel consumes the returned Bokeh models and
  is not imported by this package;
- supported coords (`cartesian`, `flipped`, `fixed` with ratio 1.0), supported
  geoms (the 26_2 table plus box/violin), and facets;
- `settings["bokeh"]` (`width`, `height`, `tools`, `hover`, `legend_click`,
  `sizing_mode`, `resources`) with defaults;
- hover default-on/opt-out and legend click-to-mute/hide;
- HTML `savedir` naming and no separate legend file;
- conversions (`96/72` pt→px, marker area→diameter);
- limitations: polar/ternary/geo/linked children, contour/image-inset/particle
  overlays, tick steps / `tick_labels` / `abs_ticks` / secondary scales / arrows
  / label-rotation policies, and continuous `alpha`/`width` legend blocks stay
  matplotlib-only.

## Files to modify

- `docs/api/renderers.md` — add `BokehRenderer` (constructor, `render`,
  `supports`, `save`, `render_legend`), supported geoms/coords, settings table,
  hover/legend behavior, conversions, and the limitations list; note the new
  renderer-neutral `BaseRenderer.default_suffix`/`save` contract.
- `docs/api/engine.md` — `renderer_name` accepts `"matplotlib"` or `"bokeh"`,
  return types, `savedir` suffix/legend behavior, and the lazy registry
  (`get_renderer`, `available_renderers`); update `FigureGenerator.render`.
- `docs/api/core.md` — document `resolve_color_values`, `resolve_group_order`,
  `dodge_positions` (`core.position`), and note that matplotlib and Bokeh share
  the colour/ordering rules.
- `README.md` — mention the Bokeh backend and the `[bokeh]` extra in the
  feature list and API link table.
- `INSTALL.md` — add `bokeh` and `panel` extras to the table, the
  `pip install "geofig-engine[bokeh]"` example, and the new test baseline.
- `ARCHITECTURE.md` — list `BokehRenderer` alongside `MatplotlibRenderer`
  (and keep `PlotlyRenderer` as a future example); note that the renderer-only
  backend respects the no-GUI non-goal.
- `ROADMAP.md` — Phase 26 section: scope, deferred surface, WP list, and full
  suite baseline.
- `CHANGELOG.md` — `## [Unreleased]` `### Added` entry for the Bokeh renderer
  and extras.
- `pyproject.toml`, `constraints.txt` — version/header updates only in the
  separate release commit; do not fold them into this ticket's working diff
  unless the reviewer asks.

## Changes

- Write the renderer reference as a peer of the matplotlib section: shared
  contract first, backend-specific behavior second. Include one minimal example:

  ```python
  figs = render_template(frame, "bivariate",
                         mapping={"x": "SiO2", "y": "Na2O"},
                         renderer_name="bokeh", savedir="out")
  # figs[0] is a bokeh.plotting.figure.Figure; out/001.html
  ```

  and a Panel hand-off note (`pn.pane.Bokeh(figs[0])`) marked as downstream
  usage, not an engine API.
- Document the settings table with defaults:
  `width`/`height` (`figsize` × 96), `tools` (pan, box_zoom, wheel_zoom,
  reset, save), `hover` (`True`), `legend_click` (`"mute"`), `sizing_mode`
  (`None`), `resources` (`"cdn"`).
- Record the new full-suite baseline in `INSTALL.md` and `ROADMAP.md` at
  closeout, matching the count produced by the green run.
- Do not retitle the changelog section or bump `[project] version` in this
  ticket; the release flow does that in its own commit.

## Acceptance criteria

- [ ] `docs/api/renderers.md` documents `BokehRenderer`, the supported
      coords/geoms/facets, the `settings["bokeh"]` keys and defaults,
      hover/legend behavior, the HTML `savedir` contract, the size/width
      conversions, and every matplotlib-only feature listed above.
- [ ] `docs/api/engine.md` documents `renderer_name="bokeh"`, the return type,
      the `savedir` suffix/legend behavior, and `get_renderer` /
      `available_renderers`; the `FigureGenerator.render` row is updated.
- [ ] `docs/api/core.md` documents `resolve_color_values`,
      `resolve_group_order`, and `dodge_positions`, and states that the shared
      resolvers keep matplotlib and Bokeh in sync.
- [ ] `README.md` and `INSTALL.md` mention the Bokeh backend and the `[bokeh]`
      / `[panel]` extras; `INSTALL.md` has the install command and baseline.
- [ ] `ARCHITECTURE.md` lists `BokehRenderer` and explains the renderer-only
      boundary; `ROADMAP.md` has the Phase 26 entry with the WP list and
      baseline; `CHANGELOG.md` has the `[Unreleased]` added entry.
- [ ] No Panel import appears in `src/` or in documented engine code paths.
- [ ] `PYTHONPATH=src pytest` is green with no new skips; the recorded baseline
      matches the run.
- [ ] The working diff contains no version bump or tag; those are the separate
      `release: geofig-engine v0.9.0` commit/tag.
