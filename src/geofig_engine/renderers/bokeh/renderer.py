"""Bokeh renderer for FigEngine (Phase 26.3 facets and native legends).

Consumes fully resolved :class:`~geofig_engine.core.spec.FigureSpec` objects and
draws them with Bokeh glyph methods. The module-level Bokeh imports are the
optional-dependency gate for ``renderers.get_renderer("bokeh")``;
``geofig_engine.renderers`` never imports this package eagerly, so a core
install does not need Bokeh.

Faceted specs return a :class:`bokeh.models.GridPlot` of panels (one
:class:`bokeh.plotting.figure` per facet group) sharing ranges where the facet
``scales`` declaration asks for it. Categorical split layers contribute native
:class:`bokeh.models.Legend` models through
:mod:`geofig_engine.renderers.bokeh.legend`.
"""

from __future__ import annotations

import dataclasses
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from bokeh.embed import file_html
from bokeh.layouts import gridplot
from bokeh.models import FactorRange, Range1d
from bokeh.plotting import figure as bokeh_figure
from bokeh.resources import CDN, INLINE

from geofig_engine.core.axis import parse_axis_settings
from geofig_engine.core.coord import CoordCartesian, CoordFixed, CoordFlipped
from geofig_engine.core.facet import FacetNull, FacetWrap, facet_panels
from geofig_engine.core.layer import LayerSpec
from geofig_engine.core.spec import FigureSpec
from geofig_engine.renderers.base import BaseRenderer
from geofig_engine.renderers.bokeh.handlers import _GEOM_HANDLERS
from geofig_engine.renderers.bokeh.legend import build_legends
from geofig_engine.renderers.bokeh.util import hover_tool

#: Defaults mirroring matplotlib ``rcParams`` so both backends look alike.
_DEFAULT_TOOLS = "pan,wheel_zoom,box_zoom,reset,save"


def _coord_supported(coord: Any) -> bool:
    """Whether the coord has a cartesian Bokeh drawing path."""
    if isinstance(coord, CoordFixed):
        return float(coord.params.get("ratio", 1.0)) == 1.0
    return isinstance(coord, (CoordCartesian, CoordFlipped))


def _is_categorical(values: Any) -> bool:
    """Whether a positional series needs a Bokeh ``FactorRange``."""
    if not isinstance(values, pd.Series):
        return False
    if pd.api.types.is_datetime64_any_dtype(values):
        return False
    return not pd.api.types.is_numeric_dtype(values)


def _is_datetime(values: Any) -> bool:
    return isinstance(values, pd.Series) and pd.api.types.is_datetime64_any_dtype(
        values
    )


def _channel_label(spec: FigureSpec, channel: str) -> str | None:
    """Column label bound to ``channel`` on the first layer that has one."""
    for layer in spec.layers:
        value = layer.visual_mapping.get(channel)
        name = getattr(value, "name", None)
        if isinstance(name, str) and name:
            return name
    return None


def _layer_geom_names(spec: FigureSpec) -> list[str]:
    return [layer.geom.name for layer in spec.layers]


#: Geoms whose marks sit at numeric group positions rather than factor strings.
_POSITIONAL_GEOMS = frozenset({"box", "violin"})


def _positional_x(spec: FigureSpec) -> bool:
    """Whether a statistical geom drives a numeric categorical x axis."""
    return any(layer.geom.name in _POSITIONAL_GEOMS for layer in spec.layers)


def _x_group_values(spec: FigureSpec) -> list:
    """First-occurrence x values across all layers (numeric or categorical)."""
    values: list = []
    seen: set[str] = set()
    for layer in spec.layers:
        x = layer.visual_mapping.get("x")
        if not isinstance(x, pd.Series):
            continue
        for value in x.dropna().unique().tolist():
            key = str(value)
            if key not in seen:
                seen.add(key)
                values.append(value)
    return values


