# Remove unused utils.typing mapping enums

**Status**: complete
**Phase**: 22
**Version target**: v0.7.0
**Dependencies**: `22_wp1_mapping_proxy_names.md`, `22_wp3_proxy_catalog.md`

## Description

Remove the vestigial global `Channel`, `MappingData`, and `Mapping` enums from
`geofig_engine.utils.typing` and their only remaining code references. The
mapping proxy feature is implemented through template-scoped `MappingField`
metadata, so these enums have no runtime consumer: they are not exported from
`utils.__all__`, are not used by `render_template` / `describe_template`, and their
only imports are private dead helpers in `engine/generator.py`.

Because these names are documented but unused, this is a small breaking cleanup.
It ships in the same pre-1.0 MINOR line as Phase 22 (`v0.7.0`) under the
versioning policy's pre-1.0 rule; there is no runtime behavior change. This
ticket runs after the proxy mechanism and the domain-specific catalog so the
final Phase 22 tree is cleaned once, not piecemeal.

## Files to modify

- `src/geofig_engine/utils/typing.py` — remove `Channel`, `MappingData`, and
  `Mapping`; keep `ALLOWED_TARGETS`, `VISUAL_ATTRIBUTES`, `SourceType`,
  `Selector`, and `DimensionsMap` unchanged.
- `src/geofig_engine/engine/generator.py` — remove the `Mapping` import and the
  unused private helpers `_align_required_mappings()` and `_resolve_mappings()`.
- `docs/api/core.md` — remove the three stale shared-type rows and state that
  `geofig_engine.core.geom.Channel` is the authoritative geom channel enum.
- `ROADMAP.md` — annotate the historical Phase 10 mention so it does not imply
  the enum still exists.
- `CHANGELOG.md` — add the removal note under the Phase 22 / v0.7.0 section.

## Changes

- Delete the global enum declarations and their dead consumers.
- Update documentation to match the actual public surface.
- Do not rename or replace the removed symbols; proxies use `MappingField` from
  `engine.template_description`.

## Acceptance criteria

- [ ] `geofig_engine.utils.typing.Channel`, `.MappingData`, and `.Mapping` are
      no longer defined.
- [ ] No live import or use of those symbols remains in `src/` or `tests/`;
      the only remaining documentation mention is the historical roadmap note
      marked as removed.
- [ ] `engine/generator.py` no longer imports `Mapping`, and
      `_align_required_mappings()` / `_resolve_mappings()` are removed.
- [ ] `core.geom.Channel`, `ALLOWED_TARGETS`, `VISUAL_ATTRIBUTES`, `SourceType`,
      `Selector`, and `DimensionsMap` are unchanged.
- [ ] The proxy behavior and schema from `22_wp1_mapping_proxy_names.md` remains
      green and unchanged.
- [ ] No upstream `geodata` / `geochemmodel` imports and no new dependencies.
- [ ] `PYTHONPATH=src pytest` stays green with no new skips.
