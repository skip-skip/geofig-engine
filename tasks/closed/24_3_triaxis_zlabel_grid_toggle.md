# Triaxis z label and grid toggle

**Status**: complete
**Phase**: 24
**Version target**: v0.8.3
**Dependencies**: none (Phase 24 follow-up; independent of 24_1/24_2)

## Description

Two triaxis-only gaps:

1. **Grid cannot be disabled.** `triaxis_builder` defaults `grid=True` and
   `parse_axis_settings` reads `grid` into `AxisFormat.grid`, but
   `_draw_triaxis_frame` in the matplotlib renderer draws the internal triangle
   grid unconditionally. Cartesian frames honor `axis.grid is not False`; the
   triaxis frame must do the same so `settings={"grid": False}` suppresses the
   internal grid lines while keeping the outline, tick labels, edge labels, and
   optional axis arrows.

2. **No z-axis label option.** `CoordTriaxis` already stores per-vertex
   `labels` (defaulting to the channel names `x, y, z`) and `_draw_triaxis_frame`
   renders `coord.labels[2]` as the right-edge (z-slot) label. The triaxis
   template builder always constructs `CoordTriaxis()` with default labels and
   exposes no setting to override the z label. Add a triaxis-only `zlabel`
   setting that overrides the z-slot edge label without changing the x/y slot
   labels or the cartesian `xlabel`/`ylabel` meaning.

Scope/non-goals: no coord/schema changes; no new `AxisFormat` field; no
cartesian label behavior changes; no change to default triaxis rendering.

## Files to modify

- `src/geofig_engine/renderers/matplotlib/renderer.py` — guard the triaxis
  internal-grid drawing block with `axis.grid is not False`.
- `src/geofig_engine/templates/triaxis.py` — read optional `zlabel` from
  settings and pass `labels=("x", "y", <zlabel>)` to `CoordTriaxis` when set;
  update module docstring/default-settings note as needed.
- `tests/test_axis_format.py` — regression for `grid=False` on triaxis (outline
  remains, interior grid lines removed, tick labels remain).
- `tests/test_pipeline_templates.py` — builder/spec test that `zlabel` reaches
  `CoordTriaxis.labels[2]` (defaults unchanged) plus a render test proving the
  custom z-edge label appears.
- `docs/api/templates.md` — document `zlabel` and `grid` toggle for triaxis.
- `docs/api/engine.md` — mention `zlabel`/`grid` in the triaxis seeded-key note.
- `CHANGELOG.md`, `ROADMAP.md`, `INSTALL.md` — unreleased entry / Phase 24
  record / test baseline.

## Changes

- In `_draw_triaxis_frame`, wrap the internal-grid loop (`for t in
  _triaxis_steps(axis.coord_grid_step): ...`) in `if axis.grid is not False:`.
  Do not gate the triangle outline, tick labels, edge labels, or axis arrows.
- In `triaxis_builder`, read `zlabel = (settings or {}).get("zlabel")`. When
  provided and not `None`, build
  `coord=CoordTriaxis(labels=("x", "y", str(zlabel)))`; otherwise keep
  `CoordTriaxis()` default labels.
- Keep the setting triaxis-scoped (builder only). Do not add `zlabel` to
  `AxisFormat` or cartesian rendering.

## Acceptance criteria

- [ ] `render_template`/triaxis builder accepts `settings={"zlabel": "K"}` (or
      equivalent) and the resulting spec's coord is `CoordTriaxis` with
      `labels[2] == "K"` while `labels[0:2] == ("x", "y")`; default build keeps
      default coord labels.
- [ ] A rendered triaxis with `zlabel` displays the custom z-edge label text.
- [ ] `settings={"grid": False}` suppresses triaxis interior grid lines; the
      triangle outline and tick labels remain. Default/grid-True rendering is
      unchanged.
- [ ] Cartesian grid behavior is unchanged.
- [ ] Docs mention `zlabel` and `grid` for the triaxis template.
- [ ] `PYTHONPATH=src pytest` is green; skip count stays at the 8
      optional-dependency gates; `INSTALL.md` baseline updated.
