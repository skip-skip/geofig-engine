"""Shared legend model and spec extraction (renderer-free).

The renderer accumulator and the dashboard serializer must emit the same
groups, labels, and glyphs, so the data model and the extraction walk live
here. Consumers inject their own colour resolver: the matplotlib renderer maps
categorical colours through its palette rules, the serializer uses CSS /
``DEFAULT_PALETTE`` rules. No renderer is imported.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Iterator, Sequence

import pandas as pd

from geofig_engine.core.channels import (
    resolve_alpha_values,
    resolve_marker_values,
    resolve_style_values,
)
from geofig_engine.core.spec import FigureSpec


#: Channels that can produce a legend group. ``alpha`` decorates entries and
#: ``width`` is rendering-only, so neither ever forms a group.
LEGEND_CHANNELS: tuple[str, ...] = ("color", "marker", "style")

_CHANNEL_HINT = (
    "legend groups can only come from 'color', 'marker', or 'style'; "
    "continuous channels ('alpha', 'width', 'size') and positional channels "
    "('x', 'y') never form groups"
)


@dataclass(frozen=True)
class LegendEntry:
    label: str
    marker: str = "o"
    color: str = "#888888"
    linestyle: str = "-"
    alpha: float = 1.0
    subgroup: str | None = None


@dataclass(frozen=True)
class LegendGroup:
    column: str
    entries: list[LegendEntry] = field(default_factory=list)

    def set_order(self, labels: list[str]) -> LegendGroup:
        order_map = {lbl: i for i, lbl in enumerate(labels)}
        sorted_entries = sorted(
            self.entries,
            key=lambda e: order_map.get(e.label, len(order_map)),
        )
        return LegendGroup(column=self.column, entries=sorted_entries)

    def filter_entries(self, keep_labels: set[str] | None = None, drop_labels: set[str] | None = None) -> LegendGroup:
        entries = self.entries
        if keep_labels is not None:
            entries = [e for e in entries if e.label in keep_labels]
        if drop_labels is not None:
            entries = [e for e in entries if e.label not in drop_labels]
        return LegendGroup(column=self.column, entries=entries)


def resolve_legend_channels(config: Any) -> tuple[str, ...]:
    """Resolve a legend-selection declaration into ordered channels.

    Accepted forms: ``None`` / ``True`` (every groupable channel), ``False``
    (none), a single channel name, or a sequence of channel names (order is
    preserved; duplicates are dropped, first occurrence wins). Anything else
    raises ``ValueError`` naming the accepted forms.
    """
    if config is None or config is True:
        return LEGEND_CHANNELS
    if config is False:
        return ()
    if isinstance(config, str):
        return _validate_channels((config,))
    if isinstance(config, (list, tuple)):
        return _validate_channels(config)
    raise ValueError(
        "legend selection must be True, False, a channel name, or a sequence "
        f"of channel names; got {type(config).__name__!r}. {_CHANNEL_HINT}"
    )


def _validate_channels(names: Iterable[Any]) -> tuple[str, ...]:
    resolved: list[str] = []
    for name in names:
        if not isinstance(name, str) or name not in LEGEND_CHANNELS:
            raise ValueError(
                f"unsupported legend channel {name!r}; accepted channels are "
                f"{LEGEND_CHANNELS}. {_CHANNEL_HINT}"
            )
        if name not in resolved:
            resolved.append(name)
    return tuple(resolved)


def iter_specs_with_children(specs: Iterable[FigureSpec]) -> Iterator[FigureSpec]:
    """Yield each spec followed by its depth-1 children."""
    for spec in specs:
        yield spec
        yield from spec.children


def merge_legend_groups(
    groups: dict[str, LegendGroup],
    incoming: Iterable[LegendGroup],
) -> None:
    """Merge ``incoming`` groups into ``groups`` by column, appending labels.

    Entries already present (same group column and label) are kept; new labels
    are appended in encounter order. Keys are the source column, so one column
    bound to several channels stays one combined group.
    """
    for group in incoming:
        existing = groups.get(group.column)
        if existing is None:
            groups[group.column] = LegendGroup(
                column=group.column, entries=list(group.entries)
            )
            continue
        known = {entry.label for entry in existing.entries}
        additions = [entry for entry in group.entries if entry.label not in known]
        if additions:
            groups[group.column] = LegendGroup(
                column=group.column,
                entries=list(existing.entries) + additions,
            )


def _geom_channels(geom: Any) -> frozenset[str]:
    required = getattr(geom, "required_channels", ()) or ()
    optional = getattr(geom, "optional_channels", ()) or ()
    return frozenset(required) | frozenset(optional)


def extract_legend_groups(
    spec: FigureSpec,
    *,
    channels: bool | str | Sequence[str] | None = None,
    resolve_color: Callable[[Any], Any],
) -> list[LegendGroup]:
    """Build legend groups from one spec's layers.

    ``channels`` is an optional explicit selection; ``None`` reads the spec's
    ``settings["legend"]`` declaration (default: every groupable channel).
    ``resolve_color`` is the consumer's colour resolver.
    """
    selection = (
        resolve_legend_channels(spec.settings.get("legend"))
        if channels is None
        else resolve_legend_channels(channels)
    )
    if not selection:
        return []

    groups: dict[str, LegendGroup] = {}

    for layer in getattr(spec, "layers", ()) or ():
        geom_channels = _geom_channels(layer.geom)
        column_channels: dict[str, dict[str, Any]] = {}
        for channel in selection:
            if channel not in geom_channels:
                continue
            value = layer.visual_mapping.get(channel)
            if isinstance(value, pd.Series) and value.name:
                column_channels.setdefault(value.name, {})[channel] = value

        if not column_channels:
            continue

        alpha_channel = layer.visual_mapping.get("alpha")
        resolved_alpha = (
            resolve_alpha_values(alpha_channel)
            if alpha_channel is not None
            else None
        )

        subgroup_series = layer.visual_mapping.get("subgroup")
        if not isinstance(subgroup_series, pd.Series):
            subgroup_series = None

        for column, channel_series in column_channels.items():
            raw_column = (
                spec.data[column]
                if column in spec.data.columns
                else next(iter(channel_series.values()))
            )

            resolved: dict[str, Any] = {}
            for name, series in channel_series.items():
                if name == "color":
                    resolved[name] = resolve_color(series)
                elif name == "marker":
                    resolved[name] = resolve_marker_values(series)
                else:
                    resolved[name] = resolve_style_values(series)

            entries: list[LegendEntry] = []
            seen: set[Any] = set()
            for index in range(len(raw_column)):
                raw_value = raw_column.iloc[index]
                if pd.isna(raw_value) or raw_value in seen:
                    continue
                seen.add(raw_value)

                marker: Any = "o"
                color: Any = "#888888"
                linestyle: Any = "-"
                for name, values in resolved.items():
                    value = (
                        values.iloc[index]
                        if isinstance(values, pd.Series)
                        else values
                    )
                    if name == "color":
                        color = value
                    elif name == "marker":
                        marker = value
                    else:
                        linestyle = value

                alpha = 1.0
                if resolved_alpha is not None:
                    alpha_value = (
                        resolved_alpha.iloc[index]
                        if isinstance(resolved_alpha, pd.Series)
                        else resolved_alpha
                    )
                    if pd.notna(alpha_value):
                        alpha = float(alpha_value)

                subgroup: str | None = None
                if subgroup_series is not None:
                    subgroup_value = subgroup_series.iloc[index]
                    subgroup = (
                        str(subgroup_value)
                        if pd.notna(subgroup_value)
                        else None
                    )

                entries.append(LegendEntry(
                    label=str(raw_value),
                    marker=marker,
                    color=color,
                    linestyle=linestyle,
                    alpha=alpha,
                    subgroup=subgroup,
                ))

            merge_legend_groups(
                groups,
                [LegendGroup(column=column, entries=entries)],
            )

    return list(groups.values())


__all__ = [
    "LEGEND_CHANNELS",
    "LegendEntry",
    "LegendGroup",
    "resolve_legend_channels",
    "iter_specs_with_children",
    "merge_legend_groups",
    "extract_legend_groups",
]
