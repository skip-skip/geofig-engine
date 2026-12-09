# Roadmap

Completed phases are marked with ✅. Remaining work is organized by theme.

---

## ✅ Phase 1–9 — Core GoG foundation
All 9 phases from the original refactor: Geom, Stat, Scale, Coord, Facet, LayerSpec, FigureSpec, Resolver pipeline, MatplotlibRenderer + 8 geom handlers, facet rendering, legend system, serialization, simplified `render_template` entry.

---

## ✅ Phase 10 — Remaining simple Geom types
Four implemented (one later refactored to GoG pattern).

- `GeomBox` — boxplot with configurable show_points (jitter), show_n, min_box_n, showfliers, showmeans, horizontal orientation; color palette via `_apply_box_colors()`; alpha from visual mapping
- `GeomViolin` — violin plot with show_medians, log_scale; alpha passed to bodies
- `GeomStepLine` — step line with drawstyle (where="pre"|"mid"|"post"), black default color
- **Shared utilities extracted**: `dodge_positions()` in `position.py` used by box and violin; `_sort_and_filter_groups()` with multi-mode sorting including `value_forward`/`value_reverse`
- ✅ **Histogram refactored** — `GeomHistogram` removed; replaced by `StatBin` + `GeomBar` composed via `histogram()` template in `templates/histogram.py`. `StatBin.compute()` bins data via `np.histogram`, returns `x`, `y`, `width` columns. Resolver in `generator.py` resolves stat-produced columns from `stat_data` before falling back to the original dataset.
- ✅ **Black outline defaults** — `render_bar`, `render_step_line`, `render_histogram` (and box/violin) all default to black edgecolor/color with `linewidth=0.5`
- ✅ **xtick preservation fix** — `_apply_settings` now guards `set_xscale`/`set_yscale` against redundant `"linear"` calls that reset tick locators

---

## ✅ Phase 11 — Enhanced bar / area features
Extend existing `GeomBar` and `GeomArea` handlers and the visual-mapping / stat pipeline.

- **Bar stacking** — new `StatStack` or `stack_col` in bar mapping that stacks series
- ✅ **Bar / boxplot sorting** — multi-mode sort via `_sort_and_filter_groups()` in `handlers.py`: `none`, `forward`, `reverse`, `value_forward`, `value_reverse`
- ✅ **Bar / boxplot smush** — smush parameter in `_sort_and_filter_groups()` removes gaps when a series is absent within a group
- ✅ **`StatBin` implemented** — `StatBin.compute()` bins a numeric column into `x`, `y`, `width` using `np.histogram`, supporting `bins`, `density`, `cumulative`, and `range` parameters. Resolver in `generator.py` routes stat-produced columns directly from `stat_data`.
- **Continuous color ramp** — `GeomPoint` / `GeomLine` support for mapping a numeric column to a continuous color scale (e.g., viridis), not just categorical

---

## ✅ Phase 12 — Circular / pie / spider geoms
Implemented via GoG composition:
- `StatSum` + `GeomBar` + `CoordPolar` → pie chart (`templates/pie.py`)
- `StatRadar` + `GeomArea` / `GeomLine` + `CoordPolar` → spider/radar (`templates/radar.py`)
- `GeomBar.position` for stacking/fill; `StatSum` supports `show_percent`/`show_count`/`show_name`
- **Phase A–D**: closing, normalisation, angle mapping moved from `StatRadar` → handlers / `ScaleNormalize` / `CoordPolar.transform_visual_mapping()`

---

## ✅ Phase 13 — Annotation / reference layer system
- `GeomHSpan` / `GeomVSpan` / `GeomRect` — shaded region annotations in data coordinates
- `GeomAbline` — slope-intercept + two-point reference lines via `ax.axline()`
- `GeomText` — `angle` channel for rotation, `bbox` channel for bounding boxes, `_measure_text_px()` helper
- Per-layer `zorder` control — optional field on `Layer`/`LayerSpec`; overrides auto-increment in `_render_axes()`
- ✅ **526 tests pass**

---

## ✅ Phase 14 — Specialized coord systems
Complex multi-element diagrams that don't fit a single Coord + Geom.

- **Piper** — ternary cation/anion triangles + diamond projection, expressed as a `FigureSpec` with `TernaryCoord` children on linked axes. Front-end handles mg/L→meq/L conversion, temperature-dependent pKa for alkalinity speciation, combined Na+K / HCO3+CO3.
  - `build_piper_specs()` → factory function returning the three-child `FigureSpec` (left/right triangles + diamond)
  - Optional overlay API via `piper_overlay_diamond()`
- **Stiff** — 6-axis polygon per sample, now an ordinary `CoordCartesian` figure built from the frame + `GeomPolygon` layer machinery (see Phase 14.59).
  - Standalone function `plot_stiff(ca, mg, na_k, cl, hco3, so4, ...)` returning a FigureSpec
- **Classification plot templates** (composition over inheritance — reuse GeomPoint + annotation layers):
  - `npr_nnp(mapping)` template adding shaded bands + quadrant labels (GeomRect + GeomAbline + GeomText)
  - `anp_agp(mapping)` template adding reference slope lines + region labels (GeomAbline + GeomText)
  - `nagph_nag(mapping)` template adding threshold lines + auto-placed labels (GeomVSpan + GeomAbline + GeomText)
- **585 tests pass** (526 existing + 59 new)

---

## ✅ Phase 14.5 — Linked axes (818 tests)

Generalize multi-panel diagrams (Piper, later Stiff/Durov) from renderer-hardcoded GridSpec layouts into a declarative **linked axes** system. A figure has one **main axis** plus zero or more **links** — named secondary axes that share the same dataset and together form a *single full axis space*. Links are positioned by an ordered `LinkTransform` chain (translate → rotate → scale) declared in world units; one flat `Affine2D` per artist group stacked on the same `ax.transData`. `FigureSpec.root_transform` optionally composes a global transform on the main axis.

### Shipped

- ✅ **`LinkTransform` / `AxisLink` / `FigureSpec.links`** — `core/link.py` with ordered affine composition, `matrix()`, `transform_point()`, serialization
- ✅ **`TernaryCoord`** — projects three fractions summing to 1 into a right-triangle local space; generic, reusable for Durov/Ternary plots beyond Piper
- ✅ **`StatIonFractions`** — performs the chemistry before visualization (concentration addition, percent normalization, diamond coordinates); follows `Stat.compute(data) -> DataFrame` contract
- ✅ **Generic linked-axes render path** — single shared matplotlib Axes, `_render_linked`, `_stamp_new_artists`, `_linked_world_limits`, box frame provider, 18 unit tests
- ✅ **Piper re-expressed as linked-axes spec** — `build_piper_specs()` returns `FigureSpec` with 3 `AxisLink`s (left/right triangles + diamond), no template-side math. `piper_overlay_diamond()` is plain layer routing
- ✅ **PiperCoord deprecated** — still importable/serializable with `DeprecationWarning`; old `_render_piper` renderer path deleted
- ✅ **Legacy piper parity verified** — ternary/diamond positions match legacy math to 1e-12

### Verification

- Unit tests: `LinkTransform.matrix()` composition, `transform_point` anchors, `TernaryCoord` round-trips, layer routing, serialization round-trip
- 29 Piper tests (structure, rendering, geom compat, legacy parity)
- Stiff/Durov identified as follow-up beneficiaries (not in scope)

