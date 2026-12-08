"""LayerSpec-based geom handlers for :class:`BokehRenderer` (Phase 26.2).

Each handler mirrors the matplotlib handler of the same geom: it reads the
already resolved ``LayerSpec.visual_mapping`` series, normalises the bound
channels through the shared core resolvers, and adds one Bokeh glyph per
layer/group to an existing figure. Handlers never re-resolve data columns.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from bokeh.models import ColumnDataSource, FixedTicker, Range1d

from geofig_engine.core.channels import (
    resolve_alpha_values,
    resolve_color_values,
    resolve_group_order,
    resolve_marker_values,
    resolve_size_values,
    resolve_style_values,
    resolve_width_values,
)
from geofig_engine.core.layer import LayerSpec
from geofig_engine.io.markers import DEFAULT_PALETTE
from geofig_engine.renderers.bokeh.stats import (
    DodgeSlot,
    dodge_slot,
    kde_values,
    summarize,
    violin_half_widths,
)
from geofig_engine.renderers.bokeh.util import (
    HOVER_CHANNELS,
    bokeh_extended_sampler,
    bokeh_is_color_like,
    bokeh_linestyle,
    bokeh_marker,
    channel_field,
    to_screen_size,
    to_screen_width,
)

#: Default matplotlib linewidth in points (``rcParams["lines.linewidth"]``).
_DEFAULT_LINEWIDTH_PT = 1.5

#: Default bar width in x data units (matplotlib ``ax.bar`` default).
_DEFAULT_BAR_WIDTH = 0.8

#: matplotlib ``GeomStepLine.where`` -> Bokeh ``Step.mode``.
_STEP_MODES = {"pre": "before", "post": "after", "mid": "center"}


@dataclass
class GeomResult:
    """What a geom handler added to a figure.

    ``groups`` maps a bound channel column to ``{category label: renderer}`` so
    the native legend builder can pair first-occurrence labels with the glyph
    renderer created for that category (split renderers get a stable ``name``).
    ``channels`` records which visual channel (``color`` / ``marker`` /
    ``style``) drives each column's split so legend selection can filter it.
    """

    renderers: list[Any] = field(default_factory=list)
    groups: dict[str, dict[str, Any]] = field(default_factory=dict)
    channels: dict[str, str] = field(default_factory=dict)

    def add(
        self,
        renderer: Any,
        *,
        column: str | None = None,
        label: Any = None,
        channel: str | None = None,
    ) -> Any:
        self.renderers.append(renderer)
        if column is not None and label is not None:
            renderer.name = f"{column}={label}"
            self.groups.setdefault(column, {})[str(label)] = renderer
            if channel is not None:
                self.channels.setdefault(column, channel)
        return renderer


def _group_labels(
    layer_spec: LayerSpec, channel: str | None, resolved: Any
) -> list[str]:
    """Raw label for each resolved group, in ``_groups`` first-occurrence order.

    One label per unique resolved value, taken from the raw value at that
    group's first row, so a resolution that cycles (more categories than
    markers/linestyles) still pairs each split renderer with one stable label.
    """
    if channel is None or not isinstance(resolved, pd.Series):
        return []
    raw = layer_spec.visual_mapping.get(channel)
    if not isinstance(raw, pd.Series):
        return []
    labels: list[str] = []
    seen: set[Any] = set()
    for raw_value, resolved_value in zip(raw.to_numpy(), resolved.to_numpy()):
        if pd.isna(resolved_value) or resolved_value in seen:
            continue
        seen.add(resolved_value)
        labels.append(str(raw_value))
    return labels


# ---------------------------------------------------------------------------
# Channel / row helpers
# ---------------------------------------------------------------------------


def _length(layer_spec: LayerSpec) -> int:
    """Row count of a layer's bound channels (``0`` when nothing is bound)."""
    for value in layer_spec.visual_mapping.values():
        if isinstance(value, pd.Series):
            return len(value)
        if isinstance(value, np.ndarray) and value.ndim == 1:
            return len(value)
    return 0


def _is_categorical(values: Any) -> bool:
    """Whether a positional series is non-numeric and not a datetime axis."""
    if not isinstance(values, pd.Series):
        return False
    if pd.api.types.is_datetime64_any_dtype(values):
        return False
    return not pd.api.types.is_numeric_dtype(values)


def _coordinate_rows(values: Any, mask: np.ndarray) -> np.ndarray:
    """Positional coordinate rows: factor strings for a categorical axis."""
    if isinstance(values, pd.Series):
        if _is_categorical(values):
            return np.array([str(value) for value in values.to_numpy()], dtype=object)[mask]
        return values.to_numpy()[mask]
    if isinstance(values, np.ndarray):
        return values[mask] if len(values) == len(mask) else values
    return np.full(int(mask.sum()), values)


def _constant(values: Any) -> Any:
    """Return the single non-missing value of a resolved channel, else ``None``."""
    if values is None:
        return None
    if isinstance(values, pd.Series):
        cleaned = values.dropna()
        if cleaned.empty or cleaned.nunique() != 1:
            return None
        return cleaned.iloc[0]
    if isinstance(values, np.ndarray):
        cleaned = [value for value in values if not pd.isna(value)]
        if not cleaned or len({str(value) for value in cleaned}) != 1:
            return None
        return cleaned[0]
    if isinstance(values, float) and pd.isna(values):
        return None
    return values


def _first(values: Any, default: Any = None) -> Any:
    """First non-missing value of a resolved channel."""
    if values is None:
        return default
    if isinstance(values, pd.Series):
        cleaned = values.dropna()
        return default if cleaned.empty else cleaned.iloc[0]
    if isinstance(values, np.ndarray):
        for value in values:
            if not pd.isna(value):
                return value
        return default
    if isinstance(values, float) and pd.isna(values):
        return default
    return values


def _first_in_mask(values: Any, mask: Any, default: Any) -> Any:
    """First non-missing value of a resolved channel inside a boolean mask."""
    if values is None:
        return default
    if isinstance(values, pd.Series):
        subset = values[mask].to_numpy()
    elif isinstance(values, np.ndarray):
        subset = values[np.asarray(mask, dtype=bool)]
    else:
        return default if pd.isna(values) else values
    for value in subset:
        if not pd.isna(value):
            return value
    return default


def _varies(values: Any) -> bool:
    """Whether a resolved channel differs between rows."""
    if isinstance(values, pd.Series):
        return values.dropna().nunique() > 1
    if isinstance(values, np.ndarray):
        cleaned = [value for value in values if not pd.isna(value)]
        return len({str(value) for value in cleaned}) > 1
    return False


