"""Native Bokeh legends for split categorical layers (Phase 26.3).

Categorical ``color`` / ``marker`` / ``style`` channels already split a layer
into one glyph renderer per value, so each split renderer becomes one legend
item. One :class:`bokeh.models.Legend` per source column groups the items in
first-occurrence order. The legend selection and default channels come from
:mod:`geofig_engine.core.legend`; this module only maps them onto Bokeh models.
"""

from __future__ import annotations

from typing import Any, Iterable

from bokeh.models import Legend

from geofig_engine.core.legend import resolve_legend_channels
from geofig_engine.renderers.bokeh.handlers import GeomResult

#: Accepted ``settings["bokeh"]["legend_click"]`` values.
LEGEND_CLICK_POLICIES: tuple[str, ...] = ("mute", "hide", "none")


def legend_click_policy(settings: dict[str, Any] | None) -> str:
    """Resolve ``Legend.click_policy`` from the Bokeh settings block."""
    options = (settings or {}).get("bokeh") or {}
    policy = options.get("legend_click", "mute")
    if policy not in LEGEND_CLICK_POLICIES:
        raise ValueError(
            "Unsupported bokeh legend_click "
            f"{policy!r}; accepted values are {LEGEND_CLICK_POLICIES}."
        )
    return policy


def build_legends(
    results: Iterable[GeomResult],
    settings: dict[str, Any] | None = None,
) -> list[Legend]:
    """Build one native legend per selected categorical column.

    ``settings["legend"]`` selects the contributing channels (default: every
    categorical channel, ``False`` for none). Columns keep first-occurrence
    order across layers; duplicate labels keep their first renderer.
    """
    selection = tuple(resolve_legend_channels((settings or {}).get("legend")))
    if not selection:
        return []
    policy = legend_click_policy(settings)

    grouped: dict[str, dict[str, Any]] = {}
    for result in results:
        for column, renderers in result.groups.items():
            if result.channels.get(column) not in selection:
                continue
            bucket = grouped.setdefault(column, {})
            for label, renderer in renderers.items():
                bucket.setdefault(label, renderer)

    legends: list[Legend] = []
    for column, items in grouped.items():
        if not items:
            continue
        legends.append(
            Legend(
                items=[(label, [renderer]) for label, renderer in items.items()],
                title=column,
                click_policy=policy,
            )
        )
    return legends


__all__ = [
    "LEGEND_CLICK_POLICIES",
    "build_legends",
    "legend_click_policy",
]
