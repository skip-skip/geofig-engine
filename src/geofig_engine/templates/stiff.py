"""
Stiff diagram template — declarative vertex stat (Phase 14.59; Phase 23 WP6).

A single cartesian :class:`~geofig_engine.core.spec.FigureSpec` carries a filled
polygon of the six signed ion concentrations and a dashed divider at x = 0.
The vertex geometry is derived by :class:`StatStiffVertices`; limits, ticks and
row labels come from the recipe's ``settings_from_data()`` hook, so the builder
itself declares structure only. Inputs must arrive as meq/L — no unit conversion
in FigEngine.
"""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Any, Mapping

import pandas as pd

from geofig_engine.core.coord import Coord, CoordCartesian
from geofig_engine.core.geom import GeomLine, GeomPolygon
from geofig_engine.core.layer import Layer, LayerSpec
from geofig_engine.core.spec import FigureSpec
from geofig_engine.core.stat import (
    StatIdentity,
    StatStiffVertices,
    _STIFF_YLIM,
)
from geofig_engine.engine.recipe_plan import DerivedStep
from geofig_engine.engine.template_description import (
    data_requirement,
    template_metadata,
)
from geofig_engine.utils.typing import SourceType

if TYPE_CHECKING:
    from geofig_engine.engine.api import TemplateRecipe
    from geofig_engine.engine.recipe_plan import BuildContext

STIFF_IONS = ("ca", "mg", "na_k", "cl", "hco3", "so4")

STIFF_DEFAULTS: dict[str, Any] = {
    "title": "",
    "figsize": (6, 6),
    "fontsize": None,
}

_STRUCTURAL_DEFAULTS: dict[str, Any] = {
    "grid": False,
    "label_offset": 0.15,
    "majortick_length": 0.06,
    "majortick_offset": 0,
    "abs_ticks": True,
    "xlabel": "meq/L",
}

_NICE_TICK_MAXES = [0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000]


def _nice_tick_max(max_val: float) -> float:
    """Return a nice round max tick value >= max_val for a 5-tick scale.

    Produces ticks at -tick_max, -tick_max/2, 0, tick_max/2, tick_max.
    """
    for nm in _NICE_TICK_MAXES:
        if nm >= max_val:
            return nm
    return _NICE_TICK_MAXES[-1]


def _settings_from_data(
    context: "BuildContext",
    derived_frames: Mapping[str, pd.DataFrame],
) -> dict[str, Any]:
    """Derive Stiff limits, ticks and row labels from the source row.

    The divider bounds are read back from the vertex stat's output so the
    frame and the divider segment always agree. These structural keys win
    over conflicting user settings; presentation keys are untouched.
    """
    frames = context.provider.expand(None)
    source = frames[0][0] if frames else pd.DataFrame()
    if source.empty or any(column not in source.columns for column in STIFF_IONS):
        return {}

    row = source.iloc[0]
    ca, mg, na_k, cl, hco3, so4 = (
        value.item() if hasattr(value, "item") else value
        for value in (row[column] for column in STIFF_IONS)
    )
    max_val = max(ca, mg, na_k, cl, hco3, so4) or 1.0
    tick_max = _nice_tick_max(max_val)
    half = tick_max / 2.0

    vertices = derived_frames.get("vertices")
    if vertices is not None and not vertices.empty:
        endpoints = vertices["divider_y"].dropna().tolist()
        ylo, yhi = (
            (endpoints[0], endpoints[-1])
            if len(endpoints) >= 2
            else _STIFF_YLIM
        )
    else:
        ylo, yhi = _STIFF_YLIM

    return {
        "xlim": (-1.5 * tick_max, 1.5 * tick_max),
        "ylim": (ylo, yhi),
        "tick_step": half,
        "y_tick_labels": {
            0: "Mg²⁺",
            1: "Ca²⁺",
            2: "Na⁺+K⁺",
        },
        "secondary_y": {
            # Range equal to the y limits so the anion rows line up with the
            # cation rows at y = 0, 1, 2.
            "range": [ylo, yhi],
            "tick_labels": {
                0: "SO₄²⁻",
                1: "HCO₃⁻",
                2: "Cl⁻",
            },
        },
    }


