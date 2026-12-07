"""LayerSpec-based geom handlers for MatplotlibRenderer."""

from __future__ import annotations

from typing import Any

import matplotlib.dates as mdates
import numpy as np
import pandas as pd
from matplotlib.axes import Axes
from matplotlib.collections import LineCollection
from matplotlib.colors import to_rgba

from geofig_engine.core.channels import (
    LINESTYLES,
    resolve_alpha_values,
    resolve_size_values,
    resolve_style_values,
    resolve_width_values,
)
from geofig_engine.core.coord import CoordPolar
from geofig_engine.core.layer import LayerSpec
from geofig_engine.renderers.matplotlib.util import resolve_color_series, resolve_marker_series

#: Fill color for ungrouped (NaN) categorical color values in site-point layers.
_NEUTRAL_COLOR = "#808080"

#: Linestyle spellings accepted as already-resolved constant ``style`` values.
_VALID_LINESTYLES = frozenset(LINESTYLES) | {
    "solid",
    "dashed",
    "dashdot",
    "dotted",
    "none",
    "None",
    " ",
    "",
}

#: Example constants used in the single-artist channel errors.
_CHANNEL_EXAMPLES = {"alpha": "0.5", "width": "1.5", "style": "'--'"}


def _resolve_constant(series: pd.Series) -> Any:
    """Return the first non-NA value if constant, else return the full Series."""
    if not isinstance(series, pd.Series):
        return series
    cleaned = series.dropna()
    if len(cleaned) > 0 and cleaned.nunique() == 1:
        return cleaned.iloc[0]
    if len(cleaned) > 0:
        return series
    return None


def _channel_value(values: Any, resolver, default: Any = None) -> Any:
    """Resolve a column-or-value channel to a scalar or a positional array.

    A column whose non-missing values are all equal collapses to a scalar so
    single-artist handlers and the existing ``Line2D`` path stay unchanged.
    """
    if values is None:
        return default
    resolved = resolver(values)
    if isinstance(resolved, pd.Series):
        cleaned = resolved.dropna()
        if cleaned.empty:
            return default
        if cleaned.nunique() == 1:
            return cleaned.iloc[0]
        return resolved.to_numpy()
    if resolved is None or pd.isna(resolved):
        return default
    return resolved


def _requires_constant(
    values: Any, channel: str, geom: Any, resolver, default: Any = None
) -> Any:
    """Resolve ``channel`` for a single-artist geom, rejecting per-row variation."""
    resolved = _channel_value(values, resolver, default)
    if isinstance(resolved, np.ndarray):
        raise ValueError(
            f"'{channel}' cannot vary per row for {type(geom).__name__}; "
            f"supply a constant (e.g. {_CHANNEL_EXAMPLES[channel]}) or use a "
            f"geom that supports per-element {channel}"
        )
    return resolved


def _validate_style(value: Any) -> Any:
    """Validate an already-resolved constant ``style`` value."""
    if value is None:
        return None
    if isinstance(value, str) and value in _VALID_LINESTYLES:
        return value
    raise ValueError(
        "'style' must be a matplotlib linestyle "
        f"(one of {', '.join(repr(name) for name in LINESTYLES)} or a named "
        f"linestyle such as 'dashed'); got {value!r}"
    )


def _style_channel(values: Any) -> Any:
    """Resolve a ``style`` channel to a validated scalar or a positional array."""
    resolved = _channel_value(values, resolve_style_values)
    if resolved is None or isinstance(resolved, np.ndarray):
        return resolved
    return _validate_style(resolved)


def _constant_style(values: Any, geom: Any) -> Any:
    """Resolve and validate a constant ``style`` channel for a single artist."""
    return _validate_style(_requires_constant(values, "style", geom, resolve_style_values))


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


def _default_linewidth() -> float:
    import matplotlib.pyplot as plt

    return float(plt.rcParams["lines.linewidth"])


def _step_segments(xs: np.ndarray, ys: np.ndarray, where: str) -> list:
    """Split a step path into ``([(x0, y0), (x1, y1)], source)`` sub-segments."""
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
        segments.extend(([start, end], index) for start, end in points)
    return segments


def _row_channel(values: Any, indices: np.ndarray) -> Any:
    """Return a per-row channel array restricted to ``indices``."""
    if values is None:
        return None
    if isinstance(values, np.ndarray):
        return values[indices]
    return np.full(len(indices), values)


def _axis_values(values: Any) -> np.ndarray:
    """Return float axis values, mapping datetimes to Matplotlib date numbers.

    ``LineCollection`` needs numeric segment coordinates. Datetimes must be
    converted with :func:`matplotlib.dates.date2num` (which accepts a naive or
    timezone-aware Series directly) rather than ``float``: the float value of a
    ``datetime64`` is nanoseconds since the epoch (~1e18) and overflows the
    renderer, while a timezone-aware Series raises ``TypeError``.
    """
    if pd.api.types.is_datetime64_any_dtype(values):
        return np.asarray(mdates.date2num(values))
    return np.asarray(
        values.values if isinstance(values, pd.Series) else values,
        dtype=float,
    )


def _draw_varying_lines(
    ax: Axes,
    x: Any,
    y: Any,
    color: Any,
    *,
    alpha: Any = None,
    width: Any = None,
    style: Any = None,
    zorder: int = 0,
    polar: bool = False,
    step: str | None = None,
) -> None:
    """Draw lines whose ``alpha`` / ``width`` / ``style`` vary per segment.

    ``plot()`` rejects array linewidths and colours, so each colour group is
    drawn as a ``LineCollection``. A segment between points *i* and *i+1* uses
    point *i*'s channel value; segments touching ``NaN`` are skipped.
    """
    x_arr = _axis_values(x)
    y_arr = _axis_values(y)

    if isinstance(color, pd.Series):
        color_arr = color.to_numpy()
        groups = [value for value in color.unique() if not pd.isna(value)]
    else:
        color_arr = None
        groups = [color]

    default_width = _default_linewidth()
    for group in groups:
        if color_arr is None:
            indices = np.arange(len(x_arr))
        else:
            indices = np.flatnonzero(color_arr == group)
        if len(indices) < 2:
            continue

        if step is None and not polar:
            ordered = indices[np.argsort(x_arr[indices], kind="stable")]
        else:
            ordered = indices
        xs = x_arr[ordered]
        ys = y_arr[ordered]

        alpha_values = _row_channel(alpha, ordered)
        width_values = _row_channel(width, ordered)
        style_values = _row_channel(style, ordered)

        if step is not None:
            segments = _step_segments(xs, ys, step)
        else:
            segments = [
                ([(xs[index], ys[index]), (xs[index + 1], ys[index + 1])], index)
                for index in range(len(xs) - 1)
            ]
            if polar:
                segments.append(([(xs[-1], ys[-1]), (xs[0], ys[0])], len(xs) - 1))

        drawn: list = []
        segment_alpha: list = []
        segment_width: list = []
        segment_style: list = []
        for points, source in segments:
            if any(pd.isna(value) for point in points for value in point):
                continue
            drawn.append(points)
            if alpha_values is not None:
                segment_alpha.append(alpha_values[source])
            if width_values is not None:
                segment_width.append(width_values[source])
            if style_values is not None:
                segment_style.append(style_values[source])

        if not drawn:
            continue

        collection_kwargs: dict[str, Any] = {"zorder": zorder}
        if group is not None:
            collection_kwargs["colors"] = group
        if alpha_values is not None:
            collection_kwargs["alpha"] = np.asarray(segment_alpha, dtype=float)
        if width_values is not None:
            widths = np.asarray(segment_width, dtype=float)
            collection_kwargs["linewidths"] = np.where(
                np.isnan(widths), default_width, widths
            )
        if style_values is not None:
            collection_kwargs["linestyles"] = [
                "-" if pd.isna(value) else value for value in segment_style
            ]
        ax.add_collection(LineCollection(drawn, **collection_kwargs))


