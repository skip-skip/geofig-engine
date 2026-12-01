# Legend channel selection and shared legend extraction

**Status**: complete
**Phase**: 23
**Version target**: v0.8.1
**Dependencies**: none

## Description

Charts that bind visual channels to data columns fail in the legend path, and
the legend offers no way to choose which mapping groups appear.

Two defects block the declarative mapping contract:

1. `LegendAccumulator.add_from_spec` (`renderers/matplotlib/legend.py`) and
   `extract_legend` (`serialize/_legend.py`) resolve `color` only. A categorical
   `marker` column puts the raw label into `LegendEntry.marker`, and
   `_make_handle` raises `ValueError: Unrecognized marker style 'A'`. A
   categorical `style` column reaches `Line2D` raw and raises
   `ValueError: 'A' is not a valid value for ls`. The dashboard twin emits the
   raw values as-is.
2. Both extractors walk `spec.layers` only, so composite templates that keep
   their point layers in `spec.children` (`piper`) produce an empty legend even
   when `marker` / `color` are mapped.

The "mapping groups are optional" requirement lands on top of the fix: today a
group is emitted for every bound `color` / `marker` / `style` column. A user
who maps `color`, `marker`, **and** `alpha` must be able to request a legend
containing only the color and marker groups:

```python
render_template(
    df,
    "timeseries",
    mapping={"x": "t", "y": "v", "color": "site", "marker": "cls", "alpha": "conf"},
    settings={"legend": ["color", "marker"]},  # alpha never forms a group
)
```

`alpha` is decoration, never a group channel: entries carry the layer's alpha
value and handles are drawn with it. `width` stays rendering-only with no
legend representation and no new field.

This ticket delivers the shared resolvers, one extraction path used by the
renderer and the dashboard, per-spec channel selection, child traversal, and
dashboard parity. Column-bound `alpha` / `width` / `style` handling in the
handlers is `23_2_render_channel_bindings.md`.

### Selected legend channels

`FigureSpec.settings["legend"]` accepts:

| Value | Groups produced |
| --- | --- |
| omitted / `None` / `True` | every bound `color`, `marker`, `style` column (unchanged) |
| `"color"` | that channel only |
| `["marker", "color"]` | those channels only, in the listed order |
| `False` / `[]` | none (empty legend figure) |
| `"alpha"`, `"width"`, `"size"`, `x`, `y`, unknown name | `ValueError` naming the valid channels and noting that continuous / positional channels cannot form a group |
| duplicate names | deduped, first occurrence wins |
| any other type | `ValueError` listing the accepted forms |

Rules:

- Group keys stay the source column. `color` and `marker` bound to different
  columns give two groups; bound to the same column they give one combined
  group whose entries carry both glyphs (existing behaviour, unchanged).
- Precedence: explicit API argument (`LegendAccumulator(channels=...)`,
  `extract_legend(..., channels=...)`, `specs_to_dashboard_dict(legend=...)`)
  > `spec.settings["legend"]` > all groupable channels.
- A composite parent's selection governs its children (children only carry
  builder settings), so `piper` + `settings={"legend": ["color"]}` yields color
  groups merged across the three triangle children.
- A channel only forms a group when at least one contributing layer's geom
  declares it (`required_channels` / `optional_channels`); `subgroup` stays
  special-cased. This removes phantom groups for undeclared bindings such as
  `bivariate` + `style`.
- `settings={"legend": False}` is currently a no-op; it becomes meaningful.
  `render_template(..., savedir=...)` then skips `legend.png`. Templates with
  no legend mappings keep writing the empty `legend.png` exactly as today.
- `legend` lives in `spec.settings`, so it appears in `definition.settings` and
  changes `template_hash` for that figure. `specs_to_dashboard_dict(...,
  legend=False)` (the payload flag) is unaffected.

### Legend functionality (target state)

