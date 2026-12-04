# Alpha normalization documentation

**Status**: complete
**Phase**: 25
**Version target**: v0.8.4
**Dependencies**: none (documents the alpha auto-normalization implemented in
`core/channels.py`)

## Description

`resolve_alpha_values` now normalizes alpha input into `0..1` instead of
raising `ValueError` for out-of-range values: values already inside the range
pass through unchanged, out-of-range values are min-max scaled across the
finite values (smallest → `0.0`, largest → `1.0`), a constant out-of-range
value is clipped to the nearest bound, and missing values still become `1.0`
(opaque).

The API reference still says the resolver "validates `0..1`", and no user docs
explain how a column-bound `alpha` channel is rescaled. Renderers and the
legend share the resolver, so the normalized values are exactly what the
`alpha: <column>` continuous blocks show. Document the rule and its
consequences:

- a column whose values are all inside `0..1` renders unchanged;
- percent-style or arbitrary numeric columns are rescaled from the whole layer
  series, so categories and continuous blocks stay consistent with the plot;
- the minimum of an out-of-range column maps to fully transparent (`alpha=0`)
  and the maximum to opaque (`alpha=1`);
- a constant out-of-range alpha clips to `1.0` (positive) or `0.0` (negative);
- missing values stay opaque (`1.0`).

Scope/non-goals: no behavior change; no code changes; no tutorial or example
rewrites beyond a short note where a template already documents `alpha`.

## Files to modify

- `docs/api/core.md` — rewrite the `resolve_alpha_values` row in the visual
  channel resolver table and the continuous-legend note so they describe
  min-max normalization, clipping, and missing → `1.0`.
- `docs/api/templates.md` — wherever column-bound `alpha` is documented
  (`timeseries`, `boxplot_with_points`, `radar`, `triaxis`, `site_map`,
  `particle_overlay`), state that out-of-range alpha columns are normalized to
  `0..1`.
- `docs/api/engine.md` — only the rows that describe `alpha` handling
  (`site_map`, `triaxis`, `particle_overlay`), if they claim a `0..1`
  requirement or silence on out-of-range input.

## Changes

- `docs/api/core.md` — rewrote the `resolve_alpha_values` resolver row, noted
  normalization in the geom channel note, and added the legend-parity sentence
  to the continuous-block paragraph.
- `docs/api/renderers.md` — the column-bound channel intro now states the
  min-max rule and constant clipping; the invalid-constant note and the legend
  block paragraph point at the shared normalized values.
- `docs/api/templates.md` — per-template notes for `triaxis`,
  `boxplot_with_points`, `timeseries`, `histogram`, `radar`, the
  hydrogeochemical family, `piper`, and the mapping-contract summary.
- `docs/api/engine.md` — the triaxis seeded-key note mentions the
  normalization.
- `CHANGELOG.md` — the behavior entry was committed with the implementation
  under `## [Unreleased]` (now `[v0.8.4]`).
- No code changes; documentation only.

## Acceptance criteria

- [x] `docs/api/core.md` describes min-max normalization, clipping, and
      missing → `1.0` for `resolve_alpha_values`; no text still claims that
      out-of-range alpha raises `ValueError`.
- [x] Template docs that mention column-bound `alpha` state that out-of-range
      columns are normalized to `0..1` (percent-style columns included).
- [x] Docs note that the minimum of an out-of-range alpha column becomes fully
      transparent (`alpha=0`).
- [x] Docs cross-reference that the same normalized values feed the legend
      (`alpha: <column>` blocks).
- [x] `PYTHONPATH=src pytest` stays green (docs-only change; skip count
      unchanged).