def _categorical_x(spec: FigureSpec) -> list[str]:
    """First-occurrence x factors across all layers (empty when numeric)."""
    categorical = False
    for layer in spec.layers:
        x = layer.visual_mapping.get("x")
        if isinstance(x, pd.Series):
            if _is_categorical(x):
                categorical = True
            elif not _is_datetime(x) and not pd.api.types.is_numeric_dtype(x):
                categorical = True
        elif x is not None:
            categorical = True
    if not categorical:
        return []

    factors: list[str] = []
    seen: set[str] = set()
    for layer in spec.layers:
        x = layer.visual_mapping.get("x")
        if not isinstance(x, pd.Series):
            if x is not None:
                values = [x]
            else:
                continue
        else:
            values = x.dropna().unique().tolist()
        for value in values:
            factor = str(value)
            if factor not in seen:
                seen.add(factor)
                factors.append(factor)
    return factors


def _numeric_extent(
    spec: FigureSpec, channels: tuple[str, ...]
) -> tuple[float, float] | None:
    """Min/max over the numeric values bound to ``channels`` across layers."""
    collected: list[np.ndarray] = []
    for layer in spec.layers:
        for channel in channels:
            value = layer.visual_mapping.get(channel)
            if not isinstance(value, pd.Series):
                continue
            if not pd.api.types.is_numeric_dtype(value):
                continue
            numeric = value.dropna()
            if numeric.empty:
                continue
            collected.append(numeric.to_numpy(dtype=float))
    if not collected:
        return None
    merged = np.concatenate(collected)
    if merged.size == 0:
        return None
    low = float(merged.min())
    high = float(merged.max())
    if not np.isfinite(low) or not np.isfinite(high):
        return None
    return low, high


def _padded(extent: tuple[float, float] | None) -> tuple[float, float] | None:
    if extent is None:
        return None
    low, high = extent
    if low == high:
        span = abs(low) or 1.0
        return low - 0.05 * span, high + 0.05 * span
    pad = 0.05 * (high - low)
    return low - pad, high + pad


def _filter_series(value: Any, rows: pd.Index, all_rows: pd.Index) -> Any:
    """Crop a base-frame series to a facet panel's rows (stat series pass through)."""
    if isinstance(value, pd.Series):
        if value.index.difference(all_rows).empty:
            return value.loc[value.index.intersection(rows)]
        return value
    return value


def _panel_spec(spec: FigureSpec, data: pd.DataFrame) -> FigureSpec:
    """Replace ``spec.data`` with a panel subset and crop its channel series."""
    rows = data.index
    all_rows = spec.data.index
    layers = [
        dataclasses.replace(
            layer,
            visual_mapping={
                key: _filter_series(value, rows, all_rows)
                for key, value in layer.visual_mapping.items()
            },
        )
        for layer in spec.layers
    ]
    return dataclasses.replace(spec, data=data, layers=layers)


def _x_range(spec: FigureSpec, axis: Any) -> Any:
    """X range model for ``spec`` (``FactorRange``, ``Range1d``, or ``None``)."""
    factors = _categorical_x(spec)
    if _positional_x(spec):
        # Box/violin marks sit at numeric group positions 1..n, so the labels
        # are installed as tick overrides instead of a categorical range.
        count = len(factors) if factors else len(_x_group_values(spec))
        if count:
            return Range1d(start=0.5, end=count + 0.5)
    if factors:
        return FactorRange(
            factors=factors, range_padding=0.05, range_padding_units="percent"
        )
    xlim = axis.xlim
    if isinstance(spec.coord, CoordFlipped):
        xlim = axis.ylim
    if xlim is None:
        xlim = _padded(_numeric_extent(spec, ("x", "xmin", "xmax")))
    if xlim is None:
        return None
    return Range1d(start=float(xlim[0]), end=float(xlim[1]))