def render_point(ax: Axes, layer_spec: LayerSpec, order: int, coord=None) -> None:
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    if x is None or y is None:
        raise ValueError("GeomPoint requires both x and y channels")

    from geofig_engine.renderers.matplotlib.position import dodge_positions

    geom = layer_spec.geom  # GeomPoint

    color = layer_spec.visual_mapping.get("color")
    size = layer_spec.visual_mapping.get("size")
    marker = layer_spec.visual_mapping.get("marker")
    alpha = layer_spec.visual_mapping.get("alpha")

    x_vals = x.values if isinstance(x, pd.Series) else np.asarray(x)
    y_vals = y.values if isinstance(y, pd.Series) else np.asarray(y)

    if len(x_vals) == 0:
        return

    # Resolve color to per-point values
    resolved_color = resolve_color_series(color) if color is not None else None

    # Resolve marker to per-point marker style strings
    resolved_marker = resolve_marker_series(marker) if marker is not None else None

    # Resolve size to per-point marker areas (categorical columns ramp)
    resolved_size = None
    if size is not None:
        resolved_size = resolve_size_values(size)
        if isinstance(resolved_size, pd.Series):
            resolved_size = resolved_size.to_numpy()

    # Resolve alpha to a scalar or a per-point array
    alpha_values = None
    if alpha is not None:
        resolved_alpha = resolve_alpha_values(alpha)
        alpha_values = (
            resolved_alpha.to_numpy()
            if isinstance(resolved_alpha, pd.Series)
            else resolved_alpha
        )

    # Dodge positions when color grouping is active
    if geom.dodge > 0 and color is not None and isinstance(color, pd.Series):
        from geofig_engine.renderers.matplotlib.position import dodge_positions
        color_str = color.astype(str)
        x_str = x.astype(str) if not pd.api.types.is_numeric_dtype(x) else x
        all_series = list(color_str.unique())
        groups = []
        try:
            groups = sorted(x_str.unique())
        except Exception:
            groups = list(dict.fromkeys(x_str))
        n_series = len(all_series)
        x_out = np.empty_like(x_vals, dtype=float)
        for gi, gval in enumerate(groups):
            for si, sname in enumerate(all_series):
                mask = (x_str == gval) & (color_str == sname)
                if not mask.any():
                    continue
                pos, _ = dodge_positions(float(gi + 1), si, n_series, geom.dodge)
                x_out[mask.values] = pos
        x_vals = x_out

    # Add jitter
    if geom.jitter > 0:
        rng = np.random.default_rng(42)
        x_vals = x_vals + rng.uniform(-geom.jitter, geom.jitter, len(x_vals))

    # When markers vary per point, scatter each marker group separately
    if resolved_marker is not None and isinstance(resolved_marker, pd.Series) and resolved_marker.nunique() > 1:
        for mkr in resolved_marker.unique():
            mask = resolved_marker == mkr
            kwargs: dict[str, Any] = {"zorder": order, "s": 20, "edgecolors": "black", "linewidths": 0.5, "marker": mkr}
            if resolved_color is not None:
                c_vals = resolved_color[mask] if isinstance(resolved_color, pd.Series) else resolved_color
                kwargs["c"] = c_vals.values if isinstance(c_vals, pd.Series) else c_vals
            if resolved_size is not None:
                s_vals = resolved_size[mask] if isinstance(resolved_size, (pd.Series, np.ndarray)) else resolved_size
                kwargs["s"] = s_vals.values if isinstance(s_vals, pd.Series) else s_vals
            if alpha_values is not None:
                kwargs["alpha"] = (
                    alpha_values[np.asarray(mask, dtype=bool)]
                    if isinstance(alpha_values, np.ndarray)
                    else alpha_values
                )
            ax.scatter(x_vals[mask.values], y_vals[mask.values], **kwargs)
    else:
        kwargs: dict[str, Any] = {"zorder": order, "s": 20, "edgecolors": "black", "linewidths": 0.5}
        if resolved_color is not None:
            kwargs["c"] = resolved_color.values if isinstance(resolved_color, pd.Series) else resolved_color
        if resolved_size is not None:
            kwargs["s"] = resolved_size
        if resolved_marker is not None:
            m = resolved_marker.iloc[0] if isinstance(resolved_marker, pd.Series) else resolved_marker
            kwargs["marker"] = m
        if alpha_values is not None:
            kwargs["alpha"] = alpha_values
        ax.scatter(x_vals, y_vals, **kwargs)


def _draw_lines_grouped(ax, x, y, color_series, kwargs, polar=False):
    for c_val in color_series.unique():
        if pd.isna(c_val):
            continue
        mask = color_series == c_val
        xg = x[mask] if isinstance(x, pd.Series) else pd.Series(x)[mask]
        yg = y[mask] if isinstance(y, pd.Series) else pd.Series(y)[mask]
        valid = ~(pd.isna(xg) | pd.isna(yg))
        xs, ys = xg[valid], yg[valid]
        if len(xs) < 2:
            continue
        order = np.argsort(xs.values, kind="stable")
        kw = dict(kwargs)
        kw["color"] = c_val
        if polar:
            sorted_xs = xs.values[order]
            sorted_ys = ys.values[order]
            ax.plot(
                np.append(sorted_xs, sorted_xs[0]),
                np.append(sorted_ys, sorted_ys[0]),
                **kw,
            )
        else:
            ax.plot(xs.values[order], ys.values[order], **kw)