def _row_values(values: Any, mask: np.ndarray) -> np.ndarray:
    """Row-subset of a resolved channel as an array."""
    if isinstance(values, pd.Series):
        return values.to_numpy()[mask]
    if isinstance(values, np.ndarray):
        return values[mask] if len(values) == len(mask) else values
    return np.full(int(mask.sum()), values)


def _add_column(data: dict[str, Any], field: str, values: Any, mask: np.ndarray) -> str:
    """Add a resolved channel column under ``field`` and return the field name."""
    data[field] = _row_values(values, mask)
    return field


def _new_source(layer_spec: LayerSpec, mask: np.ndarray, x: Any, y: Any) -> dict[str, Any]:
    """Build a source data dict with x/y and the raw hover channel columns."""
    data: dict[str, Any] = {
        "x": _coordinate_rows(x, mask),
        "y": _coordinate_rows(y, mask),
    }
    for channel in HOVER_CHANNELS:
        value = layer_spec.visual_mapping.get(channel)
        if not isinstance(value, pd.Series):
            continue
        field, _ = channel_field(value, channel)
        if field not in data:
            data[field] = value.to_numpy()[mask]
    return data


def _finish_source(data: dict[str, Any]) -> ColumnDataSource:
    return ColumnDataSource(data=data)


def _groups(values: Any, n: int) -> list[tuple[Any, np.ndarray]]:
    """First-occurrence groups of a resolved channel, or one full mask."""
    if isinstance(values, pd.Series):
        array = values.to_numpy()
        uniques = list(values.dropna().unique())
        if len(uniques) > 1:
            return [
                (value, np.array([item == value for item in array], dtype=bool))
                for value in uniques
            ]
    return [(None, np.ones(n, dtype=bool))]


def _group_channel(
    resolved: dict[str, Any], channels: tuple[str, ...]
) -> str | None:
    for channel in channels:
        if _varies(resolved.get(channel)):
            return channel
    return None


def _category_factors(layer_spec: LayerSpec, channel: str) -> list[str]:
    value = layer_spec.visual_mapping.get(channel)
    if not _is_categorical(value):
        return []
    return [str(item) for item in value.dropna().unique()]


def _figure_x_range(figure: Any) -> tuple[float, float]:
    """Current numeric x window (for ``abline``/``function_line`` sampling)."""
    x_range = figure.x_range
    if isinstance(x_range, Range1d):
        return float(x_range.start), float(x_range.end)
    return 0.0, 1.0


# ---------------------------------------------------------------------------
# Resolved channel properties
# ---------------------------------------------------------------------------


def _color_prop(resolved: Any, data: dict[str, Any], mask: np.ndarray) -> Any:
    if resolved is None:
        return DEFAULT_PALETTE[0]
    constant = _constant(resolved)
    if constant is not None:
        return str(constant)
    return _add_column(data, "g_color", resolved, mask)


def _marker_prop(resolved: Any, data: dict[str, Any], mask: np.ndarray) -> Any:
    if resolved is None:
        return bokeh_marker("o")
    constant = _constant(resolved)
    if constant is not None:
        return bokeh_marker(constant)
    values = _row_values(resolved, mask)
    data["g_marker"] = np.array([bokeh_marker(value) for value in values], dtype=object)
    return "g_marker"


def _size_prop(resolved: Any, data: dict[str, Any], mask: np.ndarray) -> Any:
    if resolved is None:
        return None
    constant = _constant(resolved)
    if constant is not None:
        return to_screen_size(float(constant))
    data["g_size"] = to_screen_size(_row_values(resolved, mask).astype(float))
    return "g_size"


def _alpha_prop(resolved: Any, data: dict[str, Any], mask: np.ndarray) -> Any:
    if resolved is None:
        return None
    constant = _constant(resolved)
    if constant is not None:
        return float(constant)
    return _add_column(data, "g_alpha", resolved, mask)


def _width_prop(resolved: Any, data: dict[str, Any], mask: np.ndarray) -> Any:
    """Bokeh line width (screen px) from a resolved point-width channel."""
    if resolved is None:
        return None
    constant = _constant(resolved)
    if constant is not None:
        return to_screen_width(float(constant))
    data["g_width"] = to_screen_width(_row_values(resolved, mask).astype(float))
    return "g_width"


def _style_prop(resolved: Any, data: dict[str, Any], mask: np.ndarray) -> Any:
    if resolved is None:
        return None
    constant = _constant(resolved)
    if constant is not None:
        return bokeh_linestyle(constant)
    values = _row_values(resolved, mask)
    data["g_style"] = np.array([bokeh_linestyle(value) for value in values], dtype=object)
    return "g_style"


def _resolved_color(layer_spec: LayerSpec) -> Any:
    value = layer_spec.visual_mapping.get("color")
    if value is None:
        return None
    return resolve_color_values(
        value,
        DEFAULT_PALETTE,
        is_color_like=bokeh_is_color_like,
        extended_sampler=bokeh_extended_sampler,
    )


def _resolved(layer_spec: LayerSpec, channel: str, resolver) -> Any:
    value = layer_spec.visual_mapping.get(channel)
    return None if value is None else resolver(value)


# ---------------------------------------------------------------------------
# point
# ---------------------------------------------------------------------------


def render_point(figure: Any, layer_spec: LayerSpec, order: int, coord=None) -> GeomResult:
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    if x is None or y is None:
        raise ValueError("GeomPoint requires both x and y channels")
    n = _length(layer_spec)
    if n == 0:
        return GeomResult()

    color = _resolved_color(layer_spec)
    marker = _resolved(layer_spec, "marker", resolve_marker_values)
    size = _resolved(layer_spec, "size", resolve_size_values)
    alpha = _resolved(layer_spec, "alpha", resolve_alpha_values)

    resolved = {"marker": marker, "color": color}
    group_channel = _group_channel(resolved, ("marker", "color"))
    group_source = resolved.get(group_channel) if group_channel else None
    labels = _group_labels(layer_spec, group_channel, group_source)
    column = getattr(group_source, "name", None) if group_channel else None

    result = GeomResult()
    for position, (group, mask) in enumerate(_groups(group_source, n)):
        data = _new_source(layer_spec, mask, x, y)
        if group_channel == "marker":
            marker_prop = bokeh_marker(group)
        else:
            marker_prop = _marker_prop(marker, data, mask)
        if group_channel == "color":
            color_prop = str(group)
        else:
            color_prop = _color_prop(color, data, mask)
        size_prop = _size_prop(size, data, mask)
        alpha_prop = _alpha_prop(alpha, data, mask)

        kwargs: dict[str, Any] = {
            "marker": marker_prop,
            "fill_color": color_prop,
            "line_color": None,
        }
        if size_prop is not None:
            kwargs["size"] = size_prop
        if alpha_prop is not None:
            kwargs["fill_alpha"] = alpha_prop
        result.add(
            figure.scatter(x="x", y="y", source=_finish_source(data), **kwargs),
            column=column,
            label=labels[position] if position < len(labels) else None,
            channel=group_channel,
        )
    return result


