# Bokeh renderer foundation and renderer dispatch

**Status**: complete
**Phase**: 26
**Version target**: v0.9.0
**Dependencies**: `25_2_categorical_alpha_size_ramps.md`,
`25_3_pie_radius_geometry.md`

## Description

Add the `renderers/bokeh` package and make renderer selection a registry lookup
instead of a hardcoded matplotlib check, without yet implementing any glyph.
This WP establishes the contract the remaining Phase 26 tickets fill in:

- a lazy `get_renderer(name)` / `available_renderers()` registry so a core
  install never imports Bokeh;
- `render_template(..., renderer_name="bokeh")` dispatching to the Bokeh
  renderer and returning its models;
- renderer-neutral persistence: `BaseRenderer.default_suffix` and
  `BaseRenderer.save(figure, path, settings=None)` so `savedir` writes PNGs for
  matplotlib and HTML for Bokeh;
- an optional legend artifact: renderers without a separate legend figure
  simply omit it instead of the engine assuming `render_legend` exists.

`BokehRenderer.render` is a stub in this WP: it raises
`NotImplementedError` naming the unsupported spec and `supports()` returns
`False`. `26_2` fills the cartesian handlers. The point of landing the skeleton
first is that dispatch, extras, persistence, and error messages are testable
and reviewable before the glyph work.

Design decisions:

- The registry keys are the existing `renderer_name` spellings: `"matplotlib"`
  and `"bokeh"`. Unknown names raise `ValueError` listing the available names.
- `get_renderer` imports `geofig_engine.renderers.bokeh` only when requested;
  `geofig_engine.renderers.__init__` keeps exporting `MatplotlibRenderer`
  eagerly (it is a required dependency).
- A missing Bokeh raises an error that names the install command
  (`pip install geofig-engine[bokeh]`), not a bare `ModuleNotFoundError`.
- `BaseRenderer.default_suffix = "png"`; `MatplotlibRenderer` overrides nothing
  but implements `save` with `figure.savefig` + `figure.clf()`. `BokehRenderer`
  sets `default_suffix = "html"` and implements `save` with
  `bokeh.embed.file_html` + the configured resources.
- `save(figure, path, settings=None)` receives the spec's settings so the Bokeh
  backend can read `settings["bokeh"]["resources"]` without holding state.
- `settings["bokeh"]["resources"]` selects `"cdn"` (default), `"inline"`, or
  `"server"`; `"cdn"` keeps HTML small and is the default.
- `render_template` builds the filename from the same zero-padded index and
  iterator-key parts as today and appends `renderer.default_suffix`.
- `render_legend` stays optional: `render_template` calls it only when the
  renderer exposes it, and skips the legend file when it returns `None`.
  `MatplotlibRenderer` keeps its current `render_legend`; `BokehRenderer`
  returns `None` because the legend is native in each figure.
- `FigureGenerator.render(renderer_name=...)` uses the same registry, so the
  legacy generator entry stops hardcoding matplotlib.

Scope/non-goals: no glyphs, no axis mapping, no facets, no legends, no docs
page changes (deferred to 26_5), no change to `render_template`'s signature or
return annotation, no serializer or spec changes.

## Files to modify

- `src/geofig_engine/renderers/__init__.py` — add `get_renderer` and
  `available_renderers` with a lazy Bokeh import and an extra-hint error;
  export them in `__all__`.
- `src/geofig_engine/renderers/base.py` — add `default_suffix: str = "png"`
  and `save(figure, path, settings=None)` to the contract; document
  `render_legend` as optional.
- `src/geofig_engine/renderers/bokeh/__init__.py` *(new)* — export
  `BokehRenderer`.
- `src/geofig_engine/renderers/bokeh/renderer.py` *(new)* — `BokehRenderer`
  skeleton: `render` raises `NotImplementedError` naming the geom/coord,
  `supports` returns `False`, `render_legend` returns `None`,
  `default_suffix = "html"`, `save` writes HTML via `file_html`.
- `src/geofig_engine/renderers/matplotlib/renderer.py` — implement `save`
  (`fig.savefig` followed by `fig.clf()`, preserving the current persistence
  cleanup) and keep `render_legend` as-is; no behavior change.
- `src/geofig_engine/engine/api.py` — replace the `renderer_name !=
  "matplotlib"` gate with `get_renderer`, use `renderer.default_suffix` and
  `renderer.save`, call `render_legend` only when present, and skip the legend
  file when it returns `None`; update the docstring/returns text.
- `src/geofig_engine/engine/generator.py` — `render()` uses
  `get_renderer(renderer_name)` when no explicit renderer is passed.