- Groups come from named `Series` in `color` / `marker` / `style`; key is the
  source column; `subgroup` passes through.
- Order: layer order, then selected channel order, then spec order, parent
  before children; deterministic across runs.
- `color` resolves per consumer (matplotlib rules in the renderer, CSS /
  `DEFAULT_PALETTE` rules in the serializer). `marker` and `style` resolve
  through the shared categorical resolvers, so legend glyphs and linestyles are
  identical to the plotted ones and raw labels never reach `Line2D`.
- `alpha` from the layer's `alpha` channel is written to `LegendEntry.alpha`
  and applied to line and marker handles.
- Accumulator merge appends unseen labels (existing behaviour); `set_order` /
  `filter_entries` are unchanged.
- Dashboard `specs_to_dashboard_dict(legend=True)` emits the same groups as the
  renderer; `marker` / `linestyle` / `alpha` are resolved values; composite
  groups are included. Schema and `schema_version` are unchanged and
  `definition` stays untouched apart from the new optional `settings.legend`
  key.

## Files to modify

- `src/geofig_engine/core/channels.py` - new renderer-free module:
  `MARKER_STYLES`, `LINESTYLES`, `resolve_marker_values`,
  `resolve_style_values`, `resolve_alpha_values`, `resolve_width_values`.
- `src/geofig_engine/core/legend.py` - new renderer-free module: canonical
  `LegendEntry` / `LegendGroup`, `LEGEND_CHANNELS`,
  `resolve_legend_channels`, `iter_specs_with_children`, group merge, and
  `extract_legend_groups(spec, *, channels, resolve_color)`.
- `src/geofig_engine/renderers/matplotlib/legend.py` - re-export the dataclasses
  and `VISUAL_CHANNELS` (alias of `LEGEND_CHANNELS`), delegate
  `LegendAccumulator` to the shared extractor (spec + children, `channels=`
  constructor argument), apply `entry.alpha` in `_make_handle`.
- `src/geofig_engine/renderers/matplotlib/util.py` - move `_MARKER_STYLES` to
  `core.channels`; `resolve_marker_series` becomes a delegate with unchanged
  glyphs and mapping rule.
- `src/geofig_engine/serialize/_legend.py` - re-export the shared dataclasses,
  delegate `extract_legend(specs, *, channels=None)` to the shared extractor
  with the existing CSS/DEFAULT_PALETTE colour resolver injected.
- `src/geofig_engine/serialize/dashboard.py` - `specs_to_dashboard_dict` /
  `specs_to_dashboard_json` accept `legend: bool | str | Sequence[str] | None`,
  `_figure_payload` takes an explicit `include_legend` flag, per-spec settings
  honoured when no explicit selection is passed.
- `src/geofig_engine/engine/api.py` - `render_template` skips `legend.png`
  when every spec resolves to an empty selection.
- `tests/test_channels.py` - new resolver-rule tests.
- `tests/test_legend.py` - marker/style resolution, alpha, selection, children,
  grouping rules.
- `tests/test_serialize_dashboard.py` - dashboard parity and selection.
- `tests/test_declarative_api.py` - savedir with a selection and with
  `legend=False`.
- `tests/test_pipeline_templates.py` - legend coverage for `bivariate`,
  `timeseries`, and `piper`.
- `docs/api/renderers.md`, `docs/api/serialize.md`, `docs/api/core.md`,
  `docs/api/engine.md` - selection, extracted model, flat-settings key entry.
- `CHANGELOG.md`, `INSTALL.md`, `ROADMAP.md` - release notes, baseline,
  Phase 23.1 entry.

## Changes

- Add `core/channels.py` with the shared marker/linestyle/alpha/width
  resolvers. Marker rules mirror `resolve_marker_series` exactly (valid single
  value passes through, otherwise unique values cycle in first-occurrence
  order) so plotted and legendary glyphs never diverge. Alpha coerces to
  numeric, validates `0..1`, maps NaN to `1.0`. Width coerces to numeric,
  validates `>= 0`, and leaves NaN to the caller's default. Invalid input
  raises `ValueError` with the offending values, never a pandas `TypeError`.
