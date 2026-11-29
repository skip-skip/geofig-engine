# Template description API for front-service discovery

**Status**: complete
**Phase**: 21
**Version target**: v0.6.0
**Dependencies**: Phase 20 distribution work (v0.5.1)

## Description

Expose a versioned, machine-readable description of each registered template so
a front-service can discover which mapping fields to render without importing
engine internals, building specs, or rendering. Built-in builders declare their
contract explicitly; third-party builders fall back to clearly marked recipe
introspection.

## Files to modify

- `src/geofig_engine/engine/template_description.py` — new schema constants,
  dataclasses, normalizer, validator, and `@template_metadata` decorator.
- `src/geofig_engine/engine/api.py` — `describe_template`, `describe_templates`,
  optional `description=` on `register_template`, and inference fallback.
- `src/geofig_engine/templates/*.py` — declare metadata on all 15 seeded
  registry builders.
- `src/geofig_engine/__init__.py` — public exports.
- `tests/test_template_descriptions.py` — schema, catalog, fallback, and
  strict-JSON tests.
- `tests/test_deprecations.py` — include the new public exports in the
  warning-free public-surface checks.
- `docs/api/engine.md`, `docs/api/templates.md`, `CHANGELOG.md`, `ROADMAP.md` —
  document the contract.

## Acceptance criteria

- [ ] `describe_template("key")` and `describe_templates()` are importable from
      the package root and return strict-JSON-safe, versioned envelopes.
- [ ] Every seeded registry key has a declared description with
      `source="declared"` and `complete=true`.
- [ ] Descriptors expose user-facing mapping fields (required/default/candidate
      columns), data requirements, and iterator/facet capabilities.
- [ ] `histogram` does not expose stat-internal `y`/`width` mapping fields;
      `piper`/`stiff` describe data columns without fake layer mappings.
- [ ] Unknown keys raise `KeyError` listing available keys.
- [ ] `register_template(..., description=...)` attaches metadata; overriding a
      key without a description drops stale metadata and falls back to
      inference.
- [ ] Builders without metadata are described by marked inference; `SpecRecipe`
      inference sets `complete=false`.
- [ ] No upstream `geodata`/`geochemmodel` imports and no new dependencies.
- [ ] Full suite stays green with no new warning-policy skips.