# ---------------------------------------------------------------------------
# line / step_line
# ---------------------------------------------------------------------------


def _step_path(xs: np.ndarray, ys: np.ndarray, where: str) -> list:
    """Split a step path into ``((x0, y0), (x1, y1), source_index)`` tuples."""
    segments: list = []
    for index in range(len(xs) - 1):
        x0, x1 = xs[index], xs[index + 1]
        y0, y1 = ys[index], ys[index + 1]
        if where == "post":
            points = [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1))]
        elif where == "pre":
            points = [((x0, y0), (x0, y1)), ((x0, y1), (x1, y1))]
        elif where == "mid":
            xm = (x0 + x1) / 2.0
            points = [
                ((x0, y0), (xm, y0)),
                ((xm, y0), (xm, y1)),
                ((xm, y1), (x1, y1)),
            ]
        else:
            raise ValueError(f"Unknown step position: {where!r}")
        segments.extend((start, end, index) for start, end in points)
    return segments


def _at(values: Any, index: int) -> Any:
    if isinstance(values, pd.Series):
        return values.iloc[index]
    if isinstance(values, np.ndarray):
        return values[index]
    return values


def _draw_varying_segments(
    figure: Any,
    layer_spec: LayerSpec,
    x: Any,
    y: Any,
    color: Any,
    alpha: Any,
    width: Any,
    style: Any,
    order: int,
    step: str | None = None,
) -> GeomResult:
    """Draw per-segment width/alpha/style lines as Bokeh ``Segment`` glyphs."""
    n = _length(layer_spec)
    full = np.ones(n, dtype=bool)
    x_arr = _coordinate_rows(x, full)
    y_arr = _coordinate_rows(y, full)

    grouped = isinstance(color, pd.Series) and _varies(color)
    column = getattr(color, "name", None) if grouped else None
    raw_labels = _group_labels(layer_spec, "color", color) if grouped else []
    if grouped:
        color_groups = _groups(color, n)
    else:
        color_groups = [(color, full)]

    result = GeomResult()
    for position, (group, mask) in enumerate(color_groups):
        indices = np.flatnonzero(mask)
        if len(indices) < 2:
            continue
        if step is None:
            indices = indices[np.argsort(x_arr[indices], kind="stable")]

        xs = x_arr[indices]
        ys = y_arr[indices]
        if step is not None:
            segments = _step_path(xs, ys, step)
        else:
            segments = [
                ((xs[index], ys[index]), (xs[index + 1], ys[index + 1]), index)
                for index in range(len(xs) - 1)
            ]

        data: dict[str, Any] = {
            "x0": [], "y0": [], "x1": [], "y1": [],
        }
        segment_width: list = []
        segment_alpha: list = []
        segment_style: list = []
        for start, end, source_index in segments:
            if any(pd.isna(value) for point in (start, end) for value in point):
                continue
            data["x0"].append(start[0])
            data["y0"].append(start[1])
            data["x1"].append(end[0])
            data["y1"].append(end[1])
            if width is not None:
                segment_width.append(_at(width, source_index))
            if alpha is not None:
                segment_alpha.append(_at(alpha, source_index))
            if style is not None:
                segment_style.append(_at(style, source_index))

        if not data["x0"]:
            continue
        kwargs: dict[str, Any] = {}
        resolved_group = _constant(group) if not isinstance(group, str) else group
        if resolved_group is not None:
            kwargs["line_color"] = str(resolved_group)
        if segment_width:
            data["g_width"] = to_screen_width(
                np.array(segment_width, dtype=float)
            )
            kwargs["line_width"] = "g_width"
        if segment_alpha:
            data["g_alpha"] = np.array(segment_alpha, dtype=float)
            kwargs["line_alpha"] = "g_alpha"
        if segment_style:
            data["g_style"] = np.array(
                [bokeh_linestyle(value) for value in segment_style], dtype=object
            )
            kwargs["line_dash"] = "g_style"
        result.add(
            figure.segment(
                x0="x0", y0="y0", x1="x1", y1="y1",
                source=ColumnDataSource(data=data), **kwargs,
            ),
            column=column,
            label=raw_labels[position] if position < len(raw_labels) else None,
            channel="color" if grouped else None,
        )
    return result


def render_line(figure: Any, layer_spec: LayerSpec, order: int, coord=None) -> GeomResult:
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    if x is None or y is None:
        raise ValueError("GeomLine requires both x and y channels")
    n = _length(layer_spec)

    color = _resolved_color(layer_spec)
    style = _resolved(layer_spec, "style", resolve_style_values)
    width = _resolved(layer_spec, "width", resolve_width_values)
    alpha = _resolved(layer_spec, "alpha", resolve_alpha_values)

    if any(_varies(value) for value in (style, width, alpha)):
        return _draw_varying_segments(
            figure, layer_spec, x, y, color, alpha, width, style, order
        )

    width_value = to_screen_width(
        float(_constant(width)) if _constant(width) is not None
        else _DEFAULT_LINEWIDTH_PT
    )
    alpha_value = _constant(alpha) if alpha is not None else None
    style_value = (
        bokeh_linestyle(_constant(style)) if _constant(style) is not None else None
    )

    grouped = isinstance(color, pd.Series) and _varies(color)
    column = getattr(color, "name", None) if grouped else None
    labels = _group_labels(layer_spec, "color", color) if grouped else []
    result = GeomResult()
    for position, (group, mask) in enumerate(
        _groups(color, n) if grouped else [(color, np.ones(n, dtype=bool))]
    ):
        rows = np.flatnonzero(mask)
        if len(rows) < 2:
            continue
        data = _new_source(layer_spec, mask, x, y)
        x_rows = data["x"]
        y_rows = data["y"]
        if grouped:
            order_rows = np.argsort(x_rows, kind="stable")
            data["x"] = x_rows[order_rows]
            data["y"] = y_rows[order_rows]
            for channel in HOVER_CHANNELS:
                value = layer_spec.visual_mapping.get(channel)
                if isinstance(value, pd.Series):
                    field, _ = channel_field(value, channel)
                    if field in data:
                        data[field] = _row_values(value, mask)[order_rows]
        kwargs: dict[str, Any] = {
            "line_color": (
                str(group) if grouped else (_constant(color) if color is not None else DEFAULT_PALETTE[0])
            ),
            "line_width": width_value,
        }
        if alpha_value is not None:
            kwargs["line_alpha"] = float(alpha_value)
        if style_value is not None:
            kwargs["line_dash"] = style_value
        result.add(
            figure.line(x="x", y="y", source=_finish_source(data), **kwargs),
            column=column,
            label=labels[position] if position < len(labels) else None,
            channel="color" if grouped else None,
        )
    return result


