# Layer-scoped mapping metadata

**Status**: complete
**Phase**: 23
**Version target**: v0.8.0
**Dependencies**: `23_wp1_canonical_z_and_triaxis_stat.md`

## Description

Make the mapping contract able to describe several layers that legitimately
reuse the same canonical channel names. Piper needs `x` / `y` / `z` for both its
cation and anion triangles; a single global key cannot express that. This WP
adds layer-qualified binding keys and moves the description schema from version
2 to version 3 without removing canonical keys or Phase 22 proxies.

Layer scoping is metadata and runtime binding only. No coord, stat, renderer,
or recipe-structure behavior changes here.

## Files to modify

- `src/geofig_engine/engine/template_description.py` — bump
  `TEMPLATE_DESCRIPTION_SCHEMA_VERSION` to 3, emit `qualified_key` from
  `MappingField.to_dict()`, and validate scoped key/proxy collisions.
- `src/geofig_engine/engine/api.py` — make proxy normalization and
  `_apply_mapping_override()` layer-aware; accept canonical keys when unique,
  qualified keys always, and proxies as declared.
- `tests/test_template_descriptions.py` — schema version, scoped-key emission,
  collision validation, and strict-JSON tests.
- `tests/test_pipeline_templates.py` — canonical, qualified, and proxy binding
  equivalence plus ambiguity errors.
- `tests/test_declarative_api.py` — direct recipe objects without metadata keep
  canonical-only behavior.
- `docs/api/engine.md`, `docs/api/templates.md` — document qualified keys and
  layer-scoped binding rules.
- `CHANGELOG.md`, `ROADMAP.md`, `INSTALL.md` — Phase 23 note and test baseline.

## Changes

- `qualified_key` is `f"{layer}.{key}"` when `layer` is set and `key` otherwise.
  It is descriptive in the dataclass and emitted in `to_dict()`.
- Uniqueness is enforced on `(layer, key)` pairs; proxies remain unique across
  the whole template and must not collide with a canonical or qualified key.
- `render_template(mapping=...)` accepts:
  - a canonical key when it is unique across the template;
  - a qualified key when the canonical key is duplicated;
  - any declared proxy, which binds to its owning field's layer.
- Supplying both a canonical key and its proxy, or two bindings for the same
  field, raises a clear `ValueError` as in Phase 22.
- Existing single-layer templates accept their canonical keys unchanged;
  their descriptors gain `qualified_key` but keep all other field payloads.
- No inference of layer scope is added for third-party recipes without
  metadata.

## Acceptance criteria

- [ ] `TEMPLATE_DESCRIPTION_SCHEMA_VERSION` is 3; all emitted envelopes
      validate and the wrong-version test is updated.
- [ ] Every `MappingField.to_dict()` payload includes a strict-JSON-safe
      `qualified_key`; fields without `layer` use the canonical key.
- [ ] Duplicate canonical keys are valid only when their `(layer, key)` pairs
      differ; duplicate pairs, proxy collisions, and qualified-key collisions
      raise `ValueError` at declaration time.
- [ ] A unique canonical key, its qualified key, and its proxy produce
      equivalent specs.
- [ ] An ambiguous canonical key raises a clear `ValueError` naming the
      available qualified keys/proxies.
- [ ] All Phase 22 proxy behavior remains green and unchanged for seeded
      templates.
- [ ] Direct recipe objects and builders without metadata continue to use
      canonical keys only.
- [ ] No coord, stat, renderer, or recipe-structure behavior changes.
- [ ] No upstream `geodata` / `geochemmodel` imports, no new dependencies, and
      no use of the `utils.typing` enums removed by Phase 22.
- [ ] `PYTHONPATH=src pytest` stays green with no new skips; `INSTALL.md`
      baseline is updated.
