from __future__ import annotations

import itertools
from typing import Any, Sequence

import pandas as pd
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
import matplotlib.pyplot as plt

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
from geofig_engine.io.markers import DEFAULT_MARKERS, DEFAULT_PALETTE, gen_markers, gen_markers_series
from geofig_engine.renderers.matplotlib.util import resolve_color_series


#: Backwards-compatible alias; the legend channels are declared in
#: :mod:`geofig_engine.core.legend`.
VISUAL_CHANNELS = LEGEND_CHANNELS


def build_dimension_legend(
    data: pd.DataFrame,
    color_col: str | None = None,
    marker_col: str | None = None,
    linetype_col: str | None = None,
    subgroup_col: str | None = None,
    palette: tuple[str, ...] = DEFAULT_PALETTE,
    markers: tuple[str, ...] = DEFAULT_MARKERS,
) -> list[LegendGroup]:
    groups: list[LegendGroup] = []

    for col, channel in [(color_col, "color"), (marker_col, "marker"), (linetype_col, "style")]:
        if col is None or col not in data.columns:
            continue
        unique = data[col].unique()
        entries: list[LegendEntry] = []
        marker_iter = itertools.cycle(markers)
        color_iter = itertools.cycle(palette)

        for val in unique:
            sub = None
            if subgroup_col and subgroup_col in data.columns:
                sub_vals = data.loc[data[col] == val, subgroup_col].unique()
                sub = str(sub_vals[0]) if len(sub_vals) == 1 else None

            kwargs: dict[str, Any] = {"label": str(val)}
            if channel == "color":
                kwargs["color"] = next(color_iter)
                kwargs["marker"] = next(marker_iter) if marker_col is None else "o"
            elif channel == "marker":
                kwargs["marker"] = next(marker_iter)
            elif channel == "style":
                kwargs["linestyle"] = "--" if len(entries) % 2 == 0 else ":"
            if sub:
                kwargs["subgroup"] = sub

            entries.append(LegendEntry(**kwargs))

        groups.append(LegendGroup(column=col, entries=entries))

    return groups


class LegendAccumulator:
    def __init__(self, channels: bool | str | Sequence[str] | None = None) -> None:
        self._groups: dict[str, LegendGroup] = {}
        self._channels = (
            None if channels is None else resolve_legend_channels(channels)
        )

    def add_from_spec(self, spec: FigureSpec) -> None:
        if self._channels is not None:
            selection = self._channels
            explicit = True
        else:
            config = spec.settings.get("legend")
            selection = resolve_legend_channels(config)
            explicit = config is not None
        for current in iter_specs_with_children([spec]):
            merge_legend_groups(
                self._groups,
                extract_legend_groups(
                    current,
                    channels=selection,
                    explicit=explicit,
                    resolve_color=resolve_color_series,
                ),
            )

    @property
    def groups(self) -> list[LegendGroup]:
        return list(self._groups.values())

    def clear(self) -> None:
        self._groups.clear()


def _make_handle(entry: LegendEntry) -> Line2D:
    linewidth = 2.0 if entry.width is None else float(entry.width)
    if entry.linestyle and entry.linestyle not in ("none", ""):
        return Line2D(
            [0], [0],
            color=entry.color,
            linestyle=entry.linestyle,
            marker=entry.marker or "",
            markersize=6,
            linewidth=linewidth,
            alpha=entry.alpha,
        )
    return Line2D(
        [0], [0],
        marker=entry.marker or "o",
        color=entry.color,
        linestyle="none",
        markersize=8,
        alpha=entry.alpha,
    )


def render_legend_figure(
    legend_data: LegendAccumulator,
    figsize: tuple[float, float] = (6, 4),
    fontsize: float = 9,
) -> plt.Figure:
    groups = list(legend_data.groups)
    if not groups:
        fig, ax = plt.subplots(figsize=(2, 1))
        ax.axis("off")
        plt.close(fig)
        return fig

    n_groups = len(groups)
    max_entries = max(len(g.entries) for g in groups)
    fig, axes = plt.subplots(1, n_groups, figsize=figsize)
    if n_groups == 1:
        axes = [axes]

    for ax, group in zip(axes, groups):
        ax.axis("off")
        handles: list[Line2D | Rectangle] = []
        labels: list[str] = []

        handles.append(Rectangle((0, 0), 0, 0, alpha=0))
        labels.append(group.column)

        current_subgroup: str | None = None
        for entry in group.entries:
            if entry.subgroup is not None and entry.subgroup != current_subgroup:
                current_subgroup = entry.subgroup
                handles.append(Rectangle((0, 0), 0, 0, alpha=0))
                labels.append(f"  {current_subgroup}")

            handles.append(_make_handle(entry))
            labels.append(entry.label)

        pad_n = max_entries - len([e for e in group.entries if e.subgroup is None])
        for _ in range(pad_n):
            handles.append(Rectangle((0, 0), 0, 0, alpha=0))
            labels.append("")

        legend = ax.legend(
            handles, labels,
            loc="center",
            frameon=False,
            handletextpad=1.5,
            labelspacing=1.2,
            fontsize=fontsize,
        )
        if legend.get_texts():
            legend.get_texts()[0].set_weight("bold")
            for t in legend.get_texts()[1:]:
                txt = t.get_text()
                if txt.startswith("  "):
                    t.set_weight("semibold")
                    t.set_fontsize(fontsize - 1)

    plt.subplots_adjust(wspace=0.4)
    plt.close(fig)
    return fig
