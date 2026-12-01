# Migrate Stiff to a declarative vertex stat

**Status**: complete
**Phase**: 23
**Version target**: v0.8.0
**Dependencies**: `23_wp4_unified_recipe_model.md`

## Description

Remove Stiff's remaining custom spec-builder dependency by turning its polygon
and divider math into a named stat and its limits/ticks into a
`settings_from_data()` hook. The recipe becomes an ordinary unified
`TemplateRecipe`; the one-row semantic constraint moves into declared data
metadata.

This completes the second half of composite-template parity: after this WP, no
seeded template needs a `SpecRecipe` closure.

## Files to modify

- `src/geofig_engine/core/stat.py` — add `StatStiffVertices`, a frozen, named,
  JSON-safe stat that derives polygon and divider `x` / `y` vertices.
- `src/geofig_engine/serialize/converters.py` — add `stiff_vertices` to stat
  round-trip support.
- `src/geofig_engine/templates/stiff.py` — return a unified `TemplateRecipe`
  with a derived step, point/line/polygon layers, and data-derived settings;
  keep `build_stiff_specs()` / `plot_stiff()` compatibility wrappers.
- `src/geofig_engine/engine/template_description.py` — declare the one-row
  requirement with `data_row_count={"exact": 1}` and `recipe="template"`.
- `tests/test_stiff.py` — vertex math, derived settings, one-row validation,
  and PNG parity.
- `tests/test_stat.py`, `tests/test_serialize.py` — new stat behavior and
  round-trip.
- `tests/test_pipeline_templates.py`, `tests/test_template_descriptions.py` —
  seeded contract and descriptor updates.
- `docs/api/core.md`, `docs/api/templates.md`, `docs/api/serialize.md`,
  `ARCHITECTURE.md`, `ROADMAP.md`, `CHANGELOG.md`, `INSTALL.md` — document the
  new stat, settings precedence, and test baseline.

## Changes

- `StatStiffVertices(ions=...)` consumes the configured cation/anion columns
  and emits derived columns for the outer polygon and internal divider, indexed
  like the source row.
- `settings_from_data()` computes `xlim`, `ylim`, `tick_step`,
  `y_tick_labels`, and `secondary_y` from the source row and derived frame.
- Precedence is explicit:
  `template defaults < user settings < data-derived structural settings` for
  limits/ticks/secondary axes, while presentation keys such as `title`,
  `figsize`, and `fontsize` remain user-wins.
- The one-row constraint is declared via `data_row_count` and enforced by the
  shared metadata validator, not by ad-hoc code in the builder.
- `iterators` and `facet` remain unsupported through declared capabilities.
- No triaxis or Piper behavior changes in this WP.

## Acceptance criteria

- [ ] `stiff_builder()` returns a `TemplateRecipe`; no seeded template returns
      a live `SpecRecipe`.
- [ ] `describe_template("stiff")` reports `recipe="template"`,
      `complete=true`, and `data.row_count` with `exact: 1`.
- [ ] `StatStiffVertices` emits the same polygon/divider coordinates as the
      previous builder math and round-trips through `stat_to_dict()` /
      `stat_from_dict()`.
- [ ] `build_template_specs()` produces the same spec structure, limits, tick
      labels, and secondary-axis settings as the pre-WP baseline.
- [ ] Rendered Stiff output is identical to the pre-WP golden image for default
      settings and existing ion configurations.
- [ ] A multi-row frame raises the shared data-contract error and names the
      declared one-row requirement.
- [ ] User presentation settings still override defaults; structural
      settings still override conflicting user values as declared.
- [ ] No upstream `geodata` / `geochemmodel` imports, no new dependencies, and
      no use of the `utils.typing` enums removed by Phase 22.
- [ ] `PYTHONPATH=src pytest` stays green with no new skips; `INSTALL.md`
      baseline is updated.