- Add `core/legend.py` holding the single legend extraction path:
  - move `LegendEntry` / `LegendGroup` verbatim (defaults, `set_order`,
    `filter_entries`) and re-export from both existing modules;
  - `resolve_legend_channels(config)` implementing the table above;
  - `iter_specs_with_children(specs)` (parent then depth-1 children);
  - `extract_legend_groups` reproducing today's per-column grouping, dedupe and
    entry ordering, with `marker` / `style` resolved through
    `core.channels`, `alpha` copied to the entry, `subgroup` passthrough, and
    colour resolution injected as a callable.
- Make `LegendAccumulator.add_from_spec` load from the spec and its children
  with the spec's resolved selection, keep the incremental merge, and accept an
  optional `channels=` override. `VISUAL_CHANNELS` stays importable.
- Make `serialize._legend.extract_legend` use the same path, so the dashboard
  can never drift from the renderer accumulator.
- Extend the dashboard `legend` argument to the accepted forms: `True`
  (default) includes the block and defers channels to each spec, `False` omits
  the key, a name or sequence overrides, `None` behaves like `True`.
- Skip `legend.png` in `render_template` only when the resolved selection is
  empty; make no other savedir change.
- No renderer import in `core.channels` / `core.legend`; no upstream
  `geodata` / `geochemmodel` imports; no new dependencies.

## Acceptance criteria

- [ ] `settings={"legend": ["color", "marker"]}` produces exactly those two
      groups, in that order, through `LegendAccumulator`, `extract_legend`, and
      `specs_to_dashboard_dict`; `"alpha"` never appears as a group.
- [ ] Omitted selection keeps today's behaviour: every bound groupable channel
      yields a group, in `color` → `marker` → `style` order.
- [ ] `settings={"legend": False}` and `settings={"legend": []}` produce no
      groups; with `savedir`, `legend.png` is not written for an explicit
      opt-out while templates without legend mappings still write it.
- [ ] `"alpha"`, `"width"`, `"size"`, `x` / `y`, unknown names, and unsupported
      types raise `ValueError` naming the accepted forms.
- [ ] A categorical or numeric `marker` column yields resolved glyphs in
      `LegendEntry.marker`, and `render_legend_figure` succeeds for
      `bivariate`, `timeseries`, `isotope`, `npr_nnp`, `anp_agp`, `nagph_nag`.
- [ ] A categorical `style` column yields resolved linestyles; no raw category
      label reaches `Line2D`.
- [ ] Legend glyphs/linestyles match `resolve_marker_values` /
      `resolve_style_values` for the same series; already-resolved inputs and
      constant channels render as before.
- [ ] `LegendEntry.alpha` reflects the layer's `alpha` channel (constant or
      per-row) and the handle is drawn with it; `alpha` never forms a group.
- [ ] Composite specs: `piper` with a `marker` / `color` column yields
      populated, deduped groups from its three child triangles, and a parent
      selection applies to its children.
- [ ] A channel no contributing layer's geom declares produces no group
      (e.g. `bivariate` + `style`); `subgroup` sections keep working.
- [ ] Dashboard legend payload matches the renderer accumulator for marker,
      style, alpha, and composite specs; schema, `schema_version`, and strict
      JSON behaviour are unchanged, and `legend=False` still omits the key.
- [ ] Explicit `channels=` / `legend=` arguments override `spec.settings`
      everywhere the two are accepted.
- [ ] `core/channels.py` and `core/legend.py` import neither `matplotlib` nor
      `geofig_engine.renderers`; the existing renderer-free dashboard test
      still passes.
- [ ] `PYTHONPATH=src pytest` stays green with no new skips;
      `INSTALL.md` baseline is updated.
