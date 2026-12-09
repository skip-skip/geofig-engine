# Changelog

All notable changes to `geofig-engine` are documented here. Versioning follows
the policy in `ARCHITECTURE.md` `## Versioning`: version authority is
`pyproject.toml` `[project] version`; a version bump is its own explicit
commit. Deprecations are introduced in MINOR releases and removed **no earlier
than the next MAJOR** (>= 1.0.0).

## [v0.9.0] - 2026-12-09

### Added

- **Bokeh renderer backend** (Phase 26): `render_template(...,
  renderer_name="bokeh")` and `get_renderer("bokeh")` return Bokeh models — a
  `Figure`, or a `GridPlot` for `FacetWrap` / `FacetGrid` specs — over the same
  resolved `FigureSpec` / `LayerSpec` contract as matplotlib.
  `available_renderers()` lists `["matplotlib", "bokeh"]` and Bokeh is imported
  lazily, so a core install never loads it. Supported surface:
  `CoordCartesian`, `CoordFlipped`, and `CoordFixed(ratio=1.0)`; the cartesian
  geoms plus `box` / `violin`; native legends with
  `settings["bokeh"]["legend_click"]` (default `"mute"`); a default-on
  `HoverTool` (opt out with `settings={"bokeh": {"hover": False}}`); and
  `settings["bokeh"]` `width` / `height` / `tools` / `sizing_mode` /
  `resources`. `savedir` writes one `.html` document per figure with no separate
  legend file (`BokehRenderer.default_suffix` is `"html"`). Polar / ternary /
  geo coords, linked children, contour / image-inset / particle overlays, and
  the matplotlib-only tick/annotation policies raise `NotImplementedError`
  naming the feature. New optional extras: `bokeh` and `panel`; `bokeh>=3.4`
  also joins `dev` and `full`. No matplotlib output change.
- **Categorical `alpha` and `size` ramps**: a non-numeric `alpha` column no
  longer raises `ValueError`. Unique values are ranked in first-occurrence order
  and mapped onto a linear `0.1..1.0` ramp (a single category takes `1.0`,
  missing values stay opaque). `size` gains a resolver
  (`resolve_size_values`) with the same ranking rule over the new `SIZE_RAMP`
  marker-area range `20..200` points² (a single category takes `200`, missing
  values fall back to the handler default), wired into `point` and
  `site_point`. Numeric input is unchanged, non-numeric constants still raise,
  and `GeomText`'s font-size `size` stays numeric-only. Legends and the
  `alpha: <column>` continuous block share the resolver, so plot alphas and
  legend samples agree.

### Changed

- **Breaking: `pie` uses a genuine polar radius** (Phase 25.3). The `pie`
  template now builds a new `StatPie` (`name="pie"`) instead of `StatSum`: the
  mapped `theta`/`x` column drives slice angles (`w_i = 2π · S_i / Σ S`, with
  `S_i` the summed numeric theta or the non-null row count for categorical
  theta) and the optional `r`/`y` column is the real polar radius (default
  `1.0`). Slices are keyed by the categorical `theta` plus each column-bound
  `color`/`alpha` source in legend precedence order, and each radius is the
  theta-weighted mean of its non-null values (plain mean for categorical theta
  or a zero theta total). The rendered wedge area `½ · r² · w` is a midpoint
  Riemann approximation of `∫ ½ r(θ)² dθ`. `y` is now optional, `color` and
  `alpha` are `column_or_value` mappings, and the `Radius (r)` metadata is
  accurate. `StatSum` is unchanged so previously serialized specs keep their
  behavior; `radar`, `StatPieLabels`, and the legend channel model are
  untouched. No new template key and no opt-in setting — `pie` changes in
  place.

## [v0.8.4] - 2026-12-04

### Changed

- **Alpha auto-normalization**: column-bound and constant `alpha` values outside
  `0..1` no longer raise `ValueError`. Values already inside the range pass
  through unchanged; anything else is min-max scaled across the finite values
  (smallest → `0.0`, largest → `1.0`), a constant out-of-range value clips to
  the nearest bound, and missing values stay opaque (`1.0`). Renderers and the
  legend share `resolve_alpha_values`, so rendered alphas and `alpha: <column>`
  continuous blocks always agree. The API reference documents the rule and
  the legend parity in `core`, `renderers`, and `templates`.

## [v0.8.3] - 2026-12-04

### Added

