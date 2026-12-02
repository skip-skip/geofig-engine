"""Renderer-agnostic legend extraction for dashboard snapshots.

Delegates to :mod:`geofig_engine.core.legend`, the single extraction path shared
with the Matplotlib ``LegendAccumulator``. Only ``pandas`` and the existing
marker/palette constants are used - no renderer module is imported.
"""

from __future__ import annotations

import itertools
from typing import Any, Iterable, Sequence

import pandas as pd

from geofig_engine.core.legend import (
    LEGEND_CHANNELS,
    LegendEntry,
    LegendGroup,
    extract_legend_groups,
    iter_specs_with_children,
    merge_legend_groups,
    resolve_legend_channels,
)
from geofig_engine.core.spec import FigureSpec
from geofig_engine.io.markers import DEFAULT_PALETTE


VISUAL_CHANNELS = LEGEND_CHANNELS

# Common CSS color names used by pipeline templates. Hex/rgb forms are
# recognized separately; categorical labels are mapped to DEFAULT_PALETTE.
_COLOR_NAMES = frozenset({
    "aqua", "black", "blue", "brown", "cyan", "darkgray", "darkgrey",
    "gold", "gray", "green", "grey", "indigo", "lightblue", "lightgray",
    "lightgrey", "magenta", "navy", "orange", "pink", "purple", "red",
    "silver", "teal", "transparent", "white", "yellow",
})
_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")


def _is_color_like(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    text = value.strip().lower()
    if text in _COLOR_NAMES:
        return True
    if text.startswith("#"):
        body = text[1:]
        return len(body) in (3, 4, 6, 8) and all(c in _HEX_DIGITS for c in body)
    return text.startswith(("rgb(", "rgba(", "hsl(", "hsla("))


def _resolve_color_series(series: pd.Series) -> pd.Series:
    """Resolve categorical color values without importing matplotlib."""
    unique = list(series.dropna().unique())
    if not unique:
        return series
    if all(_is_color_like(value) for value in unique):
        return series
    palette = itertools.cycle(DEFAULT_PALETTE)
    return series.map({value: next(palette) for value in unique})


def extract_legend(
    specs: Iterable[FigureSpec],
    *,
    channels: bool | str | Sequence[str] | None = None,
) -> list[LegendGroup]:
    """Build legend groups from specs (and their children), matching the renderer.

    ``channels`` is an explicit selection overriding each spec's
    ``settings["legend"]``. When omitted, the top-level spec's selection
    governs its children (children only carry builder settings).
    """
    groups: dict[str, LegendGroup] = {}
    explicit = channels is not None
    for spec in specs:
        if explicit:
            selection = resolve_legend_channels(channels)
            spec_explicit = True
        else:
            config = spec.settings.get("legend")
            selection = resolve_legend_channels(config)
            spec_explicit = config is not None
        for current in iter_specs_with_children([spec]):
            merge_legend_groups(
                groups,
                extract_legend_groups(
                    current,
                    channels=selection,
                    explicit=spec_explicit,
                    resolve_color=_resolve_color_series,
                ),
            )
    return list(groups.values())


__all__ = [
    "LegendEntry",
    "LegendGroup",
    "VISUAL_CHANNELS",
    "extract_legend",
]