def render_line(ax: Axes, layer_spec: LayerSpec, order: int, coord=None) -> None:
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    if x is None or y is None:
        raise ValueError("GeomLine requires both x and y channels")

    color = layer_spec.visual_mapping.get("color")
    style = layer_spec.visual_mapping.get("style")
    width = layer_spec.visual_mapping.get("width")
    alpha = layer_spec.visual_mapping.get("alpha")

    style_val = _style_channel(style)
    width_val = _channel_value(width, resolve_width_values) if width is not None else None
    alpha_val = _channel_value(alpha, resolve_alpha_values) if alpha is not None else None
    resolved = resolve_color_series(color) if color is not None else None

    if any(
        isinstance(value, np.ndarray)
        for value in (alpha_val, width_val, style_val)
    ):
        _draw_varying_lines(
            ax,
            x,
            y,
            resolved,
            alpha=alpha_val,
            width=width_val,
            style=style_val,
            zorder=order,
            polar=isinstance(coord, CoordPolar),
        )
        return

    kwargs: dict[str, Any] = {"zorder": order}
    if style_val is not None:
        kwargs["linestyle"] = style_val
    if width_val is not None:
        kwargs["linewidth"] = width_val
    if alpha_val is not None:
        kwargs["alpha"] = alpha_val

    if resolved is not None:
        if isinstance(resolved, pd.Series) and resolved.nunique() > 1:
            _draw_lines_grouped(ax, x, y, resolved, kwargs, polar=isinstance(coord, CoordPolar))
            return
        kwargs["color"] = _resolve_constant(resolved) if isinstance(resolved, pd.Series) else resolved

    x_vals = x.values if isinstance(x, pd.Series) else x
    y_vals = y.values if isinstance(y, pd.Series) else y
    if isinstance(coord, CoordPolar):
        x_vals = np.append(x_vals, x_vals[0])
        y_vals = np.append(y_vals, y_vals[0])
    ax.plot(x_vals, y_vals, **kwargs)


def _stack_values(x: pd.Series, y: pd.Series, fill: bool = False) -> tuple[pd.Series, pd.Series]:
    """Compute stacked y and bottom values for bars at each x.

    Returns (adjusted_y, bottom) where adjusted_y is normalised for fill.
    """
    df = pd.DataFrame({"x": x.values, "y": y.values})
    if fill:
        df["y"] = df.groupby("x")["y"].transform(lambda g: g / g.sum() if g.sum() > 0 else g)
    df["bottom"] = df.groupby("x")["y"].cumsum() - df["y"]
    return pd.Series(df["y"].values), pd.Series(df["bottom"].values)


def render_bar(ax: Axes, layer_spec: LayerSpec, order: int, coord=None) -> None:
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    if x is None or y is None:
        raise ValueError("GeomBar requires both x and y channels")

    kwargs: dict[str, Any] = {"zorder": order, "edgecolor": "black", "linewidth": 0.5}

    color = layer_spec.visual_mapping.get("color")
    if color is not None:
        kwargs["color"] = resolve_color_series(color)

    width = layer_spec.visual_mapping.get("width")
    if width is not None:
        width_val = _channel_value(width, resolve_width_values)
        if width_val is not None:
            kwargs["width"] = width_val

    alpha = layer_spec.visual_mapping.get("alpha")
    alpha_val = _channel_value(alpha, resolve_alpha_values) if alpha is not None else None
    if alpha_val is not None and not isinstance(alpha_val, np.ndarray):
        kwargs["alpha"] = alpha_val

    position = getattr(layer_spec.geom, "position", "identity")
    if position in ("stack", "fill"):
        y_adj, bottom = _stack_values(x, y, fill=(position == "fill"))
        kwargs["bottom"] = bottom
        y = y_adj
    bars = ax.bar(x, y, **kwargs)
    if isinstance(alpha_val, np.ndarray):
        for patch, value in zip(bars.patches, alpha_val):
            patch.set_alpha(float(value))


def _draw_areas_grouped(ax, x, y, color_series, kwargs, alpha=None, polar=False):
    x_arr = np.asarray(x.values if isinstance(x, pd.Series) else x)
    y_arr = np.asarray(y.values if isinstance(y, pd.Series) else y)
    color_arr = np.asarray(color_series)
    for c_val in color_series.unique():
        if pd.isna(c_val):
            continue
        mask = color_arr == c_val
        xs = x_arr[mask]
        ys = y_arr[mask]
        valid = ~(pd.isna(xs) | pd.isna(ys))
        xs = xs[valid]
        ys = ys[valid]
        if len(xs) < 2:
            continue
        order = np.argsort(xs, kind="stable")
        xs = xs[order]
        ys = ys[order]
        kw = dict(kwargs)
        if alpha is not None:
            kw["alpha"] = alpha[np.asarray(mask, dtype=bool)][valid][order]
        if polar:
            kw["facecolor"] = c_val
            kw.pop("color", None)
            if isinstance(kw.get("alpha"), np.ndarray):
                ax.fill_between(
                    np.append(xs, xs[0]),
                    np.append(ys, ys[0]),
                    0,
                    **kw,
                )
            else:
                ax.fill(np.append(xs, xs[0]), np.append(ys, ys[0]), **kw)
        else:
            kw["color"] = c_val
            ax.fill_between(xs, ys, 0, **kw)


def render_area(ax: Axes, layer_spec: LayerSpec, order: int, coord=None) -> None:
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    if x is None or y is None:
        raise ValueError("GeomArea requires both x and y channels")

    kwargs: dict[str, Any] = {"zorder": order}

    alpha = layer_spec.visual_mapping.get("alpha")
    alpha_val = _channel_value(alpha, resolve_alpha_values) if alpha is not None else None
    if alpha_val is not None:
        kwargs["alpha"] = alpha_val
    alpha_arr = alpha_val if isinstance(alpha_val, np.ndarray) else None

    color = layer_spec.visual_mapping.get("color")
    if color is not None:
        resolved = resolve_color_series(color)
        if isinstance(resolved, pd.Series) and resolved.nunique() > 1:
            _draw_areas_grouped(ax, x, y, resolved, kwargs, alpha=alpha_arr,
                                polar=isinstance(coord, CoordPolar))
            return
        kwargs["color"] = _resolve_constant(resolved) if isinstance(resolved, pd.Series) else resolved

    if isinstance(coord, CoordPolar):
        x_vals = np.append(x.values, x.values[0])
        y_vals = np.append(y.values, y.values[0])
        fill_kw = {"facecolor": kwargs.pop("color", None)} if "color" in kwargs else {}
        fill_kw.update(kwargs)
        if isinstance(fill_kw.get("alpha"), np.ndarray):
            ax.fill_between(x_vals, y_vals, 0, **fill_kw)
        else:
            ax.fill(x_vals, y_vals, **fill_kw)
    else:
        ax.fill_between(x, y, 0, **kwargs)


def render_polygon(ax: Axes, layer_spec: LayerSpec, order: int, coord=None) -> None:
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    if x is None or y is None:
        raise ValueError("GeomPolygon requires both x and y channels")

    geom = layer_spec.geom  # GeomPolygon

    x_vals = x.values if isinstance(x, pd.Series) else np.asarray(x)
    y_vals = y.values if isinstance(y, pd.Series) else np.asarray(y)
    if len(x_vals) < 3 or len(y_vals) < 3:
        return

    kwargs: dict[str, Any] = {"zorder": order}

    color = layer_spec.visual_mapping.get("color")
    if color is not None:
        resolved = resolve_color_series(color)
        kwargs["facecolor"] = (
            _resolve_constant(resolved) if isinstance(resolved, pd.Series) else resolved
        )

    alpha = layer_spec.visual_mapping.get("alpha")
    alpha_val = _requires_constant(alpha, "alpha", geom, resolve_alpha_values)
    if alpha_val is not None:
        kwargs["alpha"] = alpha_val

    if geom.edgealpha is not None:
        kwargs["edgecolor"] = to_rgba(geom.edgecolor, geom.edgealpha)
    else:
        kwargs["edgecolor"] = geom.edgecolor
    kwargs["linewidth"] = geom.edgewidth
    kwargs["linestyle"] = geom.edgestyle

    ax.fill(x_vals, y_vals, **kwargs)


