# Unified recipe model and single build path

**Status**: complete
**Phase**: 23
**Version target**: v0.8.0
**Dependencies**: `23_wp1_canonical_z_and_triaxis_stat.md`, `23_wp2_triaxis_coord_and_renderer.md`, `23_wp3_layer_scoped_mapping_metadata.md`

## Description

Collapse `TemplateRecipe` and `SpecRecipe` into one public recipe class and one
`build_template_specs()` path. The unified model adds declarative plan hooks for
derived columns, child specs, child transforms, and data-derived settings so
that later WPs can migrate `piper` and `stiff` without reintroducing a second
recipe type.

`SpecRecipe` is kept as a deprecated compatibility wrapper in this MINOR. It
normalizes into the unified class and emits a call-time `DeprecationWarning`;
removal is no earlier than 1.0.0.

## Files to modify

- `src/geofig_engine/engine/recipe_plan.py` — new module for `BuildContext`,
  `LayerPlan`, `DerivedStep`, `ChildPlan`, and `SpecPlan` value objects.
- `src/geofig_engine/engine/api.py` — extend `TemplateRecipe` with plan fields,
  make `Recipe` an alias of it, convert `SpecRecipe` to a deprecated wrapper,
  update `recipe_from()`, and remove the type branch from
  `build_template_specs()`.
- `src/geofig_engine/engine/generator.py` — add a context-driven build entry
  that executes derived steps, child plans, layer plans, and
  `settings_from_data()` before returning `FigureSpec` objects.
- `src/geofig_engine/engine/__init__.py` — export the unified names; keep
  legacy imports working.
- `tests/test_declarative_api.py` — recipe pass-through, override behavior, and
  deprecation warning tests.
- `tests/test_engine_new_api.py` — single build path and context tests.
- `tests/test_deprecations.py` — `SpecRecipe` warning and removal-timing note.
- `tests/test_pipeline_templates.py` — all seeded keys still build and render
  with unchanged specs.
- `tests/test_template_registry.py` — `recipe_from()` normalizes dict and
  duck-typed recipes to the unified class.
- `docs/api/engine.md`, `docs/api/templates.md`, `ARCHITECTURE.md` — describe
  the unified model, plan types, and deprecation policy.
- `CHANGELOG.md`, `ROADMAP.md`, `INSTALL.md` — Phase 23 note and test baseline.

## Changes

- `TemplateRecipe` gains `derived`, `children`, `settings_from_data`, and a
  private plan slot while retaining `name`, `layers`, `coord`,
  `default_settings`, and `mapping_consumed` for compatibility.
- `BuildContext` carries `provider`, normalized `mapping`, merged `settings`,
  effective `coord`, `iterators`, and `facet`.
- `LayerPlan` is the existing `Layer` → `FigureGenerator` path. `ChildPlan`
  declares a nested `FigureSpec` with its own layers, coord, transform, and
  settings. `DerivedStep` names a serializable stat plus its published output
  columns. `settings_from_data()` receives the context and derived frames and
  returns structural settings.
- `build_template_specs()` normalizes every recipe to `TemplateRecipe`, builds
  one `BuildContext`, and delegates to the generator exactly once.
- Capability errors are derived from `TemplateDescription.capabilities`, not
  from `isinstance(recipe, SpecRecipe)`. The message names the template key.
- `SpecRecipe(name, default_settings, build_specs)` remains callable and is
  adapted to a private `SpecPlan`; it does not become the public build path.
- No seeded template behavior changes in this WP.

## Acceptance criteria

- [ ] `Recipe is TemplateRecipe` and `recipe_from()` normalizes all recipe
      shapes to that class.
- [ ] `build_template_specs()` contains no branch on `SpecRecipe` and calls the
      generator through one code path.
- [ ] Constructing `SpecRecipe(...)` emits a call-time `DeprecationWarning`,
      still returns a working recipe, and its documented removal bound is
      >= 1.0.0.
- [ ] Seeded `piper` / `stiff` builders may keep returning the deprecated
      wrapper in this WP; their direct migration is WP5 / WP6.
- [ ] `recipe_from()` normalizes `TemplateRecipe`, deprecated `SpecRecipe`,
      `FigureTemplate`, and duck-typed recipes to the unified class.
- [ ] `BuildContext` carries normalized mapping and merged settings; proxy
      normalization from Phase 22 happens before context creation.
- [ ] Derived steps, child plans, and `settings_from_data()` are exercised by
      unit tests even though no seeded template uses them yet.
- [ ] Unsupported `iterators` / `facet` errors name the template key and come
      from declared capabilities, not recipe type.
- [ ] All seeded templates produce specs equal to the pre-WP baseline.
- [ ] No upstream `geodata` / `geochemmodel` imports, no new dependencies, and
      no use of the `utils.typing` enums removed by Phase 22.
- [ ] `PYTHONPATH=src pytest` stays green with no new skips; `INSTALL.md`
      baseline is updated.
