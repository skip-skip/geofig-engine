# Template mapping contract and complete point-channel coverage

**Status**: complete
**Phase**: 24
**Version target**: v0.9.0
**Dependencies**: `23_3_legend_continuous_channels.md`, `23_wp3_layer_scoped_mapping_metadata.md`

## Description

Template mappings are declared by the template, not inherited from the layers it
builds. `mapping_fields` is the contract; `layer=` names the primary owner and
forms `qualified_key`, but a canonical key declared once binds globally and is
applied to every layer already bound to that source. This ticket records that
decision and closes the resulting discoverability gaps: several templates accept
a visual channel in their execution flow but do not declare it, so
`_resolve_mapping` rejects the user's mapping with `unknown mapping key`.

The rejected alternative is per-layer inheritance: deriving fields from every
layer's `Geom` channels. With two point layers the same canonical key would be
declared twice, `_resolve_mapping` would raise `ambiguous mapping`, and every
caller would be forced onto `layer.key`. Composite plans are worse: `piper`
keeps its point layers in `spec.children`, while layer-scoped overrides only
walk top-level `recipe.layers`, so duplicated per-child keys would raise
`mapping refers to unknown layer(s)` instead of binding. Per-layer binding
therefore stays opt-in (schema v3), used only by a template that deliberately
declares the same key on multiple layers.

Audit rule: declare a channel only when the builder/stat actually forwards it.
A `Geom` optional channel is not sufficient evidence — `histogram`'s `width` is
the stat's bin width, `pie`'s `width`/`color`/`label` are stat outputs, and
`bar`/`box` `label` is not consumed by the handlers.

### Audit result

| Template | Declared today | Execution-supported but undeclared | Work |
| --- | --- | --- | --- |
| `anp_agp`, `bivariate`, `isotope`, `nagph_nag`, `npr_nnp` | point `x`,`y`,`color`,`marker`,`size`,`alpha` | none | none |
| `timeseries` | line `x`,`y`,`color`,`style`,`width`,`alpha`; point `marker`,`size` | none (one mapping reaches both layers, so `color`/`alpha` also apply to points) | documentation only |
| `piper` | points `color`,`marker`,`size`,`alpha` | none | none |
| `triaxis` | point `x`,`y`,`z`,`color` | **`marker`,`size`,`alpha`** | declare + forward |
| `boxplot_with_points` | box `x`,`y`,`color`,`style`,`width`,`alpha` | **point `marker`,`size`** | declare only (factory already forwards the whole mapping to both layers) |
| `radar` | line `x`,`y`,`color` | **line `style`,`width`,`alpha`** | declare + forward (area fill alpha stays the `fill_alpha` setting) |
| `site_map` | points `x`,`y`,`color`; boundary flag; labels label | **points `marker` (mapped to `shape`), `size`, `alpha`** | declare + wire |
| `particle_overlay` | points `x`,`y`,`color`,`class`,`area` | **points `marker`,`alpha`** | declare + wire (`size` stays driven by `area`) |
| `histogram`, `pie` | see above | none (stat-derived channels) | none |
| `dendrogram`, `stiff` | no user mapping by design | none | none |

Additional documentation gap: `mapping.allow_additional` is metadata-only.
Unknown keys are rejected for every described template even when it is `True`
(`_resolve_mapping` does not consult it). This ticket documents that it is
reserved/informational rather than a pass-through switch; behaviour is not
changed, because silently accepting unknown keys would hide typos.

No template currently declares the same canonical key on multiple layers, so no
ambiguity, qualified-key, proxy, or schema change is introduced. The template
description schema stays at version 3.

### Scope

- `triaxis` exposes the full `GeomPoint` channel set: `color`, `marker`, `size`,
  `alpha` (plus the `x`/`y`/`z` slot inputs).
- `boxplot_with_points` exposes point `marker` and `size`; `style`/`width`
  remain box channels.
- `radar` exposes line `style`, `width`, and `alpha`; the area layer keeps the
  constant `fill_alpha` fill.
- `site_map` exposes point `marker` (proxy `shape`, translated to the
  site-point `shape` channel), `size`, and `alpha`. Label/boundary colour and
  alpha stay constant geom styling, not user columns.
- `particle_overlay` exposes point `marker` and `alpha`; `size` remains the
  stat's `area` channel.

Non-goals: per-layer mapping inheritance, resolver/`MappingField` changes,
schema version bump, changing `allow_additional` semantics, adding channels to
templates whose builders do not forward them.

## Files to modify

- `src/geofig_engine/templates/triaxis.py` — declare `marker`/`size`/`alpha`
  and forward the point channels from the effective mapping.
- `src/geofig_engine/templates/boxplot_with_points.py` — declare point
  `marker`/`size`; no builder change.
- `src/geofig_engine/templates/radar.py` — declare line `style`/`width`/`alpha`
  and copy them into the line layer mapping.
- `src/geofig_engine/templates/site_map.py` — declare point
  `marker` (proxy `shape`)/`size`/`alpha`; hoist the points mapping and wire the
  optional channels, translating `marker` to `shape`.
- `src/geofig_engine/templates/particle_overlay.py` — declare point
  `marker`/`alpha`; hoist the points mapping and forward them.
- `tests/test_template_descriptions.py` — seeded descriptors publish the new
  fields with the expected `qualified_key`; no seeded template declares a
  duplicate canonical key.
