"""Shared helpers for the Bokeh renderer (Phase 26.2).

Unit conversion, marker/linestyle translation between the matplotlib channel
spellings and Bokeh glyph names, a Bokeh colour predicate/sampler for the shared
colour resolver, source-field sanitising, and hover-tool construction.
"""

from __future__ import annotations

import colorsys
import re
from typing import Any, Iterable

import numpy as np
import pandas as pd
from bokeh.colors import named as _named
from bokeh.core.enums import MarkerType
from bokeh.models import HoverTool


#: Points-to-screen-pixels factor (96 dpi / 72 points per inch).
PT_TO_PX: float = 96.0 / 72.0

#: Marker translation: matplotlib channel glyph -> Bokeh ``MarkerType`` name.
#: Bokeh 3.4 has no left/right triangle, pentagon, or octagon marker, so those
#: degrade to the nearest triangle-family / polygon marker.
BOKEH_MARKERS: dict[str, str] = {
    "o": "circle",
    "s": "square",
    "D": "diamond",
    "^": "triangle",
    "v": "inverted_triangle",
    "<": "triangle_pin",
    ">": "triangle_dot",
    "P": "plus",
    "*": "asterisk",
    "X": "x",
    "p": "hex",
    "h": "hex_dot",
    "H": "square_pin",
    "d": "diamond_dot",
    "8": "circle_dot",
}

#: Linestyle translation: matplotlib spelling -> Bokeh line-dash name.
BOKEH_LINESTYLES: dict[str, str] = {
    "-": "solid",
    "--": "dashed",
    "-.": "dashdot",
    ":": "dotted",
    "solid": "solid",
    "dashed": "dashed",
    "dashdot": "dashdot",
    "dotted": "dotted",
    "none": "solid",
    "None": "solid",
    " ": "solid",
    "": "solid",
}

#: Channels that can produce hover tooltips, in display order.
HOVER_CHANNELS: tuple[str, ...] = (
    "color", "marker", "size", "alpha", "width", "style", "label",
)

_HEX_COLOR = re.compile(r"^#(?:[0-9a-fA-F]{3,4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")

_CSS_COLORS: frozenset[str] = frozenset(
    name
    for name in dir(_named)
    if not name.startswith("_") and isinstance(getattr(_named, name), _named.NamedColor)
)

_BOKEH_MARKER_NAMES: frozenset[str] = frozenset(MarkerType)


def to_screen_width(points: Any) -> Any:
    """Convert a point width (matplotlib) to a screen-unit width (Bokeh)."""
    values = np.asarray(points, dtype=float) * PT_TO_PX
    return float(values) if values.ndim == 0 else values


def to_screen_size(area_points: Any) -> Any:
    """Convert a marker area in points² to a Bokeh screen diameter in pixels.

    matplotlib ``scatter`` ``s`` is an area; Bokeh ``size`` is a diameter:
    ``size_px = 2 * sqrt(area / pi) * PT_TO_PX``.
    """
    values = 2.0 * np.sqrt(np.asarray(area_points, dtype=float) / np.pi) * PT_TO_PX
    return float(values) if values.ndim == 0 else values


def bokeh_is_color_like(value: Any) -> bool:
    """Return whether ``value`` is a colour Bokeh accepts (hex or CSS name)."""
    if not isinstance(value, str):
        return False
    return bool(_HEX_COLOR.match(value)) or value.lower() in _CSS_COLORS


def bokeh_extended_sampler(n: int) -> list[str]:
    """Return ``n`` evenly spaced HSV colours as ``#rrggbb`` hex strings."""
    colors: list[str] = []
    for index in range(n):
        red, green, blue = colorsys.hsv_to_rgb(index / n, 0.65, 0.9)
        colors.append(
            "#{:02x}{:02x}{:02x}".format(
                round(red * 255), round(green * 255), round(blue * 255)
            )
        )
    return colors


def bokeh_marker(value: Any) -> str:
    """Translate a matplotlib marker glyph (or Bokeh name) into a Bokeh name."""
    name = str(value)
    if name in BOKEH_MARKERS:
        return BOKEH_MARKERS[name]
    if name in _BOKEH_MARKER_NAMES:
        return name
    return BOKEH_MARKERS["o"]


def bokeh_linestyle(value: Any) -> str:
    """Translate a resolved matplotlib linestyle into a Bokeh line-dash name."""
    return BOKEH_LINESTYLES.get(str(value), "solid")


def sanitize_field(name: Any) -> str:
    """Sanitise a column label into a Bokeh source field name."""
    return re.sub(r"[^0-9A-Za-z_]", "_", str(name))


def channel_field(value: Any, channel: str) -> tuple[str, str]:
    """Return ``(sanitised_field, display_label)`` for a bound channel value."""
    label = getattr(value, "name", None)
    if not isinstance(label, str) or not label:
        label = channel
    return sanitize_field(label), label


def hover_tooltips(spec: Any, channels: Iterable[str] | None = None) -> list[tuple[str, str]]:
    """Build ``HoverTool`` tooltips for the bound channels present on a spec."""
    wanted = None if channels is None else set(channels)
    tooltips: list[tuple[str, str]] = []
    seen: set[str] = set()
    for layer in spec.layers:
        for channel in HOVER_CHANNELS:
            if wanted is not None and channel not in wanted:
                continue
            value = layer.visual_mapping.get(channel)
            if not isinstance(value, pd.Series):
                continue
            field, label = channel_field(value, channel)
            if field in seen:
                continue
            seen.add(field)
            tooltips.append((label, f"@{field}"))
    return tooltips


def hover_tool(spec: Any, settings: dict[str, Any] | None = None) -> HoverTool | None:
    """Build the figure's default ``HoverTool`` (``None`` when disabled/empty).

    ``settings["bokeh"]["hover"]`` is ``True`` (default) for every bound
    channel, ``False`` to disable, or a list of channel names to keep.
    """
    options = (settings or {}).get("bokeh") or {}
    hover = options.get("hover", True)
    if hover is False:
        return None
    channels = None
    if isinstance(hover, (list, tuple, set)):
        channels = hover
    tooltips = hover_tooltips(spec, channels)
    if not tooltips:
        return None
    return HoverTool(tooltips=tooltips)


__all__ = [
    "PT_TO_PX",
    "BOKEH_MARKERS",
    "BOKEH_LINESTYLES",
    "HOVER_CHANNELS",
    "to_screen_size",
    "to_screen_width",
    "bokeh_is_color_like",
    "bokeh_extended_sampler",
    "bokeh_marker",
    "bokeh_linestyle",
    "sanitize_field",
    "channel_field",
    "hover_tooltips",
    "hover_tool",
]
