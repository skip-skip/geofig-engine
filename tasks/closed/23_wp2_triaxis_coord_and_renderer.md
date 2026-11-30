# Generic triaxis coord and renderer framing

**Status**: complete
**Phase**: 23
**Version target**: v0.8.0
**Dependencies**: `23_wp1_canonical_z_and_triaxis_stat.md`

## Description

Generalize the current hardcoded ternary implementation into a reusable
triaxis primitive. `CoordTriaxis` consumes canonical `x` / `y` / `z` channels
and projects them onto a local equilateral triangle; the renderer draws the
triangle grid and axes from shared axis settings and stamps them through the
spec's transform. `LinkTransform` remains responsible for offset/scale/rotation
of that plane, so no placement state is added to the coord.

A standalone `triaxis` registry key proves the path with
`StatTriaxisFractions`; Piper migration is deliberately deferred to
`23_wp5_piper_triaxis_migration.md`.

## Files to modify

- `src/geofig_engine/core/coord.py` — add `CoordTriaxis`; keep `TernaryCoord` as
  a compatibility adapter/subclass with its existing defaults.
- `src/geofig_engine/engine/template_description.py` — register the new
  template's mapping fields with `x` / `y` / `z` canonical keys and `a` / `b` /
  `c` proxies using whatever schema version the tree currently carries; this WP
  only declares fields.
- `src/geofig_engine/templates/triaxis.py` — new native builder returning a
  unified-style `TemplateRecipe` with a `StatTriaxisFractions` point layer.
- `src/geofig_engine/engine/api.py` — seed `TEMPLATES["triaxis"]`.
- `src/geofig_engine/renderers/matplotlib/renderer.py` — rename/generalize
  `_draw_ternary_frame()` to `_draw_triaxis_frame()`, dispatch on
  `CoordTriaxis`, and read grid/tick steps from `AxisFormat`.
- `src/geofig_engine/serialize/converters.py` — emit `type="triaxis"` for new
  coords; accept both `triaxis` and legacy `ternary` in `coord_from_dict()`.
- `tests/test_coord.py`, `tests/test_ternary_coord.py` — projection and
  compatibility tests.
- `tests/test_axis_format.py` — settings-driven triaxis grid/tick tests.
- `tests/test_serialize.py` — coord round-trip and legacy alias tests.
- `tests/test_pipeline_templates.py`, `tests/test_renderers.py` — standalone
  `triaxis` build/render tests.
- `tests/test_template_descriptions.py` — descriptor for the new key.
- `docs/api/core.md`, `docs/api/engine.md`, `docs/api/templates.md` — document
  `CoordTriaxis`, the `triaxis` key, and plane placement via `LinkTransform`.
- `CHANGELOG.md`, `ROADMAP.md`, `INSTALL.md` — Phase 23 note and test baseline.

## Changes

- `CoordTriaxis(channels=("x", "y", "z"), handedness="left", labels=None,
  slot_order=("apex", "bottom_left", "bottom_right"), normalize=False)`.
- `CoordTriaxis.transform_visual_mapping()` projects the three channels into
  local `x` / `y`; it does not infer domain names or chemistry.
- `TernaryCoord` keeps `channels=("a", "b", "c")` and `normalize=True` so
  existing direct specs remain byte-for-byte compatible.
- Renderer frame drawing continues to draw in local space and stamp geometry
  and text through the affine matrix; `grid_step` / `tick_step` replace the
  hardcoded 20/40/60/80 family with appearance-preserving defaults.
- Edge labels come from `coord.labels`; arrows and label rotations continue to
  come from `AxisFormat`.
- No facet-with-children support is added in this WP.

## Acceptance criteria

- [ ] A `CoordTriaxis` layer with `StatTriaxisFractions` renders an equilateral
      triangle without supplying domain-specific channel names.
- [ ] `CoordTriaxis` defaults to `("x", "y", "z")` and consumes exactly those
      channels; custom channel names remain accepted only through the legacy
      `TernaryCoord` adapter.
- [ ] Existing `TernaryCoord` specs, including normalization and handedness,
      produce unchanged artist geometry and PNG output.
- [ ] `describe_template("triaxis")` exposes canonical `x` / `y` / `z` fields
      with `a` / `b` / `c` proxies and is strict-JSON-safe.
- [ ] `coord_to_dict()` emits `type="triaxis"` for `CoordTriaxis`;
      `coord_from_dict()` accepts both `triaxis` and `ternary`.
- [ ] `grid_step` / `tick_step` settings change triaxis grid and tick spacing;
      omitting them reproduces the current 20/40/60/80 appearance.
- [ ] Top-level and child triaxis specs use the same frame-drawing path and
      honor their `LinkTransform` matrix.
- [ ] `piper` and `stiff` are unchanged in this WP.
- [ ] No upstream `geodata` / `geochemmodel` imports, no new dependencies, and
      no use of the `utils.typing` enums removed by Phase 22.
- [ ] `PYTHONPATH=src pytest` stays green with no new skips; `INSTALL.md`
      baseline is updated.
