# Datetime x in varying-line rendering

**Status**: complete
**Phase**: 24
**Version target**: v0.9.0
**Dependencies**: `23_2_render_channel_bindings.md`

## Description

`_draw_varying_lines` (`renderers/matplotlib/handlers.py:169`) converts both
position channels with `np.asarray(..., dtype=float)` so a line whose `alpha`,
`width`, or `style` varies per segment can be drawn as a `LineCollection`. A
datetime x-axis breaks that coercion:

- A naive `datetime64` Series becomes its integer nanosecond value
  (~`1.7e18`), so the `LineCollection` segments land far outside the data
  window. The axis limits stay nominally finite, but the affine transform
  overflows during `FigureCanvasAgg.draw()` (downstream the chart endpoint
  fails while saving the PNG).
- A timezone-aware `datetime64[ns, tz]` Series is rejected by `float()`
  (`TypeError`) rather than rendered.

This reproduces whenever any of `alpha` / `width` / `style` is column-bound (or
an array constant) on a datetime x-axis, which is the normal `timeseries` shape
and the normal chart path. Plain `timeseries` lines (no varying
channel) render because `render_line` hands matplotlib the `datetime64` values
directly; only the varying-line branch coerces to float.

Fix: convert datetime axes to matplotlib date numbers with
`matplotlib.dates.date2num` before building the `LineCollection`.
`date2num` accepts a naive or timezone-aware Series (and a `datetime64`
ndarray) directly, so no deprecated `.dt.to_pydatetime()` call is needed.

### Audit of the same `dtype=float` pattern on x/y

Only two x/y coercions force `dtype=float` in the renderer handlers:

| Path | Code | Datetime risk | Action |
| --- | --- | --- | --- |
| `_draw_varying_lines` (`handlers.py:188-189`) | `np.asarray(..., dtype=float)` on `x`/`y` | **yes** — the reported bug | route through the new date-aware helper |
| `render_boundary` (`handlers.py:1352-1353`) | same | no — boundary rings are lon/lat geo or pixel contour coordinates by contract (`GeomBoundary`), never datetime | leave numeric; record the audit conclusion |

The other line/area/glyph paths do **not** coerce x/y to float, so matplotlib
keeps datetime handling:

| Path | Behaviour |
| --- | --- |
| `render_line` grouped (`_draw_lines_grouped`) | passes `.values` (datetime64) to `ax.plot` |
| `render_step_line` | `np.asarray` without `dtype`, then `ax.step` |
| `render_area` / `_draw_areas_grouped` | `np.asarray` without `dtype`, then `fill_between`/`fill` |
| `_step_segments` | operates on the already-normalized numeric arrays from `_draw_varying_lines` |
| `render_point` / `render_site_point` | pass x/y series to `ax.scatter` without float coercion |
| `core/coord.py`, `core/link.py`, `site_map.py`, `core/legend.py` | float-domain coordinate/grid math, not datetime data |

Scope/non-goals: fix the varying-line branch and lock the audit with a
regression test for the point path. Do not change datetime tick formatting,
timezone conversion policy, or the coord/stat layers. No new dependencies
(`matplotlib` is already a hard dependency).

## Files to modify

- `src/geofig_engine/renderers/matplotlib/handlers.py` — import
  `matplotlib.dates as mdates`; add a module-level `_axis_values(values)` helper
  and use it for both `x` and `y` in `_draw_varying_lines`. Document why
  `render_boundary` keeps its numeric coercion (audit result).
- `tests/test_pipeline_templates.py` — datetime regression tests through
  `render_template`/`build_template_specs` in the existing
  `TestTemplateColumnBoundChannels` class: naive and timezone-aware x with
  `alpha`, `width`, and `style` each bound separately, render plus
  `FigureCanvasAgg.draw()`, `LineCollection` segments equal to
  `mdates.date2num` output, and finite axis limits. Add a `bivariate` +
  datetime-x + `alpha` guard for the audited scatter path.
- `CHANGELOG.md`, `ROADMAP.md`, `INSTALL.md` — unreleased entry, Phase 24 WP
  record, new test baseline.

## Changes

- **Date-aware axis helper** in `handlers.py`:

  ```python
  import matplotlib.dates as mdates

  def _axis_values(values: Any) -> np.ndarray:
      """Return float axis values, mapping datetimes to Matplotlib date numbers."""
      if pd.api.types.is_datetime64_any_dtype(values):
          return np.asarray(mdates.date2num(values))
      return np.asarray(
          values.values if isinstance(values, pd.Series) else values,
          dtype=float,
      )
  ```

  `is_datetime64_any_dtype` is true for a naive Series, a timezone-aware
  Series, and a `datetime64` ndarray, so the helper covers every container the
  handler may receive. `date2num` handles timezone-aware input directly; do
  **not** call the deprecated `.dt.to_pydatetime()`.
- Replace the two coercion lines in `_draw_varying_lines` with
  `x_arr = _axis_values(x)` and `y_arr = _axis_values(y)`. Numeric channels keep
  exactly today's `float` output, so existing segment ordering, NaN skipping,
  and grouping are unchanged. Applying the helper to `y` is symmetric and
  harmless (datetime y is rare but valid); the tests focus on x.
- Use `x_arr`/`y_arr` everywhere downstream (sort, segments, step/polar), so
  LineCollection coordinates are date numbers (days since the epoch), matching
  the axis unit matplotlib assigns to a datetime x-axis.
- Leave `render_boundary` numeric: its x/y are geographic lon/lat or pixel
  contour coordinates by contract. Add a short comment recording that the
  audit checked it and it cannot carry datetime data.
- No changes to templates, stats, coords, schemas, or mapping declarations.

## Acceptance criteria

- [ ] `_draw_varying_lines` normalizes x and y through `_axis_values`:
      datetime64 / timezone-aware inputs go through `mdates.date2num`, numeric
      inputs are unchanged, and no `.dt.to_pydatetime()` call is introduced.
- [ ] A `timeseries` line with a naive datetime x renders for `alpha`, `width`,
      and `style` **each bound separately**; the resulting `LineCollection`
      segment endpoints equal `mdates.date2num(df["time"])` pairs.
- [ ] The same holds for a timezone-aware datetime x (`pd.to_datetime(...,
      utc=True)` or `tz_localize`).
- [ ] Each datetime render survives `FigureCanvasAgg(fig).draw()` (this is the
      overflow the float-nanosecond path triggers), and the x-axis limits are
      finite (`np.isfinite(ax.get_xlim()).all()`).
- [ ] A `bivariate` scatter with datetime x + `alpha` renders and draws,
      confirming the audited point path needs no conversion.
- [ ] The audit is recorded in code/docs: `render_boundary` is the only other
      x/y `dtype=float` coercion and is non-datetime by contract; no other
      varying/glyph path coerces datetime x to float.
- [ ] `PYTHONPATH=src pytest` is green; the skip count stays at the 8
      optional-dependency gates; `INSTALL.md` baseline is updated.
