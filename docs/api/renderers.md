# API Reference — Renderers

Renderers consume fully resolved [`FigureSpec`](core.md#layers--specs) objects
and produce backend-specific visual artifacts. The engine dispatches to a
renderer through [`BaseRenderer`](#baserenderer); the shipped matplotlib
backend is [`MatplotlibRenderer`](#matplotlibrenderer).

```python
from geofig_engine.renderers import BaseRenderer, MatplotlibRenderer
from geofig_engine.renderers.matplotlib.legend import (
    LegendEntry, LegendGroup, LegendAccumulator,
    build_dimension_legend, render_legend_figure,
)
```

## Contents

- [BaseRenderer](#baserenderer)
- [MatplotlibRenderer](#matplotlibrenderer)
- [Legend API](#legend-api)

---

## BaseRenderer

Abstract base class defining the renderer contract.

### `render(spec)` *(abstract)*

`render(self, spec: FigureSpec) -> Any` — renders a single `FigureSpec` and
returns a backend object (for matplotlib, a `plt.Figure`).

### `render_all(specs)`

`render_all(self, specs: Iterable[FigureSpec]) -> list[Any]` — renders specs
in order. Default implementation loops `self.render`.

### `close()`

Optional cleanup hook for stateful renderers; no-op by default.

### `supports(spec)`

`supports(self, spec: FigureSpec) -> bool` — reports whether the renderer can
handle a spec. Base returns `True`.

---

## MatplotlibRenderer

```python
class MatplotlibRenderer(BaseRenderer)
```

The bundled matplotlib backend. Renders point, line, function-line, bar, area,
polygon, ribbon, text, errorbar, box, violin, step-line, hspan, vspan, rect,
and abline geoms (geometry handled in `renderers/matplotlib/handlers.py`).
Also renders linked-axes [`FigureSpec`](core.md#links) children with
`LinkTransform` placement and the unified custom cartesian/ternary/polar frame
pipeline driven by `AxisFormat` (see [core — Axis & plot settings](core.md#axis--plot-settings)).

### `render(spec)`

`render(self, spec: FigureSpec) -> plt.Figure` — renders one spec. Singleton
framed figures, plain figures, faceted figures, and linked-axis parents
(with `children`) are all supported; the renderer inspects the spec (layers,
`coord`, `children`, facets) to choose the path.

### `render_legend(legend_data, fontsize=9)`

`render_legend(self, legend_data: LegendAccumulator, fontsize: float = 9) -> plt.Figure`
— renders the accumulated legend figure (delegates to `render_legend_figure`).

### `supports(spec)`

Returns `True` for specs whose `template_name` is in
`("test", "bivariate", "isotope", "timeseries")`, or whose layers' geoms (or,
for linked-axis parents, children's layers' geoms) all have registered
handlers. Otherwise `False`.

```python
from geofig_engine import render_template

figures = render_template(
    data=df,
    template="bivariate",
    mapping={"x": "x", "y": "y", "color": "well"},
)
figures[0].show()   # render_template returns list[Figure] (no specs/legend)
```

---

## Column-bound channels

`alpha` (number), `width` (number), `size` (marker area, point layers), and
`style` (category) accept either a constant or a mapped column. Validation comes
from the shared resolvers in
[`geofig_engine.core.channels`](core.md#visual-channel-resolvers), so the plot
and the legend agree on resolved values. Out-of-range `alpha` input is
min-max normalized to `0..1` (a constant clips to the nearest bound), so a
percent-style column needs no preprocessing. A non-numeric `alpha` or `size`
column is ranked in first-occurrence order and mapped onto a linear ramp
(`alpha` `0.1..1.0`, `size` `SIZE_RAMP` `20..200` points²):

| Geom | `alpha` | `width` | `size` | `style` |
| --- | --- | --- | --- | --- |
| `point` / `site_point` | per-point scatter array | — | per-point marker-area array | — |
| `bar` | per-patch `set_alpha` (incl. `stack` / `fill`) | per-bar width array | — | — |
| `box` | per-box patch alpha | per-box width, replacing `geom.box_width` for that box (dodge scaling kept) | — | per-box box/median/whisker/cap linestyles |
| `violin` | per-body alpha | — | — | — |
| `area` / `ribbon` | per-vertex `fill_between` alpha array | — | — | — |
| `line` / `step_line` | per-segment via `LineCollection` | per-segment via `LineCollection` | — | per-segment linestyle via `LineCollection` |
| `text` | per-text | — | numeric font size only (no ramp) | — |
| `polygon`, `boundary`, `hspan`, `vspan`, `rect`, `errorbar`, `abline`, `function_line` | constant only | constant only | — | constant only |

Notes:

- The line family keeps its `Line2D` path when `alpha`, `width`, and `style` are
  all constant, so existing output and `ax.lines` counts are unchanged. When any
  of them varies, each colour group is drawn as a `LineCollection`; a segment
  between points *i* and *i+1* uses point *i*'s channel value and segments
  touching `NaN` are skipped. `step_line` expands its step vertices first and
  polar coordinates transform the vertices before segment construction.
- A per-box value is the first non-NA row of that box's subset.
- `size` is a marker area in points² on the point geoms: numeric values pass
  through, a categorical column ramps onto `20..200`, a single category takes
  `200`, and a missing value falls back to the handler default. It is not a
  selectable legend channel (`ValueError`).
- Single-artist geoms raise a precise `ValueError` when a bound channel varies
  per row, e.g. `'alpha' cannot vary per row for GeomPolygon; supply a constant
  (e.g. 0.5) or use a geom that supports per-element alpha`.
- Handlers only validate the channels they consume, so one mapping can be shared
  across layers whose geoms support different channels (`boxplot_with_points`
  binds `width` on the box layer while the point layer ignores it).
- Invalid constants raise the same errors: `style` must be a matplotlib
  linestyle (`core.channels.LINESTYLES` plus `"none"` / `" "`), `alpha` must be
  numeric (out-of-range values normalize to `0..1`), `size` must be a
  non-negative number, and `width` must be non-negative.

---

## Legend API

Legend construction is separate from plotting: it inspects a resolved spec's
visual mapping (`color`/`marker`/`style` and `subgroup` channels) and builds
per-column groups of entries. The data model and extraction walk live in
[`geofig_engine.core.legend`](core.md#legend); the renderer re-exports them and
injects its colour resolver.

### `VISUAL_CHANNELS`

`("color", "marker", "style")` — kept for backwards compatibility; identical to
`LEGEND_CHANNELS`.

### Selected legend channels

`FigureSpec.settings["legend"]` chooses which mapping groups appear:

| Value | Groups produced |
| --- | --- |
| omitted / `None` / `True` | every bound `color`, `marker`, `style` column |
| `"color"` | that channel only |
| `["marker", "color"]` | those channels only, in the listed order |
| `"alpha"` / `"width"` | that continuous channel's scale block |
| `False` / `[]` | none |
| `"size"`, `"x"`, `"y"`, `"shape"`, unknown name | `ValueError` |
| duplicate names | deduped, first occurrence wins |

`alpha` and `width` decorate categorical entries and never form a categorical
group. A column-bound `alpha` / `width` also produces a continuous scale block
keyed `"alpha: <column>"` / `"width: <column>"` with up to three entries
(min, middle, max). `alpha` samples come from `resolve_alpha_values`, so an
out-of-range column is normalized to `0..1` and a categorical column is sampled
from its first-occurrence `0.1..1.0` ramp before sampling; either way the block
matches the rendered alphas. `size` is not selectable and raises `ValueError`.
Blocks appear when the channel is explicitly selected or by default only when
the spec has no categorical group; constants never trigger a fallback block,
and an explicitly empty selection stays empty. `shape` acts as `marker` for
geoms that declare it (`GeomSitePoint`).

Explicit API arguments (`LegendAccumulator(channels=...)`,
`extract_legend(..., channels=...)`, `specs_to_dashboard_dict(legend=...)`)
override the per-spec setting and keep the block explicitness aligned with the
accumulator.

### `LegendEntry` (frozen dataclass)

```python
@dataclass(frozen=True)
class LegendEntry:
    label: str
    marker: str = "o"
    color: str = "#888888"
    linestyle: str = "-"
    alpha: float = 1.0
    width: float | None = None
    subgroup: str | None = None
```

Line handles draw with `entry.width` when present and fall back to 2 pt; alpha
applies to every handle.

### `LegendGroup` (frozen dataclass)

```python
@dataclass(frozen=True)
class LegendGroup:
    column: str
    entries: list[LegendEntry] = []
```

| Method | Signature | Returns |
| --- | --- | --- |
| `set_order` | `set_order(labels)` | New group with entries reordered by `labels` (unknown labels sort last). |
| `filter_entries` | `filter_entries(keep_labels=None, drop_labels=None)` | New group keeping only `keep_labels` and/or dropping `drop_labels`. |

### `build_dimension_legend(data, color_col=None, marker_col=None, linetype_col=None, subgroup_col=None, palette=DEFAULT_PALETTE, markers=DEFAULT_MARKERS)`

Builds legend groups directly from a dataframe and column names.

| Param | Type | Description |
| --- | --- | --- |
| `data` | `pd.DataFrame` | Source dataframe. |
| `color_col` | `str \| None` | Column driving color entries. |
| `marker_col` | `str \| None` | Column driving marker entries. |
| `linetype_col` | `str \| None` | Column driving linestyle entries. |
| `subgroup_col` | `str \| None` | Subgroup label for entries (used when a single unique subgroup corresponds to a value). |
| `palette` | `tuple[str, ...]` | `DEFAULT_PALETTE` by default (see [IO — markers](io.md#markers)). |
| `markers` | `tuple[str, ...]` | `DEFAULT_MARKERS` by default. |

**Returns:** `list[LegendGroup]` — one group per non-None present column.

### `LegendAccumulator`

Collects legend data incrementally as specs are built/rendered.

| Method | Signature | Description |
| --- | --- | --- |
| `__init__` | `LegendAccumulator(channels=None)` | Optional explicit channel selection overriding each spec's `settings["legend"]`. |
| `add_from_spec` | `add_from_spec(spec: FigureSpec)` | Scans `spec` and its depth-1 children for color/marker/style/alpha/width series, resolves glyphs/linestyles through `core.channels`, copies `alpha` / `width`, emits continuous scale blocks, dedupes per column, and merges entries into groups. |
| `groups` | property | `list[LegendGroup]` in insertion order. |
| `clear` | `clear()` | Resets the accumulator. |

### `render_legend_figure(legend_data, figsize=(6, 4), fontsize=9)`

`render_legend_figure(legend_data: LegendAccumulator, figsize=(6, 4), fontsize=9) -> plt.Figure`
— renders one legend column per group. Group headers are bold; subgroup
headers are semibold and slightly smaller; line and marker handles use the
entry's `alpha` and `width` (2 pt when `width` is `None`). Returns a small
empty figure when there are no groups.

---

*Next: [core.md](core.md) · [engine.md](engine.md) · [provider.md](provider.md) · [templates.md](templates.md) · [serialize.md](serialize.md) · [data.md](data.md) · [io.md](io.md)*