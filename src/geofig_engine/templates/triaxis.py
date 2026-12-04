"""Generic triaxis template.

A standalone registry key that proves the canonical triaxis path: a
:class:`~geofig_engine.core.stat.StatTriaxisFractions` point layer emits
``x`` / ``y`` / ``z`` fractions from three source slots and
:class:`~geofig_engine.core.coord.CoordTriaxis` projects them onto a local
equilateral triangle. No domain columns or chemistry are named here; callers
supply ``x`` / ``y`` / ``z`` (or the ``a`` / ``b`` / ``c`` proxies) mapping
entries. The point layer also accepts the canonical visual channels
``color`` / ``marker`` / ``size`` / ``alpha``. The optional ``zlabel`` setting
overrides the right-edge (z-slot) label; the x/y slot labels keep their
``x`` / ``y`` defaults.
"""

from typing import Any

from geofig_engine.core.geom import GeomPoint
from geofig_engine.core.layer import Layer
from geofig_engine.core.stat import StatTriaxisFractions
from geofig_engine.utils.typing import SourceType
from geofig_engine.engine.template_description import mapping_field, template_metadata


TRIAXIS_DEFAULTS: dict[str, Any] = {
    "figsize": (7, 7),
    "grid": True,
}

TRIAXIS_DEFAULT_MAPPING: dict[str, SourceType] = {"x": "x", "y": "y", "z": "z"}

TRIAXIS_POINT_CHANNELS: tuple[str, ...] = ("color", "marker", "size", "alpha")


def _slot_columns(value: SourceType) -> list[str]:
    """Normalize one triaxis slot to a list of source column names."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple)):
        return [str(column) for column in value]
    raise TypeError(
        "triaxis mapping values must be column names or sequences of column "
        f"names, got {type(value).__name__}"
    )


@template_metadata(
    name="triaxis",
    summary="Generic triaxis (ternary) plot of three normalized source slots.",
    mapping_fields=[
        mapping_field("x", required=True, default="x", accepted_types=("number",), proxies=("a",), description="First triaxis slot (apex); one column or a sequence summed per row.", layer="point"),
        mapping_field("y", required=True, default="y", accepted_types=("number",), proxies=("b",), description="Second triaxis slot (bottom-left); one column or a sequence summed per row.", layer="point"),
        mapping_field("z", required=True, default="z", accepted_types=("number",), proxies=("c",), description="Third triaxis slot (bottom-right); one column or a sequence summed per row.", layer="point"),
        mapping_field("color", accepted_types=("category", "number"), binding="column_or_value", description="Optional point color grouping or constant.", layer="point"),
        mapping_field("marker", accepted_types=("category",), binding="column_or_value", description="Marker shape grouping or constant.", layer="point"),
        mapping_field("size", accepted_types=("number",), binding="column_or_value", description="Marker size column or constant.", layer="point"),
        mapping_field("alpha", accepted_types=("number",), binding="column_or_value", description="Marker opacity column or constant.", layer="point"),
    ],
)
def triaxis_builder(
    mapping: dict[str, SourceType] | None = None,
    settings: dict[str, Any] | None = None,
    **_: Any,
) -> "TemplateRecipe":
    """Native registry builder for ``triaxis`` (Phase 23).

    Binds the three mapping slots into a :class:`StatTriaxisFractions` stat and
    projects the canonical ``x`` / ``y`` / ``z`` outputs with
    :class:`~geofig_engine.core.coord.CoordTriaxis`. The default mapping is
    ``{"x": "x", "y": "y", "z": "z"}`` so a frame with those columns renders
    without any mapping. ``a`` / ``b`` / ``c`` proxies are normalized to
    ``x`` / ``y`` / ``z`` before this builder runs.

    The ``TemplateRecipe`` import is deferred to call time so this template
    module never depends on ``engine.api`` at import time.
    """
    from geofig_engine.core.coord import CoordTriaxis
    from geofig_engine.engine.api import TemplateRecipe

    options = settings or {}
    effective = {**TRIAXIS_DEFAULT_MAPPING, **(mapping or {})}
    columns = [
        _slot_columns(effective["x"]),
        _slot_columns(effective["y"]),
        _slot_columns(effective["z"]),
    ]

    labels: tuple[str, str, str] | None = None
    if options.get("zlabel") is not None:
        labels = ("x", "y", str(options["zlabel"]))

    layer_mapping: dict[str, SourceType] = {"x": "x", "y": "y", "z": "z"}
    for channel in TRIAXIS_POINT_CHANNELS:
        if channel in effective:
            layer_mapping[channel] = effective[channel]

    layers = [
        Layer(
            geom=GeomPoint(),
            stat=StatTriaxisFractions(columns=columns),
            mapping=layer_mapping,
        )
    ]

    return TemplateRecipe(
        name="triaxis",
        layers=layers,
        coord=CoordTriaxis(labels=labels),
        default_settings={**TRIAXIS_DEFAULTS, **options},
        mapping_consumed=True,
    )