def render_ribbon(ax: Axes, layer_spec: LayerSpec, order: int, coord=None) -> None:
    x = layer_spec.visual_mapping.get("x")
    ymin = layer_spec.visual_mapping.get("ymin")
    ymax = layer_spec.visual_mapping.get("ymax")
    if x is None or ymin is None or ymax is None:
        raise ValueError("GeomRibbon requires x, ymin, and ymax channels")

    kwargs: dict[str, Any] = {"zorder": order}

    color = layer_spec.visual_mapping.get("color")
    if color is not None:
        resolved = resolve_color_series(color)
        kwargs["color"] = _resolve_constant(resolved) if isinstance(resolved, pd.Series) else resolved

    alpha = layer_spec.visual_mapping.get("alpha")
    alpha_val = _channel_value(alpha, resolve_alpha_values) if alpha is not None else None
    if alpha_val is not None:
        kwargs["alpha"] = alpha_val

    ax.fill_between(x, ymin, ymax, **kwargs)


def render_function_line(ax: Axes, layer_spec: LayerSpec, order: int, coord=None) -> None:
    func = layer_spec.geom.func
    if not func:
        raise ValueError("GeomFunctionLine requires a func expression")

    x = layer_spec.visual_mapping.get("x")
    kwargs: dict[str, Any] = {"zorder": order}

    color = layer_spec.visual_mapping.get("color")
    if color is not None:
        resolved = resolve_color_series(color)
        if isinstance(resolved, pd.Series):
            kwargs["color"] = _resolve_constant(resolved)
        else:
            kwargs["color"] = resolved

    style = layer_spec.visual_mapping.get("style")
    style_val = _constant_style(style, layer_spec.geom)
    if style_val is not None:
        kwargs["linestyle"] = style_val

    width = layer_spec.visual_mapping.get("width")
    width_val = _requires_constant(
        width, "width", layer_spec.geom, resolve_width_values
    )
    if width_val is not None:
        kwargs["linewidth"] = width_val

    label = layer_spec.visual_mapping.get("label")
    if label is not None:
        kwargs["label"] = _resolve_constant(label) if isinstance(label, pd.Series) else label

    alpha = layer_spec.visual_mapping.get("alpha")
    alpha_val = _requires_constant(
        alpha, "alpha", layer_spec.geom, resolve_alpha_values
    )
    if alpha_val is not None:
        kwargs["alpha"] = alpha_val

    if isinstance(x, pd.Series) and len(x) > 0:
        x_min, x_max = float(x.min()), float(x.max())
    else:
        x_min, x_max = ax.get_xlim()

    x_plot = np.linspace(x_min, x_max, 500)

    try:
        y_plot = eval(
            func.strip(),
            {"__builtins__": {}, "np": np},
            {"x": x_plot},
        )
    except Exception as exc:
        raise ValueError(
            f"Failed to evaluate function expression: '{func}'"
        ) from exc

    ax.plot(x_plot, y_plot, **kwargs)


def _measure_text_px(text: str, fontsize: float, rotation: float = 0) -> tuple[float, float]:
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(1, 1))
    t = ax.text(0, 0, text, fontsize=fontsize, rotation=rotation)
    fig.canvas.draw()
    bb = t.get_window_extent(fig.canvas.renderer)
    plt.close(fig)
    return bb.width, bb.height


def render_text(ax: Axes, layer_spec: LayerSpec, order: int, coord=None) -> None:
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    label = layer_spec.visual_mapping.get("label")
    if x is None or y is None or label is None:
        raise ValueError("GeomText requires x, y, and label channels")

    color = layer_spec.visual_mapping.get("color")
    size = layer_spec.visual_mapping.get("size")
    alpha = layer_spec.visual_mapping.get("alpha")
    angle = layer_spec.visual_mapping.get("angle")
    bbox = layer_spec.visual_mapping.get("bbox")

    alpha_values = resolve_alpha_values(alpha) if alpha is not None else None
    if isinstance(alpha_values, pd.Series):
        alpha_values = alpha_values.to_numpy()

    x_vals = x.values if isinstance(x, pd.Series) else [x]
    y_vals = y.values if isinstance(y, pd.Series) else [y]
    labels = label.values if isinstance(label, pd.Series) else [label]

    for i in range(len(x_vals)):
        kw: dict[str, Any] = {"zorder": order}
        if color is not None:
            c = color.values[i] if isinstance(color, pd.Series) else color
            kw["color"] = c
        if size is not None:
            s = size.values[i] if isinstance(size, pd.Series) else size
            kw["fontsize"] = s
        if alpha_values is not None:
            a = alpha_values[i] if isinstance(alpha_values, np.ndarray) else alpha_values
            kw["alpha"] = a
        if angle is not None:
            a = angle.values[i] if isinstance(angle, pd.Series) else angle
            kw["rotation"] = float(a)
        if bbox is not None:
            b = bbox.values[i] if isinstance(bbox, pd.Series) else bbox
            kw["bbox"] = b

        if isinstance(coord, CoordPolar):
            angle_rad = float(x_vals[i])
            kw["ha"] = "left" if -np.pi / 2 <= angle_rad % (2 * np.pi) <= np.pi / 2 else "right"
            kw["va"] = "center"

        ax.text(x_vals[i], y_vals[i], str(labels[i]), **kw)


def render_errorbar(ax: Axes, layer_spec: LayerSpec, order: int, coord=None) -> None:
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    ymin = layer_spec.visual_mapping.get("ymin")
    ymax = layer_spec.visual_mapping.get("ymax")
    if x is None or y is None or ymin is None or ymax is None:
        raise ValueError("GeomErrorbar requires x, y, ymin, and ymax channels")

    x_vals = x.values if isinstance(x, pd.Series) else [x]
    y_vals = y.values if isinstance(y, pd.Series) else [y]
    ymin_vals = ymin.values if isinstance(ymin, pd.Series) else [ymin]
    ymax_vals = ymax.values if isinstance(ymax, pd.Series) else [ymax]

    yerr_lower = np.array(y_vals) - np.array(ymin_vals)
    yerr_upper = np.array(ymax_vals) - np.array(y_vals)

    kwargs: dict[str, Any] = {"zorder": order, "fmt": "none"}

    color = layer_spec.visual_mapping.get("color")
    if color is not None:
        resolved = resolve_color_series(color)
        kwargs["color"] = _resolve_constant(resolved) if isinstance(resolved, pd.Series) else resolved

    width = layer_spec.visual_mapping.get("width")
    width_val = _requires_constant(
        width, "width", layer_spec.geom, resolve_width_values
    )
    if width_val is not None:
        kwargs["capsize"] = width_val

    alpha = layer_spec.visual_mapping.get("alpha")
    alpha_val = _requires_constant(
        alpha, "alpha", layer_spec.geom, resolve_alpha_values
    )
    if alpha_val is not None:
        kwargs["alpha"] = alpha_val

    ax.errorbar(x_vals, y_vals, yerr=[yerr_lower, yerr_upper], **kwargs)