def render_step_line(figure: Any, layer_spec: LayerSpec, order: int, coord=None) -> GeomResult:
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    if x is None or y is None:
        raise ValueError("GeomStepLine requires both x and y channels")
    n = _length(layer_spec)
    where = getattr(layer_spec.geom, "where", "pre")

    color = _resolved_color(layer_spec)
    style = _resolved(layer_spec, "style", resolve_style_values)
    width = _resolved(layer_spec, "width", resolve_width_values)
    alpha = _resolved(layer_spec, "alpha", resolve_alpha_values)

    if any(_varies(value) for value in (style, width, alpha)):
        return _draw_varying_segments(
            figure, layer_spec, x, y, color, alpha, width, style, order, step=where
        )

    width_value = to_screen_width(
        float(_constant(width)) if _constant(width) is not None
        else _DEFAULT_LINEWIDTH_PT
    )
    alpha_value = _constant(alpha) if alpha is not None else None
    style_value = (
        bokeh_linestyle(_constant(style)) if _constant(style) is not None else None
    )

    grouped = isinstance(color, pd.Series) and _varies(color)
    column = getattr(color, "name", None) if grouped else None
    labels = _group_labels(layer_spec, "color", color) if grouped else []
    result = GeomResult()
    for position, (group, mask) in enumerate(
        _groups(color, n) if grouped else [(color, np.ones(n, dtype=bool))]
    ):
        data = _new_source(layer_spec, mask, x, y)
        kwargs: dict[str, Any] = {
            "line_color": (
                str(group) if grouped else (_constant(color) if color is not None else "black")
            ),
            "line_width": width_value,
            "mode": _STEP_MODES.get(where, "before"),
        }
        if alpha_value is not None:
            kwargs["line_alpha"] = float(alpha_value)
        if style_value is not None:
            kwargs["line_dash"] = style_value
        result.add(
            figure.step(x="x", y="y", source=_finish_source(data), **kwargs),
            column=column,
            label=labels[position] if position < len(labels) else None,
            channel="color" if grouped else None,
        )
    return result


# ---------------------------------------------------------------------------
# bar
# ---------------------------------------------------------------------------


def _stack_values(
    x: np.ndarray, y: np.ndarray, fill: bool = False
) -> tuple[np.ndarray, np.ndarray]:
    """Cumulative stacked top/bottom per x (same rule as the matplotlib path)."""
    frame = pd.DataFrame({"x": x, "y": np.asarray(y, dtype=float)})
    if fill:
        frame["y"] = frame.groupby("x")["y"].transform(
            lambda group: group / group.sum() if group.sum() > 0 else group
        )
    frame["bottom"] = frame.groupby("x")["y"].cumsum() - frame["y"]
    return frame["y"].to_numpy(), frame["bottom"].to_numpy()


def render_bar(figure: Any, layer_spec: LayerSpec, order: int, coord=None) -> GeomResult:
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    if x is None or y is None:
        raise ValueError("GeomBar requires both x and y channels")
    n = _length(layer_spec)

    color = _resolved_color(layer_spec)
    alpha = _resolved(layer_spec, "alpha", resolve_alpha_values)
    width = _resolved(layer_spec, "width", resolve_width_values)
    position = getattr(layer_spec.geom, "position", "identity")

    full = np.ones(n, dtype=bool)
    x_rows = _coordinate_rows(x, full)
    top = _coordinate_rows(y, full)
    bottom = np.zeros(len(top))
    if position in ("stack", "fill"):
        heights, bottom = _stack_values(x_rows, top, fill=(position == "fill"))
        top = heights + bottom

    grouped = isinstance(color, pd.Series) and _varies(color)
    column = getattr(color, "name", None) if grouped else None
    labels = _group_labels(layer_spec, "color", color) if grouped else []
    result = GeomResult()
    for position_index, (group, mask) in enumerate(
        _groups(color, n) if grouped else [(color, np.ones(n, dtype=bool))]
    ):
        data = _new_source(layer_spec, mask, x, y)
        data["top"] = top[mask]
        data["bottom"] = bottom[mask]
        if group is not None:
            data["g_color"] = np.full(int(mask.sum()), str(group), dtype=object)
            color_prop: Any = "g_color"
        else:
            color_prop = _color_prop(color, data, mask)
        alpha_prop = _alpha_prop(alpha, data, mask)

        width_constant = _constant(width) if width is not None else None
        width_prop: Any = _DEFAULT_BAR_WIDTH
        if width_constant is not None:
            width_prop = float(width_constant)
        elif width is not None:
            width_prop = _add_column(data, "g_width", width, mask)

        kwargs: dict[str, Any] = {
            "fill_color": color_prop,
            "line_color": "black",
            "line_width": 0.5,
        }
        if alpha_prop is not None:
            kwargs["fill_alpha"] = alpha_prop
        result.add(
            figure.vbar(
                x="x", top="top", bottom="bottom", width=width_prop,
                source=_finish_source(data), **kwargs,
            ),
            column=column,
            label=labels[position_index] if position_index < len(labels) else None,
            channel="color" if grouped else None,
        )
    return result


# ---------------------------------------------------------------------------
# area / ribbon
# ---------------------------------------------------------------------------


