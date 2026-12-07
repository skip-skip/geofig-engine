# API Reference — Templates

Templates bundle a configured set of [`Layer`](core.md#layers--specs)s, a
default settings dict, and (optionally) a coordinate system + name. The
**native `*_builder` functions are the source of truth**: all ten legacy keys
are seeded directly into the [`TEMPLATES` registry](engine.md#templates-registry)
and render through `render_template` without an adapter. `FigureTemplate` and
the scalar/spec-builder functions below remain supported as **compatibility
surfaces**; the factories delegate to the same native builders.

```python
from geofig_engine.templates import (
    FigureTemplate,
    bivariate, boxplot_with_points,
    histogram, histogram_builder,
    timeseries, timeseries_builder,
    pie, pie_builder, radar, radar_builder,
    isotope, isotope_builder,
    npr_nnp, npr_nnp_builder,
    anp_agp, anp_agp_builder,
    nagph_nag, nagph_nag_builder,
    build_piper_specs, piper_builder,
    plot_stiff, stiff_builder,
    triaxis_builder,
)
```

## Contents

- [FigureTemplate (compatibility surface)](#figuretemplate-compatibility-surface)
- [Template-declared mapping contract](#template-declared-mapping-contract)
- [Native builders](#native-builders)
- [Triaxis](#triaxis)
- [Generic templates](#generic-templates)
- [Pie & radar](#pie--radar)
- [Hydrogeochemical templates](#hydrogeochemical-templates)
- [Spec builders](#spec-builders)

---

## FigureTemplate (compatibility surface)

`FigureTemplate` objects are still accepted directly by `render_template` and
are adapted via `recipe_from`; prefer the native builders or registry keys for
new code.

```python
@dataclass(frozen=True)
class FigureTemplate:
    layers: list[Layer]
    default_settings: dict[str, Any] = {}
    coord: Coord = CoordCartesian()
    name: str = "custom"
```

`__post_init__` raises `ValueError` if `layers` is empty, `TypeError` if a
layer isn't a `Layer`, if `default_settings` isn't a dict, or if `coord` isn't
a `Coord`.

Usage via `render_template` (key form — the factory set is registered in
[`TEMPLATES`](engine.md#templates-registry)):

```python
from geofig_engine import render_template

figures = render_template(
    data=df,                                    # raw DataFrame is fine
    template="bivariate",                       # registry key
    mapping={"x": "x", "y": "y"},
    settings={"figsize": (8, 6)},   # merged OVER template defaults
)
```

or equivalently with a constructed template object:

```python
figures = render_template(
    data=df,
    template=bivariate(mapping={"x": "x", "y": "y"}),
    settings={"figsize": (8, 6)},
)
```

`mapping`/`settings`/`coord` passed to `render_template` are merged **over**
the template's defaults (per-layer mapping override: only channels already
bound to a string source are remapped).

Registry templates that publish a mapping description reject keys no declared
field or proxy resolves to, naming the template and listing the accepted
canonical, qualified, and proxy keys. This surfaces a stray channel such as
`bivariate` + `style` instead of silently dropping it. `FigureTemplate` and
custom `Layer` mappings keep their permissive pass-through, and shared mappings
such as `boxplot_with_points` still bind across all their layers.

---

## Template-declared mapping contract

Mapping channels are declared by the template, not inherited from the layers it
builds. A template's `mapping_fields` is the contract: a canonical key declared
once binds globally and is applied to every layer already bound to that source,
so shared channels (for example a line layer and a point layer consuming the
same `x`/`y`/`color` fields) are declared a single time.

`layer=` names the field's primary owner and forms `qualified_key`
(`layer.key`); it is a qualifier/owner hint, **not** an inheritance hook. The
resolver does not walk a template's layers to derive fields, and declaring a
channel does not by itself make a layer consume it — the builder must forward
it.

Per-layer inheritance was rejected. Deriving fields from every layer's `Geom`
channels would declare the same canonical key twice (two point layers), raise
`ambiguous mapping`, and force every caller onto `layer.key`. Composite plans
are worse: `piper` keeps its point layers in `spec.children`, while layer-scoped
overrides only walk the top-level `recipe.layers`, so duplicated per-child keys
would fail with `mapping refers to unknown layer(s)`. Declaring the same
canonical key on multiple layers (schema v3) therefore stays an opt-in
exception, used only when a template deliberately scopes identical keys.

Audit rule: declare a channel only when the builder/stat actually forwards it.
A `Geom` optional channel is not sufficient evidence — `histogram`'s `width` is
the stat's bin width, `pie`'s `x`/`y`/`width`/`label` are stat outputs (with
`x`/`theta` and `y`/`r` user-facing inputs), and the `bar`/`box` `label`
channel is not consumed by the handlers.

`mapping.allow_additional` is **reserved/informational**: unknown keys are
rejected for every described template even when it is `True`, because the
resolver does not consult it. It is not a pass-through switch; accepting
unknown keys silently would hide typos. Declare a field (or reach the template
through a `FigureTemplate`/custom `Layer`) to bind a new channel.

---

## Native builders

The eight layer-recipe builders seeded for the legacy factory keys share this
call shape:

```python
builder(mapping=None, settings=None, **kwargs) -> TemplateRecipe
```

`render_template(key, ...)` passes `mapping` and `settings` only. When calling
a builder directly through `get_template(key)`, the listed template kwargs may
be passed as `**kwargs` instead of flat `settings` entries. Renderer settings
(`figsize`, `title`, `grid`, axis/label keys, …) always merge into
`default_settings`.

| Builder | Effective template parameters | Flat `settings` keys | Default settings |
| --- | --- | --- | --- |
| `histogram_builder` | `bins=10`, `density=False`, `cumulative=False`, `scales=None` | `bins`, `density`, `cumulative` | `{"figsize": (10, 6), "xscale": "linear", "yscale": "linear", "grid": True}` |
| `pie_builder` | `show_percent=False`, `show_count=False`, `show_name=True`, `sort=False` | `show_percent`, `show_count`, `show_name`, `sort` | `{"figsize": (8, 8), "grid": False, "polar_tick_labels": True, ...}` |
| `radar_builder` | `fill=True`, `fill_alpha=0.7`, `shared_axes=True` | `fill`, `fill_alpha`, `shared_axes` | `{"figsize": (8, 8), "grid": True, "polar_tick_labels": True, ...}` |
| `timeseries_builder` | `scales=None` | — | `{"figsize": (10, 6), "time_format": "%Y-%m-%d", "grid": True, ...}` |
| `isotope_builder` | `scales=None`, `functions=None`, `auto_filter=True` | `functions`, `auto_filter` | `{"figsize": (10, 6), "grid": True, ...}` |
| `npr_nnp_builder` | `npr_crit=3`, `nnp_crit=20`, `scales=None` | `npr_crit`, `nnp_crit` | `{"figsize": (8, 8), "title": "NPR vs NNP — ARD Classification", ...}` |
| `anp_agp_builder` | `scales=None` | — | `{"figsize": (8, 8), "title": "ANP vs AGP — Classification", ...}` |
| `nagph_nag_builder` | `scales=None` | — | `{"figsize": (8, 6), "title": "NAG pH vs NAG — Classification", ...}` |

Each builder fills a default `x`/`y` mapping stub so its registry key works
without a user mapping; a supplied `mapping` overrides those stubs. The eight
factory functions for these legacy keys call the builders with
`_legacy_factory=True` and wrap the result in a `FigureTemplate`, preserving
the original mapping validation (for example, `histogram()` still requires
`mapping["x"]`).

For machine-readable mapping requirements, use
[`describe_template`](engine.md#describetemplatetemplate--describetemplates)
rather than scraping these tables; this documentation remains the human-facing
contract.

---

## Triaxis

### `triaxis_builder(mapping=None, settings=None)`

The generic three-slot builder seeded as the `triaxis` registry key. It binds
mapping slots `x` / `y` / `z` (each a column name or a sequence of column names
summed per row) into a `StatTriaxisFractions` stat and projects the normalized
fractions with `CoordTriaxis` onto a local equilateral triangle. The stat outputs
canonical `x` / `y` / `z`, so the layer requires no domain-specific channel
names.

| Param | Type | Description |
| --- | --- | --- |
| `mapping` | `dict[str, SourceType] \| None` | Slots `x` / `y` / `z` (defaults to same-named columns) plus the optional point visual channels `color`, `marker`, `size`, and `alpha`. The `a` / `b` / `c` proxies normalize to `x` / `y` / `z` before the builder runs. |
| `settings` | `dict[str, Any] \| None` | Renderer settings; `grid_step` / `tick_step` control the triangle grid and tick spacing (defaults reproduce 20/40/60/80). `grid: false` hides the interior grid lines, and `zlabel` overrides the right-edge (z-slot) label. |

`color`, `marker`, `size`, and `alpha` bind on the point layer (qualified keys
`point.color`, `point.marker`, `point.size`, `point.alpha`); an out-of-range
`alpha` column is normalized to `0..1`. A mapping-less build
produces `visual_mapping == {"x", "y", "z"}`; only channels present in the
effective mapping are forwarded.

`settings={"zlabel": "K"}` overrides only the right-edge (z-slot) label; the
x/y edge labels stay `x` / `y` (cartesian `xlabel`/`ylabel` are unaffected).
`settings={"grid": False}` removes the interior grid lines while keeping the
triangle outline, tick labels, edge labels, and optional axis arrows.

**Defaults:** `{"figsize": (7, 7), "grid": True}`, `coord=CoordTriaxis()`, and
mapping `{"x": "x", "y": "y", "z": "z"}`.

```python
from geofig_engine import render_template

render_template(df, "triaxis")                                   # x / y / z columns
render_template(df, "triaxis", mapping={"a": "ca", "b": "mg", "c": "na"})
render_template(df, "triaxis", mapping={"x": ["ca", "mg"], "y": "na", "z": "k"})
```

Plane placement (offset / scale / rotation) is not a coord concern: compose the
spec with a `LinkTransform` when embedding the triangle in a larger figure. See
[`CoordTriaxis`](core.md#coords).

---

## Generic templates

The factory functions in this section are compatibility wrappers. Their
outputs are unchanged; see [Native builders](#native-builders) for the
registry path.

### `bivariate(mapping=None, scales=None)`

Scatter template (`GeomPoint` + `StatIdentity`, `coord=CoordCartesian`).

| Param | Type | Description |
| --- | --- | --- |
| `mapping` | `dict[str, SourceType] \| None` | Mapping to forward to the point layer (e.g. `x`, `y`, `color`, `marker`). |
| `scales` | `dict[str, Scale] \| None` | Per-channel scales passed to the point layer. |

**Defaults:** `{"figsize": (10, 6), "xscale": "linear", "yscale": "linear", "y2scale": "linear", "grid": True}`.

### `boxplot_with_points(mapping=None, scales=None, box_width=0.8, jitter_width=0.08, point_size=8, point_alpha=0.4, sort_mode="none", smush=False, showfliers=True, showmeans=False, show_n=False, min_box_n=1)`

Composes two layers sharing the same `x`/`y`/`color` mapping: a `GeomBox`
boxplot layer and a `GeomPoint` jittered point layer (dodged to the box
positions). See `GeomBox`/`GeomPoint` in [core](core.md#geoms) for the
parameters.

`style`, `width`, and `alpha` accept a column or constant on the box layer:
`width` overrides `box_width` per box (dodge scaling kept), `style` sets the
box/median/whisker/cap linestyles, and `alpha` sets the patch alpha (an
out-of-range `alpha` column is normalized to `0..1`). The point
layer keeps its own per-point alpha; it ignores `width`/`style`.

`marker` and `size` bind on the overlaid point layer (qualified keys
`point.marker`, `point.size`): `marker` chooses the glyph per point and `size`
overrides `point_size`. The box layer ignores both. A categorical `x` is still
rejected by the point layer's jitter (pre-existing limitation).

**Defaults:** `{"figsize": (10, 6), "xscale": "linear", "yscale": "linear", "grid": True}`.

### `timeseries(mapping=None, scales=None)`

Line + point template using `GeomLine` and `GeomPoint`, sharing `mapping` and
`scales`.

`style`, `width`, and `alpha` accept columns on the line layer and are drawn
per segment (each series becomes a `LineCollection`); constants keep the plain
`Line2D` output. Out-of-range `alpha` columns are normalized to `0..1` before
segments are built. See
[renderers — column-bound channels](renderers.md#column-bound-channels).
Because one mapping reaches both layers, `color` and `alpha` also apply to the
point layer even though their field owner is `line`.

**Defaults:** `{"figsize": (10, 6), "xscale": "linear", "yscale": "linear", "y2scale": "linear", "time_format": "%Y-%m-%d", "grid": True}`.

### `histogram(mapping=None, scales=None, bins=10, density=False, cumulative=False)`

Bar histogram (`GeomBar` + `StatBin` on `mapping["x"]`).

| Param | Type | Description |
| --- | --- | --- |
| `mapping` | `dict[str, SourceType] \| None` | Must include `x`; may include `color` and `alpha` (forwarded to the `StatBin`; an out-of-range `alpha` column is normalized to `0..1`). |
| `scales` | `dict[str, Scale] \| None` | Per-channel scales. |
| `bins` | `int \| str` | Bin count (or binning spec) for `StatBin`. |
| `density` | `bool` | Density-weighted histogram. |
| `cumulative` | `bool` | Cumulative counts. |

**Raises:** `ValueError` if `mapping["x"]` is missing.

**Defaults:** `{"figsize": (10, 6), "xscale": "linear", "yscale": "linear", "grid": True}`.

---

## Pie & radar

### `pie(mapping=None, show_percent=False, show_count=False, show_name=True)`

Pie template (`GeomBar` + `StatPie`, `coord=CoordPolar(theta="x")`). The mapped
`theta` column controls the slice angles and the optional `r`/`y` column is the
genuine polar radius.

| Param | Type | Description |
| --- | --- | --- |
| `mapping` | `dict[str, SourceType] \| None` | Must include `x` (or the `theta` proxy); may include optional `y` (or the `r` proxy), `color`, and `alpha`. |
| `show_percent` | `bool` | Append `NN.N%` to slice labels. |
| `show_count` | `bool` | Append `n=N` to slice labels. |
| `show_name` | `bool` | Include the key text in slice labels. |

**Slice semantics.** One slice is emitted per unique combination of the
categorical `theta` column (when categorical) and each column-bound `color`/
`alpha` source, in first-occurrence order. A slice's weight is the summed
numeric theta (or the non-null row count for categorical theta); its angular
width is `2π · S_i / Σ S`, its center is the width midpoint, and its radius is
the theta-weighted mean of the non-null `r` values (plain mean for categorical
theta or a zero theta total, `1.0` when no radius is supplied). The rendered
area `½ · r² · w` is the Riemann midpoint approximation of `∫ ½ r(θ)² dθ`.
`sort=True` (flat setting / builder keyword) reorders slices by weight descending.

**Visual channels.** `color` and `alpha` accept a column (which also forms the
slice key) or a constant (decoration only). With no `color` mapping, slices keep
the palette-per-slice `color="label"` behaviour. `width` is the derived angular
width and is not user-mappable.

**Raises:** `ValueError` if `x`/`theta` is missing from `mapping`, a numeric
theta value is negative or non-finite, the theta total is not positive, or a
grouping column is named `x`/`y`/`width`/`label` (it would collide with a stat
output).

**Defaults:** `{"figsize": (8, 8), "xscale": "linear", "yscale": "linear", "grid": False, "hide_spine": True, "hide_angular_ticks": True, "hide_radial_labels": True, "hide_radial_ticks": True, "polar_tick_labels": True, "xlabel": "", "ylabel": ""}`.

### `radar(mapping=None, fill=True, fill_alpha=0.7, shared_axes=True)`

Radar/star template (`GeomArea` + `GeomLine` with `StatRadar`,
`coord=CoordPolar(theta="x")`, `ScaleNormalize` on `y`).

| Param | Type | Description |
| --- | --- | --- |
| `mapping` | `dict[str, SourceType] \| None` | Must include `x` (axis/category) and `y` (value); may include `color` and the line visual channels `style`, `width`, and `alpha` (qualified keys `line.style`, `line.width`, `line.alpha`). |
| `fill` | `bool` | Draw the filled area layer (plus the line layer). |
| `fill_alpha` | `float` | Area fill opacity. |
| `shared_axes` | `bool` | Passed to `StatRadar`. |

Column values for `style`/`width`/`alpha` resolve to per-segment linestyles,
widths, and alphas through the shared resolvers (out-of-range `alpha` columns
are normalized to `0..1`); constants keep the plain
`Line2D` output. The area layer always receives only the constant `fill_alpha`,
so a mapped `alpha` never changes the fill.

**Raises:** `ValueError` if `x` or `y` is missing from `mapping`.

**Defaults:** `{"figsize": (8, 8), "xscale": "linear", "yscale": "linear", "grid": True, "hide_spine": True, "hide_angular_ticks": True, "polar_tick_labels": True, "xlabel": "", "ylabel": ""}`.

---

## Hydrogeochemical templates

These prepend reference/annotation layers to a final data point layer and
stamp hydrogeochemical default settings. The point layer takes the provided
`mapping`/`scales`; the reference layers use constant mappings. A mapped
`alpha` column or constant applies to the data points (out-of-range values are
normalized to `0..1`); the reference layers only accept a constant `alpha`.

### `npr_nnp(mapping=None, npr_crit=3, nnp_crit=20, scales=None)`

ARD classification: NPR vs NNP. Layers: `GeomVSpan` + `GeomHSpan` shaded
regions, two `GeomAbline` criteria lines, three `GeomText` region labels, and
the data `GeomPoint` layer (`zorder=10`).

| Param | Type | Description |
| --- | --- | --- |
| `mapping` | `dict[str, SourceType] \| None` | Data point mapping (e.g. `x="NPR", y="NNP"`). |
| `npr_crit` | `float` | NPR criterion value (vertical half-width / annotations). |
| `nnp_crit` | `float` | NNP criterion value (horizontal half-width / annotations). |
| `scales` | `dict[str, Scale] \| None` | Scales for the point layer. |

**Defaults:** `{"figsize": (8, 8), "title": "NPR vs NNP — ARD Classification", "grid": True, "xlabel": "NPR (Neutralisation Potential Ratio)", "ylabel": "NNP (Net Neutralisation Potential)"}`.

### `anp_agp(mapping=None, scales=None)`

ANP vs AGP classification. Layers: four labeled `GeomAbline` ratio lines
(NP:AP 1:1–4:1) with `GeomText` labels, three region `GeomText` labels, and the
data `GeomPoint` layer.

**Defaults:** `{"figsize": (8, 8), "title": "ANP vs AGP — Classification", "grid": True, "xlabel": "AGP (Acid Generation Potential)", "ylabel": "ANP (Acid Neutralisation Potential)"}`.

**Requires:** `mapping` with `x`/`y` for the point layer.

### `nagph_nag(mapping=None, scales=None)`

NAG pH vs NAG classification (reference lines at NAG pH 4.5 and 18.14 kg
H₂SO₄/t with four region labels and two boundary annotations).

**Defaults:** `{"figsize": (8, 6), "title": "NAG pH vs NAG — Classification", "grid": True, "xlabel": "NAG pH", "ylabel": "NAG (kg H₂SO₄/t)"}`.

**Requires:** `mapping` with `x`/`y` for the point layer.

### `isotope(mapping=None, scales=None, functions=None, auto_filter=True)`

Isotope plot: `GeomFunctionLine` reference layers from the geom preset
registry plus a `GeomPoint` data layer. See [data](data.md) for the registry.

| Param | Type | Description |
| --- | --- | --- |
| `mapping` | `dict[str, SourceType] \| None` | Data point mapping (e.g. `x="δ18O", y="δD"`). |
| `scales` | `dict[str, Scale] \| None` | Scales for the point layer. |
| `functions` | `Sequence[str] \| None` | Explicit preset IDs to load; `None` + `auto_filter=True` loads all `water_isotope`/`function_line` presets. |
| `auto_filter` | `bool` | When `functions is None` and `auto_filter=True`, include all applicable presets; if `auto_filter=False`, no reference layers are added. |

**Validation:** each requested preset must have `category == "water_isotope"`,
use only `function_line` geoms, and expose the required variable `x`.
Violations raise `ValueError`.

**Defaults:** `{"figsize": (10, 6), "xscale": "linear", "yscale": "linear", "grid": True}`.

---

## Spec builders

`piper` and `stiff` are inherently composite linked-axes figures. Both now
return a unified `TemplateRecipe`: `piper` uses three `ChildPlan`s (the cation
and anion triangles are `StatTriaxisFractions` + `CoordTriaxis` layers and the
diamond consumes `StatIonFractions`' `dia_anion_pct` / `dia_cation_pct` outputs
through a `CoordCartesian` child), while `stiff` uses one `DerivedStep` with
`StatStiffVertices` plus ordinary polygon and divider layers. Both keys run
through the same unified `build_recipe_specs` path; the resulting
[`FigureSpec`](core.md#layers--specs) objects then follow the normal
renderer/legend/savedir path. When built through a registry key, the parent
spec and its children all carry `template_name` equal to that key; a direct
recipe object keeps `"custom"`. These keys declare `capabilities.iterators =
False` and `capabilities.facet = False`, so the unified build path rejects
`iterators` / `facet` with a `ValueError` from declared metadata (no
recipe-type wording), and the renderer reports facet-with-children as a
template-named capability error. The scalar/spec-builder functions at the end
of this section remain direct compatibility entry points.

### `piper_builder(mapping=None, settings=None, **_) -> TemplateRecipe`

| Flat `settings` key | Default | Description |
| --- | --- | --- |
| `left_tri` | `("Ca", "Mg", "Na+K")` | Cation channels `(apex, bottom-left, bottom-right)`. |
| `right_tri` | `("HCO3", "SO4", "Cl")` | Anion channels. |
| `title` | `"Piper Diagram"` | Figure title. |
| `labels` | `None` | Channel → display-label overrides (charge-bearing mathtext by default). |
| `axis_label_policy` | `"parallel"` | `"parallel"` or `"upright"` ion/diamond label rotation. |
| `fontsize` | `None` | Generic font fallback on the parent and three children. |
| `point_size` | `None` | Constant marker size on the point layers. |

The frame must contain the six ion columns (or the columns named by
`left_tri` / `right_tri`). `mapping` may add visual channels such as `color`,
`marker`, or `alpha`; an `alpha` column is applied per point in every one of
the three point layers, with out-of-range values normalized to `0..1`.

### `stiff_builder(mapping=None, settings=None, **_) -> TemplateRecipe`

| Flat `settings` key | Default | Description |
| --- | --- | --- |
| `title` | `""` | Figure title. |
| `figsize` | `(6, 6)` | Figure size. |
| `fontsize` | `None` | Generic font fallback; omitted by default. |

The frame must be a **one-row** `pd.DataFrame` with columns `ca`, `mg`,
`na_k`, `cl`, `hco3`, `so4` (values in meq/L). The one-row rule is declared as
`data_row_count={"exact": 1}` (and repeated on the ion data requirement), so a
multi-row frame raises the shared data-contract `ValueError` before any
template-specific work; missing ion columns also raise `ValueError`.

`StatStiffVertices` derives the polygon/divider geometry. `settings_from_data()`
then computes `xlim`, `ylim`, `tick_step`, `y_tick_labels`, and `secondary_y`
from the row. Precedence is `template defaults < user settings < data-derived
structural settings` for those structural keys; presentation keys (`title`,
`figsize`, `fontsize`) always keep the user's value.

### `build_piper_specs(data, left_tri=("Ca", "Mg", "Na+K"), right_tri=("HCO3", "SO4", "Cl"), mapping=None, title="Piper Diagram", labels=None, axis_label_policy="parallel", fontsize=None, point_size=None)` (compatibility)

Builds a Piper diagram using linked axes. Returns a single-element `list` of
`FigureSpec`: a parent cartesian axis (the diamond, world space) with three
children — the cation triangle (`CoordTriaxis`, left-handed, scale 0.5, fed by
`StatTriaxisFractions`), the anion triangle (`CoordTriaxis`, right-handed,
mirrored + translated), and the diamond (`CoordCartesian`, `LinkTransform`
rotate 45° + scale + translate) with two `SecondaryAxis` declarations for the
cation/anion percentage scales. It delegates to the unified
`build_template_specs` path over the `piper_builder()` recipe.

| Param | Type | Description |
| --- | --- | --- |
| `data` | `pd.DataFrame` | Must contain the ion columns in `left_tri` and `right_tri` (meq/L — no unit conversion). |
| `left_tri` | `tuple[str, str, str]` | Cation channels `(apex, bottom-left, bottom-right)` reading order. |
| `right_tri` | `tuple[str, str, str]` | Anion channels (mirrored for right-handed reading). |
| `mapping` | `dict[str, SourceType] \| None` | Passthrough visual channels (`color`, `marker`, …) applied to all four sub-plots. Values may be column names or `pd.Series`. |
| `title` | `str` | Figure title. |
| `labels` | `dict[str, str] \| None` | Channel → display label overrides (defaults provide charge-bearing mathtext, e.g. `$Ca^{++}$`). |
| `axis_label_policy` | `"upright" \| "parallel"` | Rotation of axis labels (ternary ion names + diamond titles). Default `"parallel"`. |
| `fontsize` | `float \| None` | Generic font-size fallback on the parent and all three children; omitted by default. |
| `point_size` | `float \| None` | Constant marker size on the three point layers; omitted by default. A `size` channel in `mapping` wins. |

**Raises:** `ValueError` if `axis_label_policy` is invalid or if any ion column
is missing from `data`.

### `plot_stiff(ca, mg, na_k, cl, hco3, so4, title="", figsize=(6, 6), fontsize=None)` (compatibility)

Builds a single stiff-diagram `FigureSpec` from one water analysis.

| Param | Type | Description |
| --- | --- | --- |
| `ca`, `mg`, `na_k`, `cl`, `hco3`, `so4` | `float` | Concentrations in meq/L (takes the max, picks a "nice" tick max from the built-in ladder). |
| `title` | `str` | Figure title. |
| `figsize` | `(float, float)` | Figure size. |
| `fontsize` | `float \| None` | Generic font-size fallback; omitted by default. |

Returns a `FigureSpec` with a `GeomPolygon` (filled, light blue, black
1.5-width edge) and a dashed `GeomLine` divider at x=0, plus `settings` that
declare named y ticks (`Mg²⁺`, `Ca²⁺`, `Na⁺+K⁺`), a `secondary_y` axis
(`SO₄²⁻`, `HCO₃⁻`, `Cl⁻`), absolute tick labels, and majortick styling.

---

## Front-service metadata

A front-service can discover the per-template mapping contract without data or
rendering:

```python
from geofig_engine import describe_template

fields = describe_template("site_map")["template"]["mapping"]["fields"]
```

The seeded keys declare their contracts explicitly, so this call is fast and
side-effect-free. Notable declarations:

- `bivariate`, `boxplot_with_points`, and `timeseries` expose `x`/`y` as required
  with `"x"`/`"y"` defaults plus optional visual channels.
- `triaxis` exposes required `x`/`y`/`z` slot inputs plus the optional point
  channels `color`, `marker`, `size`, and `alpha` (qualified keys `point.*`).
- `histogram` exposes only `x`, `color`, and `alpha`; bin-derived `y`/`width`
  channels are deliberately hidden.
- `pie` exposes required `x` (theta, proxy `theta`) and optional `y` (radius,
  proxy `r`) plus the `color` and `alpha` column-or-constant channels; it keeps
  `allow_additional=False`. `radar` adds the line channels `style`, `width`,
  and `alpha` on layer `line`. These are accepted by
  `mapping={"theta": ..., "r": ...}` and normalized to `x` / `y` before the
  builder runs.
- `site_map` exposes point `marker` (proxy `shape`, translated to the site-point
  `shape` channel), `size`, and `alpha`; `particle_overlay` exposes point
  `marker` and `alpha`. Both publish auto-detection `candidates` for coordinate,
  group, label, boundary, image, class, and area columns.
- Column-bound `alpha` accepts any numeric scale: values already inside `0..1`
  pass through, anything else is min-max scaled across the layer's finite
  values (minimum → fully transparent, maximum → opaque), and constants
  outside the range clip to the nearest bound. Missing values stay opaque. A
  non-numeric `alpha` column is ranked in first-occurrence order onto a linear
  `0.1..1.0` ramp. The legend's continuous `alpha: <column>` blocks use the same
  normalized/ramped values, so the block matches the rendered alphas.
- A non-numeric `size` column on a point layer (`triaxis`,
  `boxplot_with_points`, `site_map`, `particle_overlay`) is ranked in
  first-occurrence order onto the `SIZE_RAMP` marker-area range `20..200`
  points²; a single category takes `200` and missing values fall back to the
  handler default. Numeric `size` values pass through unchanged and remain
  non-selectable in legends.
- `piper` exposes required data columns plus visual mapping fields
  (`color`, `marker`, `size`, `alpha`) with `recipe="template"`; `stiff` now
  also reports `recipe="template"`, `complete=true`, and `data.row_count =
  {"exact": 1}` while exposing no misleading layer mappings. Both disable
  iterator/facet capabilities.

### Mapping proxy catalog

Templates may publish template-scoped aliases on a canonical mapping key via
`mapping_field(..., proxies=(...))` and declare the owning layer with
`mapping_field(..., layer=...)`. A proxy is accepted in `mapping=` and
normalized to its owning field before the builder runs; canonical keys remain
valid, so existing callers are unaffected. The same proxy may mean different
things in different templates — `value` is `x` for `histogram` but `y` for
`timeseries` and `boxplot_with_points`. Names are case-sensitive, notably
`d18O` / `dD`.

| Template | Canonical field | Proxy name(s) |
| --- | --- | --- |
| `isotope` | `x` | `d18O` |
| `isotope` | `y` | `dD`, `deuterium` |
| `timeseries` | `x` | `time`, `date` |
| `timeseries` | `y` | `value` |
| `site_map` | `x` | `longitude`, `lon`, `easting` |
| `site_map` | `y` | `latitude`, `lat`, `northing` |
| `site_map` | `marker` | `shape` |
| `boxplot_with_points` | `x` | `group` |
| `boxplot_with_points` | `y` | `value` |
| `histogram` | `x` | `value` |
| `anp_agp` | `x` | `agp` |
| `anp_agp` | `y` | `anp` |
| `npr_nnp` | `x` | `npr` |
| `npr_nnp` | `y` | `nnp` |
| `nagph_nag` | `x` | `nag_ph` |
| `nagph_nag` | `y` | `nag` |
| `particle_overlay` | `x` | `centroid_x` |
| `particle_overlay` | `y` | `centroid_y` |
| `particle_overlay` | `class` | `particle_class` |
| `particle_overlay` | `area` | `particle_area` |

`pie` / `radar` (`theta` / `r`) are part of the same mechanism and are listed in
[engine.md](engine.md#describetemplatetemplate--describetemplates). Proxies do
not change renderer, coord, stat, or data-requirement behavior. Supplying both a
proxy and its canonical key, or two proxies for one key, raises `ValueError`.

### Layer-qualified keys

Every mapping field also publishes `qualified_key` = `layer.key`, or the plain
canonical key when no layer is declared. When several layers legitimately reuse
the same canonical name, bind each one with its qualified key or one of its
proxies; the bare canonical key raises `ValueError` naming the available
qualified keys and proxies. Supplying a qualified key and a proxy for the same
field also raises `ValueError`. Descriptors use template-description schema
version 3.

See [engine.md](engine.md#describetemplatetemplate--describetemplates) for the
full envelope and field schema.

---

*Next: [core.md](core.md) · [engine.md](engine.md) · [provider.md](provider.md) · [renderers.md](renderers.md) · [serialize.md](serialize.md) · [data.md](data.md) · [io.md](io.md)*