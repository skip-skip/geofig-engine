# Canonical z channel and triaxis normalization stat

**Status**: complete
**Phase**: 23
**Version target**: v0.8.0
**Dependencies**: `22_wp1_mapping_proxy_names.md`, `22_wp2_remove_deprecated_typing_enums.md`, `22_wp3_proxy_catalog.md`

## Description

Add the canonical channel and stat primitives needed for generic triaxis
figures. This WP does not change coords, renderers, or seeded templates; it
only establishes that a named serializable stat can turn three numeric source
columns (or grouped columns) into canonical `x` / `y` / `z` fractions.

`StatIonFractions` already proves the pattern for Piper chemistry. This WP
extracts the generic part so triaxis figures do not need domain-specific column
names in their coord configuration.

## Files to modify

- `src/geofig_engine/core/geom.py` — add `Channel.Z = "z"` to the authoritative
  geom channel enum; leave every existing geom's required/optional channels
  unchanged.
- `src/geofig_engine/core/stat.py` — add `StatTriaxisFractions`, a frozen,
  named, JSON-safe stat.
- `src/geofig_engine/serialize/converters.py` — add `triaxis_fractions` to
  `stat_to_dict()` / `stat_from_dict()` round-trip support.
- `tests/test_geom.py` — assert `z` is accepted by `Geom` validation and that
  no existing geom gains a required `z`.
- `tests/test_stat.py` — new behavior, validation, and degenerate-row tests.
- `tests/test_stat_ion_fractions.py` — assert no behavior change to the existing
  chemistry stat.
- `tests/test_serialize.py` — stat round-trip for the new stat type.
- `tests/test_engine_new_api.py` — assert per-layer stat outputs shadow input
  columns of the same name when resolving a layer channel.
- `docs/api/core.md`, `docs/api/serialize.md` — document `z` and the new stat.
- `CHANGELOG.md`, `ROADMAP.md`, `INSTALL.md` — Phase 23 note and test baseline.

## Changes

- Add `StatTriaxisFractions(columns, output=("x", "y", "z"), scale="fraction",
  zero_total="zero")`.
- `columns` is exactly three entries; each entry is a column name or a sequence
  of column names to sum into that slot. All params must be JSON-safe.
- `compute(data)` returns a new DataFrame indexed like `data` and containing
  only the three output columns.
- `scale="fraction"` emits values in `[0, 1]`; `scale="percent"` emits `[0, 100]`.
  Both are normalized by the row total.
- `zero_total="zero"` matches current Piper behavior; `zero_total="nan"` is
  available for generic triaxis use.
- Missing source columns raise a clear `ValueError`; no arbitrary callables are
  stored on the stat.
- No coordinate, renderer, template, or description-schema changes in this WP.

## Acceptance criteria

- [ ] `geofig_engine.core.geom.Channel.Z.value == "z"` and `Geom` validation
      accepts `z` in required or optional channel declarations.
- [ ] All pre-existing `Geom` instances keep their exact required/optional
      channel tuples.
- [ ] `StatTriaxisFractions` emits canonical `x`, `y`, and `z` columns whose
      values sum to 1 (or 100 with `scale="percent"`) per non-degenerate row.
- [ ] Grouped source columns are summed before normalization; missing columns
      and malformed `columns` / `output` values raise clear `ValueError`s.
- [ ] Zero-total rows follow the declared `zero_total` policy.
- [ ] `stat_to_dict()` / `stat_from_dict()` round-trip the new stat with
      `{"type": "triaxis_fractions", "params": ...}` and no callable payload.
- [ ] A layer whose stat outputs `x` / `y` / `z` resolves those channels from
      the stat frame before falling back to the provider frame.
- [ ] `StatIonFractions` output and serialization are unchanged.
- [ ] No coord or renderer behavior changes; no seeded template changes.
- [ ] No upstream `geodata` / `geochemmodel` imports, no new dependencies, and
      no use of the `utils.typing` enums removed by Phase 22.
- [ ] `PYTHONPATH=src pytest` stays green with no new skips; `INSTALL.md`
      baseline is updated.