def render_area(figure: Any, layer_spec: LayerSpec, order: int, coord=None) -> GeomResult:
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    if x is None or y is None:
        raise ValueError("GeomArea requires both x and y channels")
    n = _length(layer_spec)

    color = _resolved_color(layer_spec)
    alpha = _resolved(layer_spec, "alpha", resolve_alpha_values)

    grouped = isinstance(color, pd.Series) and _varies(color)
    column = getattr(color, "name", None) if grouped else None
    labels = _group_labels(layer_spec, "color", color) if grouped else []
    result = GeomResult()
    for position_index, (group, mask) in enumerate(
        _groups(color, n) if grouped else [(color, np.ones(n, dtype=bool))]
    ):
        data = _new_source(layer_spec, mask, x, y)
        if group is not None:
            data["g_color"] = np.full(int(mask.sum()), str(group), dtype=object)
            color_prop: Any = "g_color"
        else:
            color_prop = _color_prop(color, data, mask)
        alpha_prop = _alpha_prop(alpha, data, mask)

        kwargs: dict[str, Any] = {"fill_color": color_prop}
        if alpha_prop is not None:
            kwargs["fill_alpha"] = alpha_prop
        result.add(
            figure.varea(
                x="x", y1=0, y2="y", source=_finish_source(data), **kwargs
            ),
            column=column,
            label=labels[position_index] if position_index < len(labels) else None,
            channel="color" if grouped else None,
        )
    return result


def render_ribbon(figure: Any, layer_spec: LayerSpec, order: int, coord=None) -> GeomResult:
    x = layer_spec.visual_mapping.get("x")
    ymin = layer_spec.visual_mapping.get("ymin")
    ymax = layer_spec.visual_mapping.get("ymax")
    if x is None or ymin is None or ymax is None:
        raise ValueError("GeomRibbon requires x, ymin, and ymax channels")
    n = _length(layer_spec)

    color = _resolved_color(layer_spec)
    alpha = _resolved(layer_spec, "alpha", resolve_alpha_values)
    mask = np.ones(n, dtype=bool)
    data = _new_source(layer_spec, mask, x, ymin)
    data["ymin"] = _coordinate_rows(ymin, mask)
    data["ymax"] = _coordinate_rows(ymax, mask)

    alpha_prop = _alpha_prop(alpha, data, mask)
    kwargs: dict[str, Any] = {"fill_color": _color_prop(color, data, mask)}
    if alpha_prop is not None:
        kwargs["fill_alpha"] = alpha_prop
    result = GeomResult()
    result.add(
        figure.varea(
            x="x", y1="ymin", y2="ymax",
            source=_finish_source(data), **kwargs,
        )
    )
    return result


# ---------------------------------------------------------------------------
# polygon
# ---------------------------------------------------------------------------


def _multipart_indices(x_values: np.ndarray, y_values: np.ndarray) -> list[np.ndarray]:
    """Split a NaN-separated path into its contiguous parts."""
    parts: list[np.ndarray] = []
    current: list[int] = []
    for index, (x_value, y_value) in enumerate(zip(x_values, y_values)):
        if pd.isna(x_value) or pd.isna(y_value):
            if current:
                parts.append(np.array(current, dtype=int))
                current = []
            continue
        current.append(index)
    if current:
        parts.append(np.array(current, dtype=int))
    return parts


def render_polygon(figure: Any, layer_spec: LayerSpec, order: int, coord=None) -> GeomResult:
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    if x is None or y is None:
        raise ValueError("GeomPolygon requires both x and y channels")
    geom = layer_spec.geom

    full = np.ones(_length(layer_spec), dtype=bool)
    x_values = _coordinate_rows(x, full)
    y_values = _coordinate_rows(y, full)
    result = GeomResult()
    if len(x_values) < 3:
        return result

    color = _resolved_color(layer_spec)
    alpha = _resolved(layer_spec, "alpha", resolve_alpha_values)
    alpha_value = _constant(alpha) if alpha is not None else None

    kwargs: dict[str, Any] = {
        "fill_color": _first(color, DEFAULT_PALETTE[0]),
        "line_color": geom.edgecolor,
        "line_width": to_screen_width(float(geom.edgewidth)),
        "line_dash": bokeh_linestyle(geom.edgestyle),
    }
    if geom.edgealpha is not None:
        kwargs["line_alpha"] = float(geom.edgealpha)
    if alpha_value is not None:
        kwargs["fill_alpha"] = float(alpha_value)

    for part in _multipart_indices(x_values, y_values):
        if len(part) < 3:
            continue
        result.add(
            figure.patch(
                x=x_values[part].tolist(),
                y=y_values[part].tolist(),
                **kwargs,
            )
        )
    return result


# ---------------------------------------------------------------------------
# text
# ---------------------------------------------------------------------------


def _bbox_kwargs(bbox: Any) -> dict[str, Any]:
    """Map a matplotlib-style ``bbox`` dict onto Bokeh text-box properties."""
    if not isinstance(bbox, dict):
        return {}
    kwargs: dict[str, Any] = {}
    facecolor = bbox.get("facecolor", bbox.get("fc"))
    edgecolor = bbox.get("edgecolor", bbox.get("ec"))
    if facecolor is not None:
        kwargs["background_fill_color"] = facecolor
    if edgecolor is not None:
        kwargs["border_line_color"] = edgecolor
    if bbox.get("alpha") is not None:
        kwargs["background_fill_alpha"] = float(bbox["alpha"])
    if bbox.get("linewidth", bbox.get("lw")) is not None:
        kwargs["border_line_width"] = to_screen_width(
            float(bbox.get("linewidth", bbox.get("lw")))
        )
    return kwargs


def render_text(figure: Any, layer_spec: LayerSpec, order: int, coord=None) -> GeomResult:
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    label = layer_spec.visual_mapping.get("label")
    if x is None or y is None or label is None:
        raise ValueError("GeomText requires x, y, and label channels")
    n = _length(layer_spec)

    color = _resolved_color(layer_spec)
    size = layer_spec.visual_mapping.get("size")
    alpha = _resolved(layer_spec, "alpha", resolve_alpha_values)
    angle = layer_spec.visual_mapping.get("angle")
    bbox = layer_spec.visual_mapping.get("bbox")

    grouped = isinstance(color, pd.Series) and _varies(color)
    column = getattr(color, "name", None) if grouped else None
    labels = _group_labels(layer_spec, "color", color) if grouped else []
    result = GeomResult()
    for position_index, (group, mask) in enumerate(
        _groups(color, n) if grouped else [(color, np.ones(n, dtype=bool))]
    ):
        data = _new_source(layer_spec, mask, x, y)
        data["text"] = np.array(
            [str(value) for value in _row_values(label, mask)], dtype=object
        )
        if group is not None:
            data["g_color"] = np.full(int(mask.sum()), str(group), dtype=object)
            color_prop: Any = "g_color"
        else:
            color_prop = _color_prop(color, data, mask)

        kwargs: dict[str, Any] = {"text_color": color_prop}
        size_value = _first(size)
        if size_value is not None:
            kwargs["text_font_size"] = f"{float(size_value):g}pt"
        if angle is not None:
            angle_value = _first(angle)
            if angle_value is not None:
                kwargs["angle"] = math.radians(float(angle_value))
        alpha_prop = _alpha_prop(alpha, data, mask)
        if alpha_prop is not None:
            kwargs["text_alpha"] = alpha_prop
        kwargs.update(_bbox_kwargs(_first(bbox)))

        result.add(
            figure.text(x="x", y="y", text="text", source=_finish_source(data), **kwargs),
            column=column,
            label=labels[position_index] if position_index < len(labels) else None,
            channel="color" if grouped else None,
        )
    return result