def _sort_and_filter_groups(
    x_series: pd.Series,
    sort_mode: str,
    smush: bool,
    y_series: pd.Series | None = None,
) -> list:
    """Sort unique x-group labels by sort_mode, optionally filtering empty groups.

    Parameters
    ----------
    x_series : pd.Series
        Categorical x-values used for grouping.
    sort_mode : str
        One of ``"none"``, ``"forward"``, ``"reverse"``, ``"value_forward"``,
        or ``"value_reverse"``.
    smush : bool
        If True, groups with no data are omitted.
    y_series : pd.Series or None
        Numeric y-values. Required for ``value_forward`` / ``value_reverse``.
    """
    if len(x_series) == 0:
        return []
    unique = list(x_series.unique())
    if sort_mode == "forward":
        return sorted(unique)
    elif sort_mode == "reverse":
        return sorted(unique, reverse=True)
    elif sort_mode in ("value_forward", "value_reverse"):
        if y_series is None:
            return unique
        meds = {g: float(y_series[x_series == g].median()) for g in unique}
        rev = sort_mode == "value_reverse"
        return sorted(unique, key=lambda g: meds.get(g, 0), reverse=rev)
    return unique  # none


def _build_color_map(color_series):
    """Build {label -> rgba} from the matplotlib prop cycle (first-appearance order)."""
    import matplotlib.pyplot as plt
    cycle = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    unique = list(color_series.astype(str).unique())
    return {s: cycle[i % len(cycle)] for i, s in enumerate(unique)}


def render_box(ax: Axes, layer_spec: LayerSpec, order: int, coord=None) -> None:
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    if x is None or y is None:
        raise ValueError("GeomBox requires both x and y channels")

    from geofig_engine.renderers.matplotlib.position import dodge_positions

    geom = layer_spec.geom  # GeomBox
    color = layer_spec.visual_mapping.get("color")
    alpha = layer_spec.visual_mapping.get("alpha")
    width = layer_spec.visual_mapping.get("width")
    style = layer_spec.visual_mapping.get("style")

    alpha_values = resolve_alpha_values(alpha) if alpha is not None else None
    width_values = resolve_width_values(width) if width is not None else None
    style_values = _style_channel(style)

    x_labels = x.astype(str) if not pd.api.types.is_string_dtype(x) else x

    if color is not None and isinstance(color, pd.Series):
        color_vals = color.astype(str)
        all_series = list(color_vals.unique())
        groups = _sort_and_filter_groups(x_labels, geom.sort_mode, geom.smush, y_series=y)
        n_series = len(all_series)
        positions: list[float] = []
        data_vals: list = []
        series_for_pos: list[str] = []
        masks: list = []

        for gi, group in enumerate(groups):
            center = gi + 1
            for si, sname in enumerate(all_series):
                mask = (x_labels == group) & (color_vals == sname)
                subset = y[mask].dropna()
                if geom.smush and len(subset) == 0:
                    continue
                if len(subset) < geom.min_box_n:
                    continue
                pos, _ = dodge_positions(center, si, n_series, geom.box_width)
                positions.append(pos)
                data_vals.append(subset.values)
                series_for_pos.append(sname)
                masks.append(mask)

        widths = [
            _first_in_mask(width_values, mask, geom.box_width) / n_series * 0.85
            for mask in masks
        ]
        bp = ax.boxplot(
            data_vals,
            positions=positions,
            widths=widths,
            patch_artist=True,
            showfliers=geom.showfliers,
            showmeans=geom.showmeans,
            zorder=order,
        )

        box_alphas = [_first_in_mask(alpha_values, mask, None) for mask in masks]
        _apply_box_colors(bp, series_for_pos, all_series, box_alphas)
        _style_box_lines(bp)
        _apply_box_linestyles(
            bp, [_first_in_mask(style_values, mask, None) for mask in masks]
        )

        tick_positions = [i + 1 for i in range(len(groups))]
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(groups)
    else:
        groups = _sort_and_filter_groups(x_labels, geom.sort_mode, geom.smush, y_series=y)
        data_vals = [y[x_labels == g].dropna().values for g in groups]
        data_vals = [d for d in data_vals if len(d) >= geom.min_box_n]
        if not data_vals:
            raise ValueError("No data groups with sufficient samples for GeomBox")
        groups = [g for g, d in zip(groups, data_vals) if len(d) >= geom.min_box_n]
        positions = list(range(1, len(groups) + 1))
        masks = [x_labels == g for g in groups]

        widths = [
            _first_in_mask(width_values, mask, geom.box_width) * 0.85
            for mask in masks
        ]
        bp = ax.boxplot(
            data_vals,
            positions=positions,
            widths=widths,
            patch_artist=True,
            showfliers=geom.showfliers,
            showmeans=geom.showmeans,
            zorder=order,
        )

        _style_box_lines(bp)
        _apply_box_alphas(
            bp["boxes"], [_first_in_mask(alpha_values, mask, None) for mask in masks]
        )
        _apply_box_linestyles(
            bp, [_first_in_mask(style_values, mask, None) for mask in masks]
        )

        ax.set_xticks(positions)
        ax.set_xticklabels(groups)

    # Show n-labels
    if geom.show_n:
        for pos, vals in zip(positions, data_vals):
            n = len(vals)
            vmax = float(np.nanmax(vals)) if len(vals) > 0 else 0
            ax.text(pos, vmax, f"n={n}", ha="center", va="bottom", fontsize=7, zorder=order + 1)


def _apply_box_linestyles(bp, styles):
    """Apply per-box linestyles to the box, median, whisker, and cap artists."""
    for index, style in enumerate(styles):
        if style is None:
            continue
        artists = [bp["boxes"][index], bp["medians"][index]]
        for offset in (2 * index, 2 * index + 1):
            artists.append(bp["whiskers"][offset])
            artists.append(bp["caps"][offset])
        for artist in artists:
            artist.set_linestyle(style)


def _apply_box_alphas(boxes, alphas):
    """Apply per-box alpha values to box patches."""
    for patch, alpha in zip(boxes, alphas):
        if alpha is not None:
            patch.set_alpha(float(alpha))


