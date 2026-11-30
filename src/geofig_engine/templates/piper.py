"""
Piper diagram template — declarative triaxis child plans (Phase 14.5; Phase 23 WP5).

A single parent :class:`~geofig_engine.core.spec.FigureSpec` (diamond, world
space) carries three linked child specs: two ternary triangles and the diamond.
The triangles are ordinary ``StatTriaxisFractions`` + ``CoordTriaxis`` layers;
the diamond consumes ``StatIonFractions``' derived percentage columns through a
``CoordCartesian`` child. Placement stays in ``LinkTransform``.

Inputs must arrive as meq/L — no unit conversion in FigEngine.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

from geofig_engine.core.coord import CoordCartesian, CoordTriaxis
from geofig_engine.core.geom import GeomPoint
from geofig_engine.core.layer import Layer
from geofig_engine.core.link import LinkTransform
from geofig_engine.core.stat import (
    StatIdentity,
    StatIonFractions,
    StatTriaxisFractions,
)
from geofig_engine.engine.recipe_plan import ChildPlan, DerivedStep
from geofig_engine.utils.typing import SourceType
from geofig_engine.engine.template_description import (
    data_requirement,
    mapping_field,
    template_metadata,
)

if TYPE_CHECKING:
    import pandas as pd

    from geofig_engine.core.spec import FigureSpec
    from geofig_engine.engine.api import TemplateRecipe

_SQRT3_2 = math.sqrt(3) / 2.0
_SQRT2 = math.sqrt(2)

# Charge-bearing display labels (matplotlib mathtext sub/superscripts).
# Keyed by channel (data column) name; the ternary vertex label order follows
# the channel order, and the diamond axis titles are derived from these below.
_PIPER_ION_LABELS: dict[str, str] = {
    "Ca": r"$Ca^{++}$",
    "Mg": r"$Mg^{++}$",
    "Na+K": r"$(Na+K)^{+}$",
    "HCO3": r"$HCO_3^{-} + CO_3^{--}$",
    "SO4": r"$SO_4^{--}$",
    "Cl": r"$Cl^{-}$",
}

#: Mapping channels that pass through to every child point layer.
_VISUAL_CHANNELS = ("color", "marker", "size", "alpha")


def _resolve_ion_label(channel: str, overrides: dict[str, str] | None) -> str:
    """Display label for a channel: explicit override, then known-ion, then name."""
    if overrides and channel in overrides:
        return overrides[channel]
    return _PIPER_ION_LABELS.get(channel, channel)


def _validate_axis_label_policy(axis_label_policy: str) -> str:
    if axis_label_policy not in ("upright", "parallel"):
        raise ValueError(
            f"axis_label_policy must be 'upright' or 'parallel', got "
            f"{axis_label_policy!r}"
        )
    return axis_label_policy


PIPER_DEFAULTS: dict[str, Any] = {
    "left_tri": ("Ca", "Mg", "Na+K"),
    "right_tri": ("HCO3", "SO4", "Cl"),
    "title": "Piper Diagram",
    "labels": None,
    "axis_label_policy": "parallel",
    "fontsize": None,
    "point_size": None,
}


def _visual_mapping(
    mapping: dict[str, Any],
    point_size: float | None,
) -> dict[str, Any]:
    """Bind the visual channels (and an optional constant point size)."""
    visuals = {
        channel: mapping[channel]
        for channel in _VISUAL_CHANNELS
        if channel in mapping
    }
    if point_size is not None and "size" not in visuals:
        visuals["size"] = point_size
    return visuals


def _triangle_child(
    *,
    name: str,
    columns: tuple[str, str, str],
    handedness: str,
    labels: tuple[str, str, str],
    transform: LinkTransform,
    settings: dict[str, Any],
    visuals: dict[str, Any],
) -> ChildPlan:
    """One ternary child fed by ``StatTriaxisFractions`` + ``CoordTriaxis``."""
    layer_mapping: dict[str, SourceType] = {"x": "x", "y": "y", "z": "z"}
    layer_mapping.update(visuals)
    return ChildPlan(
        name=name,
        layers=[
            Layer(
                geom=GeomPoint(),
                stat=StatTriaxisFractions(columns=columns, zero_total="nan"),
                mapping=layer_mapping,
                zorder=10,
            )
        ],
        coord=CoordTriaxis(
            channels=("x", "y", "z"),
            handedness=handedness,
            labels=labels,
        ),
        transform=transform,
        settings=settings,
    )


def _diamond_child(
    *,
    settings: dict[str, Any],
    transform: LinkTransform,
    visuals: dict[str, Any],
) -> ChildPlan:
    """The diamond child consuming ``StatIonFractions``' percentage columns."""
    layer_mapping: dict[str, SourceType] = {
        "x": "dia_anion_pct",
        "y": "dia_cation_pct",
    }
    layer_mapping.update(visuals)
    return ChildPlan(
        name="diamond",
        layers=[
            Layer(
                geom=GeomPoint(),
                stat=StatIdentity(),
                mapping=layer_mapping,
                zorder=10,
            )
        ],
        coord=CoordCartesian(),
        transform=transform,
        settings=settings,
    )