- `tests/test_pipeline_templates.py` — triaxis, boxplot, and radar channel
  binding/rendering; triaxis `point.marker` equals `marker`.
- `tests/test_site_map.py` — `marker`/`shape`, `size`, and `alpha` bind and
  render with basemap, contours, and streams disabled (offline).
- `tests/test_particle_overlay.py` — `marker` and `alpha` bind and render.
- `docs/api/templates.md` — add the template-declared mapping-contract note;
  update the `triaxis`, `boxplot_with_points`, and `radar` mapping parameter
  docs.
- `docs/api/engine.md` — link the contract note from the mapping-field section;
  document `allow_additional` as reserved; note the optional visual channels on
  the `triaxis` seeded-key row.
- `CHANGELOG.md`, `ROADMAP.md`, `INSTALL.md` — unreleased entry, Phase 24
  record, and updated test baseline.
- `docs/api/templates.md` — note that `timeseries` `color`/`alpha` also apply to
  the point layer even though their field owner is `line`.

## Changes

- `triaxis`: add `mapping_field`s `marker` (`category`), `size` (`number`), and
  `alpha` (`number`), all `binding="column_or_value"` and `layer="point"`, with
  the same labels/descriptions as `bivariate`. Replace the `color`-only builder
  special case with a loop over `("color", "marker", "size", "alpha")` that
  copies present channels from the effective mapping into `layer_mapping`.
  Forwarding stays conditional so a mapping-less build still produces
  `visual_mapping == {"x", "y", "z"}`; the module docstring mentions the
  optional visual channels.
- `boxplot_with_points`: add `marker` (`category`) and `size` (`number`) with
  `layer="point"`. The legacy factory already passes the entire mapping to both
  layers; the box handler ignores these channels. No builder change.
- `radar`: add `style` (`category`), `width` (`number`), and `alpha` (`number`)
  with `layer="line"`; copy them from the effective mapping into `line_mapping`.
  The area layer continues to receive only the constant `fill_alpha`, so a
  per-row `alpha` never changes the fill.
- `site_map`: add `marker` (`category`, `proxies=("shape",)`), `size`
  (`number`), and `alpha` (`number`), all `binding="column_or_value"` and
  `layer="points"`. Build the points layer mapping as a dict and, when the
  effective mapping carries them, set `shape` from `marker` and forward `size`
  and `alpha`. The points stat copies the frame, so provider columns remain
  resolvable; the generic per-layer override pass keeps working for the
  canonical keys.
- `particle_overlay`: add `marker` (`category`) and `alpha` (`number`) with
  `layer="points"`. Hoist the points layer mapping and forward the channels when
  present. `size` stays the stat-produced `area` channel and is not exposed as
  a user mapping.
- No changes to `engine/api.py`, `engine/template_description.py`, the resolver,
  or the schema version. No upstream `geodata`/`geochemmodel` imports and no new
  dependencies.
- Documentation states the design decision and its rationale, the audit rule,
  and that `layer=` is a qualifier/owner hint rather than an inheritance hook.

## Acceptance criteria

- [ ] `describe_template("triaxis")` publishes `color`, `marker`, `size`, and
      `alpha` on layer `point` (qualified keys `point.*`), alongside required
      `x`/`y`/`z`; a triaxis build with `marker`, `size`, and `alpha` puts those
      sources in the point layer's `visual_mapping`, and `point.marker` produces
      the same spec as `marker`.
- [ ] `render_template(df, "triaxis", mapping={"x": ..., "y": ..., "z": ...,
      "color": ..., "marker": ..., "size": ..., "alpha": ...})` renders and the
      legend shows the `marker` group; a build with no optional channels still
      yields `visual_mapping == {"x", "y", "z"}`.
- [ ] `boxplot_with_points` accepts `marker` and `size`: both reach the overlaid
      point layer's `visual_mapping`, render without error, and the box layer is
      unaffected.
- [ ] `radar` accepts `style`, `width`, and `alpha`: the line layer receives
      them, column values resolve to linestyles/widths/alphas through the shared
      resolvers, and the area fill keeps `fill_alpha`.
- [ ] `site_map` accepts `marker`/`shape`, `size`, and `alpha`: each reaches the
      points layer (`shape` for marker), renders offline with
      `settings={"basemap": None, "contours": None, "streams": None}`, and a
      `shape` proxy produces the same spec as `marker`.
- [ ] `particle_overlay` accepts `marker` and `alpha`: both reach the points
      layer and render; `area` still drives marker size.
- [ ] Every seeded template description has unique canonical keys, emits the
      `layer.key` invariant for every field, and strict JSON serialisation still
      passes.
- [ ] Unknown-key errors for the changed templates list the newly declared
      canonical/qualified keys and proxies.
- [ ] `docs/api/templates.md` contains the template-declared mapping-contract
      section (shared channels declared once; per-layer inheritance rejected
      because it forces ambiguous canonical keys and cannot reach child-plan
      layers; schema-v3 per-layer declaration is the opt-in exception), and the
      per-template mapping docs match the declared fields.
- [ ] `docs/api/engine.md` links that section, documents `allow_additional` as
      reserved/informational, and lists the triaxis optional visual channels.
- [ ] `PYTHONPATH=src pytest` is green with the new tests; skips stay at the 8
      optional-dependency gates (no warning-policy skips); `INSTALL.md` baseline
      and `ROADMAP.md` Phase 24 entry are updated.
