"""
Engine interface for FigEngine.

Provides the top-level classes used by the engine orchestration layer,
plus the canonical ``render_template`` entry point (Phase 15). The legacy
tuple-form entry lives in ``engine/entry.py`` (renamed to
``render_template_legacy`` in ``15_wp5``).

Phase 23 WP4 exports the unified recipe model: ``Recipe`` is an alias of
``TemplateRecipe`` (the deprecated ``SpecRecipe`` wrapper is kept for
compatibility), and the plan value objects from ``recipe_plan.py`` are
importable here.
"""

from .api import (
    Recipe,
    SpecRecipe,
    TemplateRecipe,
    build_template_specs,
    recipe_from,
    render_template,
)
from .generator import (
    EngineConfig,
    FigureEngine,
    build_recipe_specs,
)
from .recipe_plan import BuildContext, ChildPlan, DerivedStep, LayerPlan, SpecPlan

__all__ = [
    "BuildContext",
    "ChildPlan",
    "DerivedStep",
    "EngineConfig",
    "FigureEngine",
    "LayerPlan",
    "Recipe",
    "SpecPlan",
    "SpecRecipe",
    "TemplateRecipe",
    "build_recipe_specs",
    "build_template_specs",
    "recipe_from",
    "render_template",
]