@template_metadata(
    name="piper",
    summary="Linked-axes Piper diagram for cation and anion concentrations.",
    recipe="template",
    data_requirements=[
        data_requirement(
            "ions",
            columns=("Ca", "Mg", "Na+K", "HCO3", "SO4", "Cl"),
            source="settings.left_tri + settings.right_tri",
            description="Six ion columns in meq/L; names are configurable via left_tri/right_tri.",
        )
    ],
    mapping_fields=[
        mapping_field("color", accepted_types=("category", "number"), binding="column_or_value", description="Optional point color for all subplots.", layer="points"),
        mapping_field("marker", accepted_types=("category",), binding="column_or_value", description="Optional point marker for all subplots.", layer="points"),
        mapping_field("size", accepted_types=("number",), binding="column_or_value", description="Optional point-size override.", layer="points"),
        mapping_field("alpha", accepted_types=("number",), binding="column_or_value", description="Optional point opacity.", layer="points"),
    ],
    capabilities={"iterators": False, "facet": False},
)
def piper_builder(
    mapping: dict[str, SourceType] | None = None,
    settings: dict[str, Any] | None = None,
    **_: Any,
) -> "TemplateRecipe":
    """Native registry builder for ``piper`` (Phase 23 WP5).

    Returns a unified :class:`~geofig_engine.engine.api.TemplateRecipe` with one
    derived step (the diamond percentages) and three linked child plans. The
    ``TemplateRecipe`` import is deferred so this template module never depends
    on ``engine.api`` at import time.
    """
    from geofig_engine.engine.api import TemplateRecipe

    options = {**PIPER_DEFAULTS, **(settings or {})}
    axis_label_policy = _validate_axis_label_policy(options["axis_label_policy"])
    left_tri = tuple(options["left_tri"])
    right_tri = tuple(options["right_tri"])
    labels = options["labels"]
    fontsize = options["fontsize"]
    point_size = options["point_size"]

    # axis_label_policy applies to the labels; tick labels stay on label_policy.
    child_settings: dict[str, Any] = {
        "axis_arrows": True,
        "axis_label_policy": axis_label_policy,
    }
    if fontsize is not None:
        child_settings["fontsize"] = fontsize

    visuals = _visual_mapping(dict(mapping or {}), point_size)

    # Channel order = (apex, bottom-left, bottom-right) in the equilateral
    # ternary projection. Left triangle: apex=Ca, bottom-left=Mg. Right
    # triangle (right-handed mirror): apex=Cl, bottom-right=SO4.
    left_channels = (left_tri[0], left_tri[1], left_tri[2])
    right_channels = (right_tri[2], right_tri[1], right_tri[0])
    left_labels = tuple(_resolve_ion_label(ch, labels) for ch in left_channels)
    right_labels = tuple(_resolve_ion_label(ch, labels) for ch in right_channels)

    left = _triangle_child(
        name="cation",
        columns=left_channels,
        handedness="left",
        labels=left_labels,
        transform=LinkTransform().scale(0.5, 0.5),
        settings=dict(child_settings),
        visuals=visuals,
    )
    right = _triangle_child(
        name="anion",
        columns=right_channels,
        handedness="right",
        labels=right_labels,
        transform=LinkTransform().scale(-0.5, 0.5).translate(1.2, 0.0),
        settings=dict(child_settings),
        visuals=visuals,
    )

    dia_pct = _SQRT3_2 / 100.0
    diamond_settings: dict[str, Any] = {
        "axis_arrows": True,
        "axis_label_policy": axis_label_policy,
        "xlim": (0, 100),
        "ylim": (0, 100),
        "x_reversed": True,
        "y_reversed": True,
        "grid_step": 20,
        "tick_step": 20,
        "majortick_length": 2.0,
        "majortick_offset": 0,
        "secondary_x": {
            "range": [0, 100],
            "label": f"{_resolve_ion_label(right_tri[1], labels)} + {_resolve_ion_label(right_tri[2], labels)}",
        },
        "secondary_y": {
            "range": [0, 100],
            "label": f"{_resolve_ion_label(left_tri[0], labels)} + {_resolve_ion_label(left_tri[1], labels)}",
        },
    }
    if fontsize is not None:
        diamond_settings["fontsize"] = fontsize
    diamond = _diamond_child(
        settings=diamond_settings,
        transform=LinkTransform()
        .rotate(45.0)
        .scale(_SQRT2 / 400.0, dia_pct * _SQRT2 / 2.0)
        .translate(0.6, 0.1),
        visuals=visuals,
    )

    parent_settings: dict[str, Any] = {"figsize": (10, 8), "title": options["title"]}
    if fontsize is not None:
        parent_settings["fontsize"] = fontsize

    return TemplateRecipe(
        name="piper",
        default_settings=parent_settings,
        mapping_consumed=True,
        derived=(
            DerivedStep(
                name="ion_fractions",
                stat=StatIonFractions(cations=left_tri, anions=right_tri),
                columns=("dia_anion_pct", "dia_cation_pct"),
            ),
        ),
        children=(left, right, diamond),
    )