---

## ✅ Phase 14.51 — Linked axes refactor: nested FigureSpecs (794 tests)

Replace `AxisLink` + `LayerSpec.subplot` string-routing with nested `FigureSpec` children where frames are implied by coord type and transform. Depth-1 only — children must not nest.

### Shipped

- ✅ **Core model** — `FigureSpec` gains `children`, `transform`, `frame_config`; removes `links`, `root_transform`; `AxisLink` deleted; `LayerSpec` loses `subplot` and `coord`
- ✅ **Frame implication** — `_draw_implied_frame` auto-selects ternary/diamond based on coord type; `TernaryCoord` → triangle frame with auto-derived `ions`, `reversals`, `title`; `CoordCartesian` + `rotate` → diamond frame
- ✅ **Renderer refactor** — `_render_children` renders child FigureSpecs on one shared Axes; child coord transforms, frame stamping (snapshot→draw→stamp with affine), `_children_world_limits`
- ✅ **Piper template rewrite** — `build_piper_specs()` creates 3 child FigureSpecs (left, right, diamond) with own coord/transform/layers/frame_config; `piper_overlay_diamond` removed
- ✅ **Serialization** — recursive `_spec_to_dict`/`_spec_from_dict` for children; `link_to_dict`/`link_from_dict` deleted
- ✅ **Tests rewritten** — `test_links.py`, `test_piper.py`, `test_linked_render.py` updated for children API; 794 tests pass
- ✅ **Debug demo updated** — `debug_piper_axes.py` uses children API, no orange artifact

### Verification

- 794 tests pass (previously 676 non-linked + 142 linked tests)
- `hydro_demo.py` produces all 7 figures correctly
- `debug_piper_axes.py` renders 35 lines, 46 texts — frames with tick labels, grid, titles, ion arrows
- Piper serialization round-trip preserves children, transforms, frame_config

---

## ✅ Phase 14.52 — Fluent orderable transforms + generalized cartesian axis

Made `LinkTransform` a fluent, orderable builder (`LinkTransform().rotate(45).scale(...).translate(...)`) with call-order = point-operation order, and replaced the diamond special-case with a general cartesian-axis handler dispatched by coord type + frame hints in `settings` (removing the `rotate != 0` proxy).

- **WP1 Fluent LinkTransform** — `LinkTransform` is now an immutable, ordered-op builder: `rotate(deg)` / `scale(sx, sy)` / `translate(tx, ty)` each append an op to `.ops` and return a new instance; call-order = point-op order so `matrix()` = `T·S·R` reproduces the old diamond convention. Supports `transform_point(s)`, `transform_direction`, `matrix()`, and op-list (de)serialization via `to_dict()`/`from_dict()`.
- **WP2 Generalized cartesian-axis handler** — new `_draw_cartesian_axis(ax, matrix, settings)` subsumes the deleted `_draw_diamond_frame`; `_draw_implied_frame` dispatches by coord type + frame hints in settings (ternary → triangle, cartesian + `xlim`/`ylim` in settings → axes, cartesian without → no frame). `_child_local_bbox` reads bounds from settings. Tick/title text stays upright world-side; only geometry gets the affine.
- **WP3 Piper template + demo** — fluent transform construction for left/right triangles + diamond; diamond declares `[0,100]²` bounds + `grid_step`/`tick_step` in `settings`; renderer skips tick labels at bounding edges (interior 20–80 only).
- **WP4 Serialization** — ordered-op `to_dict`/`from_dict` round-trip through `figure_spec_to_dict`/`spec_from_json`; restore tuple-valued `xlim`/`ylim` after JSON (which coerces them to lists).
- **WP5 Tests** — rewrote `test_piper.py` / `test_linked_render.py` to the fluent API, asserting against `matrix()` / `.ops` directly; diamond render test passes explicit bounds. Full suite: **800 passed**.
- **WP6 Cleanup + ROADMAP** — no constructor-form (`LinkTransform(rotate=, translate=, scale=)`) or field reads remain; no `_draw_diamond_frame` / `rotate != 0` dispatch; `hydro_demo.py` renders all 7 figures with consistent per-sample colors and no orange regression; `debug_piper_axes.py` geometry unchanged (35 lines / 47 texts including DIAMOND title).
- **WP7-12 settings-based frames** — removed the `frame_config` field from `FigureSpec` entirely; frame hints (`title`, `xlim`/`ylim` bounds, `grid_step`, `tick_step`, `label_policy`) now live in each spec's `settings`. For children, `xlim`/`ylim` in settings are local-space frame bounds (e.g. diamond `[0,100]²`), not matplotlib axis limits; child settings feed only the frame-drawing logic, not the generic `_apply_settings` handler. Serializer round-trips `settings` (restoring tuple bounds); piper template + debug demo and all tests updated. Full suite: **800 passed**.

## ✅ Phase 14.53 — General secondary axis system for cartesian coordinates