def _style_box_lines(bp):
    """Set outline elements of a boxplot to black."""
    for line_list in (bp["whiskers"], bp["caps"], bp["medians"]):
        for line in line_list:
            line.set_color("black")
            line.set_linewidth(0.8)
    if bp.get("fliers"):
        for flier in bp["fliers"]:
            flier.set_markeredgecolor("black")
            flier.set_markeredgewidth(0.5)
    if bp.get("means"):
        for mean in bp["means"]:
            mean.set_markeredgecolor("black")


def _apply_box_colors(bp, series_for_pos, all_series, alphas):
    """Apply categorical colors to boxplot patches and set black outlines."""
    import matplotlib.pyplot as plt
    cycle = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    color_map = {s: cycle[i % len(cycle)] for i, s in enumerate(all_series)}
    for patch, sname, alpha in zip(bp["boxes"], series_for_pos, alphas):
        patch.set_facecolor(color_map[sname])
        patch.set_edgecolor("black")
        patch.set_linewidth(0.5)
        if alpha is not None and not pd.isna(alpha):
            patch.set_alpha(float(alpha))


def _style_violin_lines(parts):
    """Set violin percentile/center lines to black."""
    for key in ("cbars", "cmins", "cmaxes", "cmedians"):
        coll = parts.get(key)
        if coll is not None:
            coll.set_color("black")
            coll.set_linewidth(0.5)


def _apply_violin_colors(bodies, series_for_pos, all_series, alphas):
    """Apply categorical colors to violin bodies with black outline and alpha=1 default."""
    import matplotlib.pyplot as plt
    cycle = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    color_map = {s: cycle[i % len(cycle)] for i, s in enumerate(all_series)}
    for body, sname, alpha in zip(bodies, series_for_pos, alphas):
        body.set_facecolor(color_map[sname])
        body.set_edgecolor("black")
        body.set_linewidth(0.5)
        if alpha is not None and not pd.isna(alpha):
            body.set_alpha(float(alpha))
        else:
            body.set_alpha(1.0)


def render_violin(ax: Axes, layer_spec: LayerSpec, order: int, coord=None) -> None:
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    if x is None or y is None:
        raise ValueError("GeomViolin requires both x and y channels")

    from geofig_engine.renderers.matplotlib.position import dodge_positions

    geom = layer_spec.geom  # GeomViolin
    color = layer_spec.visual_mapping.get("color")
    alpha = layer_spec.visual_mapping.get("alpha")
    alpha_values = resolve_alpha_values(alpha) if alpha is not None else None
    x_labels = x.astype(str) if not pd.api.types.is_string_dtype(x) else x

    if color is not None and isinstance(color, pd.Series):
        color_vals = color.astype(str)
        all_series = list(color_vals.unique())
        groups = _sort_and_filter_groups(x_labels, geom.sort_mode, geom.smush, y_series=y)
        n_series = len(all_series)
        total_width = 0.8
        positions: list[float] = []
        data_vals: list = []
        series_for_pos: list[str] = []
        masks: list = []

        for gi, group in enumerate(groups):
            center = gi + 1
            for si, sname in enumerate(all_series):
                mask = (x_labels == group) & (color_vals == sname)
                subset = y[mask].dropna()
                if geom.smush and len(subset) == 0:
                    continue
                if len(subset) == 0:
                    continue
                pos, _ = dodge_positions(center, si, n_series, total_width)
                positions.append(pos)
                data_vals.append(subset.values)
                series_for_pos.append(sname)
                masks.append(mask)

        parts = ax.violinplot(
            data_vals,
            positions=positions,
            showmedians=geom.show_medians,
            widths=total_width / n_series,
        )
        _apply_violin_colors(
            parts.get("bodies", []),
            series_for_pos,
            all_series,
            [_first_in_mask(alpha_values, mask, None) for mask in masks],
        )
        _style_violin_lines(parts)
        tick_positions = [i + 1 for i in range(len(groups))]
        ax.set_xticks(tick_positions)
        ax.set_xticklabels(groups)
    else:
        groups = _sort_and_filter_groups(x_labels, geom.sort_mode, geom.smush, y_series=y)
        data_vals = [y[x_labels == g].dropna().values for g in groups]
        data_vals = [d for d in data_vals if len(d) > 0]
        groups = [g for g, d in zip(groups, data_vals) if len(d) > 0]
        positions = list(range(1, len(groups) + 1))
        masks = [x_labels == g for g in groups]

        parts = ax.violinplot(data_vals, positions=positions, showmedians=geom.show_medians)
        _style_violin_lines(parts)

        ax.set_xticks(positions)
        ax.set_xticklabels(groups)

    if color is not None and isinstance(color, pd.Series):
        pass
    else:
        alphas = [_first_in_mask(alpha_values, mask, None) for mask in masks]
        for body, alpha in zip(parts.get("bodies", []), alphas):
            body.set_edgecolor("black")
            body.set_linewidth(0.5)
            if alpha is not None and not pd.isna(alpha):
                body.set_alpha(float(alpha))
            else:
                body.set_alpha(1.0)


def render_abline(ax: Axes, layer_spec: LayerSpec, order: int, coord=None) -> None:
    geom = layer_spec.geom
    kwargs: dict[str, Any] = {"zorder": order}

    color = layer_spec.visual_mapping.get("color")
    if color is not None:
        resolved = resolve_color_series(color)
        kwargs["color"] = _resolve_constant(resolved) if isinstance(resolved, pd.Series) else resolved
    style = layer_spec.visual_mapping.get("style")
    style_val = _constant_style(style, geom)
    if style_val is not None:
        kwargs["linestyle"] = style_val
    width = layer_spec.visual_mapping.get("width")
    width_val = _requires_constant(width, "width", geom, resolve_width_values)
    if width_val is not None:
        kwargs["linewidth"] = width_val
    alpha = layer_spec.visual_mapping.get("alpha")
    alpha_val = _requires_constant(alpha, "alpha", geom, resolve_alpha_values)
    if alpha_val is not None:
        kwargs["alpha"] = alpha_val

    if geom.slope is not None:
        ax.axline(xy1=(0, geom.intercept), slope=geom.slope, **kwargs)
    else:
        ax.axline(xy1=(geom.x1, geom.y1), xy2=(geom.x2, geom.y2), **kwargs)


def render_hspan(ax: Axes, layer_spec: LayerSpec, order: int, coord=None) -> None:
    ymin = layer_spec.visual_mapping.get("ymin")
    ymax = layer_spec.visual_mapping.get("ymax")
    if ymin is None or ymax is None:
        raise ValueError("GeomHSpan requires ymin and ymax channels")

    ymin_val = _resolve_constant(ymin) if isinstance(ymin, pd.Series) else ymin
    ymax_val = _resolve_constant(ymax) if isinstance(ymax, pd.Series) else ymax

    kwargs: dict[str, Any] = {"zorder": order}
    color = layer_spec.visual_mapping.get("color")
    if color is not None:
        resolved = resolve_color_series(color)
        kwargs["color"] = _resolve_constant(resolved) if isinstance(resolved, pd.Series) else resolved
    alpha = layer_spec.visual_mapping.get("alpha")
    alpha_val = _requires_constant(
        alpha, "alpha", layer_spec.geom, resolve_alpha_values
    )
    if alpha_val is not None:
        kwargs["alpha"] = alpha_val

    ax.axhspan(ymin_val, ymax_val, **kwargs)