- **Template mapping contract and complete point-channel coverage** (Phase
  24.1): templates now declare every visual channel their builders forward, so
  the audited gaps resolve instead of raising `unknown mapping key`. `triaxis`
  exposes and forwards point `marker`, `size`, and `alpha` (alongside `color`);
  `boxplot_with_points` exposes point `marker` and `size`; `radar` exposes and
  forwards line `style`, `width`, and `alpha` (the area fill stays `fill_alpha`);
  `site_map` exposes point `marker` (proxy `shape`, translated to the site-point
  `shape` channel), `size`, and `alpha`; `particle_overlay` exposes point
  `marker` and `alpha` while `size` remains the stat's `area` channel. Docs now
  state the template-declared mapping contract (shared channels declared once;
  per-layer inheritance rejected because it forces ambiguous canonical keys and
  cannot reach child-plan layers; schema-v3 per-layer declaration is the opt-in
  exception), the declare-only-what-is-forwarded audit rule, and that
  `mapping.allow_additional` is reserved/informational. No resolver,
  `MappingField`, or schema-version changes; canonical keys remain unique across
  every seeded template.
- **Triaxis z-slot label** (Phase 24.3): the `triaxis` template accepts an
  optional `zlabel` setting that overrides the right-edge (z-slot) label on the
  `CoordTriaxis` while the x/y edge labels keep their `x` / `y` defaults.
  Cartesian `xlabel`/`ylabel` are unaffected; the setting is builder-scoped, so
  there is no `AxisFormat` or coord-schema change and default rendering is
  unchanged.

### Fixed

- **Datetime x in varying-line rendering** (Phase 24.2): `_draw_varying_lines`
  now normalizes x/y through a date-aware `_axis_values()` helper, converting
  `datetime64` (naive or timezone-aware) inputs with `matplotlib.dates.date2num`
  before building `LineCollection` segments. This fixes the `OverflowError` /
  affine-transform failure (`int too big to convert`) and the timezone-aware
  `TypeError` that occurred when a `timeseries`/line rendered column-bound
  `alpha`, `width`, or `style` on a datetime x-axis. Numeric axes are unchanged.
  The `render_boundary` `dtype=float` coercion is audited as the only other x/y
  float coercion and is intentional (lon/lat or pixel contour coordinates, never
  datetimes).
- **Triaxis grid toggle** (Phase 24.3): `_draw_triaxis_frame` now honors
  `grid: false`, suppressing the interior grid lines to match the cartesian
  frame. The triangle outline, tick labels, edge labels, and optional axis
  arrows still draw; default (`grid: true`) rendering is unchanged.

## [v0.8.2] - 2026-12-01

### Added

- **Legend continuous channels and scale blocks** (Phase 23.3): `alpha` and
  `width` are now valid legend selections (`settings["legend"]`, the
  `LegendAccumulator` / `extract_legend` / `specs_to_dashboard_dict` arguments)
  and decorate categorical entries. A column-bound `alpha` / `width` emits a
  continuous scale block (up to three entries: min, middle, max) keyed
  `"alpha: <column>"` / `"width: <column>"` when explicitly selected, or by
  default only when no categorical group is produced; constants never trigger a
  fallback block. `LegendEntry` gains `width`, matplotlib line handles draw with
  it (2 pt when absent), and `extract_legend_groups` gains an `explicit` flag so
  callers can force blocks alongside categorical groups. `shape` now acts as
  `marker` for geoms that declare it, so `GeomSitePoint` layers gain marker
  legend groups.

### Fixed

- **Undeclared registry mapping keys** (Phase 23.3): `_resolve_mapping` now
  raises a clear `ValueError` when a user key resolves to no declared field or
  proxy, naming the template and listing the accepted canonical, qualified, and
  proxy keys. `bivariate` + `style` is rejected instead of silently ignored;
  templates without a descriptor and `boxplot_with_points`' shared mapping keep
  their behaviour.

## [v0.8.1] - 2026-12-01

### Added

- **Legend channel selection** (Phase 23.1): `FigureSpec.settings["legend"]` now
  chooses which mapping groups appear — omitted / `None` / `True` keeps every
  bound `color` / `marker` / `style` column, `False` / `[]` produces none, and a
  channel name or ordered sequence selects those channels. `alpha`, `width`,
  `size`, positional channels, and unknown names raise `ValueError`.
  `LegendAccumulator(channels=…)`, `extract_legend(..., channels=…)`, and
  `specs_to_dashboard_dict(legend=…)` override the per-spec setting.
  `render_template(..., savedir=…)` skips `legend.png` only for an explicit
  opt-out; templates without legend mappings still write the empty legend.
