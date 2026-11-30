# Migrate Piper to generic triaxis child plans

**Status**: complete
**Phase**: 23
**Version target**: v0.8.0
**Dependencies**: `23_wp2_triaxis_coord_and_renderer.md`, `23_wp3_layer_scoped_mapping_metadata.md`, `23_wp4_unified_recipe_model.md`

## Description

Replace Piper's `SpecRecipe` closure with a unified `TemplateRecipe` composed
of three declarative child plans: left cation triangle, right anion triangle,
and the diamond. The two triangles use `StatTriaxisFractions` plus
`CoordTriaxis`; the diamond reuses `StatIonFractions` for its percentage
coordinates. Placement stays in `LinkTransform`.

The public key, factory function, settings, and renderer output stay intact.
The point of this WP is to prove that linked composite specs are expressible
without a custom spec builder.

## Files to modify

- `src/geofig_engine/templates/piper.py` — return a unified `TemplateRecipe`
  with derived steps and three child plans; keep `build_piper_specs()` as a
  compatibility wrapper.
- `src/geofig_engine/engine/template_description.py` — no manual descriptor
  payload change is needed; confirm `recipe="template"` and
  `complete=True` after migration.
- `tests/test_piper.py` — spec structure, child transforms, and PNG parity for
  default and custom ion triples, labels, font/point-size knobs, and
  `axis_label_policy`.
- `tests/test_linked_render.py` — facet-with-children rejection comes from
  declared capabilities, not recipe type.
- `tests/test_pipeline_templates.py` — `piper_builder()` is no longer a spec
  recipe and still matches the seeded contract.
- `tests/test_template_descriptions.py` — `recipe="template"`,
  `complete=true`, unchanged data requirement, and strict JSON.
- `docs/api/templates.md`, `ARCHITECTURE.md`, `ROADMAP.md`, `CHANGELOG.md`,
  `INSTALL.md` — describe the migrated Piper path and test baseline.

## Changes

- `piper_builder()` returns `TemplateRecipe(name="piper", ...)` with:
  - cation child: `StatTriaxisFractions(columns=left_tri)` and left-handed
    `CoordTriaxis`;
  - anion child: `StatTriaxisFractions(columns=right_tri)` and right-handed
    `CoordTriaxis`;
  - diamond child: `CoordCartesian` mapped to `StatIonFractions`'s
    `dia_anion_pct` / `dia_cation_pct` outputs.
- Existing `LinkTransform` values, zorders, child settings, secondary axes, and
  parent settings are preserved exactly.
- `build_piper_specs(data, ...)` remains importable and returns the same
  `list[FigureSpec]` by building a spec from the recipe with a one-frame
  provider.
- Public mapping fields remain visual channels (`color`, `marker`, `size`,
  `alpha`); ion triples remain a data requirement driven by settings, not new
  static proxies.
- `iterators` and `facet` remain unsupported through declared capabilities.

## Acceptance criteria

- [ ] `piper_builder()` returns a unified `TemplateRecipe` without constructing
      the deprecated `SpecRecipe` wrapper; `stiff` remains unchanged until WP6.
- [ ] `describe_template("piper")` reports `recipe="template"`,
      `complete=true`, and the same data requirement and visual mapping fields.
- [ ] `build_template_specs(df, "piper", ...)` produces one parent spec with
      exactly three children in the same order, with unchanged transforms and
      settings.
- [ ] Rendered Piper output is identical to the pre-WP golden image for default
      settings and unchanged within the existing tolerance for label/font
      variants.
- [ ] `build_piper_specs()` keeps its legacy signature and return shape.
- [ ] Manual ion/visual mapping behavior is unchanged, including color,
      marker, size, and alpha passthrough.
- [ ] `iterators` and `facet` still raise clear unsupported-combination errors
      from capability metadata; no error mentions `SpecRecipe` or v0.4.0.
- [ ] No upstream `geodata` / `geochemmodel` imports, no new dependencies, and
      no use of the `utils.typing` enums removed by Phase 22.
- [ ] `PYTHONPATH=src pytest` stays green with no new skips; `INSTALL.md`
      baseline is updated.