def build_piper_specs(
    data: "pd.DataFrame",
    left_tri: tuple[str, str, str] = ("Ca", "Mg", "Na+K"),
    right_tri: tuple[str, str, str] = ("HCO3", "SO4", "Cl"),
    mapping: dict[str, SourceType] | None = None,
    title: str = "Piper Diagram",
    labels: dict[str, str] | None = None,
    axis_label_policy: str = "parallel",
    fontsize: float | None = None,
    point_size: float | None = None,
) -> "list[FigureSpec]":
    """Build a Piper FigureSpec using linked axes (compatibility wrapper).

    Returns a single-element list containing a FigureSpec with 3 children:
    - Left cation triangle (``CoordTriaxis`` left-handed, LinkTransform scale 0.5)
    - Right anion triangle (``CoordTriaxis`` right-handed, LinkTransform scale -0.5)
    - Diamond (CoordCartesian, LinkTransform rotate 45° + scale + translate)

    ``labels`` optionally maps a channel (data column) name to a display label
    (e.g. ``{"Ca": "$Ca^{2+}$"}``); defaults provide charge-bearing mathtext
    labels for the standard ion columns.

    ``axis_label_policy`` ("upright" or "parallel") controls the rotation of the
    axis labels only (ternary ion names and diamond axis titles). The default
    ``"parallel"`` rotates them alongside their edge/axis while tick labels remain
    upright; pass ``"upright"`` to keep the ion names horizontal and the diamond
    titles horizontal.

    ``fontsize`` sets the generic font-size fallback on the parent and all three
    children. ``point_size`` sets a constant marker size on the three point
    layers unless ``mapping`` already supplies a ``size`` channel. Both are
    optional and absent by default.
    """
    _validate_axis_label_policy(axis_label_policy)

    # -- validate ion columns exist (legacy error message) --
    all_ions = set(left_tri + right_tri)
    missing = [c for c in all_ions if c not in data.columns]
    if missing:
        raise ValueError(
            f"Piper data must contain ion columns {missing}; "
            f"available: {sorted(data.columns)}"
        )

    from geofig_engine.engine.api import build_template_specs

    recipe = piper_builder(
        mapping=mapping,
        settings={
            "left_tri": left_tri,
            "right_tri": right_tri,
            "title": title,
            "labels": labels,
            "axis_label_policy": axis_label_policy,
            "fontsize": fontsize,
            "point_size": point_size,
        },
    )
    return build_template_specs(data, recipe)