# ---------------------------------------------------------------------------
# errorbar
# ---------------------------------------------------------------------------


def render_errorbar(figure: Any, layer_spec: LayerSpec, order: int, coord=None) -> GeomResult:
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    ymin = layer_spec.visual_mapping.get("ymin")
    ymax = layer_spec.visual_mapping.get("ymax")
    if x is None or y is None or ymin is None or ymax is None:
        raise ValueError("GeomErrorbar requires x, y, ymin, and ymax channels")
    n = _length(layer_spec)

    full = np.ones(n, dtype=bool)
    x_values = _coordinate_rows(x, full)
    ymin_values = _coordinate_rows(ymin, full)
    ymax_values = _coordinate_rows(ymax, full)

    color = _resolved_color(layer_spec)
    width = _resolved(layer_spec, "width", resolve_width_values)
    alpha = _resolved(layer_spec, "alpha", resolve_alpha_values)
    width_value = _constant(width) if width is not None else None
    alpha_value = _constant(alpha) if alpha is not None else None
    color_value = _constant(color) if color is not None else None

    line_kwargs: dict[str, Any] = {
        "line_color": str(color_value) if color_value is not None else "black",
        "line_width": to_screen_width(_DEFAULT_LINEWIDTH_PT),
    }
    if alpha_value is not None:
        line_kwargs["line_alpha"] = float(alpha_value)
    if width_value is not None:
        line_kwargs["line_width"] = to_screen_width(float(width_value))

    data: dict[str, Any] = {
        "x0": x_values,
        "y0": ymin_values,
        "x1": x_values,
        "y1": ymax_values,
    }
    result = GeomResult()
    result.add(
        figure.segment(
            x0="x0", y0="y0", x1="x1", y1="y1",
            source=ColumnDataSource(data=data), **line_kwargs,
        )
    )

    # The Bokeh caps are horizontal spans in x data units.
    capsize = _constant(width) if width is not None else 0.0
    cap = float(capsize) if capsize is not None else 0.0
    if cap:
        cap_data: dict[str, Any] = {
            "x0": np.concatenate([x_values - cap, x_values - cap]),
            "x1": np.concatenate([x_values + cap, x_values + cap]),
            "y0": np.concatenate([ymin_values, ymax_values]),
            "y1": np.concatenate([ymin_values, ymax_values]),
        }
        result.add(
            figure.segment(
                x0="x0", y0="y0", x1="x1", y1="y1",
                source=ColumnDataSource(data=cap_data), **line_kwargs,
            )
        )
    return result


# ---------------------------------------------------------------------------
# abline / function_line
# ---------------------------------------------------------------------------


def _line_style_kwargs(layer_spec: LayerSpec, default_color: str = "black") -> dict[str, Any]:
    """Constant colour/style/width/alpha kwargs shared by the reference lines."""
    kwargs: dict[str, Any] = {}
    color = _resolved_color(layer_spec)
    color_value = _constant(color) if color is not None else None
    kwargs["line_color"] = str(color_value) if color_value is not None else default_color

    style = _resolved(layer_spec, "style", resolve_style_values)
    style_value = _constant(style) if style is not None else None
    if style_value is not None:
        kwargs["line_dash"] = bokeh_linestyle(style_value)

    width = _resolved(layer_spec, "width", resolve_width_values)
    width_value = _constant(width) if width is not None else None
    kwargs["line_width"] = to_screen_width(
        float(width_value) if width_value is not None else _DEFAULT_LINEWIDTH_PT
    )

    alpha = _resolved(layer_spec, "alpha", resolve_alpha_values)
    alpha_value = _constant(alpha) if alpha is not None else None
    if alpha_value is not None:
        kwargs["line_alpha"] = float(alpha_value)
    return kwargs


def render_abline(figure: Any, layer_spec: LayerSpec, order: int, coord=None) -> GeomResult:
    geom = layer_spec.geom
    x_min, x_max = _figure_x_range(figure)
    if geom.slope is not None:
        slope = float(geom.slope)
        intercept = float(geom.intercept)
    else:
        slope = (float(geom.y2) - float(geom.y1)) / (float(geom.x2) - float(geom.x1))
        intercept = float(geom.y1) - slope * float(geom.x1)

    x_values = np.array([x_min, x_max])
    y_values = intercept + slope * x_values
    result = GeomResult()
    result.add(
        figure.line(
            x=x_values.tolist(), y=y_values.tolist(),
            **_line_style_kwargs(layer_spec),
        )
    )
    return result


def render_function_line(figure: Any, layer_spec: LayerSpec, order: int, coord=None) -> GeomResult:
    func = layer_spec.geom.func
    if not func:
        raise ValueError("GeomFunctionLine requires a func expression")

    x = layer_spec.visual_mapping.get("x")
    if isinstance(x, pd.Series) and len(x) > 0:
        x_min, x_max = float(x.min()), float(x.max())
    else:
        x_min, x_max = _figure_x_range(figure)

    x_values = np.linspace(x_min, x_max, 500)
    try:
        y_values = eval(
            func.strip(),
            {"__builtins__": {}, "np": np},
            {"x": x_values},
        )
    except Exception as exc:
        raise ValueError(
            f"Failed to evaluate function expression: '{func}'"
        ) from exc

    result = GeomResult()
    result.add(
        figure.line(
            x=x_values.tolist(), y=np.asarray(y_values, dtype=float).tolist(),
            **_line_style_kwargs(layer_spec),
        )
    )
    return result


# ---------------------------------------------------------------------------
# hspan / vspan / rect
# ---------------------------------------------------------------------------


