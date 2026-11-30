from typing import Any

from geofig_engine.core.geom import GeomAbline, GeomPoint, GeomText
from geofig_engine.core.layer import Layer
from geofig_engine.core.scale import Scale
from geofig_engine.core.stat import StatIdentity
from geofig_engine.templates.base import FigureTemplate
from geofig_engine.utils.typing import SourceType
from geofig_engine.engine.template_description import mapping_field, template_metadata


NAGPH_NAG_DEFAULTS: dict[str, Any] = {
    "figsize": (8, 6),
    "title": "NAG pH vs NAG — Classification",
    "grid": True,
    "xlabel": "NAG pH",
    "ylabel": "NAG (kg H\u2082SO\u2084/t)",
}


@template_metadata(
    name="nagph_nag",
    summary="NAG pH vs NAG classification plot with reference annotations.",
    mapping_fields=[
        mapping_field("x", required=True, default="x", accepted_types=("number",), label="NAG pH", proxies=("nag_ph",), description="NAG pH column (nag_ph).", layer="point"),
        mapping_field("y", required=True, default="y", accepted_types=("number",), label="NAG", proxies=("nag",), description="NAG column (nag).", layer="point"),
        mapping_field("color", accepted_types=("category", "number"), binding="column_or_value", description="Point color grouping or constant.", layer="point"),
        mapping_field("marker", accepted_types=("category",), binding="column_or_value", description="Marker shape grouping or constant.", layer="point"),
        mapping_field("size", accepted_types=("number",), binding="column_or_value", description="Marker size column or constant.", layer="point"),
        mapping_field("alpha", accepted_types=("number",), binding="column_or_value", description="Marker opacity column or constant.", layer="point"),
    ],
)
def nagph_nag_builder(
    mapping: dict[str, SourceType] | None = None,
    settings: dict[str, Any] | None = None,
    **kwargs: Any,
) -> "TemplateRecipe":
    """Native registry builder for ``nagph_nag`` (18.4)."""
    from geofig_engine.engine.api import DEFAULT_TEMPLATE_MAPPING, TemplateRecipe

    options = settings or {}
    effective_mapping = (
        dict(mapping or {})
        if kwargs.get("_legacy_factory", False)
        else {**DEFAULT_TEMPLATE_MAPPING, **(mapping or {})}
    )
    vline_x = 4.5
    hline_y = 18.14

    return TemplateRecipe(
        name="nagph_nag",
        layers=[
            Layer(
                geom=GeomAbline(x1=vline_x, y1=0, x2=vline_x, y2=1),
                stat=StatIdentity(),
                mapping={"color": "gray", "style": "dashed", "width": 1.0},
                zorder=1,
            ),
            Layer(
                geom=GeomAbline(slope=0, intercept=hline_y),
                stat=StatIdentity(),
                mapping={"color": "gray", "style": "dashed", "width": 1.0},
                zorder=1,
            ),
            Layer(
                geom=GeomText(),
                stat=StatIdentity(),
                mapping={
                    "x": vline_x / 2, "y": hline_y / 2,
                    "label": "Uncertain\nAcid Generating\nCharacteristics",
                    "size": 6,
                },
                zorder=2,
            ),
            Layer(
                geom=GeomText(),
                stat=StatIdentity(),
                mapping={
                    "x": (vline_x + 14) / 2, "y": hline_y / 2,
                    "label": "Non-Acid Generating\nMaterial",
                    "size": 6,
                },
                zorder=2,
            ),
            Layer(
                geom=GeomText(),
                stat=StatIdentity(),
                mapping={
                    "x": (vline_x + 14) / 2, "y": (hline_y + 30) / 2,
                    "label": "Uncertain\nAcid Generating\nCharacteristics",
                    "size": 6,
                },
                zorder=2,
            ),
            Layer(
                geom=GeomText(),
                stat=StatIdentity(),
                mapping={
                    "x": vline_x / 2, "y": (hline_y + 30) / 2,
                    "label": "Potentially\nAcid Generating\nMaterial",
                    "size": 6,
                },
                zorder=2,
            ),
            Layer(
                geom=GeomText(),
                stat=StatIdentity(),
                mapping={
                    "x": vline_x - 0.3, "y": hline_y / 2,
                    "label": "NAG pH = 4.5", "size": 6, "color": "gray",
                    "rotation": 90,
                },
                zorder=3,
            ),
            Layer(
                geom=GeomText(),
                stat=StatIdentity(),
                mapping={
                    "x": (vline_x + 14) / 2, "y": hline_y - 1.5,
                    "label": "18.14 kg H\u2082SO\u2084/t", "size": 6, "color": "gray",
                },
                zorder=3,
            ),
            Layer(
                geom=GeomPoint(),
                stat=StatIdentity(),
                mapping=effective_mapping,
                scales=kwargs.get("scales"),
                zorder=10,
            ),
        ],
        default_settings={**NAGPH_NAG_DEFAULTS, **options},
        mapping_consumed=True,
    )


def nagph_nag(
    mapping: dict[str, SourceType] | None = None,
    scales: dict[str, Scale] | None = None,
) -> FigureTemplate:
    recipe = nagph_nag_builder(mapping=mapping, scales=scales, _legacy_factory=True)
    return FigureTemplate(
        name=recipe.name,
        layers=recipe.layers,
        coord=recipe.coord,
        default_settings=recipe.default_settings,
    )
