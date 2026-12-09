# API Reference — Engine

`geofig_engine.engine` provides the **declarative entry surface** (Phase 15,
unified in 18.4): a template-key registry (`TEMPLATES`), the canonical
`render_template` entry point, and the provider-driven `FigureGenerator`
orchestrator. Phase 19 adds `build_template_specs(...)`, the shared spec-only
step that `render_template` calls before rendering. The engine consumes
**only** [`DataProvider`](provider.md) objects - raw frames are wrapped for you
- resolves registry keys to a unified `TemplateRecipe` (the deprecated
`SpecRecipe` wrapper adapts into it but no seeded key returns one), builds
validated [`FigureSpec`](core.md#layers--specs) objects whose `template_name`
is the registry key, and dispatches them to a renderer.

The legacy `Dataset`-based surface is deprecated (see
[Legacy entry & deprecations](#legacy-entry--deprecations)).

## Contents

- [render_template](#render_template)
- [build_template_specs](#build_template_specs)
- [TEMPLATES registry](#templates-registry)
- [FigureGenerator](#figuregenerator)
- [Providers](#providers)
- [Legacy entry & deprecations](#legacy-entry--deprecations)

---

## render_template

The **canonical single-call entry point**: coerce data → provider, resolve the
template key (or object) → recipe, merge `mapping`/`coord`/`settings`
overrides, build specs, render, optionally save. Import it from the package
root (or from `geofig_engine.engine`):

```python
from geofig_engine import render_template
```

```python
def render_template(
    data: pd.DataFrame | DataProvider | np.ndarray,
    template: str | FigureTemplate | TemplateRecipe | SpecRecipe | dict,
    mapping: dict[str, Any] | None = None,
    settings: dict[str, Any] | None = None,
    iterators: list[DimensionIterator] | None = None,
    facet: Facet | None = None,
    coord: Coord | None = None,
    savedir: str | Path | None = None,
    renderer_name: str = "matplotlib",
) -> list[Any]:
```

| Param | Type | Description |
| --- | --- | --- |
| `data` | `pd.DataFrame \| DataProvider \| np.ndarray` | A `DataProvider` passes through; a `pd.DataFrame` is wrapped in `DataFrameProvider`; an ndarray is wrapped in a frame with **string positional columns** (`"0"`, `"1"`, …) so mappings can address it (e.g. a dendrogram linkage matrix). |
| `template` | `str \| FigureTemplate \| TemplateRecipe \| SpecRecipe \| dict` | A registry **key** (resolved via `get_template`), or a `FigureTemplate` / duck-typed recipe (anything exposing `name`/`layers`/`coord`/`default_settings`) adapted via `recipe_from`. The deprecated `SpecRecipe` wrapper is normalized to a `TemplateRecipe` carrying a private `SpecPlan`. |
| `mapping` | `dict[str, Any] \| None` | Per-layer mapping override, merged over the recipe layers. Declared canonical keys bind globally when unique; `layer.key` qualified keys and proxies bind to their owning layer. Only channels the layer already binds to a **string source** are remapped, so scalar-literal channels (fixed annotation text, …) are left intact. For composite plans it is passed to the adapted plan. |
| `settings` | `dict[str, Any] \| None` | User settings merged **on top of** the recipe's `default_settings`. For registry keys the flat template-specific keys below are also passed to the builder. `settings["legend"]` selects the legend groups (`True`/`None` = every bound `color`/`marker`/`style` column, `False`/`[]` = none, or a channel name / ordered list); see [core.md](core.md#legend--visual-channels). |
| `iterators` | `list[DimensionIterator] \| None` | Optional dimension iterators for multi-figure expansion (a single iterator is also accepted). Unsupported when the template declares `capabilities.iterators = False` (for example `piper` / `stiff`). |
| `facet` | `Facet \| None` | Optional facet spec; splits the data into panels within a single figure (renderer-side). One figure per iterator combination, each containing the full facet panel grid. Defaults to `FacetNull()`. Unsupported when the template declares `capabilities.facet = False`. |
| `coord` | `Coord \| None` | Overrides the recipe's coord when given (e.g. `CoordGeo(crs=...)`); defaults to the recipe's. |
| `savedir` | `str \| Path \| None` | If provided, each figure is persisted as `NNN_<iterator keys>.<suffix>` (zero-padded index + context values joined by `_`), where `<suffix>` is the renderer's `default_suffix` (`png` for matplotlib, `html` for Bokeh). matplotlib also writes a `legend.png`, skipped only when every spec resolves to an explicitly empty legend selection (`settings["legend"]` is `False` / `[]`); templates with no legend mappings still write the empty legend. Bokeh legends are native to each figure and `BokehRenderer.render_legend` returns `None`, so the Bokeh path writes no legend file. |
| `renderer_name` | `str` | Backend name resolved through the renderer registry: `"matplotlib"` (default) or `"bokeh"` (optional `[bokeh]` extra, imported lazily). Unknown names raise `ValueError` listing the available renderers. |

**Returns:** `list[Any]` — the rendered backend figures: `plt.Figure`
objects for matplotlib, or Bokeh models (`Figure`, `GridPlot` for facets) for
`renderer_name="bokeh"`. Specs and the legend figure are **not** returned here;
they live in the legacy path ([`render_template_legacy`](#legacy-entry--deprecations)).

**Raises:**

- `KeyError` — unknown template key (the message lists the available keys).
- `TypeError` — unsupported `data` or `template` type.
- `ValueError` - unsupported `renderer_name`, missing required channels at
  spec-build time (informative message, not a generator-internals traceback),
  an invalid `point_size`, or `iterators` / `facet` that the template's declared
  capabilities do not support.
- `ImportError` — `renderer_name="bokeh"` without the optional extra; the
  message names `pip install geofig-engine[bokeh]`.

**Renderer registry.** Rendering is dispatched by name through
`available_renderers()` / `get_renderer()` (see
[renderers.md](renderers.md#renderer-registry)). `"matplotlib"` is always
available; `"bokeh"` imports `geofig_engine.renderers.bokeh` only when
requested, so a core install never loads Bokeh. The same registry drives
[`FigureGenerator.render`](#figuregenerator).

**Style knobs** — `settings={"point_size": <float>}` supplies a constant marker
size for `point`/`site_point` layers. Layers that already bind a `size` channel
win; text/annotation `size` channels are untouched. Numeric strings are
accepted so an iterator-formatted value (e.g. `"{marker_size}"`) resolves per
figure. A non-positive or non-numeric value raises `ValueError`. Tick-label
font sizes follow `tick_fontsize`, then the generic `fontsize` fallback, then
matplotlib's rcParam default (see
[core.md](core.md#axisformat-frozen-dataclass)).

```python
import pandas as pd
from geofig_engine import render_template

df = pd.DataFrame({
    "x": [1, 2, 3, 4, 5],
    "y": [2, 3, 5, 7, 11],
    "well": ["A", "A", "B", "B", "B"],
})

figures = render_template(
    data=df,
    template="bivariate",
    mapping={"x": "x", "y": "y", "color": "well"},
    settings={"figsize": (8, 6)},
)
figures[0].show()
```

---

## build_template_specs

The **spec-only** half of the declarative path. It performs the same input
coercion, template resolution, override merging, iterator expansion, and spec
validation as `render_template`, then returns the resolved specs without
instantiating a renderer, drawing a legend figure, or writing PNGs. Import it
from the package root (or from `geofig_engine.engine.api`):

```python
from geofig_engine import build_template_specs
```

```python
def build_template_specs(
    data: pd.DataFrame | DataProvider | np.ndarray,
    template: str | FigureTemplate,
    mapping: dict[str, Any] | None = None,
    settings: dict[str, Any] | None = None,
    iterators: list[DimensionIterator] | None = None,
    facet: Facet | None = None,
    coord: Coord | None = None,
) -> list[FigureSpec]:
```

| Param | Type | Description |
| --- | --- | --- |
| `data` | `pd.DataFrame \| DataProvider \| np.ndarray` | Same coercion as `render_template`: a `DataProvider` passes through, a `pd.DataFrame` is wrapped in `DataFrameProvider`, and an ndarray becomes a frame with string positional columns (`"0"`, `"1"`, …). |
| `template` | `str \| FigureTemplate` | A registry key resolved via `get_template`, or a `FigureTemplate` / duck-typed recipe adapted via `recipe_from`. |
| `mapping` | `dict[str, Any] \| None` | Per-layer mapping override. Declared canonical keys bind globally when unique; `layer.key` qualified keys and proxies bind to their owning layer. Native builders that consume their own mapping skip the generic override pass. |
| `settings` | `dict[str, Any] \| None` | User settings merged over the recipe defaults; also passed to key builders as flat template-specific knobs. |
| `iterators` | `list[DimensionIterator] \| None` | Optional multi-figure expansion. A single iterator is accepted. |
| `facet` | `Facet \| None` | Stamped on each spec for renderer-side panel expansion. |
| `coord` | `Coord \| None` | Overrides the recipe coord when given. |

**Returns:** `list[FigureSpec]` — one validated spec per iterator combination.
The result is the same spec list `render_template` hands to the resolved
renderer, and is also the input to the
[dashboard wire format](serialize.md#dashboard-wire-format).

`render_template(...)` calls `build_template_specs(...)` with `data`,
`template`, `mapping`, `settings`, `iterators`, `facet`, and `coord`, then adds
renderer gating, rendering, the grouped legend figure, and optional `savedir`
persistence. There is no `savedir` or `renderer_name` argument here. Unsupported
`iterators` / `facet` checks come from the template's declared capabilities
(for `piper` / `stiff` both are `False`). Raises `KeyError`, `TypeError`, and
`ValueError` with the same meanings as `render_template`.

---

## TEMPLATES registry

`TEMPLATES` is the exported registry mapping a **template key** to a builder
callable. Every builder returns a duck-typed recipe - `name` / `layers` /
`coord` / `default_settings` - which `recipe_from` normalizes to the unified
`TemplateRecipe`; the deprecated `SpecRecipe` wrapper adapts to a private
`SpecPlan`. Third-party builders (`geochemmodel` workflows, downstream
adapters) register without engine changes.

```python
from geofig_engine import TEMPLATES, register_template, get_template
```

Every seeded builder is called as `builder(mapping=None, settings=None,
**kwargs)`. `render_template` supplies the user `mapping` and `settings`;
callers of `get_template(key)` may also pass factory kwargs directly. Flat
template-specific settings are read from `settings` (renderer keys such as
`figsize`, `title`, and `grid` live there too). The `piper` / `stiff` composite
builders consume only `mapping` / `settings`; both now build through declarative
recipe plans.

The seeded `triaxis` key is the generic layer-recipe path for three-slot
figures: it binds `x` / `y` / `z` mapping slots (with `a` / `b` / `c` proxies)
into a `StatTriaxisFractions` point layer and projects the normalized output
with `CoordTriaxis` onto a local equilateral triangle. The optional point visual
channels `color`, `marker`, `size`, and `alpha` (qualified keys `point.*`) bind
on that layer; an out-of-range `alpha` column is normalized to `0..1`. Set
`grid_step` / `tick_step` in `settings` to change the
triangle grid and tick spacing; the defaults reproduce the 20/40/60/80
appearance. `settings={"grid": False}` hides the interior grid lines, and
`settings={"zlabel": ...}` overrides the right-edge (z-slot) label without
changing the x/y labels.

```python
render_template(df, "triaxis")  # df has x / y / z columns
render_template(df, "triaxis", mapping={"a": "ca", "b": "mg", "c": "na"})
```

### `register_template(name, builder)`

Registers (or **overrides**) a builder under `name`. `name` must be a string
and `builder` must be callable — anything else raises `ValueError`. Overriding
an existing key is allowed.

### `get_template(name)`

Returns the builder registered under `name`. Unknown keys raise `KeyError`
listing the available keys.

### `describe_template(template)` / `describe_templates()`

Return versioned, strict-JSON-safe template contracts for a front-service.
`describe_template` accepts a registry key (the normal front-service path), a
builder callable, or a recipe/template object; `describe_templates` returns a
catalog for every currently registered key. Both are importable from the
package root.

```python
from geofig_engine import describe_template, describe_templates

detail = describe_template("histogram")["template"]
catalog = describe_templates()["templates"]
```

Each envelope carries `schema`, `schema_version`, and `engine_version`; the
template-description schema version is currently **3**. A
descriptor carries:

- `key`, `name`, `recipe`, `summary`, `source`, `complete`, and `notes`
- `mapping.allow_additional` and `mapping.fields`
- `data.kind`, `data.requirements`, and `data.row_count`
- `settings.fields` (reserved extension point)
- `capabilities.iterators` and `capabilities.facet`

Mapping fields declare `key`, `qualified_key`, `label`, `required`, `default`,
`binding`, `cardinality`, `accepted_types`, `candidates`, `description`, `layer`,
and `proxies`. `qualified_key` is `layer.key` when `layer` is set and the
canonical `key` otherwise. `required=True` means a usable binding is needed;
`default` or an auto-detected `candidate` may satisfy it. `data.requirements`
describes provider columns and shapes that are distinct from user mapping keys.

Fields are declared by the template, not inherited from the layers it builds: a
canonical key declared once binds globally, and `layer=` is an owner/qualifier
hint rather than an inheritance hook. See
[templates.md — template-declared mapping contract](templates.md#template-declared-mapping-contract)
for the rationale. `mapping.allow_additional` is reserved/informational — it is
published for front-services, but the resolver rejects unknown keys for every
described template even when it is `true`.

`proxies` are template-scoped aliases for a canonical `key`. `pie` and `radar`
declare `theta` for `x` and `r` for `y`, so both of these calls produce the same
spec:

```python
from geofig_engine import build_template_specs

build_template_specs(df, "pie", mapping={"theta": "cat", "r": "val"})
build_template_specs(df, "pie", mapping={"x": "cat", "y": "val"})
```

A qualified key selects one field when several layers reuse the same canonical
name: `mapping={"cation.x": "ca", "anion.x": "cl"}` binds each triangle
independently. A field without a `layer` has `qualified_key == key`.

Aliases are normalized to their owning field before the builder is called, so
`mapping_consumed=True` builders work too. When the same canonical key is
declared on more than one layer, supply the field's `qualified_key`
(`layer.key`) or one of its proxies; the bare canonical key raises `ValueError`
listing the available qualified keys and proxies. Supplying both an alias or
qualified key and the canonical key, or two bindings for the same field, raises
`ValueError`. Proxies and qualified keys come only from declared metadata; a
`CoordPolar` coord never implies one.

A registry template that publishes a mapping description rejects keys that no
declared field or proxy resolves to, rather than silently ignoring them:
`build_template_specs(df, "bivariate", mapping={"style": "group"})` raises
`ValueError` naming the template and listing the accepted canonical, qualified,
and proxy keys. Templates without a descriptor keep the historical pass-through.

Seeded builders return `source="declared"`, `recipe="template"`, and
`complete=True` without calling the builder, reading data, or rendering.
Third-party builders without metadata are described by best-effort recipe
introspection with `source="inferred"`; `SpecRecipe` and
`mapping_consumed=True` builders are marked `complete=False` because their
layer channels can be stat outputs rather than user-facing fields. No seeded
key returns a live `SpecRecipe`. Builders can declare the same metadata with the
`geofig_engine.template_metadata` decorator or with
`register_template(name, builder, description={...})`; overriding a key without
a new description clears stale metadata.

### `TemplateRecipe` (frozen dataclass)

```python
@dataclass(frozen=True)
class TemplateRecipe:
    name: str
    layers: list[Layer] = []
    coord: Coord = CoordCartesian()
    default_settings: dict[str, Any] = {}
    mapping_consumed: bool = False
    derived: tuple[DerivedStep, ...] = ()
    children: tuple[ChildPlan, ...] = ()
    settings_from_data: Callable[[BuildContext, Mapping[str, pd.DataFrame]],
                                  Mapping[str, Any] | None] | None = None
```

The **single** public recipe class returned by template builders; `Recipe` is an
alias of it. Missing *required channels* are not validated here - that check
happens lazily at spec-build time. `mapping_consumed=True` means the builder
already bound the user mapping into its layers/stats, so the generic override
pass is skipped.

The optional plan hooks let a builder declare derived columns, nested linked
axes, and data-derived structural settings without a second recipe type;
`piper` uses `derived` + `children` and `stiff` uses `derived` +
`settings_from_data`:

- `derived` - `DerivedStep(name, stat, columns)` runs a serializable stat and
  publishes the named output columns before layer resolution.
- `children` - `ChildPlan(name, layers, coord, transform, settings)` attaches a
  nested `FigureSpec` linked to the parent coordinate space.
- `settings_from_data(context, derived)` - receives the `BuildContext` and the
  derived frames and returns structural settings before layer resolution.

### `BuildContext` and plan value objects

`geofig_engine.engine.recipe_plan` (also exported from `geofig_engine.engine`)
defines the context-driven build pieces:

```python
@dataclass(frozen=True)
class BuildContext:
    provider: DataProvider
    mapping: Mapping[str, Any] = {}
    settings: Mapping[str, Any] = {}
    coord: Coord | None = None
    iterators: tuple[DimensionIterator, ...] | None = None
    facet: Facet | None = None

@dataclass(frozen=True)
class LayerPlan:
    layers: tuple[Layer, ...] = ()
    coord: Coord | None = None
    settings: Mapping[str, Any] = {}

@dataclass(frozen=True)
class DerivedStep:
    name: str
    stat: Stat
    columns: tuple[str, ...] = ()

@dataclass(frozen=True)
class ChildPlan:
    name: str
    layers: tuple[Layer, ...] = ()
    coord: Coord | None = None
    transform: LinkTransform = LinkTransform()
    settings: Mapping[str, Any] = {}
```

`BuildContext.mapping` is the **normalized** binding map (Phase 22 proxy and
qualified-key resolution happens before the context is created) and
`.settings` is already merged over the recipe defaults. `LayerPlan` is the
existing `Layer` → `FigureGenerator` path.

### `SpecRecipe` (deprecated compatibility wrapper)

```python
@dataclass(frozen=True)
class SpecRecipe:
    name: str
    default_settings: dict[str, Any]
    build_specs: Callable[
        [pd.DataFrame, dict[str, Any] | None, dict[str, Any] | None, Coord | None],
        list[FigureSpec],
    ]
```

Kept only as a downstream compatibility wrapper; no seeded key returns one.
Constructing it emits a call-time `DeprecationWarning`; removal is no earlier
than geofig-engine **1.0.0**. `recipe_from` normalizes it to a
`TemplateRecipe` carrying a private `SpecPlan`, and the unified build path
invokes `build_specs(frame, mapping, settings, coord)` once with the coerced
provider frame. It is not a second public build path. Direct recipe inputs keep
the historical `"custom"` spec identity; only registry-key builds are stamped
with their key. See [templates - Spec builders](templates.md#spec-builders).

### `recipe_from(template_or_recipe)`

Normalizes every recipe shape to the unified `TemplateRecipe`:

- `TemplateRecipe` instances pass through unchanged.
- The deprecated `SpecRecipe` wrapper adapts to a `TemplateRecipe` with a
  private `SpecPlan`.
- `FigureTemplate` objects are adapted (layers / coord / default settings /
  name are copied over).
- Other duck-typed recipes (objects or dicts exposing
  `name`/`layers`/`coord`/`default_settings`) are coerced.

Anything else raises `TypeError`.

### Seeded keys

| Key | Builder | Recipe | Flat template-specific settings / contract |
| --- | --- | --- | --- |
| `bivariate` | `bivariate_builder` | `TemplateRecipe` | Pipeline builder (scatter). |
| `boxplot_with_points` | `boxplot_with_points_builder` | `TemplateRecipe` | Pipeline builder. |
| `dendrogram` | `dendrogram_builder` | `TemplateRecipe` | Pipeline builder (takes the linkage-matrix ndarray via `data`). |
| `particle_overlay` | `particle_overlay_builder` | `TemplateRecipe` | Pipeline builder. |
| `site_map` | `site_map_builder` | `TemplateRecipe` | Pipeline builder (geo; use with `CoordGeo`). Default-on DEM elevation contours — terrarium tiles, lazy 10%-buffered fetch, bbox-keyed cache, white 0.5 pt at alpha 0.6 with a relief-aware default interval (`None` = at least 10 m, ~20 lines across the DEM relief; set an explicit `interval` for old-geomapper 10 m parity; [DEM contract](dem.md)). Contour settings are builder-level (`site_map_builder(settings={"contours": ...})`): a dict overrides `interval`/`color`/`linewidth`/`alpha` (+ `dem_source` for synthetic DEMs and `dem_bounds=(west, south, east, north)` to pin the DEM fetch extent), `{"contours": None}` disables the layer; failures degrade to a warning + no contours. Default-on surface-water streams — blue 0.7 pt at alpha 0.7, no legend — query the public USGS `NHDPlus_HR` REST service for the frame's unbuffered lon/lat bbox ([stream contract](streams.md)). Stream settings are builder-level (`site_map_builder(settings={"streams": ...})`): a dict overrides `color`/`linewidth`/`alpha`/`service_url`/`layer_id`/`where`/`max_pages` or injects a `streams_source(bbox)` callable (never serialized); `{"streams": None}` or `{"enabled": False}` disables the layer and skips HTTP. Failures/truncation warn and render no lines; an empty successful query is silent. Basemap tiles configured via `settings={"basemap": ...}`; declared `xlim`/`ylim` drive the tile fetch extent (with a data-window fallback). |
| `histogram` | `histogram_builder` | `TemplateRecipe` | `bins`, `density`, `cumulative`; `scales` is also accepted as a direct builder kwarg. |
| `pie` | `pie_builder` | `TemplateRecipe` | `show_percent`, `show_count`, `show_name`. |
| `radar` | `radar_builder` | `TemplateRecipe` | `fill`, `fill_alpha`, `shared_axes`. |
| `timeseries` | `timeseries_builder` | `TemplateRecipe` | No template-specific flat keys; `scales` is accepted as a direct builder kwarg. |
| `isotope` | `isotope_builder` | `TemplateRecipe` | `functions`, `auto_filter`; `scales` is accepted as a direct builder kwarg. |
| `npr_nnp` | `npr_nnp_builder` | `TemplateRecipe` | `npr_crit`, `nnp_crit`; `scales` is accepted as a direct builder kwarg. |
| `anp_agp` | `anp_agp_builder` | `TemplateRecipe` | No template-specific flat keys; `scales` is accepted as a direct builder kwarg. |
| `nagph_nag` | `nagph_nag_builder` | `TemplateRecipe` | No template-specific flat keys; `scales` is accepted as a direct builder kwarg. |
| `triaxis` | `triaxis_builder` | `TemplateRecipe` | Generic three-slot triaxis layer (`x` / `y` / `z`, proxies `a` / `b` / `c`) with optional point channels `color` / `marker` / `size` / `alpha` (qualified `point.*`), `grid_step` / `tick_step`; canonical channel conventions. |
| `piper` | `piper_builder` | `TemplateRecipe` | `left_tri`, `right_tri`, `title`, `labels`, `axis_label_policy`, `fontsize`, `point_size`; standard ion frame. |
| `stiff` | `stiff_builder` | `TemplateRecipe` | `title`, `figsize`, `fontsize`; one-row ion frame (`ca`/`mg`/`na_k`/`cl`/`hco3`/`so4`). |

All seeded keys are registered directly to native builders; `legacy_adapter`
is retained as a deprecated compatibility shim and is not used by the registry.
Registry-key builds stamp `FigureSpec.template_name` with the key (including
children); direct recipe objects keep `"custom"`.

---

## FigureGenerator

Provider-driven orchestrator and the **only** component allowed to orchestrate
multiple subsystems. It consumes only `DataProvider` (`.resolve` / `.expand` /
`.subset`) — it never touches a `Dataset` object directly; legacy `Dataset`
input reaches it through `DatasetProvider`.

```python
from geofig_engine import FigureGenerator

class FigureGenerator:
    def __init__(
        self,
        provider: DataProvider,
        layers: list[Layer],
        coord: Coord,
        facet: Facet = FacetNull(),
        scales: dict[str, Scale] | None = None,
        settings: dict | None = None,
        iterators: list[DimensionIterator] | None = None,
    ) -> None: ...
```

| Method | Signature | Description |
| --- | --- | --- |
| `build_specs` | `build_specs(self) -> list[FigureSpec]` | Expands the provider iterators (`provider.expand`) and builds one validated `FigureSpec` per iterator combination. Resolution order: expand → resolve channel selectors (`provider.resolve`) + scales → package into validated specs. Facets are stamped on each spec and applied panel-wise by the renderer (one multi-panel figure per spec). Missing required channels raise the informative spec-build error here. |
| `build_recipe_specs` | `build_recipe_specs(self, recipe, context: BuildContext \| None = None, *, template_name: str \| None = None) -> list[FigureSpec]` | Executes one unified recipe plan: derived steps, `settings_from_data`, layer plans, and child plans. A recipe carrying a private `SpecPlan` delegates to its adapted builder. A supplied registry `template_name` is stamped on the parent and its children. |
| `render` | `render(self, renderer=None, renderer_name="matplotlib") -> list[Any]` | Builds the specs and hands them to a renderer; returns backend figures. With no explicit `renderer`, the name is resolved through the lazy renderer registry (`matplotlib` by default, `bokeh` for the optional backend); an explicit `renderer` wins over `renderer_name`. |

The module-level `build_recipe_specs(recipe, context, *, template_name=None)`
helper composes a `FigureGenerator` from the context and delegates to
`build_recipe_specs` once. `render_template` and `build_template_specs` both use
this **single** path: `_wrap_data(data)` → `recipe_from(...)` → one `BuildContext`
→ `build_recipe_specs(...)` → `get_renderer(renderer_name).render_all(specs)`
(plus a legend figure where the backend provides one, and optional persistence
in the backend's own format). `build_template_specs` passes the
registry key as `template_name` for string builds, so the top-level spec and its
children carry that identity; direct recipes keep `"custom"`. Composite recipes
adapted from the deprecated `SpecRecipe` share the same path rather than
substituting a second build entry.

---

## Providers

Every input the engine consumes must satisfy the `DataProvider` protocol
(`columns` / `resolve` / `expand` / `subset` / `unique_values` / `dimensions`).
`render_template` coerces raw frames ndarrays for you; you only construct
providers (or implement the protocol) when you go through `FigureGenerator`
directly.

See [Providers](provider.md) for the protocol, the `DataFrameProvider` and
`DatasetProvider` implementations, and the selector forms.

---

## Legacy entry & deprecations

The former root-level names still resolve, but access to the legacy symbols
emits an **import-time** `DeprecationWarning` (once per symbol per process);
`render_template_legacy` and `legacy_adapter` are importable without a warning
and warn at **call time**. All are removed no earlier than geofig-engine >=
1.0.0.

| Deprecated name | Recommended replacement | Warning |
| --- | --- | --- |
| `Dataset` | raw `DataFrame` + `DataFrameProvider(df)`, or `DatasetProvider` | import-time |
| `Dimension` | geodata metadata (provider `dimensions(column)`) | import-time |
| `DimensionSelector` / `ColumnSelector` | plain column names + `provider.resolve(selector)` | import-time |
| `IteratorEngine` | `provider.expand(iterators)` | import-time |
| `FigureEngine` | `FigureGenerator` + `render_template` | import-time |
| `render_template_legacy` | `render_template` (returns `list[Figure]`) | call-time |
| `legacy_adapter` | native `*_builder` keys via `get_template` / `render_template` | call-time |

`geofig_engine.engine` still exports `EngineConfig` and `FigureEngine` for the
legacy path; only the root-level names route through the warning shims, so
`from geofig_engine import render_template` stays warning-free.

---

*Next: [core.md](core.md) · [provider.md](provider.md) · [templates.md](templates.md) · [renderers.md](renderers.md) · [serialize.md](serialize.md) · [data.md](data.md) · [io.md](io.md)*