"""
Timeseries figure template for FigEngine.

Defines the contract for two-dimensional plots with optional
color and marker encodings.
"""

from typing import Any

from geofig_engine.core.geom import GeomLine, GeomPoint
from geofig_engine.core.layer import Layer
from geofig_engine.core.scale import Scale
from geofig_engine.core.stat import StatIdentity
from geofig_engine.templates.base import FigureTemplate
from geofig_engine.utils.typing import SourceType
from geofig_engine.engine.template_description import mapping_field, template_metadata


TIMESERIES_DEFAULTS: dict[str, Any] = {
    "figsize": (10, 6),
    "xscale": "linear",
    "yscale": "linear",
    "y2scale": "linear",
    "time_format": "%Y-%m-%d",
    "grid": True,
}


@template_metadata(
    name="timeseries",
    summary="Time-series line and point plot sharing one mapping.",
    mapping_fields=[
        mapping_field("x", required=True, default="x", accepted_types=("datetime", "number"), label="Time/date", proxies=("time", "date"), description="Time/date column (time / date).", layer="line"),
        mapping_field("y", required=True, default="y", accepted_types=("number",), label="Value", proxies=("value",), description="Value column (value).", layer="line"),
        mapping_field("color", accepted_types=("category", "number"), binding="column_or_value", description="Series color grouping or constant.", layer="line"),
        mapping_field("marker", accepted_types=("category",), binding="column_or_value", description="Point marker grouping or constant.", layer="point"),
        mapping_field("size", accepted_types=("number",), binding="column_or_value", description="Point size column or constant.", layer="point"),
        mapping_field("style", accepted_types=("category",), binding="column_or_value", description="Line style grouping or constant.", layer="line"),
        mapping_field("width", accepted_types=("number",), binding="column_or_value", description="Line width column or constant.", layer="line"),
        mapping_field("alpha", accepted_types=("number",), binding="column_or_value", description="Opacity column or constant.", layer="line"),
    ],
)
def timeseries_builder(
    mapping: dict[str, SourceType] | None = None,
    settings: dict[str, Any] | None = None,
    **kwargs: Any,
) -> "TemplateRecipe":
    """Native registry builder for ``timeseries`` (18.4)."""
    from geofig_engine.engine.api import DEFAULT_TEMPLATE_MAPPING, TemplateRecipe

    options = settings or {}
    effective_mapping = (
        dict(mapping or {})
        if kwargs.get("_legacy_factory", False)
        else {**DEFAULT_TEMPLATE_MAPPING, **(mapping or {})}
    )
    scales = kwargs.get("scales")
    return TemplateRecipe(
        name="timeseries",
        layers=[
            Layer(
                geom=GeomLine(),
                stat=StatIdentity(),
                mapping=effective_mapping,
                scales=scales,
            ),
            Layer(
                geom=GeomPoint(),
                stat=StatIdentity(),
                mapping=effective_mapping,
                scales=scales,
            ),
        ],
        default_settings={**TIMESERIES_DEFAULTS, **options},
        mapping_consumed=True,
    )


def timeseries(
    mapping: dict[str, SourceType] | None = None,
    scales: dict[str, Scale] | None = None,
) -> FigureTemplate:
    recipe = timeseries_builder(mapping=mapping, scales=scales, _legacy_factory=True)
    return FigureTemplate(
        name=recipe.name,
        layers=recipe.layers,
        coord=recipe.coord,
        default_settings=recipe.default_settings,
    )