def _y_range(spec: FigureSpec, axis: Any) -> Any:
    """Y range model for ``spec`` (``Range1d`` or ``None``)."""
    ylim = axis.ylim
    if isinstance(spec.coord, CoordFlipped):
        ylim = axis.xlim
    if ylim is None:
        ylim = _padded(_numeric_extent(spec, ("y", "ymin", "ymax")))
    if ylim is None:
        return None
    return Range1d(start=float(ylim[0]), end=float(ylim[1]))


class BokehRenderer(BaseRenderer):
    """Bokeh backend for cartesian FigureSpec objects."""

    default_suffix = "html"

    # ------------------------------------------------------------------
    # Support
    # ------------------------------------------------------------------

    def supports(self, spec: FigureSpec) -> bool:
        if spec.children:
            return False
        if not _coord_supported(spec.coord):
            return False
        if not spec.layers:
            return False
        return all(name in _GEOM_HANDLERS for name in _layer_geom_names(spec))

    def _validate(self, spec: FigureSpec) -> None:
        if spec.children:
            raise NotImplementedError(
                "The Bokeh renderer does not support linked child axes yet; "
                "use renderer_name='matplotlib' for child/link layouts."
            )
        if not _coord_supported(spec.coord):
            raise NotImplementedError(
                "The Bokeh renderer does not support coord "
                f"{spec.coord.name!r} yet; only cartesian, flipped, and "
                "fixed(ratio=1.0) coords are supported."
            )
        unsupported = [
            name for name in _layer_geom_names(spec)
            if name not in _GEOM_HANDLERS
        ]
        if unsupported:
            raise NotImplementedError(
                "The Bokeh renderer does not support geom(s) "
                f"{', '.join(sorted(set(unsupported)))} yet."
            )
        if not spec.layers:
            raise ValueError("FigureSpec must define at least one layer")

    # ------------------------------------------------------------------
    # Rendering
    # ------------------------------------------------------------------

    def render(self, spec: FigureSpec) -> Any:
        self._validate(spec)
        spec = self._apply_coord_transform(spec)

        axis = parse_axis_settings(spec.settings, spec.coord)
        options = (spec.settings or {}).get("bokeh") or {}

        if not isinstance(spec.facet, FacetNull):
            return self._render_faceted(spec, axis, options)

        return self._render_panel(
            spec,
            spec,
            axis,
            options,
            x_range=_x_range(spec, axis),
            y_range=_y_range(spec, axis),
        )

    def _render_panel(
        self,
        spec: FigureSpec,
        panel_spec: FigureSpec,
        axis: Any,
        options: dict[str, Any],
        *,
        panel_title: str | None = None,
        x_range: Any = None,
        y_range: Any = None,
    ) -> Any:
        """Render one panel figure: glyph dispatch, axis format, native legends."""
        figure = self._build_figure(
            spec,
            panel_spec,
            axis,
            options,
            panel_title=panel_title,
            x_range=x_range,
            y_range=y_range,
        )

        results = []
        for index, layer in enumerate(panel_spec.layers):
            order = layer.zorder if layer.zorder is not None else (10 + index)
            handler = _GEOM_HANDLERS[layer.geom.name]
            results.append(handler(figure, layer, order, coord=panel_spec.coord))

        self._apply_axis_format(figure, spec, axis, panel_title=panel_title)
        for legend in build_legends(results, spec.settings):
            figure.add_layout(legend, "right")
        return figure

    def _render_faceted(
        self, spec: FigureSpec, axis: Any, options: dict[str, Any]
    ) -> Any:
        """Lay out facet panels in a ``GridPlot`` with shared ranges per ``scales``."""
        facet = spec.facet
        data = spec.data
        panels = facet_panels(facet, data)
        if not panels:
            raise ValueError("Facet produced zero panels")

        if isinstance(facet, FacetWrap):
            ncol = facet.params.get("ncol", 0) or min(len(panels), 3)
            nrow = facet.params.get("nrow", 0) or math.ceil(len(panels) / ncol)
            grid: list[list[tuple[pd.DataFrame, dict[str, Any]] | None]] = [
                [None] * ncol for _ in range(nrow)
            ]
            for index, item in enumerate(panels):
                grid[index // ncol][index % ncol] = item
            nrow, ncol = len(grid), len(grid[0]) if grid else 0
        else:
            row_key = facet.params["row"]
            col_key = facet.params["col"]
            row_values = sorted(data[row_key].unique())
            col_values = sorted(data[col_key].unique())
            row_index = {value: index for index, value in enumerate(row_values)}
            col_index = {value: index for index, value in enumerate(col_values)}
            grid = [[None] * len(col_values) for _ in range(len(row_values))]
            for subset, ctx in panels:
                grid[row_index[ctx[row_key]]][col_index[ctx[col_key]]] = (
                    subset,
                    ctx,
                )
            nrow, ncol = len(row_values), len(col_values)

        scales = facet.scales
        share_x = scales in ("fixed", "free_y")
        share_y = scales in ("fixed", "free_x")
        shared_x = _x_range(spec, axis) if share_x else None
        shared_y = _y_range(spec, axis) if share_y else None

        figures: list[list[Any | None]] = [[None] * ncol for _ in range(nrow)]
        for row in range(nrow):
            for col in range(ncol):
                item = grid[row][col]
                if item is None:
                    continue
                subset, ctx = item
                panel_spec = _panel_spec(spec, subset)
                figures[row][col] = self._render_panel(
                    spec,
                    panel_spec,
                    axis,
                    options,
                    panel_title=", ".join(
                        f"{key}={value}" for key, value in ctx.items()
                    ),
                    x_range=shared_x if share_x else _x_range(panel_spec, axis),
                    y_range=shared_y if share_y else _y_range(panel_spec, axis),
                )

        return gridplot(
            figures,
            merge_tools=True,
            sizing_mode=options.get("sizing_mode"),
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _canvas_size(
        settings: dict[str, Any], options: dict[str, Any]
    ) -> tuple[int, int]:
        figsize = settings.get("figsize", (10, 6))
        width = int(options.get("width", round(float(figsize[0]) * 96)))
        height = int(options.get("height", round(float(figsize[1]) * 96)))
        return width, height

    def _build_figure(
        self,
        spec: FigureSpec,
        panel_spec: FigureSpec,
        axis: Any,
        options: dict[str, Any],
        *,
        panel_title: str | None = None,
        x_range: Any = None,
        y_range: Any = None,
    ) -> Any:
        settings = spec.settings or {}
        width, height = self._canvas_size(settings, options)
        factors = _categorical_x(panel_spec)
        x_axis_type, y_axis_type = self._axis_types(spec, axis, factors)

        figure_kwargs: dict[str, Any] = {
            "width": width,
            "height": height,
            "title": panel_title or axis.title or None,
            "tools": options.get("tools", _DEFAULT_TOOLS),
            "sizing_mode": options.get("sizing_mode"),
        }
        if x_axis_type is not None:
            figure_kwargs["x_axis_type"] = x_axis_type
        if y_axis_type is not None:
            figure_kwargs["y_axis_type"] = y_axis_type
        if x_range is not None:
            # Built at construction so Bokeh also picks the matching
            # CategoricalScale/CategoricalAxis for a FactorRange.
            figure_kwargs["x_range"] = x_range
        if y_range is not None:
            figure_kwargs["y_range"] = y_range

        figure = bokeh_figure(**figure_kwargs)
        if isinstance(spec.coord, CoordFixed):
            figure.match_aspect = True

        hover = hover_tool(spec, settings)
        if hover is not None:
            figure.add_tools(hover)
        return figure

    @staticmethod
    def _axis_types(
        spec: FigureSpec, axis: Any, factors: list[str]
    ) -> tuple[str | None, str | None]:
        xscale = axis.xscale
        yscale = axis.yscale
        if isinstance(spec.coord, CoordFlipped):
            xscale, yscale = yscale, xscale

        def resolve(scale: str | None, channel: str) -> str | None:
            if factors and channel == "x":
                return None
            if scale in ("log", "datetime"):
                return scale
            for layer in spec.layers:
                value = layer.visual_mapping.get(channel)
                if _is_datetime(value):
                    return "datetime"
            return None

        return resolve(xscale, "x"), resolve(yscale, "y")

    @staticmethod
    def _apply_axis_format(
        figure: Any,
        spec: FigureSpec,
        axis: Any,
        *,
        panel_title: str | None = None,
    ) -> None:
        xlabel = axis.xlabel if axis.xlabel is not None else _channel_label(spec, "x")
        ylabel = axis.ylabel if axis.ylabel is not None else _channel_label(spec, "y")
        if isinstance(spec.coord, CoordFlipped):
            xlabel, ylabel = ylabel, xlabel

        if xlabel:
            figure.xaxis.axis_label = xlabel
        if ylabel:
            figure.yaxis.axis_label = ylabel

        if axis.grid is not None:
            if axis.grid:
                figure.xgrid.grid_line_color = axis.grid_style.get("color", "gray")
                figure.ygrid.grid_line_color = axis.grid_style.get("color", "gray")
            else:
                figure.xgrid.grid_line_color = None
                figure.ygrid.grid_line_color = None

        if panel_title:
            figure.title.text = panel_title
            figure.title.text_font_size = (
                f"{axis.resolve_fontsize('facet_title'):g}pt"
            )
        elif axis.title:
            figure.title.text = axis.title
            figure.title.text_font_size = (
                f"{axis.resolve_fontsize('title'):g}pt"
            )

        figure.xaxis.axis_label_text_font_size = (
            f"{axis.resolve_fontsize('xlabel'):g}pt"
        )
        figure.yaxis.axis_label_text_font_size = (
            f"{axis.resolve_fontsize('ylabel'):g}pt"
        )

        tick_size = f"{axis.resolve_fontsize('tick'):g}pt"
        figure.xaxis.major_label_text_font_size = tick_size
        figure.yaxis.major_label_text_font_size = tick_size

    @staticmethod
    def _apply_coord_transform(spec: FigureSpec) -> FigureSpec:
        if not spec.layers:
            return spec
        layers = []
        for layer in spec.layers:
            visual_mapping = spec.coord.transform_visual_mapping(
                dict(layer.visual_mapping), layer.geom
            )
            layers.append(
                LayerSpec(
                    geom=layer.geom,
                    stat=layer.stat,
                    visual_mapping=visual_mapping,
                    data_override=layer.data_override,
                    zorder=layer.zorder,
                    xlim=layer.xlim,
                    ylim=layer.ylim,
                )
            )
        return dataclasses.replace(spec, layers=layers)

    # ------------------------------------------------------------------
    # Legend / persistence
    # ------------------------------------------------------------------

    def render_legend(self, legend_data: Any, fontsize: float = 9) -> None:
        """Bokeh legends are native per figure, so there is no legend artifact."""
        return None

    def save(
        self,
        figure: Any,
        path: str | Path,
        settings: dict[str, Any] | None = None,
    ) -> None:
        """Write ``figure`` to ``path`` as a standalone HTML document.

        ``settings["bokeh"]["resources"]`` selects the bundle: ``"cdn"``
        (default) keeps the file small, ``"inline"`` embeds Bokeh's JS/CSS, and
        ``"server"`` falls back to CDN resources for the static document. The
        document title comes from ``settings["title"]`` or the file stem.
        """
        options = (settings or {}).get("bokeh") or {}
        resources = options.get("resources", "cdn")
        bundle = INLINE if resources == "inline" else CDN
        title = (settings or {}).get("title") or Path(path).stem
        Path(path).write_text(file_html(figure, bundle, title), encoding="utf-8")