@template_metadata(
    name="stiff",
    summary="Single-row Stiff diagram of six ion concentrations.",
    recipe="template",
    allow_additional=False,
    data_requirements=[
        data_requirement(
            "ions",
            columns=STIFF_IONS,
            row_count={"exact": 1},
            description="Exactly one row of ca/mg/na_k/cl/hco3/so4 values in meq/L.",
        )
    ],
    data_row_count={"exact": 1},
    capabilities={"iterators": False, "facet": False},
)
def stiff_builder(
    mapping: dict[str, SourceType] | None = None,
    settings: dict[str, Any] | None = None,
    **_: Any,
) -> "TemplateRecipe":
    """Native registry builder for ``stiff`` (Phase 23 WP6).

    Returns a unified :class:`~geofig_engine.engine.api.TemplateRecipe` with
    one derived vertex step, the polygon/divider layers, and a
    ``settings_from_data`` hook. The ``TemplateRecipe`` import is deferred so
    this template module never depends on ``engine.api`` at import time.
    """
    from geofig_engine.engine.api import TemplateRecipe

    options = {**STIFF_DEFAULTS, **(settings or {})}
    presentation = {
        key: value
        for key, value in options.items()
        if key != "fontsize" or value is not None
    }
    layers = [
        Layer(
            geom=GeomPolygon(edgecolor="black", edgewidth=1.5),
            stat=StatIdentity(),
            mapping={"x": "x", "y": "y", "color": "lightblue"},
        ),
        Layer(
            # Dashed cation/anion divider at x = 0, clipped to the frame box
            # bounds (a bounded segment, not an infinite abline).
            geom=GeomLine(),
            stat=StatIdentity(),
            mapping={
                "x": [0, 0],
                "y": [_STIFF_YLIM[0], _STIFF_YLIM[1]],
                "color": "black",
                "style": "dashed",
            },
        ),
    ]

    return TemplateRecipe(
        name="stiff",
        layers=layers,
        coord=CoordCartesian(),
        default_settings={**presentation, **_STRUCTURAL_DEFAULTS},
        mapping_consumed=True,
        derived=(
            DerivedStep(
                name="vertices",
                stat=StatStiffVertices(ions=STIFF_IONS),
                columns=("x", "y"),
            ),
        ),
        settings_from_data=_settings_from_data,
    )


def build_stiff_specs(
    frame: pd.DataFrame,
    mapping: dict[str, SourceType] | None = None,
    settings: dict[str, Any] | None = None,
    coord: Coord | None = None,
) -> list[FigureSpec]:
    """Build the canonical stiff spec from a one-row ion frame (compatibility).

    Delegates to the unified ``stiff`` recipe and restores the historical
    ``template_name`` on the resulting spec(s).
    """
    if not isinstance(frame, pd.DataFrame):
        raise ValueError("stiff frame must be a pandas DataFrame")
    missing = [column for column in STIFF_IONS if column not in frame.columns]
    if missing:
        raise ValueError(
            f"stiff frame requires ion columns {missing}; "
            f"available: {sorted(frame.columns)}"
        )

    from geofig_engine.engine.api import build_template_specs

    specs = build_template_specs(
        frame, "stiff", mapping=mapping, settings=settings, coord=coord
    )
    return [replace(spec, template_name="stiff") for spec in specs]


def plot_stiff(
    ca: float,
    mg: float,
    na_k: float,
    cl: float,
    hco3: float,
    so4: float,
    title: str = "",
    figsize: tuple[float, float] = (6, 6),
    fontsize: float | None = None,
):
    """Build a stiff-diagram FigureSpec from one water analysis.

    ``fontsize`` sets the generic font-size fallback on the spec; omit it to
    keep renderer defaults.
    """
    frame = pd.DataFrame(
        {
            "ca": [ca],
            "mg": [mg],
            "na_k": [na_k],
            "cl": [cl],
            "hco3": [hco3],
            "so4": [so4],
        }
    )
    settings: dict[str, Any] = {"title": title, "figsize": figsize}
    if fontsize is not None:
        settings["fontsize"] = fontsize
    return build_stiff_specs(frame, settings=settings)[0]


__all__ = [
    "STIFF_DEFAULTS",
    "STIFF_IONS",
    "build_stiff_specs",
    "plot_stiff",
    "stiff_builder",
]
