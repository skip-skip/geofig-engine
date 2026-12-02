# Legend alpha/width channels and continuous scale blocks

**Status**: complete
**Phase**: 23
**Version target**: v0.8.1
**Dependencies**: `23_1_legend_channels.md`, `23_2_render_channel_bindings.md`

## Description

`23_1`/`23_2` made `alpha`, `width`, and `style` render per element, but the
legend only represents part of that surface. Validated on the current tree:

| Channel | Legend behaviour today | Evidence |
| --- | --- | --- |
| `style` | categorical group for line/step/box/function_line/abline | `LEGEND_CHANNELS` in `core/legend.py` |
| `alpha` | decoration on entries, only when a group channel exists; selecting it raises | `resolve_legend_channels` rejects it; `LegendEntry.alpha` copied in `extract_legend_groups` |
| `width` | no legend representation at all; selecting it raises | `LegendEntry` has no width; `_make_handle` hardcodes `linewidth=2` |

Concrete gaps:

- A `width`-bound `line`/`step_line`/box renders varying widths but every
  legend handle is 2 pt, so the legend misrepresents the plot.
- `alpha`-only or `width`-only column mappings produce no legend at all
  (`extract_legend_groups` returns `[]`) instead of an empty legend figure.
- `settings["legend"] = "alpha"` / `"width"` raises `ValueError`, so a caller
  cannot ask for a continuous channel.
- `style` is silently dropped on point geoms: `GeomPoint.optional_channels` does
  not include it and `GeomSitePoint` uses `shape`, yet `bivariate` accepts a
  `style` mapping (unknown mapping keys pass through `_resolve_mapping`) and
  `extract_legend_groups` skips channels the geom does not declare.
- Site-point `shape` groupings never reach the legend because only `marker`
  forms marker groups.

Decisions for this ticket:

- `alpha` and `width` stay out of categorical grouping. They **decorate**
  categorical entries (alpha as today, width new) and emit **continuous scale
  blocks** when explicitly selected or when they are the only column-bound
  non-positional channel. A block samples up to three unique values
  (min, middle, max) and is keyed `"alpha: <column>"` / `"width: <column>"` so
  it cannot collide with a categorical group on the same source column.
- `shape` acts as the `marker` channel for geoms that declare `shape`.
- Registry template mappings now reject undeclared keys with a clear
  `ValueError` instead of silently ignoring them (`bivariate` + `style`).
  Internal shared mappings remain permitted: `boxplot_with_points` still binds
  one mapping across its box and point layers, and handlers keep validating only
  the channels they consume.

Release context: v0.8.1 was tagged from the pre-ticket tree but nothing was
published. After this ticket is green the `geofig-engine-v0.8.1` tag is moved to
the new commit, artifacts are rebuilt, and the release proceeds to TestPyPI.

## Files to modify

- `src/geofig_engine/core/legend.py` — `LegendEntry.width`; selectable
  continuous channels; width decoration; scale blocks; `shape` → `marker`
  alias; explicit-vs-fallback selection handling. Keep the module renderer-free.
- `src/geofig_engine/renderers/matplotlib/legend.py` — apply
  `LegendEntry.width` in `_make_handle` (default stays 2 pt).
- `src/geofig_engine/serialize/_legend.py` — pass the explicitness flag so the
  dashboard payload matches the accumulator, including blocks.
- `src/geofig_engine/engine/api.py` — `_resolve_mapping` raises a clear
  `ValueError` for user keys that no declared field/proxy resolves to.
- `tests/test_legend.py` — selection acceptance, width decoration and handles,
  scale blocks, constant fallback suppression, `shape` alias.
- `tests/test_pipeline_templates.py` — `bivariate` + `style` rejection;
  `timeseries`/`boxplot_with_points` width/alpha legend behaviour.
- `tests/test_serialize_dashboard.py` — dashboard parity for the new entry field
  and blocks.
- `tests/test_declarative_api.py` — `settings={"legend": "alpha"}` renders and
  still writes `legend.png`.
- `docs/api/core.md`, `docs/api/renderers.md`, `docs/api/engine.md`,
  `docs/api/templates.md` — channel sets, `LegendEntry` schema, scale-block
  rules, `shape` alias, unknown-key behaviour.
- `CHANGELOG.md`, `INSTALL.md`, `ROADMAP.md` — v0.8.1 entries, new test
  baseline, WP `23_3`.

## Changes

- **`LegendEntry`**: add `width: float | None = None`. `_make_handle` draws
  with `entry.width if entry.width is not None else 2`; alpha handling is
  unchanged. Dashboard serialization picks the field up via `asdict`.