def _span_kwargs(layer_spec: LayerSpec) -> dict[str, Any]:
    kwargs: dict[str, Any] = {}
    color = _resolved_color(layer_spec)
    color_value = _constant(color) if color is not None else None
    if color_value is not None:
        kwargs["line_color"] = str(color_value)
    alpha = _resolved(layer_spec, "alpha", resolve_alpha_values)
    alpha_value = _constant(alpha) if alpha is not None else None
    if alpha_value is not None:
        kwargs["line_alpha"] = float(alpha_value)
    return kwargs


def render_hspan(figure: Any, layer_spec: LayerSpec, order: int, coord=None) -> GeomResult:
    ymin = layer_spec.visual_mapping.get("ymin")
    ymax = layer_spec.visual_mapping.get("ymax")
    if ymin is None or ymax is None:
        raise ValueError("GeomHSpan requires ymin and ymax channels")

    kwargs = _span_kwargs(layer_spec)
    result = GeomResult()
    for value in (ymin, ymax):
        result.add(figure.hspan(y=float(_first(value)), **kwargs))
    return result


def render_vspan(figure: Any, layer_spec: LayerSpec, order: int, coord=None) -> GeomResult:
    xmin = layer_spec.visual_mapping.get("xmin")
    xmax = layer_spec.visual_mapping.get("xmax")
    if xmin is None or xmax is None:
        raise ValueError("GeomVSpan requires xmin and xmax channels")

    kwargs = _span_kwargs(layer_spec)
    result = GeomResult()
    for value in (xmin, xmax):
        result.add(figure.vspan(x=float(_first(value)), **kwargs))
    return result


def render_rect(figure: Any, layer_spec: LayerSpec, order: int, coord=None) -> GeomResult:
    xmin = layer_spec.visual_mapping.get("xmin")
    xmax = layer_spec.visual_mapping.get("xmax")
    ymin = layer_spec.visual_mapping.get("ymin")
    ymax = layer_spec.visual_mapping.get("ymax")
    if xmin is None or xmax is None or ymin is None or ymax is None:
        raise ValueError("GeomRect requires xmin, xmax, ymin, and ymax channels")

    x_low, x_high = float(_first(xmin)), float(_first(xmax))
    y_low, y_high = float(_first(ymin)), float(_first(ymax))

    kwargs: dict[str, Any] = {"line_color": None}
    color = _resolved_color(layer_spec)
    color_value = _constant(color) if color is not None else None
    if color_value is not None:
        kwargs["fill_color"] = str(color_value)
    alpha = _resolved(layer_spec, "alpha", resolve_alpha_values)
    alpha_value = _constant(alpha) if alpha is not None else None
    if alpha_value is not None:
        kwargs["fill_alpha"] = float(alpha_value)

    result = GeomResult()
    result.add(
        figure.rect(
            x=(x_low + x_high) / 2.0,
            y=(y_low + y_high) / 2.0,
            width=x_high - x_low,
            height=y_high - y_low,
            **kwargs,
        )
    )
    return result


# ---------------------------------------------------------------------------
# box / violin
# ---------------------------------------------------------------------------


def _stat_labels(values: Any) -> Any:
    """Stringify non-string x labels, matching the matplotlib group keying."""
    return values.astype(str) if not pd.api.types.is_string_dtype(values) else values


def _stat_entries(
    layer_spec: LayerSpec,
    x_labels: Any,
    y: Any,
    color: Any,
    *,
    min_n: int = 1,
) -> tuple[list[tuple[Any, Any, np.ndarray, int, int, int]], list[str], list[str]]:
    """Ordered per-mark groups shared by the box and violin handlers.

    Returns ``(entries, tick_labels, series_names)`` where each entry is
    ``(series_name, mask, values, group_center, series_index, n_series)``.
    ``tick_labels`` are the x labels the matplotlib handlers put on the axis.
    """
    geom = layer_spec.geom
    groups = resolve_group_order(
        x_labels, geom.sort_mode, geom.smush, y_series=y
    )
    entries: list[tuple[Any, Any, np.ndarray, int, int, int]] = []
    if color is not None and isinstance(color, pd.Series):
        color_vals = color.astype(str)
        series_names = list(color_vals.unique())
        n_series = len(series_names)
        for group_index, group in enumerate(groups):
            center = group_index + 1
            for series_index, series_name in enumerate(series_names):
                mask = (x_labels == group) & (color_vals == series_name)
                values = y[mask].dropna().to_numpy(dtype=float)
                if geom.smush and values.size == 0:
                    continue
                if values.size < min_n:
                    continue
                entries.append(
                    (series_name, mask, values, center, series_index, n_series)
                )
        return entries, [str(group) for group in groups], series_names

    filtered: list = []
    for group in groups:
        mask = x_labels == group
        values = y[mask].dropna().to_numpy(dtype=float)
        if values.size < min_n:
            continue
        filtered.append(group)
        entries.append((None, mask, values, len(filtered), 0, 1))
    return entries, [str(group) for group in filtered], []


def _set_group_axis(figure: Any, labels: list[str]) -> None:
    """Label numeric group positions with their x labels (matplotlib xticks)."""
    if not labels or not isinstance(figure.x_range, Range1d):
        return
    ticks = list(range(1, len(labels) + 1))
    figure.xaxis[0].ticker = FixedTicker(ticks=ticks)
    figure.xaxis[0].major_label_overrides = {
        tick: label for tick, label in zip(ticks, labels)
    }


def _series_color_map(series_names: list[str]) -> dict[str, str]:
    return {
        name: DEFAULT_PALETTE[index % len(DEFAULT_PALETTE)]
        for index, name in enumerate(series_names)
    }