- **Shared visual-channel resolvers** (Phase 23.1): new renderer-free
  `geofig_engine.core.channels` exposes `MARKER_STYLES`, `LINESTYLES`,
  `resolve_marker_values`, `resolve_style_values`, `resolve_alpha_values`, and
  `resolve_width_values`, so plot handlers and legends share one glyph table and
  one validation rule.
- **Renderer-free legend model** (Phase 23.1): new `geofig_engine.core.legend`
  holds the canonical `LegendEntry` / `LegendGroup`, `LEGEND_CHANNELS`,
  `resolve_legend_channels`, `iter_specs_with_children`, the group merge, and
  `extract_legend_groups(spec, *, channels, resolve_color)`. The
  matplotlib accumulator and the dashboard serializer both delegate to it.

### Fixed

- **Column-bound `alpha` / `width` / `style` channels** (Phase 23.2): the
  matplotlib handlers now honour mapped column values instead of crashing inside
  pandas/matplotlib. `point` / `site_point`, `bar` (incl. `stack` / `fill`),
  `box`, `violin`, `area` / `ribbon`, and `text` take per-element `alpha`; `bar`
  and `box` take per-element `width`; and the `line` / `step_line` family takes
  per-segment `alpha` / `width` / `style` through a `LineCollection` (a segment
  uses point *i*'s value and `NaN` segments are skipped). Constant channels keep
  the existing `Line2D` output. Single-artist geoms (`polygon`, `boundary`,
  spans, `rect`, `errorbar`, `abline`, `function_line`) raise a precise
  `ValueError` when a channel varies per row. Validation comes from the shared
  `geofig_engine.core.channels` resolvers, so invalid constants and
  `float(Series)` / ambiguous-truth / raw-linestyle failures are gone.
- **Constant `style` on line geoms** (Phase 23.2): `style="--"` (and the other
  `LINESTYLES` forms) now renders instead of raising `KeyError`.
- **`GeomBox` channel contract** (Phase 23.2): `optional_channels` includes
  `style` and `width`, matching what `boxplot_with_points` already declared;
  `width` overrides `box_width` per box and `style` sets the
  box/median/whisker/cap linestyles.
- **Legend glyphs for column-bound channels** (Phase 23.1): a categorical or
  numeric `marker` column now yields resolved glyphs in `LegendEntry.marker`, and
  a categorical `style` column yields resolved linestyles, so raw category
  labels no longer reach `Line2D`. `LegendEntry.alpha` reflects the layer's
  `alpha` channel (constant or per-row) and the handles are drawn with it.
- **Composite legends** (Phase 23.1): `LegendAccumulator.add_from_spec` and
  `extract_legend` walk a spec's depth-1 children, so `piper` produces populated,
  deduped groups from its three child triangles; a composite parent's selection
  governs its children. A channel no contributing geom declares (for example
  `bivariate` + `style`) no longer produces a phantom group.

## [v0.8.0] - 2026-12-01

### Added

- **Template-scoped mapping proxies** (Phase 22): `MappingField.proxies` declares
  alternative user-facing mapping keys that normalize to canonical channels
  before a template builder runs, including `mapping_consumed=True` builders.
  `pie` and `radar` expose `theta` for `x` and `r` for `y`. Template-description
  schema is now version 2; descriptors publish `proxies` on every mapping field.
- **Domain-specific proxy catalog** (Phase 22): `isotope`, `timeseries`,
  `site_map`, `boxplot_with_points`, `histogram`, `anp_agp`, `npr_nnp`,
  `nagph_nag`, and `particle_overlay` publish template-scoped aliases for their
  domain-specific canonical fields (for example `d18O` / `dD`, `time` / `date`,
  `longitude` / `latitude`, and `centroid_x` / `centroid_y`). Canonical keys and
  rendering behavior are unchanged.
- **Generic triaxis fraction stat** (Phase 23): `StatTriaxisFractions` normalizes
  three grouped numeric source columns into canonical `x` / `y` / `z` fractions
  (`scale="fraction"`) or percentages (`scale="percent"`), with `zero_total`
  selecting zero or NaN handling for degenerate rows. The authoritative
  `geofig_engine.core.geom.Channel` enum gains `z`; no built-in geom requires
  it. The stat round-trips through `stat_to_dict` / `stat_from_dict` as
  `triaxis_fractions`, and per-layer stat outputs shadow same-named provider
  columns during channel resolution.
- **Generic triaxis coord, frame, and template** (Phase 23): new
  `CoordTriaxis(channels=("x", "y", "z"), handedness="left", labels=None,
  slot_order=("apex", "bottom_left", "bottom_right"), normalize=False)` projects
  canonical channels onto a local equilateral triangle without naming domain
  columns; plane placement stays with `LinkTransform`. `TernaryCoord` remains as
  a byte-for-byte-compatible adapter (`channels=("a", "b", "c")`,
  `normalize=True`). The matplotlib renderer draws both via the generalized
  `_draw_triaxis_frame`, driven by `AxisFormat` `grid_step` / `tick_step`
  (defaults reproduce the 20/40/60/80 appearance), and a new standalone
  `triaxis` registry key renders a `StatTriaxisFractions` point layer with
  canonical `x` / `y` / `z` mapping fields and `a` / `b` / `c` proxies.
  `coord_to_dict` emits `type="triaxis"`; `coord_from_dict` accepts both
  `triaxis` and legacy `ternary`.
- **Layer-scoped mapping metadata** (Phase 23): template-description schema is
  now version 3. Every mapping field publishes `qualified_key` (`layer.key`, or
  the canonical key when no layer is declared), canonical keys may repeat across
  layers, and `render_template(mapping=...)` accepts qualified keys and proxies
  for disambiguation. Duplicate `(layer, key)` pairs, qualified-key collisions,
  and proxy collisions raise `ValueError` at declaration time; an ambiguous
  canonical key raises a `ValueError` naming the available qualified keys and
  proxies. Existing single-layer templates keep accepting their canonical keys
  unchanged.
- **Stiff vertex stat** (Phase 23 WP6): `StatStiffVertices` derives the seven
  closed Stiff polygon vertices (`x` / `y`) and two divider endpoints
  (`divider_x` / `divider_y`) from six meq/L ion columns. Its JSON-safe `params`
  (`ions` / `ylim`) round-trip through `stat_to_dict` / `stat_from_dict`.
- **Registry-key spec identity** (Phase 23 WP7): `build_template_specs()` now
  passes a string template key through to the unified generator, so each
  top-level spec and its children carry that key as `FigureSpec.template_name`.
  Direct recipe / `FigureTemplate` inputs to `build_template_specs()` keep the
  historical `"custom"` identity; `build_stiff_specs()` keeps restamping its
  documented `"stiff"` identity.

### Changed

- **Unified recipe model and single build path** (Phase 23 WP4): `Recipe` is now
  an alias of `TemplateRecipe`, which gains optional `derived` (`DerivedStep`),
  `children` (`ChildPlan`), and `settings_from_data` plan hooks plus a private
  `SpecPlan` slot. `recipe_from()` normalizes `TemplateRecipe`, the deprecated
  `SpecRecipe`, `FigureTemplate`, and duck-typed recipes to the unified class,
  and `build_template_specs()` builds one `BuildContext` and delegates to the
  generator's `build_recipe_specs()` exactly once. Unsupported `iterators` /
  `facet` errors now come from `TemplateDescription.capabilities` rather than
  `isinstance(recipe, SpecRecipe)`. `SpecRecipe` remains as a call-time
  `DeprecationWarning` compatibility wrapper (removed no earlier than 1.0.0);
  no seeded key now returns one. Seeded template rendering behavior is
  unchanged.
- **Piper migrated to generic triaxis child plans** (Phase 23 WP5):
  `piper_builder()` now returns a unified `TemplateRecipe` instead of the
  deprecated `SpecRecipe` wrapper. The two triangle children are ordinary
  `StatTriaxisFractions` + `CoordTriaxis` layers (left-handed cation,
  right-handed anion) and the diamond child consumes `StatIonFractions`'
  `dia_anion_pct` / `dia_cation_pct` outputs through a `CoordCartesian` child,
  all placed by the existing `LinkTransform` chains. Parent/child settings,
  zorders, secondary axes, mapping passthrough, and rendered PNG output for
  default and label/font variants are unchanged; `build_piper_specs()` remains
  as a compatibility wrapper over the unified build path. `describe_template`
  reports `recipe="template"`, and child plans no longer inherit parent-only
  settings. `piper` continues to reject `iterators` / `facet` from declared
  capabilities, and capability errors no longer mention `SpecRecipe` or
  v0.4.0.
- **Stiff migrated to a declarative vertex stat** (Phase 23 WP6):
  `stiff_builder()` now returns a unified `TemplateRecipe` with one
  `StatStiffVertices` derived step and a `settings_from_data()` hook, so no
  seeded template returns a live `SpecRecipe`. The spec data, limits, tick
  labels, secondary-axis settings, and rendered PNG match the pre-WP golden;
  `build_stiff_specs()` / `plot_stiff()` remain compatibility wrappers.
  Structural settings (`xlim`, `ylim`, `tick_step`, `y_tick_labels`,
  `secondary_y`) are data-derived and win over conflicting user values, while
  `title` / `figsize` / `fontsize` stay user-wins. The one-row rule is declared
  as `data_row_count={"exact": 1}` and enforced by the shared metadata
  validator; `iterators` / `facet` remain rejected from declared capabilities.
  `describe_template("stiff")` reports `recipe="template"` and
  `complete=true`.
- **Capability, identity, and compatibility closeout** (Phase 23 WP7):
  `iterators` / `facet` rejection is entirely capability-driven for seeded
  keys (`piper` / `stiff` stay `false`; `triaxis` and other layer templates stay
  `true`), and the renderer's facet-with-children error now names the template
  as a capability error. `describe_templates()` remains schema version 3 with
  every seeded key reporting `recipe="template"` and `complete=true`.
  **Dashboard `template_hash` migration:** because `template_name` is part of
  the structural definition, seeded-key snapshots emit new `figure_id` and
  `template_hash` values; the dashboard wire/patch schema is unchanged and
  data-only patches still keep the hash. `SpecRecipe` remains importable and
  functional with its call-time `DeprecationWarning` and documented removal no
  earlier than 1.0.0.

### Removed

- **Unused mapping enums** (Phase 22): removed `Channel`, `MappingData`, and
  `Mapping` from `geofig_engine.utils.typing` along with their dead private
  helpers in `engine/generator.py`. `geofig_engine.core.geom.Channel` remains
  the authoritative geom channel enum, and mapping contracts use `MappingField`
  from `engine.template_description`.

## [v0.6.0] - 2026-11-29

### Added

- **Template description API** (Phase 21): `describe_template` and
  `describe_templates` expose versioned, strict-JSON-safe mapping contracts for
  registered templates so a front-service can discover which fields to show
  without data, rendering, or engine internals. Built-in builders declare their
  contracts with `template_metadata`; third-party builders fall back to clearly
  marked recipe inference, and `register_template(..., description=...)` accepts
  explicit metadata.

## [v0.5.1] - 2026-11-24

### Added

- Shareable packaging deliverables (Phase 20): `INSTALL.md`, `constraints.txt`,
  `MANIFEST.in`, a PEP 561 `py.typed` marker, and regression tests for the
  packaging metadata.
- Optional dependency groups: `dev`, `geo`, `network`, and `full`, separating
  test/build tooling and geospatial/network capabilities from the core runtime.

### Changed

- Setuptools now discovers every `geofig_engine*` subpackage, so built wheels
  and sdists contain `core/`, `engine/`, `templates/`, `renderers/`, and the
  other modules rather than only the top-level package.
- `numpy` and `openpyxl` are declared as runtime dependencies; they are imported
  by core modules on a clean install.
- Preset JSON and the typing marker are explicitly declared as package data.
- `README.md` now summarizes install modes and links to the full install guide.

## [v0.5.0] - 2026-11-23

### Added

- **Spec-only template API (Phase 19)** — `build_template_specs(data, template,
  mapping=…, settings=…, iterators=…, facet=…, coord=…) -> list[FigureSpec]`
  builds validated specs for all seeded keys without rendering. It is exported
  from the package root and from `geofig_engine.engine.api`.
- **Dashboard wire format** — `specs_to_dashboard_dict` /
  `specs_to_dashboard_json` emit a versioned, browser-safe snapshot with a
  template definition / columnar data split, stable figure and layer IDs,
  `template_hash`, `revision`, serialized legend data, and nested child
  definitions. Strict JSON normalization maps non-finite numbers/`NaT` to
  `null`, datetimes to ISO strings, numpy scalars to Python scalars, and tuples
  to arrays; callables are rejected with a clear error.
- **Incremental dashboard patches** — `diff_dashboard_payload`,
  `apply_dashboard_patch`, and `validate_dashboard_patch` support data
  replace/append, definition replace, settings update, and figure removal
  with `base_revision` stale-patch rejection and no transport implementation.

### Changed

- `render_template(...)` now delegates spec construction to
  `build_template_specs(...)` before renderer gating, rendering, legend
  assembly, and optional PNG persistence. Rendered figures and saved PNG names
  are unchanged.
- API, serialization, architecture, roadmap, and epic documentation describe
  the spec-only build path, the dashboard boundary, and the unchanged Python
  round-trip / Matplotlib paths.

Nothing was removed or deprecated in this release. The existing
`spec_to_json` / `spec_from_json` round-trip format and Matplotlib
`FigureSpec` rendering path are unchanged.

## [v0.4.0] - 2026-11-22

### Added

- **Native template builders (Phase 18.4)** — `histogram_builder`,
  `pie_builder`, `radar_builder`, `timeseries_builder`, `isotope_builder`,
  `npr_nnp_builder`, `anp_agp_builder`, and `nagph_nag_builder` are the source
  of truth for the eight legacy layer-template keys. Flat template-specific
  settings (`bins`, `show_percent`, `npr_crit`, …) are read by the builders;
  `render_template` passes `mapping`/`settings` directly.
- **First-class `piper` / `stiff` registry templates (Phase 18.4)** — their
  builders return `SpecRecipe`s that build linked/composite `FigureSpec`s and
  reuse the standard renderer/legend/savedir path. `iterators` and `facet` are
  not supported for these keys.
- Contract/parity tests cover all ten seeded keys, native builder delegation,
  renderer PNG parity for the eight factory keys, canonical Piper/Stiff
  rendering, and the `SpecRecipe` error surface.

### Changed

- All ten legacy keys now render through the same canonical `render_template`
  pathway as the pipeline templates; registry seeding no longer uses adapters.
- API and architecture docs describe native builders, `TemplateRecipe` /
  `SpecRecipe`, builder arguments, and flat settings keys instead of the old
  adapter/“raises with guidance” model.

### Deprecated

- `legacy_adapter` now emits a call-time `DeprecationWarning`. It remains
  importable and functional as a compatibility shim but is no longer used for
  registry seeding.

Nothing was removed in this release. All public keys, `FigureTemplate`
factories, scalar/spec-builder functions, and the existing shims remain;
deprecations are retained until at least 1.0.0 per the versioning policy.

## [v0.3.2] - 2026-11-22

### Added

- **Surface-water stream overlay for `site_map` (Phase 18.3)** — default-on
  `GeomStreams` layer backed by a self-contained `io/streams.py` client for
  the public USGS `NHDPlus_HR` ArcGIS REST service (layer 3,
  `where=ftype = 460`, WGS84 envelope, `resultOffset` pagination capped at
  `max_pages=5`). Old-geomapper constant style (blue, 0.7 pt, alpha 0.7), no
  legend entry, zorder-1 band above contour/boundary and below sites/labels.
  A `streams_source(bbox)` seam keeps tests network-free; HTTP/parse failures
  and truncation warn and render no lines, while an empty successful query
  (US-only coverage) is silent. No new required dependency (`requests` +
  stdlib `json`; no `[geo]` extra needed).
- **Style knobs** — generic `settings["point_size"]` for point/site-point
  layers (iterator-resolved and validated), native-axis tick font sizing via
  `tick_fontsize` / generic `fontsize`, and explicit `fontsize` /
  `point_size` parameters on the Piper and Stiff spec builders. Omitting the
  knobs preserves the existing appearance.

### Fixed

- **Geo viewport** — basemap tile fetches now use declared `xlim`/`ylim`
  (with partial-axis fallback to the data window and `CoordFlipped` handling)
  instead of the transient data auto-window.
- **Contour DEM bounds** — `site_map_builder(settings={"contours":
  {"dem_bounds": ...}})` now propagates the override to `StatContour`, with
  clear validation for invalid bounds.

Nothing removed or deprecated in this release. Deprecations introduced in
v0.2.0 remain retained through at least the next MAJOR (>= 1.0.0).

## [v0.3.1] - 2026-09-11

### Added

- **Facet / iterator consistency fix (Phase 18.1)** — facets split the data
  into panels within a **single figure**; iterator permutations produce one
  independent figure per combination, per the `core/facet.py` contract, with
  generator + renderer coverage.
- **DEM elevation contours for `site_map` (Phase 18.2)** — default-on
  contour layer from a lazy AWS Terrarium XYZ tile fetch (`io/dem.py`;
  `requests` + `Pillow` only, no new required dependency), bbox-keyed tile
  cache, old-geomapper line style (white, 0.5 pt, alpha 0.6), offline/HTTP
  degrade to no lines.
- **Contour viewport + relief-aware interval fix (Phase 18.2 follow-up)** —
  contour layers render after the viewport is captured from the data layers,
  so the buffered DEM extent can no longer inflate the figure bounds; the
  default contour interval is derived from the DEM relief (~20 levels, ≥ 10 m
  spacing) instead of a fixed 10 m.

Nothing removed or deprecated in this release (additive MINOR).

Per the versioning policy, deprecations introduced in v0.2.0 are retained
through at least the next MAJOR (>= 1.0.0).

## [v0.3.0] - 2026-09-10

### Added

- `geofig_engine.io` data-utilities subpackage (pandas-only, no new required
  dependencies; input frames/series never mutated):
  - **EQuIS format conversion** (`io/equis.py`) — `equisflat_to_sample_df()`
    (flat→wide pivot, first-appearance parameter order, duplicate
    `(sample, parameter)` and non-constant extra columns raise
    `ValueError`), `sample_df_to_equisflat()` (inverse melt, round-trips),
    `equis_crosstab_to_flat()` (parse cross-tab DataFrames or Excel paths;
    underscore / parenthesized unit suffixes; `openpyxl` needed only by
    callers/tests exercising Excel files).
  - **Unit utilities** (`io/units.py`) — `equisflat_normalize_units()`
    group-scoped SI-prefix normalization (documented `SI_PREFIXES` n→G;
    most-frequent recognized unit wins, ties → lexicographically smallest;
    unrecognized units pass through untouched).
  - **Column utilities** (`io/columns.py`) — `ecesis_to_sample_df()` (parse
    Ecesis-style column names into a wide `(analyte, unit)` MultiIndex
    frame) and `create_bins()` (range / quantile categorical binning of
    numeric or datetime columns; NaN → NaN category).

Nothing removed or deprecated in this release (additive MINOR).

Per the versioning policy, deprecations introduced in v0.2.0 are retained
through at least the next MAJOR (>= 1.0.0).

## [v0.2.0] - 2026-09-10

### Added

- Canonical declarative entry `render_template(data, template=<key> |
  FigureTemplate, mapping=, settings=, iterators=, facet=, coord=, savedir=)
  -> list[Figure]` — all args after `data`/`template` are optional. Raw
  `pandas.DataFrame` and ndarray inputs are accepted and wrapped in a
  `DataProvider`.
- `TEMPLATES` registry with `register_template` / `get_template`, seeded with
  the pipeline keys `dendrogram`, `site_map`, `particle_overlay`, the support
  templates `bivariate` / `boxplot_with_points`, and thin adapters over the
  legacy factory set (`histogram`, `pie`, `radar`, `timeseries`, `isotope`,
  `npr_nnp`, `anp_agp`, `nagph_nag`, `piper`, `stiff`).
- `DataProvider` Protocol (`columns` / `resolve` / `expand` / `subset` /
  `unique_values` / `dimensions`) with `DataFrameProvider` for standalone
  frames and `DatasetProvider` adapting the legacy `Dataset`; provider-driven
  `FigureGenerator`. No `geodata` / `geochemmodel` import anywhere in
  `geofig_engine`.
- Geo support: `CoordGeo`, geo geoms (site point, boundary, label,
  annotation-inset, image) and the `[geo]` extra. `site_map` basemap tiles —
  Web-Mercator XYZ mosaic (Esri WorldImagery default, opt-out) — work without
  the `[geo]` extra.

### Deprecated

- `render_template_legacy` — old `(specs, figures, legend_fig)` tuple entry;
  warns at call time. Migrate to the new `render_template`.
- Legacy re-exports `Dataset`, `Dimension`, `DimensionSelector`,
  `ColumnSelector`, `IteratorEngine`, `FigureEngine` — import-time
  `DeprecationWarning`, pointing at `DataFrameProvider` / `DatasetProvider`
  and the generator path.

Per the versioning policy, nothing is removed before 1.0.0; these
deprecations are retained through at least the next MAJOR.