- `pyproject.toml` — add `bokeh = ["bokeh>=3.4"]` and
  `panel = ["bokeh>=3.4", "panel>=1.4"]`; add `bokeh>=3.4` to `dev` and
  `full`.
- `constraints.txt` — pin the validated `bokeh==3.4.1` (keep the file's
  "optional packages not pinned" rule for panel).
- `tests/test_renderers.py` — `get_renderer`/`available_renderers` tests,
  unknown-name error, and the import-failure hint.
- `tests/test_renderer_bokeh.py` *(new)* — `default_suffix`, `save` HTML output,
  and the stub `render`/`supports` contract; `pytest.importorskip("bokeh")`.
- `tests/test_engine_new_api.py` — retarget the existing renderer monkeypatch
  from `renderers.MatplotlibRenderer` to `renderers.get_renderer`; add a
  dispatch test for `renderer_name="bokeh"` with a fake renderer.
- `tests/test_engine.py` — `savedir` naming stays PNG for the default renderer.
- `tests/test_packaging.py` — assert `bokeh`/`panel` extras and that `dev` and
  `full` include `bokeh`.

## Changes

- In `renderers/__init__.py`:

  ```python
  def available_renderers() -> list[str]:
      return ["matplotlib", "bokeh"]

  def get_renderer(name: str) -> BaseRenderer:
      if name == "matplotlib":
          return MatplotlibRenderer()
      if name == "bokeh":
          try:
              from .bokeh import BokehRenderer
          except ImportError as exc:
              raise ImportError(
                  "The Bokeh renderer requires the optional dependency: "
                  "pip install geofig-engine[bokeh]"
              ) from exc
          return BokehRenderer()
      raise ValueError(
          f"Unsupported renderer: {name!r}. Available: {available_renderers()}"
      )
  ```

  Keep the function local import inside `get_renderer`; do not import
  `renderers.bokeh` at module import time.
- In `base.py`, add the two members with docstrings; `save` raises
  `NotImplementedError` by default so a new backend cannot silently write the
  wrong format.
- `BokehRenderer.save`:

  ```python
  def save(self, figure, path, settings=None) -> None:
      from bokeh.embed import file_html
      from bokeh.resources import CDN, INLINE
      resources = (settings or {}).get("bokeh", {}).get("resources", "cdn")
      bundle = INLINE if resources == "inline" else CDN
      Path(path).write_text(file_html(figure, bundle, title), encoding="utf-8")
  ```

  `title` comes from the spec title or the file stem.
- In `api.py`, replace the hardcoded gate with
  `renderer = get_renderer(renderer_name)`; build each filename with
  `renderer.default_suffix`; persist with
  `renderer.save(fig, path, spec.settings)`; call
  `legend_fig = renderer.render_legend(accumulator) if hasattr(renderer,
  "render_legend") else None` and only save a `legend.<suffix>` when
  `legend_fig is not None`.
- In `generator.py`, mirror the same registry lookup; keep the explicit
  `renderer=` argument taking precedence.
- Do not change `render_template`'s public signature, mapping resolution, or
  spec-building path.

## Acceptance criteria

- [ ] `available_renderers()` returns `["matplotlib", "bokeh"]`;
      `get_renderer("matplotlib")` returns a `MatplotlibRenderer`;
      `get_renderer("bokeh")` returns a `BokehRenderer`; an unknown name raises
      `ValueError` listing both names.
- [ ] With `sys.modules["bokeh"] = None` (import blocked), importing
      `geofig_engine.renderers` and using the matplotlib renderer succeeds, and
      `get_renderer("bokeh")` raises an error naming
      `pip install geofig-engine[bokeh]`.
- [ ] `BaseRenderer.default_suffix == "png"`; `MatplotlibRenderer.save` writes
      a valid PNG; `BokehRenderer.default_suffix == "html"` and
      `BokehRenderer.save` writes an HTML document containing the Bokeh CDN
      script tag.
- [ ] `render_template(..., renderer_name="bokeh")` builds specs and calls the
      Bokeh renderer's `render_all`, returning its models; the default
      `"matplotlib"` path still returns matplotlib figures.
- [ ] `render_template` with the default renderer and `savedir` still writes
      `NNN[_context].png` plus `legend.png`; a renderer whose `render_legend`
      returns `None` writes figures only, with the renderer's suffix.
- [ ] `BokehRenderer.render` raises `NotImplementedError` naming the geom/coord,
      and `supports()` returns `False` for every spec until 26_2.
- [ ] `pyproject.toml` declares `bokeh` and `panel` extras, `dev` and `full`
      include `bokeh>=3.4`, and the packaging tests assert them.
- [ ] No Panel import anywhere in `src/`; no change to the matplotlib figure or
      legend output.
- [ ] `PYTHONPATH=src pytest` is green with no new skips.
