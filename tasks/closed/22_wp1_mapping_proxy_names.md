# Template-scoped mapping proxy names

**Status**: complete
**Phase**: 22
**Version target**: v0.7.0
**Dependencies**: `21_wp1_template_description_api.md`

## Description

Add template-scoped proxy names to the declarative mapping contract so a polar
template can describe its canonical `x` / `y` channels with domain names such as
`theta` / `r`. A proxy is an additional user-facing key accepted by
`render_template(mapping=...)`; it normalizes to the canonical channel before a
template builder or the generic layer override sees the mapping.

This work extends the Phase 21 `MappingField` contract rather than the global
`utils.typing.Mapping` enum: proxies are per-template, and the same canonical
channel needs different descriptive names in different templates. Canonical keys
remain valid, so existing callers are unaffected. WP1 stays focused on the
mechanism plus `pie` / `radar` as the polar proof; the broader domain-specific
catalog is tracked in `22_wp3_proxy_catalog.md`. Removal of the unused typing
enums is tracked in `22_wp2_remove_typing_enums.md`.

## Files to modify

- `src/geofig_engine/engine/template_description.py` — add a JSON-safe
  `proxies` field to `MappingField` and `mapping_field()`, validate proxy names
  and collisions, emit `proxies` in `to_dict()`, and bump the description schema
  version from 1 to 2.
- `src/geofig_engine/engine/api.py` — add private helpers that derive a
  `proxy -> canonical key` map from declared template metadata and normalize the
  user mapping in `build_template_specs()` before the builder is called. This
  must also cover `mapping_consumed=True` builders.
- `src/geofig_engine/templates/pie.py` — declare `theta` as a proxy for `x` and
  `r` as a proxy for `y`, with polar-specific labels/descriptions.
- `src/geofig_engine/templates/radar.py` — declare the same `theta` / `r`
  proxies on its `x` / `y` mapping fields.
- `tests/test_template_descriptions.py` — schema-version update plus proxy
  normalization, validation, descriptor, and strict-JSON tests.
- `tests/test_pipeline_templates.py` — proxy-vs-canonical spec equivalence for
  `pie` / `radar`, legacy canonical mappings, and ambiguous-key errors.
- `docs/api/engine.md`, `docs/api/templates.md` — document `proxies`, accepted
  mapping keys, and the polar example.
- `CHANGELOG.md`, `ROADMAP.md` — add the unreleased feature note and Phase 22
  entry.
- `INSTALL.md` — update the passing-test baseline after the suite runs.

## Changes

- `MappingField.key` stays the canonical channel; `proxies` is an additive tuple
  of alternative user-facing names (default `()`).
- Accepted keys for a field are `key` plus every name in `proxies`; generated
  descriptors expose both so a front-service can display descriptive names.
- Declared proxies must be non-empty strings, unique across a template, and must
  not collide with another field's canonical key or proxy.
- If a caller supplies both a proxy and its canonical key, or two proxies that
  target the same key, `build_template_specs()` raises a clear `ValueError`.
- Normalization happens before the template builder call, so native builders
  that consume the mapping themselves (including `pie` / `radar`) work with
  proxy keys.
- No change to `CoordPolar`, the renderer, `DEFAULT_TEMPLATE_MAPPING`, or
  existing canonical mapping behavior.

## Acceptance criteria

- [ ] `MappingField.proxies` defaults to `()`, accepts a single string or a
      sequence via `mapping_field()`, is normalized to a tuple, and appears in
      `to_dict()` as a JSON-safe list.
- [ ] `TEMPLATE_DESCRIPTION_SCHEMA_VERSION` is 2; emitted envelopes validate,
      validator rejects other versions, and the existing wrong-version test is
      updated accordingly.
- [ ] Invalid proxy values and proxy/key or proxy/proxy collisions raise
      `ValueError` at declaration time.
- [ ] `describe_template("pie")` and `describe_template("radar")` keep canonical
      `x` / `y` fields and expose `theta` / `r` proxies; every seeded key remains
      `source="declared"`, `complete=true`, and strict-JSON-safe.
- [ ] `build_template_specs(df, "pie", mapping={"theta": ..., "r": ...})` and
      the equivalent canonical `x` / `y` call produce identical specs; the same
      holds for `radar`.
- [ ] Canonical `x` / `y` mappings still work for both templates, and ambiguous
      proxy-plus-canonical or duplicate-target mappings raise a clear
      `ValueError`.
- [ ] Third-party builders without metadata and direct recipe objects continue
      to use canonical keys only; no inference is added from `CoordPolar`.
- [ ] No seeded templates beyond `pie` / `radar` gain proxies in this ticket;
      the domain-specific catalog is covered by `22_wp3_proxy_catalog.md`.
- [ ] No upstream `geodata` / `geochemmodel` imports, no new dependencies, and
      no use of the `utils.typing` `Mapping` / `Channel` / `MappingData` enums.
- [ ] `PYTHONPATH=src pytest` stays green with no new skips; `INSTALL.md` is
      updated to the new baseline.