- **Channel selection**: keep `LEGEND_CHANNELS = ("color", "marker", "style")`
  as the categorical set and add a selectable set that also contains `alpha`
  and `width`. `None` / `True` still resolve to `LEGEND_CHANNELS`; `False` / `[]`
  still resolve to `()`. `"alpha"` / `"width"` and order-preserving sequences are
  accepted and deduped; `"size"`, positional names, `"shape"`, and unknown names
  still raise, with a hint that names the categorical and continuous channels.
- **Extraction** (`extract_legend_groups`):
  - Categorical groups only for `color` / `marker` / `style`.
  - `marker` reads `visual_mapping["marker"]`, or `visual_mapping["shape"]` when
    the geom declares `shape` (`GeomSitePoint`).
  - Every entry is decorated with the resolved `alpha` (existing) and the new
    `width` from the first row of that entry's category.
  - `_scale_block(column, channel, series)` samples unique finite values
    (min, middle, max), labels entries with the formatted value, and sets
    `alpha=v` or `width=v` respectively.
  - Blocks are emitted when the channel is explicitly selected, or by default
    only when a spec's layers produced no categorical group and the channel is
    column-bound (a `Series`). Constant alpha/width never trigger a default
    block, so templates such as `npr_nnp` do not grow an `alpha: 1` legend.
  - An explicitly empty selection still returns `[]` (no fallback).
- **Explicitness plumbing**: `LegendAccumulator` and
  `serialize._legend.extract_legend` compute whether the selection came from
  `settings["legend"]` / the explicit `channels` argument and pass it through so
  children of composite templates (`piper`) follow the parent's intent.
- **Unknown mapping keys**: in `_resolve_mapping`, when a declared description
  exists and a user key resolves to no field or proxy, raise
  `ValueError("unknown mapping key 'style' for template 'bivariate'; declared
  mapping keys: ...")` listing canonical keys and qualified/proxy forms.
  `description is None` or descriptor-less templates keep the current
  pass-through.
- **Site points**: `shape` groups resolve through `resolve_marker_values`, so
  manual `GeomSitePoint` layers with a `shape` column gain marker legend groups.
  No template currently exposes a `shape` mapping field; behaviour is covered by
  a direct `FigureSpec` test.

## Acceptance criteria

- [ ] `LegendEntry` has `width` (default `None`); legend handles use it when
      present and keep the 2 pt default otherwise; `alpha` decoration is
      unchanged.
- [ ] `resolve_legend_channels` accepts `"alpha"` / `"width"` (single name and
      sequences, deduped, order preserved); `None` / `True` still return
      `LEGEND_CHANNELS`; `"size"`, `x`, `y`, `"shape"`, unknown names, and
      unsupported types still raise `ValueError`.
- [ ] A column-bound `alpha`-only or `width`-only mapping produces a scale block
      by default (no empty legend); the block has at most three entries sampled
      in ascending order and is keyed `"alpha: <column>"` / `"width: <column>"`.
- [ ] When `alpha` / `width` are co-bound with a categorical channel, they
      decorate the categorical entries and produce no extra block under the
      default selection; explicit selection (`settings["legend"]` or the API
      argument) emits the block in addition to the categorical groups.
- [ ] Constant `alpha` / `width` values never produce a default fallback block.
- [ ] `LegendAccumulator`, `extract_legend`, and
      `specs_to_dashboard_dict` emit identical groups and entries, including
      width values and scale blocks.
- [ ] A `GeomSitePoint` layer with a `shape` column yields a marker legend group
      whose glyphs come from `resolve_marker_values`.
- [ ] A registry template mapped to an undeclared channel (e.g. `bivariate` +
      `style`) raises a clear `ValueError` naming the template and accepted
      keys; `boxplot_with_points` still binds its shared mapping across box and
      point layers without a global channel/geom rejection.
- [ ] `core.legend` / `core.channels` remain renderer-free (no `matplotlib`, no
      `geofig_engine.renderers`), with no upstream `geodata` / `geochemmodel`
      imports and no new dependencies.
- [ ] Documentation is updated (`core.md`, `renderers.md`, `engine.md`,
      `templates.md`); `CHANGELOG.md` v0.8.1 describes the final legend
      behaviour; `ROADMAP.md` tracks WP `23_3`.
- [ ] `PYTHONPATH=src pytest` stays green with no new skips; `INSTALL.md`
      baseline is updated to the new pass count.
