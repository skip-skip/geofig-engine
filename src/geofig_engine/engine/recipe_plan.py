"""Declarative recipe plans for the unified build path (Phase 23 WP4).

The value objects here are data-free until a :class:`BuildContext` is supplied.
``TemplateRecipe`` composes them into one plan:

- :class:`LayerPlan` keeps the existing ``Layer`` → ``FigureGenerator`` path.
- :class:`ChildPlan` declares a nested ``FigureSpec`` (linked axes) with its own
  layers, coord, transform, and settings.
- :class:`DerivedStep` names a serializable stat plus the columns it publishes.
- :class:`SpecPlan` adapts the deprecated ``SpecRecipe`` wrapper without making
  it a second public build path.

``settings_from_data`` hooks receive the context and the derived frames and
return structural settings before layer resolution. This module never imports
``geodata`` or ``geochemmodel``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Mapping

import pandas as pd

from geofig_engine.core.coord import Coord
from geofig_engine.core.facet import Facet
from geofig_engine.core.iterator import DimensionIterator
from geofig_engine.core.layer import Layer
from geofig_engine.core.link import LinkTransform
from geofig_engine.core.spec import FigureSpec
from geofig_engine.core.stat import Stat
from geofig_engine.provider import DataProvider


@dataclass(frozen=True)
class BuildContext:
    """Everything the unified build path needs besides the recipe plan.

    ``mapping`` is the normalized (canonical / qualified / proxy-resolved)
    binding map, ``settings`` is merged over the recipe defaults, and ``coord``
    is the effective coordinate system (user override or recipe default).
    """

    provider: DataProvider
    mapping: Mapping[str, Any] = field(default_factory=dict)
    settings: Mapping[str, Any] = field(default_factory=dict)
    coord: Coord | None = None
    iterators: tuple[DimensionIterator, ...] | None = None
    facet: Facet | None = None

    def __post_init__(self) -> None:
        if self.provider is None:
            raise ValueError("BuildContext provider must be a DataProvider")
        object.__setattr__(self, "mapping", dict(self.mapping or {}))
        object.__setattr__(self, "settings", dict(self.settings or {}))
        if self.iterators is not None:
            object.__setattr__(self, "iterators", tuple(self.iterators))


@dataclass(frozen=True)
class LayerPlan:
    """The existing ``Layer`` → ``FigureGenerator`` path for one figure."""

    layers: tuple[Layer, ...] = ()
    coord: Coord | None = None
    settings: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "layers", tuple(self.layers))
        object.__setattr__(self, "settings", dict(self.settings or {}))


@dataclass(frozen=True)
class DerivedStep:
    """A named stat plus the output columns it publishes to later plans."""

    name: str
    stat: Stat
    columns: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name:
            raise ValueError("derived step name must be a non-empty string")
        if not callable(getattr(self.stat, "compute", None)):
            raise TypeError("derived step stat must implement compute()")
        object.__setattr__(
            self,
            "columns",
            tuple(str(column) for column in self.columns or ()),
        )

    def compute(self, frame: pd.DataFrame) -> pd.DataFrame:
        """Apply the stat to ``frame`` and return its derived frame."""
        return self.stat.compute(frame)


@dataclass(frozen=True)
class ChildPlan:
    """A nested (linked) ``FigureSpec`` with its own layers, coord and settings."""

    name: str
    layers: tuple[Layer, ...] = ()
    coord: Coord | None = None
    transform: LinkTransform = field(default_factory=LinkTransform)
    settings: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name:
            raise ValueError("child plan name must be a non-empty string")
        object.__setattr__(self, "layers", tuple(self.layers))
        object.__setattr__(self, "settings", dict(self.settings or {}))
        if self.transform is None:
            object.__setattr__(self, "transform", LinkTransform())


@dataclass(frozen=True)
class SpecPlan:
    """Private adapter for the deprecated ``SpecRecipe`` wrapper.

    The callable keeps the historical ``(frame, mapping, settings, coord)``
    signature; the unified build path supplies those from a ``BuildContext``.
    """

    name: str
    build_specs: Callable[
        [pd.DataFrame, dict[str, Any] | None, dict[str, Any] | None, Coord | None],
        list[FigureSpec],
    ]

    def build(self, context: BuildContext) -> list[FigureSpec]:
        """Invoke the adapted builder against exactly one provider frame."""
        frame_pairs = list(
            context.provider.expand(context.iterators if context.iterators else None)
        )
        if len(frame_pairs) != 1:
            raise ValueError(
                f"Spec recipe '{self.name}' requires exactly one provider "
                f"frame; got {len(frame_pairs)}"
            )
        frame = frame_pairs[0][0]
        return list(
            self.build_specs(
                frame,
                dict(context.mapping) or None,
                dict(context.settings) or None,
                context.coord,
            )
        )
