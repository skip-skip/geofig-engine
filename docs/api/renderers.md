# API Reference — Renderers

Renderers consume fully resolved [`FigureSpec`](core.md#layers--specs) objects
and produce backend-specific visual artifacts. The engine dispatches through
[`BaseRenderer`](#baserenderer) and a lazy name registry; two backends ship:
[`MatplotlibRenderer`](#matplotlibrenderer) (required dependency, PNG output)
and [`BokehRenderer`](#bokehrenderer) (optional `[bokeh]` extra, HTML output).

```python
from geofig_engine.renderers import (
    BaseRenderer, MatplotlibRenderer, available_renderers, get_renderer,
)
from geofig_engine.renderers.matplotlib.legend import (
    LegendEntry, LegendGroup, LegendAccumulator,
    build_dimension_legend, render_legend_figure,
)
```

## Contents

- [BaseRenderer](#baserenderer)
- [Renderer registry](#renderer-registry)
- [MatplotlibRenderer](#matplotlibrenderer)
- [BokehRenderer](#bokehrenderer)
- [Column-bound channels](#column-bound-channels)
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

### `default_suffix`

`default_suffix: str = "png"` — the file extension (no leading dot) used by
`save` and by `render_template(..., savedir=...)` persistence. A backend
overrides it with the format it actually writes (`"html"` for Bokeh).

### `save(figure, path, settings=None)`

`save(self, figure: Any, path: str | Path, settings: dict[str, Any] | None = None) -> None`
— writes one rendered figure in the renderer's own format. The base
implementation raises `NotImplementedError`, so a new backend cannot silently
write the wrong format; `settings` is the rendered spec's settings, which lets
the backend read its own settings namespace without holding state.

### `render_legend(legend_data, fontsize=9)`

Optional. `render_template` calls it only when a renderer exposes it and skips
the `legend.<suffix>` artifact when it returns `None`; backends with native
per-figure legends (Bokeh) return `None`.

---

## Renderer registry

```python
from geofig_engine.renderers import available_renderers, get_renderer

available_renderers()     # ["matplotlib", "bokeh"]
get_renderer("bokeh")     # BokehRenderer, imported on demand
```

`available_renderers()` returns the accepted `renderer_name` spellings in
registry order. `get_renderer(name)` instantiates one of them: `"matplotlib"`
is always available, `"bokeh"` imports `renderers.bokeh` lazily (so a core
install never loads Bokeh), and any other name raises `ValueError` listing the
available names. A missing Bokeh installation raises `ImportError` naming
`pip install geofig-engine[bokeh]` rather than a bare `ModuleNotFoundError`.
The same registry backs `render_template(..., renderer_name=...)` and
`FigureGenerator.render`.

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

## BokehRenderer

```python
class BokehRenderer(BaseRenderer)
```

The optional browser backend. It consumes the same resolved
`FigureSpec`/`LayerSpec` contract as matplotlib and returns Bokeh models; it
never imports Panel, assembles a dashboard, or runs a Bokeh server.

The constructor takes no arguments; `get_renderer("bokeh")` builds one with the
lazy import described below:

```python
from geofig_engine.renderers import get_renderer

renderer = get_renderer("bokeh")   # imports renderers.bokeh on demand
```

### `render(spec)`

`render(self, spec: FigureSpec) -> bokeh.plotting.figure.Figure | bokeh.layouts.GridPlot`
— renders one spec. A spec without facets returns a single
`bokeh.plotting.figure.Figure`; a faceted spec returns a `GridPlot` with one
figure per panel, sharing ranges according to `facet.scales` (`"fixed"` shares
both axes, `"free_y"` shares x, `"free_x"` shares y, `"free"` shares neither).

Raises `NotImplementedError` for linked `spec.children`, for coords outside the
supported set, and for geoms without a Bokeh handler; the message names the
unsupported feature.

### `supports(spec)`

Returns `True` when the spec has at least one layer, no `children`, a supported
coord, and a handler for every layer geom. It mirrors the `render` validation
without raising.

### Supported coords, geoms, and facets

| Coord | Support |
| --- | --- |
| `CoordCartesian` | full |
| `CoordFlipped` | full (labels and limits swap) |
| `CoordFixed(ratio=1.0)` | full (`match_aspect`) |
| `CoordFixed(ratio != 1.0)`, `CoordPolar`, `CoordTernary`, `CoordGeo` | matplotlib-only |

Supported geoms: `point`, `line`, `step_line`, `bar`, `area`, `ribbon`,
`polygon`, `text`, `errorbar`, `box`, `violin`, `abline`, `hspan`, `vspan`,
`rect`, and `function_line`. `FacetWrap` and `FacetGrid` render; linked child
axes do not. Contour, image-inset, and particle-overlay geoms stay on
matplotlib.

### `settings["bokeh"]`

| Key | Default | Meaning |
| --- | --- | --- |
| `width` | `settings["figsize"][0] × 96` | Figure width in pixels. |
| `height` | `settings["figsize"][1] × 96` | Figure height in pixels. |
| `tools` | `"pan,wheel_zoom,box_zoom,reset,save"` | Toolbar tools passed to Bokeh. |
| `hover` | `True` | `True` = tooltips for every bound channel; a list keeps only those channels; `False` disables the `HoverTool`. |
| `legend_click` | `"mute"` | Native legend click policy: `"mute"`, `"hide"`, or `"none"`. Any other value raises `ValueError`. |
| `sizing_mode` | `None` | Forwarded to `bokeh.plotting.figure` and `gridplot`. |
| `resources` | `"cdn"` | HTML bundle used by `save`: `"cdn"` (small file), `"inline"` (embeds Bokeh JS/CSS), or `"server"` (falls back to CDN for the static document). |

`settings["figsize"]` defaults to `(10, 6)` inches, so the default canvas is
960 × 576 px; explicit `width`/`height` win over the `figsize` conversion.

### Hover and native legends

Every figure whose layers bind at least one channel column gets one `HoverTool`
by default. Tooltips list the bound `color`, `marker`, `size`, `alpha`,
`width`, `style`, and `label` columns in that order, using the source column
label as the tooltip header. Opt out with
`settings={"bokeh": {"hover": False}}`.

A categorical `color`/`marker`/`style` layer splits into one glyph renderer per
value, and the selected legend channels (the same `settings["legend"]` rules as
matplotlib) become one native `bokeh.models.Legend` per column, in
first-occurrence order. Clicking an item applies
`settings["bokeh"]["legend_click"]` (mute by default). Continuous `alpha:` /
`width:` scale blocks are matplotlib-only.

### `save(figure, path, settings=None)`

`default_suffix = "html"`. Writes one standalone HTML document through
`bokeh.embed.file_html`, using the `resources` bundle and the document title
from `settings["title"]` or the file stem. `render_template(..., savedir=...)`
persists each figure as `NNN[_context].html` with the same zero-padded
index/context naming as the matplotlib path, and writes no legend file. There
is no PNG/PDF export and no Selenium/WebDriver dependency.

### `render_legend(legend_data, fontsize=9)`

Returns `None`: Bokeh legends are native to each figure, so `savedir` writes no
separate `legend.html` artifact.

### Conversions

matplotlib expresses line widths in points and marker `s` as an **area** in
points²; Bokeh wants screen units and a marker **diameter**:

- width — `px = pt × 96/72` (`PT_TO_PX`);
- marker size — `size_px = 2 · sqrt(area_pt² / π) × 96/72`;
- font sizes — written as `"<pt>pt"` strings;
- text angles — degrees (matplotlib `rotation`) converted to radians.

### Example

```python
figs = render_template(frame, "bivariate",
                       mapping={"x": "SiO2", "y": "Na2O"},
                       renderer_name="bokeh", savedir="out")
# figs[0] is a bokeh.plotting.figure.Figure; out/001.html
```

Panel consumes the returned models in downstream code; it is not an engine API
and the package never imports it:

```python
# downstream code (not imported by geofig_engine)
pn.pane.Bokeh(figs[0])
```

### Matplotlib-only surface

Polar / ternary / geo coords, linked `children`, contour / image-inset /
particle overlays, tick steps, `tick_labels`, `abs_ticks`, secondary scales,
arrow annotations, label-rotation policies, and continuous `alpha`/`width`
legend blocks stay on the matplotlib backend. Unsupported specs raise
`NotImplementedError` naming the feature, and `supports()` returns `False` for
them.

---

## Column-bound channels

`alpha` (number), `width` (number), `size` (marker area, point layers), and
`style` (category) accept either a constant or a mapped column. Validation comes
from the shared resolvers in
[`geofig_engine.core.channels`](core.md#visual-channel-resolvers), so the plot
and the legend agree on resolved values. The implementation nouns below
(`set_alpha`, `LineCollection`, `fill_between`, `Line2D`) name matplotlib
artists; the Bokeh backend reads the same resolvers, so a layer keeps the same
channel semantics on either backend. Out-of-range `alpha` input is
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