def render_vspan(ax: Axes, layer_spec: LayerSpec, order: int, coord=None) -> None:
    xmin = layer_spec.visual_mapping.get("xmin")
    xmax = layer_spec.visual_mapping.get("xmax")
    if xmin is None or xmax is None:
        raise ValueError("GeomVSpan requires xmin and xmax channels")

    xmin_val = _resolve_constant(xmin) if isinstance(xmin, pd.Series) else xmin
    xmax_val = _resolve_constant(xmax) if isinstance(xmax, pd.Series) else xmax

    kwargs: dict[str, Any] = {"zorder": order}
    color = layer_spec.visual_mapping.get("color")
    if color is not None:
        resolved = resolve_color_series(color)
        kwargs["color"] = _resolve_constant(resolved) if isinstance(resolved, pd.Series) else resolved
    alpha = layer_spec.visual_mapping.get("alpha")
    alpha_val = _requires_constant(
        alpha, "alpha", layer_spec.geom, resolve_alpha_values
    )
    if alpha_val is not None:
        kwargs["alpha"] = alpha_val

    ax.axvspan(xmin_val, xmax_val, **kwargs)


def render_rect(ax: Axes, layer_spec: LayerSpec, order: int, coord=None) -> None:
    xmin = layer_spec.visual_mapping.get("xmin")
    xmax = layer_spec.visual_mapping.get("xmax")
    ymin = layer_spec.visual_mapping.get("ymin")
    ymax = layer_spec.visual_mapping.get("ymax")
    if xmin is None or xmax is None or ymin is None or ymax is None:
        raise ValueError("GeomRect requires xmin, xmax, ymin, and ymax channels")

    xmin_val = _resolve_constant(xmin) if isinstance(xmin, pd.Series) else xmin
    xmax_val = _resolve_constant(xmax) if isinstance(xmax, pd.Series) else xmax
    ymin_val = _resolve_constant(ymin) if isinstance(ymin, pd.Series) else ymin
    ymax_val = _resolve_constant(ymax) if isinstance(ymax, pd.Series) else ymax

    from matplotlib.patches import Rectangle

    kwargs: dict[str, Any] = {"zorder": order}
    color = layer_spec.visual_mapping.get("color")
    if color is not None:
        resolved = resolve_color_series(color)
        kwargs["facecolor"] = _resolve_constant(resolved) if isinstance(resolved, pd.Series) else resolved
    alpha = layer_spec.visual_mapping.get("alpha")
    alpha_val = _requires_constant(
        alpha, "alpha", layer_spec.geom, resolve_alpha_values
    )
    if alpha_val is not None:
        kwargs["alpha"] = alpha_val

    rect = Rectangle(
        (xmin_val, ymin_val),
        xmax_val - xmin_val,
        ymax_val - ymin_val,
        **kwargs,
    )
    ax.add_patch(rect)


def render_step_line(ax: Axes, layer_spec: LayerSpec, order: int, coord=None) -> None:
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    if x is None or y is None:
        raise ValueError("GeomStepLine requires both x and y channels")

    geom = layer_spec.geom  # GeomStepLine
    color = layer_spec.visual_mapping.get("color")
    style = layer_spec.visual_mapping.get("style")
    width = layer_spec.visual_mapping.get("width")
    alpha = layer_spec.visual_mapping.get("alpha")

    style_val = _style_channel(style)
    width_val = _channel_value(width, resolve_width_values) if width is not None else None
    alpha_val = _channel_value(alpha, resolve_alpha_values) if alpha is not None else None
    resolved = resolve_color_series(color) if color is not None else None

    if any(
        isinstance(value, np.ndarray)
        for value in (alpha_val, width_val, style_val)
    ):
        _draw_varying_lines(
            ax,
            x,
            y,
            resolved,
            alpha=alpha_val,
            width=width_val,
            style=style_val,
            zorder=order,
            step=geom.where,
        )
        return

    kwargs: dict[str, Any] = {"zorder": order, "drawstyle": f"steps-{geom.where}", "color": "black"}

    if resolved is not None:
        if isinstance(resolved, pd.Series) and resolved.nunique() > 1:
            _draw_lines_grouped(ax, x, y, resolved, kwargs)
            return
        kwargs["color"] = _resolve_constant(resolved) if isinstance(resolved, pd.Series) else resolved

    if style_val is not None:
        kwargs["linestyle"] = style_val
    if width_val is not None:
        kwargs["linewidth"] = width_val
    if alpha_val is not None:
        kwargs["alpha"] = alpha_val

    x_vals = x.values if isinstance(x, pd.Series) else x
    y_vals = y.values if isinstance(y, pd.Series) else y
    ax.plot(x_vals, y_vals, **kwargs)


# ---------------------------------------------------------------------------
# Geo handlers (Phase 15, wp8): geometry/image geoms for CoordGeo figures.
# ---------------------------------------------------------------------------


def render_site_point(ax: Axes, layer_spec: LayerSpec, order: int, coord=None) -> None:
    if isinstance(coord, CoordPolar):
        return NotImplemented
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    if x is None or y is None:
        raise ValueError("GeomSitePoint requires both x and y channels")

    geom = layer_spec.geom  # GeomSitePoint
    color = layer_spec.visual_mapping.get("color")
    shape = layer_spec.visual_mapping.get("shape")
    size = layer_spec.visual_mapping.get("size")
    alpha = layer_spec.visual_mapping.get("alpha")
    label = layer_spec.visual_mapping.get("label")

    x_vals = x.values if isinstance(x, pd.Series) else np.asarray(x)
    y_vals = y.values if isinstance(y, pd.Series) else np.asarray(y)
    if len(x_vals) == 0:
        return

    base_kwargs: dict[str, Any] = {
        "zorder": order,
        "s": 50,
        "edgecolors": "black",
        "linewidths": 0.5,
    }
    # Legend group label: an explicit constant label channel wins, else the
    # geom's group name (grouped site-map legends build on it later).
    if label is not None:
        lab = _resolve_constant(label) if isinstance(label, pd.Series) else label
        if isinstance(lab, str):
            base_kwargs["label"] = lab
    else:
        base_kwargs["label"] = geom.group

    resolved_color = resolve_color_series(color) if color is not None else None
    if isinstance(resolved_color, pd.Series) and resolved_color.isna().any():
        # NaN categorical values (e.g. boundary rows sharing the points frame
        # when a color override hits a group-less column) are ungrouped; give
        # them the neutral plot color so the scatter color array stays
        # resolvable instead of raising "Invalid RGBA argument: nan".
        resolved_color = resolved_color.fillna(_NEUTRAL_COLOR)
    resolved_marker = resolve_marker_series(shape) if shape is not None else None
    resolved_size = None
    if size is not None:
        resolved_size = resolve_size_values(size)
        if isinstance(resolved_size, pd.Series):
            resolved_size = resolved_size.to_numpy()
    alpha_values = resolve_alpha_values(alpha) if alpha is not None else None
    if isinstance(alpha_values, pd.Series):
        alpha_values = alpha_values.to_numpy()

    if resolved_marker is not None and isinstance(resolved_marker, pd.Series) and resolved_marker.nunique() > 1:
        for mkr in resolved_marker.unique():
            mask = resolved_marker == mkr
            kwargs = dict(base_kwargs)
            kwargs["marker"] = mkr
            if resolved_color is not None:
                c_vals = resolved_color[mask] if isinstance(resolved_color, pd.Series) else resolved_color
                kwargs["c"] = c_vals.values if isinstance(c_vals, pd.Series) else c_vals
            if resolved_size is not None:
                s_vals = resolved_size[mask] if isinstance(resolved_size, (pd.Series, np.ndarray)) else resolved_size
                kwargs["s"] = s_vals.values if isinstance(s_vals, pd.Series) else s_vals
            if alpha_values is not None:
                kwargs["alpha"] = (
                    alpha_values[np.asarray(mask, dtype=bool)]
                    if isinstance(alpha_values, np.ndarray)
                    else alpha_values
                )
            ax.scatter(x_vals[mask.values], y_vals[mask.values], **kwargs)
    else:
        kwargs = dict(base_kwargs)
        if resolved_color is not None:
            kwargs["c"] = resolved_color.values if isinstance(resolved_color, pd.Series) else resolved_color
        if resolved_size is not None:
            kwargs["s"] = resolved_size
        if resolved_marker is not None:
            m = resolved_marker.iloc[0] if isinstance(resolved_marker, pd.Series) else resolved_marker
            kwargs["marker"] = m
        if alpha_values is not None:
            kwargs["alpha"] = alpha_values
        ax.scatter(x_vals, y_vals, **kwargs)


