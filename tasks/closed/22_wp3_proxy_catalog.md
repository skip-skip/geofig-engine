# Domain-specific mapping proxy catalog

**Status**: complete
**Phase**: 22
**Version target**: v0.7.0
**Dependencies**: `22_wp1_mapping_proxy_names.md`

## Description

Apply the proxy mechanism delivered by `22_wp1_mapping_proxy_names.md` to the
domain-specific templates where `x` / `y` is ambiguous. WP1 stays focused on the
schema/runtime mechanism plus `pie` / `radar` as the polar proof; this ticket
adds the rest of the catalog.

Proxy names are template-scoped aliases for canonical mapping keys. They do not
replace or rename canonical keys, and they do not change renderer, coord, stat,
or data-requirement behavior. Reusing a proxy name across templates is allowed
(for example, `value` means `x` in `histogram` but `y` in `timeseries`).

The agreed catalog is:

| Template | Canonical field | Proxy name(s) |
| --- | --- | --- |
| `isotope` | `x` | `d18O` |
| `isotope` | `y` | `dD`, `deuterium` |
| `timeseries` | `x` | `time`, `date` |
| `timeseries` | `y` | `value` |
| `site_map` | `x` | `longitude`, `lon`, `easting` |
| `site_map` | `y` | `latitude`, `lat`, `northing` |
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

`pie` / `radar` (`theta` / `r`) are already covered by WP1 and are not repeated
here. `d18O` / `dD` are case-sensitive and intentionally preserve isotope
notation.

## Files to modify

- `src/geofig_engine/templates/isotope.py` — declare `d18O` / `dD` /
  `deuterium` proxies and update labels/descriptions.
- `src/geofig_engine/templates/timeseries.py` — declare `time` / `date` and
  `value` proxies.
- `src/geofig_engine/templates/site_map.py` — declare longitude/latitude and
  `lon` / `lat` / `easting` / `northing` proxies.
- `src/geofig_engine/templates/boxplot_with_points.py` — declare `group` /
  `value` proxies.
- `src/geofig_engine/templates/histogram.py` — declare `value` for `x`.
- `src/geofig_engine/templates/anp_agp.py` — declare `agp` / `anp` proxies.
- `src/geofig_engine/templates/npr_nnp.py` — declare `npr` / `nnp` proxies.
- `src/geofig_engine/templates/nagph_nag.py` — declare `nag_ph` / `nag` proxies.
- `src/geofig_engine/templates/particle_overlay.py` — declare `centroid_x`,
  `centroid_y`, `particle_class`, and `particle_area` proxies.
- `tests/test_template_descriptions.py` — assert the exact proxy catalog in
  descriptors and keep all seeded payloads strict-JSON-safe.
- `tests/test_pipeline_templates.py` — assert proxy-vs-canonical spec
  equivalence for every catalog template that accepts user mapping.
- `docs/api/templates.md` — publish the proxy catalog and naming rules.
- `CHANGELOG.md`, `ROADMAP.md`, `INSTALL.md` — update the Phase 22 note and
  passing-test baseline.

## Changes

- Add `proxies=(...)` to the listed `mapping_field(...)` declarations only.
- Keep every canonical `key`, default, candidate, binding, and description
  otherwise intact; refine labels/descriptions only where a proxy is added.
- Do not add proxies to generic visual channels (`color`, `marker`, `size`,
  `style`, `width`, `alpha`) or to fields that are already descriptive
  (`boundary`, `label`, `image`, `contour_x`, `contour_y`).
- Do not add proxies to `bivariate`, `dendrogram`, `piper`, or `stiff`; those
  templates have no domain-specific canonical mapping contract to rename.

## Acceptance criteria

- [ ] Every catalog row above appears in `describe_template(...)` with the exact
      proxy spelling; `d18O` and `dD` remain case-sensitive.
- [ ] All canonical mapping keys for those templates still work unchanged and
      still appear in the descriptor alongside their proxies.
- [ ] For each catalog template, `build_template_specs()` with a proxy key
      produces specs equal to the same call with the canonical `x` / `y` /
      `class` / `area` key.
- [ ] Proxy/key and proxy/proxy collisions remain rejected by the WP1
      validation; no catalog entry introduces a collision within its template.
- [ ] `bivariate`, `dendrogram`, `piper`, `stiff`, and generic visual channels
      have no new proxies.
- [ ] Every seeded descriptor remains `source="declared"`, `complete=true`,
      and strict-JSON-safe.
- [ ] No renderer, coord, stat, or data-requirement behavior changes.
- [ ] No upstream `geodata` / `geochemmodel` imports, no new dependencies, and
      no use of the `utils.typing` enums removed by WP2.
- [ ] `PYTHONPATH=src pytest` stays green with no new skips; `INSTALL.md`
      baseline is updated.