def render_box(figure: Any, layer_spec: LayerSpec, order: int, coord=None) -> GeomResult:
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    if x is None or y is None:
        raise ValueError("GeomBox requires both x and y channels")

    geom = layer_spec.geom
    color = layer_spec.visual_mapping.get("color")
    alpha = _resolved(layer_spec, "alpha", resolve_alpha_values)
    width = _resolved(layer_spec, "width", resolve_width_values)

    x_labels = _stat_labels(x)
    entries, tick_labels, series_names = _stat_entries(
        layer_spec, x_labels, y, color, min_n=geom.min_box_n
    )
    if not entries:
        raise ValueError("No data groups with sufficient samples for GeomBox")

    grouped = bool(series_names)
    column = getattr(color, "name", None) if grouped else None
    color_map = _series_color_map(series_names)
    line_kwargs: dict[str, Any] = {
        "line_color": "black",
        "line_width": to_screen_width(0.5),
    }

    result = GeomResult()
    legend_seen: set[str] = set()
    for series_name, mask, values, center, series_index, n_series in entries:
        slot = dodge_slot(center, series_index, n_series, geom.box_width)
        summary = summarize(values)
        width_value = float(_first_in_mask(width, mask, geom.box_width))
        body_width = (
            width_value / n_series * 0.85 if grouped else width_value * 0.85
        )
        half = body_width / 2.0
        alpha_value = _first_in_mask(alpha, mask, None)

        body_kwargs: dict[str, Any] = {
            "fill_color": color_map.get(series_name, DEFAULT_PALETTE[0]),
            "line_color": "black",
            "line_width": to_screen_width(0.5),
        }
        if alpha_value is not None and not pd.isna(alpha_value):
            body_kwargs["fill_alpha"] = float(alpha_value)
            body_kwargs["line_alpha"] = float(alpha_value)

        legend_kwargs: dict[str, Any] = {}
        if grouped and series_name not in legend_seen:
            legend_seen.add(series_name)
            legend_kwargs = {
                "column": column,
                "label": series_name,
                "channel": "color",
            }

        result.add(
            figure.rect(
                x=[slot.position],
                y=[(summary.q1 + summary.q3) / 2.0],
                width=[body_width],
                height=[summary.q3 - summary.q1],
                **body_kwargs,
            ),
            **legend_kwargs,
        )
        result.add(
            figure.segment(
                x0=[slot.position, slot.position],
                y0=[summary.q1, summary.q3],
                x1=[slot.position, slot.position],
                y1=[summary.whisker_low, summary.whisker_high],
                **line_kwargs,
            )
        )
        result.add(
            figure.segment(
                x0=[slot.position - half, slot.position - half],
                y0=[summary.whisker_low, summary.whisker_high],
                x1=[slot.position + half, slot.position + half],
                y1=[summary.whisker_low, summary.whisker_high],
                **line_kwargs,
            )
        )
        result.add(
            figure.segment(
                x0=[slot.position - half],
                y0=[summary.median],
                x1=[slot.position + half],
                y1=[summary.median],
                **line_kwargs,
            )
        )
        if geom.showfliers and summary.fliers.size:
            result.add(
                figure.scatter(
                    x=np.full(summary.fliers.size, slot.position),
                    y=summary.fliers,
                    marker="circle",
                    size=to_screen_width(6.0),
                    fill_color="black",
                    line_color=None,
                )
            )
        if geom.showmeans:
            result.add(
                figure.scatter(
                    x=[slot.position],
                    y=[summary.mean],
                    marker="circle",
                    size=to_screen_width(6.0),
                    fill_color="black",
                    line_color="black",
                )
            )
        if geom.show_n:
            result.add(
                figure.text(
                    x=[slot.position],
                    y=[float(np.max(values))],
                    text=[f"n={summary.n}"],
                    text_align="center",
                    text_baseline="bottom",
                    text_font_size="7pt",
                )
            )

    _set_group_axis(figure, tick_labels)
    return result


def render_violin(figure: Any, layer_spec: LayerSpec, order: int, coord=None) -> GeomResult:
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    if x is None or y is None:
        raise ValueError("GeomViolin requires both x and y channels")

    geom = layer_spec.geom
    color = layer_spec.visual_mapping.get("color")
    alpha = _resolved(layer_spec, "alpha", resolve_alpha_values)

    x_labels = _stat_labels(x)
    entries, tick_labels, series_names = _stat_entries(
        layer_spec, x_labels, y, color
    )
    grouped = bool(series_names)
    column = getattr(color, "name", None) if grouped else None
    color_map = _series_color_map(series_names)

    result = GeomResult()
    legend_seen: set[str] = set()
    for series_name, mask, values, center, series_index, n_series in entries:
        slot = (
            dodge_slot(center, series_index, n_series, 0.8)
            if grouped
            else DodgeSlot(position=float(center), width=0.5)
        )
        coords, density = kde_values(values)
        half_widths = violin_half_widths(density, slot.width)
        position = slot.position
        x_values = np.concatenate(
            [
                position + half_widths,
                (position - half_widths)[::-1],
                [position + half_widths[0]],
            ]
        )
        y_values = np.concatenate([coords, coords[::-1], [coords[0]]])

        alpha_value = _first_in_mask(alpha, mask, None)
        body_kwargs: dict[str, Any] = {
            "fill_color": color_map.get(series_name, DEFAULT_PALETTE[0]),
            "line_color": "black",
            "line_width": to_screen_width(0.5),
        }
        if alpha_value is not None and not pd.isna(alpha_value):
            body_kwargs["fill_alpha"] = float(alpha_value)
            body_kwargs["line_alpha"] = float(alpha_value)

        legend_kwargs: dict[str, Any] = {}
        if grouped and series_name not in legend_seen:
            legend_seen.add(series_name)
            legend_kwargs = {
                "column": column,
                "label": series_name,
                "channel": "color",
            }

        result.add(
            figure.patch(
                x=x_values.tolist(), y=y_values.tolist(), **body_kwargs
            ),
            **legend_kwargs,
        )

        if geom.show_medians:
            median_half = slot.width * 0.25
            result.add(
                figure.segment(
                    x0=[position - median_half],
                    y0=[float(np.median(values))],
                    x1=[position + median_half],
                    y1=[float(np.median(values))],
                    line_color="black",
                    line_width=to_screen_width(0.5),
                )
            )

    _set_group_axis(figure, tick_labels)
    return result


_GEOM_HANDLERS = {
    "point": render_point,
    "line": render_line,
    "step_line": render_step_line,
    "bar": render_bar,
    "area": render_area,
    "ribbon": render_ribbon,
    "polygon": render_polygon,
    "text": render_text,
    "errorbar": render_errorbar,
    "box": render_box,
    "violin": render_violin,
    "abline": render_abline,
    "hspan": render_hspan,
    "vspan": render_vspan,
    "rect": render_rect,
    "function_line": render_function_line,
}


__all__ = [
    "GeomResult",
    "render_abline",
    "render_area",
    "render_bar",
    "render_box",
    "render_errorbar",
    "render_function_line",
    "render_hspan",
    "render_line",
    "render_point",
    "render_polygon",
    "render_rect",
    "render_ribbon",
    "render_step_line",
    "render_text",
    "render_violin",
    "render_vspan",
]