def render_boundary(ax: Axes, layer_spec: LayerSpec, order: int, coord=None) -> None:
    if isinstance(coord, CoordPolar):
        return NotImplemented
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    if x is None or y is None:
        raise ValueError("GeomBoundary requires both x and y channels")

    geom = layer_spec.geom  # GeomBoundary
    # Audit (24_2): this is the only other x/y dtype=float coercion in the
    # handlers. GeomBoundary carries lon/lat or pixel contour coordinates by
    # contract, never datetimes, so numeric coercion is intentional.
    x_vals = np.asarray(x.values if isinstance(x, pd.Series) else x, dtype=float)
    y_vals = np.asarray(y.values if isinstance(y, pd.Series) else y, dtype=float)
    if len(x_vals) < 3 or len(y_vals) < 3:
        return

    kwargs: dict[str, Any] = {"zorder": order}
    color = layer_spec.visual_mapping.get("color")
    if color is not None:
        resolved = resolve_color_series(color)
        kwargs["color"] = _resolve_constant(resolved) if isinstance(resolved, pd.Series) else resolved
    else:
        kwargs["color"] = (
            to_rgba(geom.edgecolor, geom.edgealpha)
            if geom.edgealpha is not None
            else geom.edgecolor
        )
    kwargs["linestyle"] = geom.edgestyle
    kwargs["linewidth"] = geom.edgewidth
    alpha = layer_spec.visual_mapping.get("alpha")
    alpha_val = _requires_constant(alpha, "alpha", geom, resolve_alpha_values)
    if alpha_val is not None:
        kwargs["alpha"] = alpha_val

    # NaN-separated multipart paths stay open (matplotlib breaks at NaN);
    # otherwise close the ring for a continuous outline.
    has_nan = bool(np.isnan(x_vals).any() or np.isnan(y_vals).any())
    if not has_nan:
        x_vals = np.append(x_vals, x_vals[0])
        y_vals = np.append(y_vals, y_vals[0])
    ax.plot(x_vals, y_vals, **kwargs)


def render_geo_label(ax: Axes, layer_spec: LayerSpec, order: int, coord=None) -> None:
    if isinstance(coord, CoordPolar):
        return NotImplemented
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    label = layer_spec.visual_mapping.get("label")
    if x is None or y is None or label is None:
        raise ValueError("GeomLabel requires x, y, and label channels")

    geom = layer_spec.geom  # GeomLabel
    color = layer_spec.visual_mapping.get("color")
    alpha = layer_spec.visual_mapping.get("alpha")

    x_vals = x.values if isinstance(x, pd.Series) else [x]
    y_vals = y.values if isinstance(y, pd.Series) else [y]
    labels = label.values if isinstance(label, pd.Series) else [label]

    for i in range(len(x_vals)):
        kw: dict[str, Any] = {
            "zorder": order,
            "fontsize": geom.size,
            "rotation": geom.rotation,
            "ha": "center",
            "va": "center",
        }
        if color is not None:
            c = color.values[i] if isinstance(color, pd.Series) else color
            kw["color"] = c
        if alpha is not None:
            a = alpha.values[i] if isinstance(alpha, pd.Series) else alpha
            kw["alpha"] = float(a)
        ax.text(x_vals[i], y_vals[i], str(labels[i]), **kw)


def render_image_inset(ax: Axes, layer_spec: LayerSpec, order: int, coord=None) -> None:
    if isinstance(coord, CoordPolar):
        return NotImplemented
    x = layer_spec.visual_mapping.get("x")
    y = layer_spec.visual_mapping.get("y")
    image = layer_spec.visual_mapping.get("image")
    if x is None or y is None or image is None:
        raise ValueError("GeomImageInset requires x, y, and image channels")

    geom = layer_spec.geom  # GeomImageInset
    from matplotlib.offsetbox import AnnotationBbox, OffsetImage

    x_vals = x.values if isinstance(x, pd.Series) else [x]
    y_vals = y.values if isinstance(y, pd.Series) else [y]
    if isinstance(image, pd.Series):
        images = list(image.values)
    elif isinstance(image, np.ndarray) and image.ndim in (2, 3):
        images = [image] * len(x_vals)
    elif isinstance(image, (list, tuple)):
        images = list(image)
        if len(images) == 1 and len(x_vals) > 1:
            images = images * len(x_vals)
    else:
        images = [image] * len(x_vals)
    if len(images) < len(x_vals):
        raise ValueError(
            "image channel must provide one 2-D/3-D array per anchor point "
            f"(got {len(images)} for {len(x_vals)} anchors)"
        )

    for i in range(len(x_vals)):
        img = np.asarray(images[i])
        if img.ndim not in (2, 3):
            raise ValueError(
                f"image channel entries must be 2-D/3-D arrays, got {img.ndim}-D"
            )
        offset_kwargs: dict[str, Any] = {"zoom": geom.zoom}
        if img.ndim == 2:
            offset_kwargs["cmap"] = "gray"
        box = AnnotationBbox(
            OffsetImage(img, **offset_kwargs),
            (x_vals[i], y_vals[i]),
            frameon=False,
            zorder=order,
        )
        ax.add_artist(box)



