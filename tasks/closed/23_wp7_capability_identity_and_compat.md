# Capability negotiation, template identity, and compatibility closeout

**Status**: complete
**Phase**: 23
**Version target**: v0.8.0
**Dependencies**: `23_wp5_piper_triaxis_migration.md`, `23_wp6_stiff_declarative_migration.md`

## Description

Finish the parity refactor by making identity, capabilities, and compatibility
surfaces consistent. Top-level specs from seeded keys carry the registry key;
capability errors come from declared metadata; `SpecRecipe` is documented as
deprecated with a >= 1.0.0 removal bound; and dashboard hash changes caused by
the identity/stamping change are called out explicitly.

This WP also updates the phase-level docs and closes out Phase 23.

## Files to modify

- `src/geofig_engine/engine/generator.py` — stamp seeded top-level specs with
      the recipe name instead of the hardcoded `"custom"`.
- `src/geofig_engine/engine/api.py` — finalize capability negotiation and
      remove any residual recipe-type wording from error messages.
- `src/geofig_engine/renderers/matplotlib/renderer.py` — keep facet-with-children
      rejection as a renderer capability error with a template-specific message.
- `src/geofig_engine/serialize/dashboard.py` — no format change; update tests
      for the new `template_name` input and document the hash impact.
- `tests/test_engine.py`, `tests/test_engine_new_api.py`,
      `tests/test_pipeline_templates.py`, `tests/test_serialize_dashboard.py`,
      `tests/test_dashboard_patch.py` — identity and hash updates.
- `tests/test_deprecations.py` — final `SpecRecipe` warning/removal-bound tests.
- `tests/test_template_descriptions.py` — phase-wide schema/capability snapshot.
- `docs/api/engine.md`, `docs/api/templates.md`, `docs/api/serialize.md`,
      `ARCHITECTURE.md`, `ROADMAP.md`, `CHANGELOG.md`, `INSTALL.md` — final
      parity documentation, migration notes, deprecation note, and baseline.

## Changes

- Seeded top-level `FigureSpec.template_name` is the registry key. Direct
      ad-hoc layer recipes without a registry key keep `"custom"`.
- Child specs keep their parent's `template_name`; nested identity remains in
      the dashboard child definitions, not in a new spec field.
- `iterators` / `facet` validation is entirely capability-driven. `piper` and
      `stiff` retain `{"iterators": false, "facet": false}`; `triaxis` and the
      other layer templates retain `true`.
- The renderer's facet-with-children error remains and names the template.
- `SpecRecipe` stays importable with a call-time deprecation warning. Its
      CHANGELOG entry states removal no earlier than 1.0.0.
- Dashboard `template_hash` values change for specs that previously used
      `"custom"`; the wire schema itself is unchanged and this is documented as
      a definition migration.

## Acceptance criteria

- [ ] Every seeded top-level spec has `template_name` equal to its registry
      key; direct ad-hoc recipes still use `"custom"`.
- [ ] Dashboard tests use the new identity, and the `template_hash` migration
      is documented in `CHANGELOG.md`.
- [ ] No error message for `iterators` / `facet` mentions `SpecRecipe` or
      hardcoded version text; all come from declared capabilities.
- [ ] Facet-with-children still raises a clear renderer capability error.
- [ ] `describe_templates()` reports schema version 3, all seeded keys are
      `recipe="template"` and `complete=true`, and every payload is strict JSON.
- [ ] `SpecRecipe` remains importable and functional with a deprecation warning
      and a documented >= 1.0.0 removal bound.
- [ ] `ARCHITECTURE.md` and docs describe the single build path, plan types,
      stats/coords/renderer responsibilities, and triaxis channel conventions.
- [ ] No upstream `geodata` / `geochemmodel` imports and no new dependencies.
- [ ] `PYTHONPATH=src pytest` stays green with no new skips; `INSTALL.md`
      baseline is updated.