Add a general secondary-axis system to the cartesian frame: secondary **x** and
secondary **y** axes that (a) draw tick labels on the frame's top/right edges and
(b) support plotting a second data series against them (twin-axis). Secondary
axes are transformed exactly like primary axes (local-space anchors stamped by
the child's `LinkTransform`, rotated per `label_policy`). Declared as structured
`settings` entries; used to add complement scales to the piper diamond.

- **Data model + mapping** — `core/secondary_axis.py`: `SecondaryAxis` (frozen
  dataclass: `range`, `tick_step`, `label_policy`, `position`, `label`,
  `primary_range`), `linear_mapping()` pure `fwd`/`inv` helpers,
  `tick_values()`/`tick_coordinates()`, and `parse_secondary_settings()`
  (validated declarative reader with default inheritance). matplotlib-free.
- **Frame tick-label rendering** — `_draw_cartesian_axis` draws secondary-x
  ticks on the top edge and secondary-y ticks on the right edge, plus optional
  world-side axis titles; both loops opt-in via the settings declarations, same
  `_apply_matrix_pts`/`label_rotation` path as primary ticks.
- **Piper diamond integration** — diamond child carries `secondary_x`/`secondary_y`
  with `[0,100]` ranges so its upper edges show the complement anion/cation scales
  (un-reversed — the reverse-scale idea was dropped in the layout change).
- **Data twin-axis** — `_remap_secondary_channels`: a layer whose visual mapping
  carries `x2`/`y2` (secondary units) is mapped through the matching
  `SecondaryAxis.inv` into local `x`/`y` before rendering, then deforms with the
  child transform; missing matching declaration raises a clear error.
- **Serialization + validation** — `_settings_from_dict` restores tuple-valued
  `secondary_x`/`secondary_y` `range` entries after JSON; `_validate_secondary_settings`
  enforces the declaration shape on `FigureSpec` construction.
- **Type-system hardening (historical)** — `x2` was added to `ALLOWED_TARGETS`,
  `Channel`, and `Mapping` (mirroring `y2`) so both twin-axis channels were
  first-class. The unused shared `Channel` / `Mapping` enums were later removed
  in Phase 22; `geofig_engine.core.geom.Channel` remains authoritative.
- **World limits** — `_children_world_limits` now includes `x2`/`y2` series
  (mapped to local coords) in the world-bounding-box computation.
- **849 tests pass**

---

## ✅ Phase 14.54 — Unified axis/frame rendering pipeline (908 tests)

Unify top-level and child frame-drawing on a single shared `AxisFormat` model
read from flat top-level settings keys, so a top-level spec renders through the
same functions and the same formatting spec as a nested child. Delivered across
WP-A through WP-J.

- **`AxisFormat` model** (`core/axis.py`) — frozen, matplotlib-free dataclass:
  common fields (`title`, `xlabel`/`ylabel`, `limits`, `grid`, `grid_step`,
  `tick_step`, `label_policy`, `xscale`/`yscale`, `time_format`, `tick_format`)
  plus appearance-preserving style knobs and a per-coordinate `options` dict
  (e.g. polar toggles `hide_spine`, `hide_angular_ticks`, `hide_radial_labels`,
  `hide_radial_ticks`, `polar_tick_labels`). `parse_axis_settings(settings, coord)`
  reads flat top-level keys (`title`, `xlabel`/`ylabel`, `xlim`/`ylim`, `grid`,
  `grid_step`, `tick_step`, `label_policy`, `xscale`/`yscale`, `time_format`,
  `tick_format`, polar toggles) and maps them into the equivalent `AxisFormat`
  fields / `options`.
- **Unified `_draw_frame` entry** — a single frame renderer consumed by BOTH the
  top-level path and the child path. Top-level cartesian-with-limits and ternary
  render through `_render_single_framed` (one child, identity transform);
  top-level polar renders natively but still formats via `_draw_frame` →
  `_draw_polar_frame`; the linked-axes children path drives `_draw_frame` per
  child. Frame contents (triangle/grid/ticks/ion arrows, cartesian/ternary
  tick+title text) stay world-side upright; only geometry is affined.
- **Custom polar frame** — `_draw_polar_frame(ax, axis, spec)` instance method:
  grid from `axis.grid` (`AxisFormat`-driven), `options` toggles for spine /
  angular/radial ticks and labels, `tick_params(labelsize=axis.tick_fontsize)`.
- **Top-level ≡ child unification** — `_render_single_framed` treats the top
  level as one child with an identity transform, reusing
  `_apply_child_coord_transforms` + `_draw_frame` + `_render_axes` +
  `_children_world_limits`. Side effect: **top-level ternary now draws a frame**
  (parity fix — previously it rendered frameless).
- **Facet path** — `_render_faceted` parses `AxisFormat` once per panel and
  applies per-panel native formatting (`_apply_axis_format_native`): title,
  labels, limits, scales, grid, `time_format`; preserves `CoordFlipped` swap and
  `CoordFixed` aspect. Facets stay native (no ternary/polar facet rewiring).
- **`tick_format` capability** — format-spec style (`":g"`, `":.1f"`) applied to
  numeric tick labels only; parser strips the leading `:` via `_tick_label`.
- **Validation** — `_validate_axis_settings` (delegating to
  `parse_axis_settings`) runs on `FigureSpec` construction, rejecting malformed
  `xlim`/`ylim`, non-positive `tick_step`/`grid_step`, bad
  `label_policy`/`tick_format`.
- **Serialization** — `_settings_from_dict` restores `figsize` and flat
  `xlim`/`ylim` as tuples after JSON round-trips.
- **Axis declarations stay flat** — axis-formatting (`title`, `xlabel`,
  `ylabel`, `xlim`/`ylim`, `grid`, `grid_step`, `tick_step`, `time_format`,
  polar toggles) is declared as flat top-level settings keys and parsed into
  `AxisFormat`; there is **no nested `settings["axis"]` dict** (an earlier
  structured form was reverted as confusing). Templates/examples/tests all use
  flat keys; `_child_local_bbox` parses `AxisFormat`. `figsize`/`secondary_*`
  stay top-level.
- **`y2scale` intentionally untouched** (dormant twin-axis scale).
- **Backward compatibility note** — `parse_axis_settings` accepts flat top-level
  axis keys only; the structured `settings["axis"]` form was removed entirely.

### Verification

- 908 tests pass (WP-A 30, WP-B 4, WP-C 5, WP-D 5, WP-E 3, WP-F 9, WP-G 4, plus
  template/integration updates and the existing suite)
- `hydro_demo.py` renders all 7 figures, appearance preserved
- `debug_piper_axes.py` diamond unchanged (children path)

---

## ✅ Phase 14.55 — General axis-direction arrows (932 tests)

Add a generic, opt-in "direction arrow" capability to every framed coordinate
drawer. Each axis can annotate its **direction of increasing (ascending) value**
with a shared arrow helper, so arrows are now configured per-spec instead of
being hardcoded (and inconsistent) across cartesian/ternary/polar.

- **`axis_arrows` field** (`core/axis.py`) — common `AxisFormat` field, a flat
  top-level settings key read by `parse_axis_settings` and validated as bool in
  `__post_init__` (`_bool_value`). Accessor `show_arrows()` returns `bool`.
  Default **off** — no template opts in except the ternary ones (WP-F).
- **Shared `_draw_axis_arrow` helper** (`renderer.py`) — draws an `annotate`
  arrow parallel to an axis via `_apply_matrix_pts`, with the arrowhead on the
  **high-value end**. Callers pass already-displaced low→high endpoints (offset
  ownership is explicit, not a perpendicular-scalar knob). Optional midpoint
  label rotates via `label_rotation(local_vec, matrix, policy)`, so it stays
  parallel under `"parallel"`. Direction always follows ascending numeric value
  regardless of declared/descending limit order ("axis values must be sorted");
  `_draw_cartesian_axis` normalizes `min/max` of `xlim`/`ylim` so descending
  declarations can no longer empty out the grid/ticks (`np.arange` with
  `start > stop`) or drive tick/title offsets negative.
- **`x_reversed`/`y_reversed` common fields** (`core/axis.py`) — flat keys
  `x_reversed`/`y_reversed`, validated as plain bools (default `False`; `None`
  rejected, unlike `axis_arrows`). Arrow direction always follows **increasing
  data**: reversing an axis flips its tick labels high→low **and** swaps the
  arrowhead to the low-value end, so arrows reverse together with the data and
  labels. Secondary axes (mapped via `SecondaryAxis.range`) keep pointing toward
  increasing *secondary* value.
- **Cartesian framed** (`_draw_cartesian_axis`) — arrows on the bottom (x),
  left (y), and, when declared, top (`secondary_x`) and right (`secondary_y`)
  edges, offset outside the frame to match the tick-label offset `d`.
- **Ternary** (`_draw_ternary_frame`) — ion edge labels (`Mg`/`Ca`/`Na+K`) are
  **decoupled** from arrows and always drawn as standalone text; the old fused
  `_arrow` closure and `reverse`/arrowstyle logic were removed. Arrows (bottom,
  left, right edges) are now opt-in via `axis_arrows` and point toward ascending
  value (toward the apex), not by `coord.handedness`.
- **Polar** (`_draw_polar_frame`) — one radial arrow on the north ray
  (θ = π/2) pointing outward (increasing `r`), drawn in native theta/r data
  space via the helper with an identity matrix; independent of the
  `hide_spine`/`hide_radial_ticks`/etc. `options` toggles.
- **Templates opt in** — piper template and `debug_piper_axes.py` set
  `"axis_arrows": True` on both ternary children to preserve their edge arrows;
  the diamond cartesian child also opts in (`axis_arrows`) and, in `piper.py`,
  expresses its inward-pointing arrows via normalized `xlim`/`ylim` `(0, 100)`
  plus `x_reversed`/`y_reversed` `True` (replacing the former descending-limits
  hack).
- **Default-off note** — a ternary without `axis_arrows` now shows ion labels
  but **no** arrows (formerly implicit); cartesian/polar output is unchanged by
  default.
- **Tests** — WP-G adds arrow-specific coverage across the model/parse, cartesian
  (counts + descending-limits sorted direction), ternary (labels-without-arrows
  and per-edge ascending direction via `annotate` head/tail geometry), and polar
  (outward + independence from hide toggles). WP-I/M add `x_reversed`/`y_reversed`
  model/parse/validation, descending-limit normalization (grid + ticks non-empty,
  titles above/right), and arrow+label reversal (head flips with the reversed
  reading). Full suite: **932 passed**.

---

## ✅ Phase 14.56 — Configurable font sizes for all text elements (955 tests)

Make every text element's font size configurable as a flat settings key, with a
uniform resolution cascade. One **per-element knob** per text element plus a
generic **`fontsize`** fallback, so a single value can restyle everything.

- **`AxisFormat` font knobs** (`core/axis.py`) — all font sizes are now
  `float | None` (default `None`, meaning "unset"): `tick_fontsize`,
  `axis_label_fontsize`, `title_fontsize`, `xlabel_fontsize`, `ylabel_fontsize`,
  `suptitle_fontsize`, `legend_fontsize`, `facet_title_fontsize`, plus the
  generic `fontsize`. Each validated via `_positive` (rejects non-positive and
  non-numeric values, e.g. `"11"`).
- **Resolution cascade** — `resolve_fontsize(kind)` returns the per-element knob
  if set, else the generic `fontsize`, else the built-in default. Built-in
  defaults: title 7, axis_label 7, xlabel 10, ylabel 10, tick 5, suptitle 14,
  legend 9, facet_title 10. Unknown `kind` raises `ValueError`.
- **`axis_label` unification** — the previous inconsistency (ternary ion labels
  at 7 vs cartesian secondary titles hardcoded at 6) is resolved: both the
  ternary ion labels and cartesian Anion/Cation secondary titles now use
  `axis_label_fontsize` (default 7).
- **Wiring** — drawn frames (ternary/cartesian/polar) use `resolve_fontsize`
  for tick/title/axis_label; the native `set_xlabel`/`set_ylabel`/`set_title`
  path uses xlabel/ylabel/title; facet panel titles + row ylabels use
  `facet_title`; top-level `fig.suptitle` uses `suptitle`; legend text uses
  `legend` (subgroup text `legend - 1`).
- **Flat keys** — `parse_axis_settings` reads every `*_fontsize` key plus
  `fontsize`; each parses to the matching field only.
- **Out of scope: stiffness labels** — stiff row labels/axis titles remain
  hardcoded (10/7) and are not covered by these knobs.
- **Tests** — model/parse/validation, the cascade (per-element > generic >
  built-in), drawn-frame coverage across ternary/cartesian/polar, native-path +
  facet, piper Anion/Cation == `axis_label_fontsize` (7), suptitle, and legend.
  Full suite: **955 passed**.

---

## ✅ Phase 14.57 — Independent axis-label & tick-label rotation policies (968 tests)

Split the single `label_policy` (upright/parallel) text-rotation control into two
independently-settable policies, plus fix a ternary ion-label tangent bug.

- **`axis_label_policy` / `tick_label_policy`** (`core/axis.py`) — new `AxisFormat`
  fields (`str | None`, default `None` = "inherit"), validated via `_policy_value`.
  Each resolves independently: `axis_label_policy_eff()` governs axis labels
  (frame/edge titles, ternary ion names) and `tick_label_policy_eff()` governs tick
  labels. Both inherit from the shared `label_policy` unless set, so existing
  `label_policy: "parallel"` configs keep rotating both — fully backward compatible.
  Read as flat settings keys by `parse_axis_settings`.
- **`SecondaryAxis`** — same two new fields, each defaulting to inherit the
  secondary's `label_policy`; `parse_secondary_settings` inherits them from the
  primary's effective policies unless a `secondary_x/y` declaration overrides.
- **Wiring** (`renderer.py`) — `_draw_cartesian_axis` uses the effective tick
  policy for primary + secondary ticks and the effective axis policy for secondary
  titles; `_draw_ternary_frame` uses the effective tick policy for ticks and axis
  policy for ion labels.
- **Ternary ion-label bug fix** — previously all three ion names rotated with the
  base-edge tangent `(1,0)`, so under `"parallel"` they all read 0°. Each ion now
  follows its own edge tangent: base `(1,0)` → 0°, left `(0.5, √3/2)` → 60°, right
  `(-0.5, √3/2)` → 120° (identity map). Default `"upright"` output is unchanged.
- **Tests** — model defaults/inheritance/override for both fields, parse round-trip,
  invalid-policy rejection, secondary inheritance + override, render tests proving
  axis-vs-tick rotation independence and the ternary per-edge ion rotation.
  Full suite: **968 passed**.

## ✅ Phase 14.58 — Charge-bearing ion labels for the Piper diagram (972 tests)

Render chemical sub/superscripts on the Piper ion labels using matplotlib mathtext,
decoupled from the underlying data column names.

- **`TernaryCoord.labels`** (`core/coord.py`) — optional display labels for the three
  vertices (default `None` = fall back to `channels`, so data columns stay keyed by
  their plain names while the rendered text can carry charges). Validated,
  serialized in `params`, and round-tripped by the ternary converter.
- **Wiring** (`renderer.py`) — `_draw_ternary_frame` draws ion edge labels from
  `coord.labels` instead of `coord.channels` when present.
- **Piper template** (`templates/piper.py`) — default charge-bearing mathtext labels
  for the six standard ions: `Ca^{++}`, `Mg^{++}`, `(Na+K)^{+}` (cations) and
  `SO_4^{--}`, `Cl^{-}`, and a compound `HCO_3^{-} + CO_3^{--}` for the HCO3 vertex.
  Diamond axis titles now summarize the summed ions: `SO_4^{--} + Cl^{-}` (anions,
  was "Anions (%)") and `Ca^{++} + Mg^{++}` (cations, was "Cations (%)"). A new
  `labels: dict[str, str] | None` arg lets callers override any label; unknown ion
  columns fall back to their channel name.
- **Tests** — render asserts all six superscripted ion labels + the HCO3/CO3 compound
  + the two diamond titles; display labels don't alter data channels; custom override;
  TernaryCoord `labels` serialization round-trip. Full suite: **972 passed**.

---

## ✅ Phase 14.59 — Stiff-as-cartesian migration (1039 tests)

The Stiff diagram became an ordinary `CoordCartesian` figure built from the
declarative frame + layer machinery, and the `StiffCoord` / deprecated `PiperCoord`
coordinate types were removed entirely.

- **Named + absolute tick labels** — per-axis flat settings keys
  `x_abs_ticks` / `y_abs_ticks` and `x_tick_labels` / `y_tick_labels` (with
  `abs_ticks_eff()` / `tick_labels_eff()` helpers), read by `parse_axis_settings`;
  `parse_secondary_settings` inherits orientation-prefixed defaults so secondary
  axes can declare their own named rows.
- **Framed xlabel caption** — an `xlabel` caption (e.g. `"meq/L"`) rendered below
  the cartesian frame alongside the tick labels.
- **`GeomPolygon`** — first-class closed filled-polygon geom (`ax.fill`,
  auto-closing), with optional outline `edgecolor` / `edgealpha` / `edgewidth` /
  `edgestyle`; replaces the shape-special-cased area-handler path.
- **Stiff as cartesian template** — `templates/stiff.py` returns a `CoordCartesian`
  `FigureSpec`: raw signed meq/L vertices (7-point closed ring; cations negative on
  the left, anions positive on the right), symmetric `xlim = ±1.5·tick_max`,
  `tick_step = tick_max/2`, `abs_ticks`, `xlabel = "meq/L"`, named cation rows via
  `y_tick_labels` and anion rows via `secondary_y.tick_labels` (the secondary
  `range` equals `ylim = (-0.55, 2.5)` so both label columns align at y = 0, 1, 2);
  a light-blue filled `GeomPolygon` plus dashed center `GeomAbline` and mid-row
  `GeomLine` reference. `figsize` and `title` flow through `settings`; the framed
  title renders once as `fig.suptitle` (children keep their own edge titles).
- **Coord removals** — `StiffCoord` and `PiperCoord` deleted from `core/coord.py`,
  their serializer branches removed (`coord_from_dict` rejects unknown types), and
  the renderer `StiffCoord` dispatch + stiff-drawing section deleted. No references
  remain in `src/` or the tests.
- **Tests** — stiff tests rewritten to the spec-level contract: cartesian coord,
  symmetric limits, half-tick-max ruler, cation/anion named rows, raw signed
  polygon coordinates, serialization round-trip, render smoke (single axis, filled
  polygon, labels, caption, suptitle). New `tests/test_polygon.py` covers
  `GeomPolygon` model/render/serialization. Full suite: **1039 passed**.

---

## Backlog

Unnumbered items not yet assigned to a phase; triaged into a numbered phase when the roadmap advances.

- **Multi-level grouped legends** — `subseries_col` pattern with section headers and aligned columns (from geochemplot's grouped-legend pattern)
- **Dimension legend builder** — `build_dimension_legend()` standalone function from color_col + shape_col + linetype_col
- **Legend ordering / filtering** — allow reordering legend entries, filtering by series

---

## ✅ Phase 15 — Declarative API + provider refactor (interoperability M1 → v0.2.0)

Pipeline interop milestone — item 1 of the M1 vertical slice in
`../PIPELINE_MODULES.md` (`## Implementation Order`). Converts the engine's
entry to a single declarative, provider-driven surface while keeping the
legacy path intact and deprecated (shims removed no earlier than 1.0.0).
**Shipped in v0.2.0** — WPs delivered: wp1 provider contract, wp2 template
registry, wp3 figure generator, wp4 `render_template`, wp5 legacy shims, wp6
base templates, wp7 dendrogram, wp8 CoordGeo geoms, wp9 site_map, wp10
particle_overlay, wp11 interop validation, wp14 site_map basemap tiles
(`tasks/closed/15_*.md`); wp12 docs/roadmap and wp13 epic review wrap up the
phase. Full suite: **1332 passed / 6 skipped** — +293 over the Phase 14.59
baseline of 1039 (the 6 skips are pyproj-gated; none from the warning policy).

- **Data** — `DataProvider` Protocol (`columns` / `resolve` / `expand` /
  `subset` / `unique_values` / `dimensions`), accepted duck-typed;
  `DataFrameProvider` wraps raw frames (standalone use); `DatasetProvider`
  adapts the legacy `Dataset`. No geodata/geochemmodel import anywhere in
  `geofig_engine`.
- **Spec** — exported `TEMPLATES` registry (`register_template` /
  `get_template`) resolving template keys and the keys emitted by
  `geochemmodel.VisualizationEncoding`; a duck-typed template recipe
  (`layers`, `coord`, `default_settings`, `name`) with `FigureTemplate`
  adapted to the same shape.
- **Render** — canonical `render_template(data, template=<key>|FigureTemplate,
  mapping=, settings=, iterators=, facet=, coord=, savedir=) -> list[Figure]`,
  all args after `data`/`template` optional; raw `DataFrame` accepted and
  wrapped. Provider-driven `FigureGenerator`; legacy `FigureEngine` untouched.
- **Registry templates** — `bivariate`, `boxplot_with_points`, `dendrogram`,
  `site_map`, `particle_overlay`, plus the legacy key set
  (`histogram`, `pie`, `radar`, `timeseries`, `isotope`, `npr_nnp`, `anp_agp`,
  `nagph_nag`, `piper`, `stiff`). Phase 15 used thin adapters; Phase 18.4
  replaced them with native builders and retained the factories/shims as
  compatibility surfaces.
- **Geo support** — `CoordGeo`, geo geoms (site point, boundary, label,
  annotation-inset, image), geometry/image renderer handlers, and the `[geo]`
  extra. Tile basemaps were pulled forward from M2 and shipped with `site_map`
  in wp14; the DEM contour geom shipped via Phase 18.2 and the stream geom via
  Phase 18.3. **Deferred to M2:** `GeomTable` / `GeomColorbar`.
- **Audit / compat** — legacy entry preserved as `render_template_legacy`
  (call-time `DeprecationWarning`); `Dataset` & co. re-exported through a
  `deprecated.py` module with **import-time** warnings; public vs deprecated
  `__all__` split.
- **Validation** — standalone `DataFrame` + upstream interop smoke, provider
  conformance; full suite green (1332 passed / 6 skipped — no skips from the
  warning policy; see test counts above).

---

## ✅ Phase 16 — Categorized geom preset database
Replaced the function-registry JSON catalog (`data/functions.json`) with a data-only, categorized preset database in `src/geofig_engine/data/geom_presets/`. Adding a preset now requires only a JSON entry — no code changes.

- **`GeomPreset` / `GeomPresetItem` models** — frozen dataclasses: id, category, tags, items, reference/description/valid_domain/geospatial metadata; items carry validated geom params + constant visual mapping + optional zorder
- **Six annotation geom kinds** — `function_line`, `abline` (slope-intercept or two-point), `hspan`, `vspan`, `rect`, `text`; per-kind validation table (required/allowed mapping keys, bound ordering, scalar-only values)
- **Expression safety preserved** — function_line expressions route through the existing `FunctionValidator` (AST-based) at load time
- **Per-category JSON storage** — bundled `water_isotope.json` (15 migrated entries); loader globs the package directory so adding a file adds a category; errors annotated with file/index/id
- **`GeomPresetRegistry`** — queries by id/category/tags/state, metadata stats, `layers_for(ids)` + `auto_layers(category, geom_kinds)` hydration to standard Layers, lazy global singleton with reset hook
- **User extensibility** — `merge_path(path, overwrite=False)` merges external preset files into a registry at runtime (duplicate-id conflict raises unless overwrite)
- **Legacy shim** — `FunctionLoader.load()` / `get_function_registry()` rebuilt as MathFunction views over function_line presets (func_type retained per-item for lossless round-trip); existing tests pass unmodified
- **Isotope template switched** — `_load_functions()` now sources from `get_geom_preset_registry()`; public API unchanged
- **691 tests pass**

---

## ✅ Phase 17 — IO / Data subpackage (`geofig_engine.io`)
Port and generalize geochemplot's data-handling utilities into a dedicated
`io` subpackage. **Shipped for v0.3.0** — WPs delivered: wp1 EQuIS conversion,
wp2 unit utilities, wp3 column utilities (`tasks/closed/17_*.md`), closed out
by a wp4 epic review. Parts of the scope shipped earlier (Phase 14, `de36ea1`)
under the same `tests/test_io.py`; the `Pipeline`/`PipelineStep` transforms
also cover the Phase 18 "data preprocessing pipeline" item, and the
marker/color combinatorial generators resolve the Backlog item of the same
name. Full suite: **1387 passed / 6 skipped** — +55 over the v0.2.0 baseline
of 1332 (the 6 skips are pyproj-gated; none from the warning policy).

- **EQuIS format conversion**:
  - `equisflat_to_sample_df()` — pivot EQuIS flat to wide
  - `sample_df_to_equisflat()` — melt wide to EQuIS flat
  - `equis_crosstab_to_flat()` — parse EQuIS cross-tab Excel
- **Unit utilities**:
  - `equisflat_normalize_units()` — normalize SI prefixes (nano→milli→kilo) within analyte groups
  - Note: mg/L → meq/L conversion is intentionally excluded — deferred to an external data system
- **Column utilities**:
  - `ecesis_to_sample_df()` — parse Ecesis-style column names with embedded units
  - `create_bins()` — create categorical bins from numeric/datetime columns (range or quantile)
- **Geospatial utilities**:
  - `haversine()` — great-circle distance
  - `path_distance()` — cumulative path distance along ordered points
- **General generators**: `gen_markers()`, `gen_markers_series()`, `gen_markers_cross_grouping()`
- **Constraints** — deterministic, pure-pandas (no new required dependencies);
  input frames never mutated; malformed input raises `ValueError` with
  informative messages; Excel file reading is gated on `openpyxl`
  availability (`pytest.importorskip` in tests; no hard dependency).

---

## ✅ Phase 18.1 — Facet / iterator consistency (bug-fix mini-phase)

Bug-fix mini-phase closing the Phase-15 generator/renderer facet divergence:
`render_template(..., facet=...)` now returns **one multi-panel figure** whose
panels split the facet groups (renderer-side), instead of one single-panel
figure per group. `facet=` + `iterators=` compose as N independent figures,
each carrying the full facet panel grid (parity with the legacy
`FigureEngine` path); `FacetGrid` missing row×col combos render as hidden
axes; empty data + facet renders a single empty panel instead of raising
`ValueError: Facet produced zero panels`; generator `context`/`iterator_key`
carry iterator keys only, so savedir filenames no longer include facet
values. WPs: generator (`18_1_wp1_facet_generator`), tests
(`18_1_wp2_facet_tests`), docs/ROADMAP (`18_1_wp3_facet_docs_roadmap`) —
`tasks/closed/18_1_*.md`. Full suite: **1392 passed / 6 skipped**.

---

## ✅ Phase 18.2 — DEM elevation contours (site_map)

DEM elevation contours for the `site_map` template, ported from the old
geomapper's `add_contours` with a self-contained terrarium DEM stack (no
elevation/GDAL/rasterio dependencies): lazy AWS Terrain Tiles fetches over the
frame's lon/lat extent (10% buffer, bbox-keyed PNG cache) decoded to meters,
with old-geomapper parity (10 m white 0.5 pt at alpha 0.6) and **default-on**
contours — a `dem_source` seam allows synthetic in-bounds DEMs (no network),
`settings={"contours": None}` opts out, and offline/HTTP/DEM failures degrade
to a warning + a contour-free render. WPs: DEM access (`18_2_wp1_dem_io`),
contour stat/geom (`18_2_wp2_stat_geom_contour`), template wiring
(`18_2_wp3_template_wiring`), tests/docs/ROADMAP (`18_2_wp4_tests_docs_roadmap`)
— `tasks/closed/18_2_*.md`. Full suite: **1439 passed / 7 skipped** (all 7
skips gated on pyproj/upstream extras; +16 over the Phase 18.1 baseline of 1392).

---

## ✅ Phase 18.3 — Stream overlay (site_map)

Default-on surface-water streams for the `site_map` template, pulled forward
from M2: a self-contained `io/streams.py` access layer queries the public USGS
National Map `NHDPlus_HR` ArcGIS REST service (layer 3, `ftype = 460`, WGS84
envelope, `resultOffset` pagination capped at `max_pages=5`) with `requests` +
stdlib `json` only — no API key, geopandas/fiona, or `[geo]` extra. A
`GeomStreams` layer in the zorder-1 band (above contour/boundary, below
sites/labels) draws the NaN-separated open multipart frame with the
old-geomapper blue 0.7 pt / alpha 0.7 constant style and **no legend entry**.
A `streams_source(bbox)` seam keeps the whole suite network-free; failures and
truncation warn and render no lines, while an empty successful query (US-only
coverage) is silent. WPs: IO (`18_3_wp1_io_streams`), stat/template wiring
(`18_3_wp2_stat_template_wiring`), tests/docs/roadmap (`18_3_wp3_tests_docs_roadmap`)
— `tasks/closed/18_3_*.md`. Full suite: **1501 passed / 8 skipped** (all 8
skips gated on pyproj/upstream extras; none from the warning policy).

---

## ✅ Phase 18.4 — Legacy template pathway unification

All ten legacy keys are first-class registry templates seeded to native
`*_builder` functions. The eight factory keys return `TemplateRecipe`s and keep
their legacy rendering byte-for-byte; at this phase `piper` / `stiff` returned
`SpecRecipe`s that built linked/composite specs directly and then shared the
normal renderer/legend/savedir path (`iterators` and `facet` remain unsupported
for those two keys). Phase 23 later migrated both to unified `TemplateRecipe`s.
No public key, factory, or shim was removed: `FigureTemplate`,
the scalar/spec-builder functions, and `legacy_adapter` remain compatibility
surfaces, with `legacy_adapter` deprecated and removed no earlier than 1.0.0.
WPs: native recipe builders (`18_4_wp1_native_recipe_builders`),
`piper`/`stiff` registry builders (`18_4_wp2_spec_builder_templates`),
tests/docs/roadmap (`18_4_wp3_tests_docs_roadmap`). Full suite:
**1576 passed / 8 skipped** (all 8 skips gated on pyproj/upstream extras; none
from the warning policy).

---

## ✅ Phase 19 — Dashboard serialization and incremental updates

Target **v0.5.0**; shipped additively, with no removals before 1.0.0. Added a
Matplotlib-free spec build path and a versioned dashboard wire format so a web
frontend can receive full snapshots and apply higher-frequency data/template
patches. The existing `spec_to_json` / `spec_from_json` round-trip format stays
intact; the dashboard schema is a parallel projection, not a replacement.
`MatplotlibRenderer` continues to consume `FigureSpec` objects and does not
ingest dashboard JSON. Frontend rendering and WebSocket/SSE transport remain
out of scope.

WPs (all complete): spec-only template API
(`19_wp1_spec_only_template_api`), dashboard wire schema
(`19_wp2_dashboard_wire_schema`), incremental update protocol
(`19_wp3_incremental_update_protocol`), tests/docs/roadmap
(`19_wp4_tests_docs_roadmap`). Full suite: **1643 passed / 8 skipped** (all 8
skips pyproj/upstream-gated; none from the warning policy). The version bump and
tag remain a separate release commit.

---

## ✅ v0.3.2 closeout — style and geo viewport patches

Bundled with the 18.3 release: generic `point_size` and native tick-font
knobs (plus explicit Piper/Stiff font/point-size builder parameters) with
appearance-preserving defaults; basemap tile fetches now honor declared
`xlim`/`ylim` (partial-axis fallback, `CoordFlipped` swap); and
`site_map_builder(... {"contours": {"dem_bounds": ...}})` now pins the DEM
fetch extent. Full suite: **1501 passed / 8 skipped**.

---

## ✅ Phase 18 — Infrastructure

- **Multithread / parallel iteration processing** — parse iterators in parallel thread pool *(deferred — archived from active planning; revisit only when profiling justifies parallel spec construction)*
- **Data preprocessing pipeline** — assign new columns / groups / aggregates before spec building *(shipped — Phase 17, `io/preprocess.py`)*
- **Multi-page figure output** — render multiple specs onto pages (e.g., PDF with one plot per page) *(archived — out of scope; geofig-engine emits raw figures and page/layout assembly is handled externally)*
- **Axis limit overrides per layer** — expose xlim/ylim per layer, not just globally *(shipped — Phase 14, `de36ea1`)*

---

## ✅ Phase 20 — Distribution and shareability (v0.5.1)

Prepares the v0.5.0 tree for handoff to another machine without changing the
public API. Setuptools discovers all `geofig_engine*`
subpackages; `numpy` and `openpyxl` join `pandas`/`matplotlib` as runtime
dependencies; `dev` / `geo` / `network` / `full` extras separate optional
capabilities; preset JSON and `py.typed` are declared as package data and
`MANIFEST.in` carries the install/versioning docs into sdists. `INSTALL.md`
documents source, wheel, offline, headless, geo/network, and verification flows,
with `constraints.txt` pinning the validated core versions.

WP: `20_1_packaging_distribution` (complete). Shipped in v0.5.1; the version
bump and tag are a separate release commit.

---

## ✅ Phase 21 — Template description API (v0.6.0)

Adds a data-free, machine-readable contract for the registered template set so
a front-service can render the correct mapping controls without importing
builder internals or building specs. Built-in builders declare their fields,
required data columns, auto-detection candidates, and iterator/facet
capabilities; third-party builders are described by marked inference.
Target: next MINOR release (v0.6.0).

WP: `21_wp1_template_description_api` (complete). Shipped in v0.6.0; the version
bump and tag are a separate release commit. No API removals or deprecations.

---

## ✅ Phase 22 — Template-scoped mapping proxies (shipped in v0.8.0)

Extends the Phase 21 mapping contract with per-template aliases so a polar
template can describe canonical `x` / `y` channels as `theta` / `r`. Proxies are
declared on `MappingField`, published in version-2 descriptions, and normalized
to canonical keys before builders see the mapping, including builders that
consume the mapping themselves. `pie` and `radar` are the first proof case; the
domain catalog now covers `isotope`, `timeseries`, `site_map`,
`boxplot_with_points`, `histogram`, `anp_agp`, `npr_nnp`, `nagph_nag`, and
`particle_overlay`. Removal of the unused typing enums remains tracked in WP2.
Target: next MINOR release (v0.7.0).

WP: `22_wp1_mapping_proxy_names` (complete). WP:
`22_wp2_remove_deprecated_typing_enums` (complete). WP:
`22_wp3_proxy_catalog` (complete). Shipped in v0.8.0 (no v0.7.0 release was
cut); the version bump and tag are a separate release commit.

---

## ✅ Phase 23 — Generic triaxis figures (v0.8.0)

Adds the canonical `z` geom channel and a generic `StatTriaxisFractions` that
normalizes three grouped numeric source columns into canonical `x` / `y` / `z`
fractions or percentages, so triaxis coords and renderers can consume canonical
channels without domain-specific column names. Later work packages generalize
the ternary coord/frame into `CoordTriaxis`, seed a standalone `triaxis`
template, build the unified recipe model, finish the composite-template
migration by moving Stiff onto a named vertex stat, and close out identity and
capability negotiation. Target: next MINOR release (v0.8.0).

WP: `23_wp1_canonical_z_and_triaxis_stat` (complete),
`23_wp2_triaxis_coord_and_renderer` (complete; generic `CoordTriaxis`, settings-
driven `_draw_triaxis_frame`, and a seeded `triaxis` key with `a`/`b`/`c`
proxies), `23_wp3_layer_scoped_mapping_metadata` (complete; schema v3 with
`qualified_key`, duplicate canonical keys across layers, and layer-aware
qualified/proxy binding), `23_wp4_unified_recipe_model` (complete; `Recipe is
TemplateRecipe`, one `build_recipe_specs(recipe, BuildContext)` path, plan value
objects, and a call-time-warning `SpecRecipe` wrapper removed no earlier than
1.0.0), `23_wp5_piper_triaxis_migration` (complete; `piper_builder()` returns a
unified `TemplateRecipe` with `StatTriaxisFractions` + `CoordTriaxis` triangle
children and a `StatIonFractions` diamond child, identical rendered output and
`build_piper_specs()` compatibility wrapper), `23_wp6_stiff_declarative_migration`
(complete; `stiff_builder()` returns a unified `TemplateRecipe` with a
`StatStiffVertices` derived step and `settings_from_data()` hook; the one-row
contract is declared and enforced by the shared metadata validator; rendered
PNG matches the pre-WP golden; `build_stiff_specs()` / `plot_stiff()` remain
compatibility wrappers), `23_wp7_capability_identity_and_compat` (complete;
seeded specs inherit their registry key as `template_name`, children follow the
parent, direct recipes keep `"custom"`, capability errors are metadata-driven,
the renderer names templates in facet-with-children errors, and the dashboard
hash/identity migration is documented without a wire-format change).

Shipped in v0.8.0; the version bump and tag are a separate release commit.

---

---

## 🚧 Phase 23.1 — Legend channel selection & render channel bindings (shipped in v0.8.1)

Charts whose template mappings bind non-positional channels (`marker`, `style`,
`alpha`, `width`) to data columns fail in the legend path: a categorical
`marker` reaches `Line2D` as a raw label, a categorical `style` is rejected as a
linestyle, and composite templates (`piper`) yield an empty legend because their
point layers live in `spec.children`. The legend also offers no way to choose
which mapping groups appear. This phase adds shared renderer-free resolvers and
one legend extraction path used by the Matplotlib accumulator and the dashboard
serializer, then makes the plot handlers consume the same resolved channel
values. Target: PATCH release (v0.8.1).

WP: `23_1_legend_channels` (shipped in v0.8.1: `core.channels`
marker/linestyle/alpha/width resolvers, renderer-free `core.legend` extraction
with composite child traversal, optional `settings["legend"]` channel selection,
alpha-aware handles, dashboard parity, and `legend.png` opt-out). WP:
`23_2_render_channel_bindings` (shipped in v0.8.1: handler-level
column bindings for `alpha`, `width`, and `style` - per-element point/bar/box/
violin/area/ribbon alpha, per-bar and per-box width, per-box linestyles, and
per-segment `LineCollection` lines - plus precise single-artist `ValueError`s and
the chart-failure matrix coverage). WP: `23_3_legend_continuous_channels`
(shipped in v0.8.2: `LegendEntry.width` and width-aware handles, selectable
`alpha` / `width` continuous channels with min/middle/max scale blocks,
explicit-vs-default block emission, `shape` → `marker` grouping for site
points, and clear `ValueError`s for undeclared registry mapping keys). Full
suite: **1983 passed / 8 skipped** (the 8 skips are optional-dependency gates,
not warning-policy skips).

---

## 🚧 Phase 24 — Template-declared mapping contract & complete point channels (shipped in v0.8.3)

Templates declare their mapping contract, and the audit found several templates
that accept a visual channel in their execution flow but never declare it, so
`_resolve_mapping` rejected the user's mapping with `unknown mapping key`. This
phase documents the contract (fields are declared by the template, not inherited
from its layers; `layer=` is an owner/qualifier hint; per-layer inheritance is
rejected because duplicate canonical keys force ambiguity and cannot reach
child-plan layers; schema-v3 per-layer declaration is the opt-in exception) and
closes the gaps. `triaxis` gains point `marker`/`size`/`alpha`,
`boxplot_with_points` gains point `marker`/`size`, `radar` gains line
`style`/`width`/`alpha`, `site_map` gains point `marker` (proxy `shape`)/`size`/
`alpha`, and `particle_overlay` gains point `marker`/`alpha` (`size` stays
stat-driven). The resolver, `MappingField`, and schema version are unchanged,
and `allow_additional` is documented as reserved/informational. The phase also
closes two triaxis-only follow-ups: `zlabel` overrides the right-edge (z-slot)
label, and `grid: false` now suppresses the interior triangle grid instead of
being ignored.

WP: `24_1_template_mapping_gaps`, `24_2_datetime_varying_lines`, and
`24_3_triaxis_zlabel_grid_toggle` (shipped in v0.8.3: template-declared
mapping contract and complete point-channel coverage, datetime-aware
varying-line rendering, and triaxis `zlabel` plus working `grid: false`). Full
suite: **2016 passed / 8 skipped** (the 8 skips are optional-dependency gates,
not warning-policy skips).

---

## Phase 25 — Alpha channel normalization (v0.8.4 → v0.8.5)

Visual `alpha` bindings are self-normalizing: any numeric column or constant is
mapped into `0..1` through `resolve_alpha_values` instead of raising when a
value falls outside the range. Values already inside the range pass through
unchanged; out-of-range values are min-max scaled across the layer's finite
values (minimum → transparent, maximum → opaque), a constant out-of-range
value clips to the nearest bound, and missing values stay opaque. Renderers and
legend continuous blocks share the resolver, so plot alphas and
`alpha: <column>` samples always agree, and percent-style columns need no
preprocessing. WP: `25_1_alpha_normalization_docs` (shipped in v0.8.4: API
reference updates across `core`, `renderers`, `templates`, and `engine`).

WP `25_2_categorical_alpha_size_ramps` extends the same normalization to
categorical columns: unique values are ranked in first-occurrence order and
mapped onto a linear `0.1..1.0` alpha ramp (non-zero start, so the first
category stays visible), while a new `resolve_size_values` /
`SIZE_RAMP = (20.0, 200.0)` pair ramps categorical `size` columns onto marker
areas in points². A single category takes each ramp's maximum, missing values
keep the channel defaults (`alpha=1.0`, `size=NaN`), numeric input is unchanged,
and non-numeric constants still raise `ValueError`. `point` and `site_point`
resolve both channels through the shared helpers; `GeomText`'s font-size `size`
stays numeric-only. `alpha: <column>` legend blocks sample the resolved ramp.
Full suite: **2050 passed / 8 skipped** (the 8 skips are optional-dependency
gates, not warning-policy skips).

WP `25_3_pie_radius_geometry` makes the `pie` template's mapped radius a
genuine polar radius (breaking, pre-1.0). A new `StatPie` (`name="pie"`) emits
one slice per unique combination of the categorical `theta` column and each
column-bound `color`/`alpha` source, in legend precedence order. Slice width is
`2π · S_i / Σ S` (numeric theta sum, or non-null row count for categorical
theta), the center is the width midpoint, and the radius is the theta-weighted
mean of the non-null `r` values (plain mean for categorical/zero theta, `1.0`
when no radius is mapped). The wedge area `½ · r² · w` is a midpoint Riemann
approximation of `∫ ½ r(θ)² dθ`. `y` becomes optional, `color`/`alpha` are
`column_or_value` channels, and `StatSum` stays unchanged for previously
serialized specs. Full suite: **2076 passed / 8 skipped** (the 8 skips are
optional-dependency gates, not warning-policy skips).

---

## Phase 26 — Interactive Bokeh renderer backend (shipped in v0.9.0)

`MatplotlibRenderer` was the only production backend, so every figure was a
static image. This phase adds `BokehRenderer`, a second backend over the same
resolved `FigureSpec` contract, so downstream applications can embed figures in
a Panel/Bokeh page and get native pan/zoom, hover tooltips, and clickable
legends. The boundary is deliberately narrow: the engine ships the renderer and
HTML persistence, not a dashboard, widget layer, or server. Panel consumes the
returned Bokeh models and is never imported by the package.

Scope: cartesian coords (`CoordCartesian`, `CoordFlipped`, and
`CoordFixed(ratio=1.0)`), the 26_2 geom set plus `box` / `violin`, `FacetWrap` /
`FacetGrid` panels with shared or free ranges, native legends with
click-to-mute/hide, a default-on `HoverTool`, `settings["bokeh"]` sizing / tools
/ resources, and HTML `savedir` output with no separate legend artifact. The
shared channel helpers (`resolve_color_values`, `resolve_group_order`, and
`dodge_positions`) moved to `core`, so matplotlib and Bokeh agree on colours,
group ordering, and dodge positions while matplotlib output stays unchanged.

Deferred to a follow-up phase: polar / ternary / geo coords, linked child axes,
contour / image-inset / particle overlays, tick steps, `tick_labels`,
`abs_ticks`, secondary scales, arrow annotations, label-rotation policies, and
continuous `alpha`/`width` legend blocks. These raise `NotImplementedError`
naming the feature and stay on matplotlib.

WP: `26_1_bokeh_foundation` (shipped: `renderers/bokeh` package, lazy
`get_renderer` / `available_renderers` registry, `render_template` dispatch,
renderer-neutral `default_suffix` / `save`, HTML persistence, and the `[bokeh]`
/ `[panel]` extras). WP: `26_2_cartesian_geoms` (shipped: cartesian glyph
handlers, one `ColumnDataSource` per layer/group, shared colour resolution,
`AxisFormat` axis mapping, hover, and unsupported-feature errors). WP:
`26_3_facets_legends` (shipped: `GridPlot` facets with shared/free ranges,
native legends, click policy, and legend-channel selection parity). WP:
`26_4_box_violin` (shipped: box/violin glyph composition from primitive Bokeh
glyphs and the `boxplot_with_points` overlay). WP: `26_5_docs_release`
(documentation, changelog, roadmap/architecture/install updates, and the v0.9.0
release). Full suite: **2205 passed / 8 skipped** (the 8 skips are
optional-dependency gates, not warning-policy skips).
