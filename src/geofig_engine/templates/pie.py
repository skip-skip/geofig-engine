from typing import Any

from geofig_engine.core.coord import CoordPolar
from geofig_engine.core.geom import GeomBar
from geofig_engine.core.layer import Layer
from geofig_engine.core.stat import StatPie
from geofig_engine.templates.base import FigureTemplate
from geofig_engine.utils.typing import SourceType
from geofig_engine.engine.template_description import mapping_field, template_metadata


PIE_DEFAULTS: dict[str, Any] = {
    "figsize": (8, 8),
    "xscale": "linear",
    "yscale": "linear",
    "grid": False,
    "hide_spine": True,
    "hide_angular_ticks": True,
    "hide_radial_labels": True,
    "hide_radial_ticks": True,
    "polar_tick_labels": True,
    "xlabel": "",
    "ylabel": "",
}


@template_metadata(
    name="pie",
    summary="Pie chart with theta-proportional slices and an optional radius.",
    allow_additional=False,
    mapping_fields=[
        mapping_field("x", required=True, default="x", accepted_types=("number", "category"), label="Angle (theta)", proxies=("theta",), description="Weight column used for slice angles (theta); categorical values count rows.", layer="bar"),
        mapping_field("y", required=False, accepted_types=("number",), label="Radius (r)", proxies=("r",), description="Optional radial value column (r); slices default to unit radius.", layer="bar"),
        mapping_field("color", accepted_types=("category", "number"), binding="column_or_value", description="Slice colour column or constant; column-bound values form slices.", layer="bar"),
        mapping_field("alpha", accepted_types=("number", "category"), binding="column_or_value", description="Slice opacity column or constant; column-bound values form slices.", layer="bar"),
    ],
)
def pie_builder(
    mapping: dict[str, SourceType] | None = None,
    settings: dict[str, Any] | None = None,
    **kwargs: Any,
) -> "TemplateRecipe":
    """Native registry builder for ``pie`` (18.4 / 25.3).

    ``theta``/``x`` provides the slice angle weights, ``r``/``y`` an optional
    radius, and column-bound ``color``/``alpha`` sources split the slices in
    legend precedence order. ``show_percent`` / ``show_count`` / ``show_name``
    come from flat settings or direct factory kwargs; renderer settings merge
    into the defaults.
    """
    from geofig_engine.engine.api import TemplateRecipe

    options = settings or {}
    effective_mapping = (
        dict(mapping or {})
        if kwargs.get("_legacy_factory", False)
        else {"x": "x", **(mapping or {})}
    )
    theta_col = effective_mapping.get("x", effective_mapping.get("theta"))
    radius_col = effective_mapping.get("y", effective_mapping.get("r"))
    if theta_col is None:
        raise ValueError("pie template requires 'x' (or 'theta') in mapping")

    layer_mapping: dict[str, SourceType] = {
        "x": "x",
        "y": "y",
        "width": "width",
        "label": "label",
    }

    group_columns: list[str] = []

    if "color" in effective_mapping:
        color_source = effective_mapping["color"]
        layer_mapping["color"] = color_source
        if isinstance(color_source, str):
            group_columns.append(color_source)
    else:
        layer_mapping["color"] = "label"

    if "alpha" in effective_mapping:
        alpha_source = effective_mapping["alpha"]
        layer_mapping["alpha"] = alpha_source
        if isinstance(alpha_source, str):
            group_columns.append(alpha_source)

    return TemplateRecipe(
        name="pie",
        layers=[
            Layer(
                geom=GeomBar(),
                stat=StatPie(
                    theta=str(theta_col),
                    radius=None if radius_col is None else str(radius_col),
                    groups=tuple(dict.fromkeys(group_columns)),
                    sort=kwargs.get("sort", options.get("sort", False)),
                    show_percent=kwargs.get(
                        "show_percent", options.get("show_percent", False)
                    ),
                    show_count=kwargs.get(
                        "show_count", options.get("show_count", False)
                    ),
                    show_name=kwargs.get(
                        "show_name", options.get("show_name", True)
                    ),
                ),
                mapping=layer_mapping,
            ),
        ],
        coord=CoordPolar(theta="x"),
        default_settings={**PIE_DEFAULTS, **options},
        mapping_consumed=True,
    )


def pie(
    mapping: dict[str, SourceType] | None = None,
    show_percent: bool = False,
    show_count: bool = False,
    show_name: bool = True,
) -> FigureTemplate:
    recipe = pie_builder(
        mapping=mapping,
        show_percent=show_percent,
        show_count=show_count,
        show_name=show_name,
        _legacy_factory=True,
    )
    return FigureTemplate(
        name=recipe.name,
        layers=recipe.layers,
        coord=recipe.coord,
        default_settings=recipe.default_settings,
    )
