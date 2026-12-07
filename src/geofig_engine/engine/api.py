"""
Declarative API: template registry + recipe shape + canonical ``render_template``
(Phase 15 — interoperability M1).

The exported ``TEMPLATES`` registry maps a template key to a builder callable
that returns a duck-typed **template recipe** (``name`` / ``layers`` /
``coord`` / ``default_settings``). Native builders own the legacy factory set;
the ``FigureTemplate`` factories remain compatibility wrappers and are still
adapted via ``recipe_from`` when passed directly. Every recipe shape normalizes
to the unified :class:`TemplateRecipe`; the deprecated :class:`SpecRecipe`
wrapper adapts to a private plan (removed no earlier than 1.0.0).

``build_template_specs`` exposes the spec-construction half of that pipeline
without instantiating a renderer. ``describe_template`` exposes the versioned,
data-free mapping contract for a registered key so a front-service can discover
which fields to show. ``render_template`` is the **one canonical
rendering entry point**: it coerces raw ``pandas.DataFrame``/ndarray input into
a ``DataProvider``, resolves the template key or object to a recipe, merges
``mapping``/``coord``/``settings`` overrides on top of the recipe defaults, and
hands one ``BuildContext`` to the generator's unified build path. It returns
``list[Figure]`` — the old ``(specs, figures, legend_fig)`` tuple form lives in
the legacy path (``render_template_legacy``, ``15_wp5``).

This module never imports ``geodata`` or ``geochemmodel``.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Callable, Mapping

import numpy as np
import pandas as pd

from geofig_engine.core.coord import Coord, CoordCartesian
from geofig_engine.core.facet import Facet
from geofig_engine.core.iterator import DimensionIterator
from geofig_engine.core.layer import Layer
from geofig_engine.core.legend import resolve_legend_channels
from geofig_engine.core.spec import FigureSpec
from geofig_engine.engine.entry import render_template_legacy
from geofig_engine.engine.generator import build_recipe_specs
from geofig_engine.engine.recipe_plan import (
    BuildContext,
    ChildPlan,
    DerivedStep,
    SpecPlan,
)
from geofig_engine.provider import DataProvider, DataFrameProvider
from geofig_engine.renderers.matplotlib.legend import LegendAccumulator
from geofig_engine.engine.template_description import (
    TEMPLATE_DESCRIPTION_SCHEMA,
    TEMPLATE_DESCRIPTION_SCHEMA_VERSION,
    MappingField,
    TemplateDescription,
    description_from_builder,
    json_safe,
    normalize_template_description,
    validate_data_contract,
    validate_template_description,
)
from geofig_engine.templates.anp_agp import anp_agp_builder
from geofig_engine.templates.base import FigureTemplate
from geofig_engine.templates.bivariate import bivariate_builder
from geofig_engine.templates.boxplot_with_points import boxplot_with_points_builder
from geofig_engine.templates.dendrogram import dendrogram_builder
from geofig_engine.templates.histogram import histogram_builder
from geofig_engine.templates.isotope import isotope_builder
from geofig_engine.templates.nagph_nag import nagph_nag_builder
from geofig_engine.templates.npr_nnp import npr_nnp_builder
from geofig_engine.templates.particle_overlay import particle_overlay_builder
from geofig_engine.templates.pie import pie_builder
from geofig_engine.templates.piper import piper_builder
from geofig_engine.templates.radar import radar_builder
from geofig_engine.templates.site_map import site_map_builder
from geofig_engine.templates.stiff import stiff_builder
from geofig_engine.templates.timeseries import timeseries_builder
from geofig_engine.templates.triaxis import triaxis_builder


#: Stub channels native builders merge under a user mapping so registry keys
#: stay usable without one. Kept separate from ``legacy.py`` so adapter and
#: native paths can evolve independently.
DEFAULT_TEMPLATE_MAPPING: dict[str, str] = {"x": "x", "y": "y"}


@dataclass(frozen=True)
class TemplateRecipe:
    """Unified template recipe returned by every template builder.

    A recipe carries everything ``render_template`` needs to build specs:
    ``name`` (registry key), ``layers`` (Layer list), ``coord`` (the
    coordinate system), and ``default_settings`` (renderer defaults).
    ``mapping_consumed`` marks builders that already bound the user mapping
    into their layers/stats, so the generic override pass is skipped for them.
    Plan hooks (``derived`` / ``children`` / ``settings_from_data``) are
    optional; the seeded ``piper`` recipe uses ``derived`` and ``children``.
    Missing *required channels*
    are **not** validated here — that check happens lazily at spec-build time
    (see ``15_wp3`` / ``15_wp4``).
    """

    name: str
    layers: list[Layer] = field(default_factory=list)
    coord: Coord = field(default_factory=CoordCartesian)
    default_settings: dict[str, Any] = field(default_factory=dict)
    mapping_consumed: bool = False
    derived: tuple[DerivedStep, ...] = ()
    children: tuple[ChildPlan, ...] = ()
    settings_from_data: (
        Callable[[BuildContext, Mapping[str, pd.DataFrame]], Mapping[str, Any] | None]
        | None
    ) = None
    _plan: SpecPlan | None = field(default=None, repr=False, compare=False)


@dataclass(frozen=True)
class SpecRecipe:
    """Deprecated composite-recipe wrapper (removed no earlier than 1.0.0).

    Kept callable for builders that still return it; :func:`recipe_from`
    normalizes it into a :class:`TemplateRecipe` carrying a private
    :class:`~geofig_engine.engine.recipe_plan.SpecPlan`.
    """

    name: str
    default_settings: dict[str, Any]
    build_specs: Callable[
        [
            pd.DataFrame,
            dict[str, Any] | None,
            dict[str, Any] | None,
            Coord | None,
        ],
        list[FigureSpec],
    ]

    def __post_init__(self) -> None:
        warnings.warn(
            "SpecRecipe is deprecated and will be removed no earlier than "
            "geofig-engine 1.0.0; return a TemplateRecipe with a SpecPlan instead.",
            DeprecationWarning,
            stacklevel=2,
        )

    def to_recipe(self) -> TemplateRecipe:
        """Adapt this wrapper to the unified recipe class."""
        return TemplateRecipe(
            name=self.name,
            default_settings=dict(self.default_settings),
            _plan=SpecPlan(name=self.name, build_specs=self.build_specs),
        )


#: Public unified recipe type (``SpecRecipe`` is a deprecated compatibility shim).
Recipe = TemplateRecipe


def _is_recipe(obj: Any) -> bool:
    """Duck-typed recipe check (``name``/``layers``/``coord``/``default_settings``)."""
    if isinstance(obj, dict):
        return {"name", "layers", "coord", "default_settings"} <= set(obj)
    return all(
        hasattr(obj, attr) for attr in ("name", "layers", "coord", "default_settings")
    )


def _coerce_recipe(obj: Any) -> TemplateRecipe:
    """Build a :class:`TemplateRecipe` from a duck-typed recipe object/dict."""
    if isinstance(obj, Mapping):
        return TemplateRecipe(
            name=obj["name"],
            layers=list(obj.get("layers") or []),
            coord=obj.get("coord") or CoordCartesian(),
            default_settings=dict(obj.get("default_settings") or {}),
            mapping_consumed=bool(obj.get("mapping_consumed", False)),
        )
    return TemplateRecipe(
        name=obj.name,
        layers=list(getattr(obj, "layers", None) or []),
        coord=getattr(obj, "coord", None) or CoordCartesian(),
        default_settings=dict(getattr(obj, "default_settings", None) or {}),
        mapping_consumed=bool(getattr(obj, "mapping_consumed", False)),
    )


def recipe_from(template_or_recipe: Any) -> Recipe:
    """Normalize a recipe shape to the unified :class:`TemplateRecipe`.

    - ``TemplateRecipe`` instances pass through unchanged.
    - Deprecated ``SpecRecipe`` instances are adapted to a recipe carrying a
      private ``SpecPlan`` (the wrapper already warned at construction).
    - ``FigureTemplate`` objects are adapted (layers / coord / default settings
      / name are copied over).
    - Any other duck-typed recipe (e.g. a plain dict exposing
      ``name``/``layers``/``coord``/``default_settings``) is coerced.
    """
    if isinstance(template_or_recipe, TemplateRecipe):
        return template_or_recipe
    if isinstance(template_or_recipe, SpecRecipe):
        return template_or_recipe.to_recipe()
    if isinstance(template_or_recipe, FigureTemplate):
        return TemplateRecipe(
            name=template_or_recipe.name,
            layers=list(template_or_recipe.layers),
            coord=template_or_recipe.coord,
            default_settings=dict(template_or_recipe.default_settings),
        )
    if _is_recipe(template_or_recipe):
        return _coerce_recipe(template_or_recipe)
    raise TypeError(
        "Expected a TemplateRecipe, a deprecated SpecRecipe, a duck-typed "
        "recipe (name/layers/coord/default_settings), or a FigureTemplate; got "
        f"{type(template_or_recipe).__name__}"
    )


# Exported registry: template key → builder callable. Plain dict semantics;
# builders may accept mapping/settings overrides and return a recipe.
TEMPLATES: dict[str, Callable[..., Recipe]] = {}

#: Explicit description overrides registered via ``register_template``. Builder
#: declarations (``@template_metadata``) are read lazily; this map exists so a
#: downstream adapter can attach metadata to callables it does not own.
_TEMPLATE_DESCRIPTIONS: dict[str, TemplateDescription] = {}


def register_template(
    name: str,
    builder: Callable[..., Recipe],
    *,
    description: TemplateDescription | dict[str, Any] | None = None,
) -> None:
    """Register (or override) a template builder under ``name``.

    ``name`` must be a string and ``builder`` must be callable; anything else
    raises ``ValueError``. Overriding an existing key is allowed so downstream
    adapters (e.g. ``geochemmodel`` workflows) can register or replace keys
    without engine changes.

    ``description`` is optional metadata for ``describe_template``. A builder
    decorated with :func:`~geofig_engine.engine.template_description.template_metadata`
    is described without it. Re-registering a key without a description clears
    any previously registered description so stale metadata cannot survive an
    override.
    """
    if not isinstance(name, str):
        raise ValueError(f"template name must be a string, got {type(name).__name__}")
    if not callable(builder):
        raise ValueError(
            f"template builder for '{name}' must be callable, "
            f"got {type(builder).__name__}"
        )
    TEMPLATES[name] = builder
    if description is None:
        _TEMPLATE_DESCRIPTIONS.pop(name, None)
    else:
        _TEMPLATE_DESCRIPTIONS[name] = normalize_template_description(
            description, key=name
        )


def get_template(name: str) -> Callable[..., Recipe]:
    """Return the builder registered under ``name``.

    Unknown keys raise ``KeyError`` with a helpful message listing the
    available keys.
    """
    if name not in TEMPLATES:
        available = ", ".join(sorted(TEMPLATES)) or "(none registered)"
        raise KeyError(f"Unknown template key: '{name}'. Available keys: {available}")
    return TEMPLATES[name]


# ---------------------------------------------------------------------------
# Seed the registry (18.4): native layer + spec builders
# ---------------------------------------------------------------------------

TEMPLATES["bivariate"] = bivariate_builder
TEMPLATES["boxplot_with_points"] = boxplot_with_points_builder
TEMPLATES["dendrogram"] = dendrogram_builder
TEMPLATES["particle_overlay"] = particle_overlay_builder
TEMPLATES["site_map"] = site_map_builder
TEMPLATES["histogram"] = histogram_builder
TEMPLATES["pie"] = pie_builder
TEMPLATES["radar"] = radar_builder
TEMPLATES["timeseries"] = timeseries_builder
TEMPLATES["isotope"] = isotope_builder
TEMPLATES["npr_nnp"] = npr_nnp_builder
TEMPLATES["anp_agp"] = anp_agp_builder
TEMPLATES["nagph_nag"] = nagph_nag_builder
TEMPLATES["piper"] = piper_builder
TEMPLATES["stiff"] = stiff_builder
TEMPLATES["triaxis"] = triaxis_builder


# ---------------------------------------------------------------------------
# describe_template — data-free template contract for front services
# ---------------------------------------------------------------------------


def _description_envelope(
    payload: dict[str, Any],
    *,
    plural: bool = False,
) -> dict[str, Any]:
    """Wrap a descriptor (or catalog) in the versioned wire envelope."""
    from geofig_engine.serialize.dashboard import ENGINE_VERSION

    envelope: dict[str, Any] = {
        "schema": TEMPLATE_DESCRIPTION_SCHEMA,
        "schema_version": TEMPLATE_DESCRIPTION_SCHEMA_VERSION,
        "engine_version": ENGINE_VERSION,
        "templates" if plural else "template": payload,
    }
    validate_template_description(envelope)
    return envelope


def _infer_description_from_recipe(recipe: Any, key: str) -> TemplateDescription:
    """Best-effort contract for builders that do not declare metadata."""
    if getattr(recipe, "_plan", None) is not None:
        return TemplateDescription(
            name=key,
            summary="Composite spec recipe; no declarative layer mapping contract is available.",
            recipe="spec",
            complete=False,
            notes=(
                "Spec recipe builders must declare template_metadata to expose mapping "
                "fields; only data requirements can be inferred here.",
            ),
            capabilities={"iterators": False, "facet": False},
        )

    layers = (
        list(recipe.get("layers") or [])
        if isinstance(recipe, Mapping)
        else list(getattr(recipe, "layers", None) or [])
    )
    if not layers:
        return TemplateDescription(
            name=key,
            summary="Recipe exposes no layers; no mapping fields can be inferred.",
            complete=False,
            notes=("Register explicit template metadata for this builder.",),
        )

    consumed = _mapping_consumed(recipe)
    fields: dict[str, MappingField] = {}
    for index, layer in enumerate(layers):
        if isinstance(layer, Mapping):
            layer_mapping = dict(layer.get("mapping") or {})
            geom = layer.get("geom")
            geom_name = getattr(geom, "name", None) or str(index)
        else:
            layer_mapping = dict(getattr(layer, "mapping", None) or {})
            geom = getattr(layer, "geom", None)
            geom_name = getattr(geom, "name", None) or str(index)

        required = tuple(getattr(geom, "required_channels", None) or ())
        optional = tuple(getattr(geom, "optional_channels", None) or ())
        channels = list(required)
        channels.extend(channel for channel in optional if channel not in channels)
        channels.extend(
            channel for channel in sorted(layer_mapping) if channel not in channels
        )

        for channel in channels:
            is_required = channel in required
            existing = fields.get(channel)
            if existing is not None:
                if is_required and not existing.required:
                    fields[channel] = replace(existing, required=True)
                continue
            source = layer_mapping.get(channel)
            try:
                default = json_safe(source, f"mapping.{channel}.default")
            except TypeError:
                default = None
            fields[channel] = MappingField(
                key=channel,
                required=is_required,
                default=default,
                binding="column_or_value" if default is not None else "column",
                layer=geom_name,
                description="Inferred from recipe layer channels.",
            )

    notes = ["Inferred from recipe layers; declare template_metadata for an authoritative contract."]
    if consumed:
        notes.append(
            "Builder consumes the mapping itself; layer channels may be stat outputs "
            "rather than user-facing mapping fields."
        )
    return TemplateDescription(
        name=key,
        summary="Inferred mapping contract from recipe layers.",
        complete=not consumed,
        notes=tuple(notes),
        mapping_fields=tuple(fields.values()),
        allow_additional=True,
    )


def describe_template(template: str | Callable[..., Any] | Any) -> dict[str, Any]:
    """Return the versioned, JSON-safe mapping contract for one template.

    ``template`` is normally a registry key. Builder callables,
    :class:`TemplateRecipe` / :class:`SpecRecipe` objects, and
    :class:`~geofig_engine.templates.base.FigureTemplate` objects are also
    accepted. Declared metadata is returned without calling the builder;
    builders without metadata are invoked with no mapping/settings and
    described by best-effort recipe introspection.
    """
    declared: TemplateDescription | None = None
    key: str | None = None

    if isinstance(template, str):
        key = template
        builder = get_template(key)
        declared = _TEMPLATE_DESCRIPTIONS.get(key)
        if declared is None:
            declared = description_from_builder(builder, key=key)
    elif callable(template):
        builder = template
        key = getattr(template, "__name__", None)
        declared = description_from_builder(builder, key=key)
    else:
        recipe = recipe_from(template)
        key = getattr(recipe, "name", None) or "template"
        descriptor = _infer_description_from_recipe(recipe, key)
        payload = descriptor.to_dict(key)
        payload["source"] = "inferred"
        return _description_envelope(payload)

    if declared is None:
        recipe = recipe_from(builder(mapping=None, settings=None))
        descriptor = _infer_description_from_recipe(recipe, key or recipe.name)
    else:
        descriptor = declared

    payload = descriptor.to_dict(key or descriptor.name)
    payload["source"] = "declared" if declared is not None else "inferred"
    return _description_envelope(payload)


def describe_templates() -> dict[str, Any]:
    """Return a catalog of descriptions for every currently registered key."""
    payload = [
        describe_template(key)["template"] for key in sorted(TEMPLATES)
    ]
    return _description_envelope(payload, plural=True)


# ---------------------------------------------------------------------------
# render_template — canonical entry point
# ---------------------------------------------------------------------------


def _wrap_data(data: pd.DataFrame | DataProvider | np.ndarray) -> DataProvider:
    """Coerce the ``data`` input into a ``DataProvider``.

    - ``DataProvider`` instances pass through unchanged.
    - ``pd.DataFrame`` is wrapped in a ``DataFrameProvider``.
    - ``np.ndarray`` is wrapped in a frame with **string positional columns**
      (``"0"``, ``"1"``, ...) so provider mappings can address them — e.g. the
      dendrogram linkage matrix input.
    """
    if isinstance(data, DataProvider):
        return data
    if isinstance(data, pd.DataFrame):
        return DataFrameProvider(data)
    if isinstance(data, np.ndarray):
        n_cols = data.shape[1] if data.ndim >= 2 else 1
        frame = pd.DataFrame(
            data if data.ndim >= 2 else data.reshape(-1, 1),
            columns=[str(i) for i in range(n_cols)],
        )
        return DataFrameProvider(frame)
    raise TypeError(
        "data must be a pandas.DataFrame, a DataProvider, or an ndarray; "
        f"got {type(data).__name__}"
    )


def _apply_mapping_override(
    layers: list[Layer],
    mapping: dict[str, Any] | None,
    scoped_mapping: dict[str, dict[str, Any]] | None = None,
) -> list[Layer]:
    """Merge a user ``mapping`` over each recipe layer's mapping (per-layer).

    ``mapping`` holds canonical channels that apply to every layer already
    bound to that source. ``scoped_mapping`` maps a declared layer name to
    layer-specific channel overrides, used when the same canonical key is
    declared on more than one layer. A layer is matched to its declared name
    by ``layer.geom.name``.

    Only channels the layer already binds to a **data source** (a string
    reference) are remapped, so scalar-literal channels on annotation layers
    (e.g. the fixed zone text of the ARD ternary templates) are left intact —
    matching the legacy behaviour where the mapping is bound to the data
    layers only. Unmapped recipe channels are kept.
    """
    if not mapping and not scoped_mapping:
        return layers
    scoped_mapping = scoped_mapping or {}
    if scoped_mapping:
        layer_names = {
            getattr(getattr(layer, "geom", None), "name", None) for layer in layers
        }
        layer_names.discard(None)
        missing = sorted(set(scoped_mapping) - layer_names)
        if missing:
            available = ", ".join(sorted(layer_names)) or "(none)"
            raise ValueError(
                "mapping refers to unknown layer(s) "
                f"{', '.join(repr(name) for name in missing)}; available "
                f"layers: {available}"
            )
    overridden: list[Layer] = []
    for layer in layers:
        layer_mapping = dict(layer.mapping)
        for channel, source in (mapping or {}).items():
            if isinstance(layer_mapping.get(channel), str):
                layer_mapping[channel] = source
        layer_name = getattr(getattr(layer, "geom", None), "name", None)
        for channel, source in scoped_mapping.get(layer_name, {}).items():
            if isinstance(layer_mapping.get(channel), str):
                layer_mapping[channel] = source
        overridden.append(replace(layer, mapping=layer_mapping))
    return overridden


def _mapping_consumed(recipe: Any) -> bool:
    """Whether a recipe bound the user mapping itself (native legacy builders)."""
    if isinstance(recipe, dict):
        return bool(recipe.get("mapping_consumed", False))
    return bool(getattr(recipe, "mapping_consumed", False))


def _declared_description(
    key: str,
    builder: Callable[..., Recipe],
) -> TemplateDescription | None:
    """Return declared metadata for a registry key without calling its builder."""
    declared = _TEMPLATE_DESCRIPTIONS.get(key)
    if declared is None:
        declared = description_from_builder(builder, key=key)
    return declared


def _resolve_mapping(
    mapping: dict[str, Any] | None,
    description: TemplateDescription | None,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Resolve user keys to canonical and layer-scoped override maps.

    Canonical keys bind globally when they are unique across the template.
    Qualified keys (``layer.key``) and proxies select one declared field even
    when its canonical key is reused by another layer. A canonical key that is
    declared on more than one layer is ambiguous and must be qualified or
    addressed with one of its proxies.
    """
    if not mapping:
        return {}, {}
    if description is None or not description.mapping_fields:
        return dict(mapping), {}

    by_qualified: dict[str, MappingField] = {}
    by_canonical: dict[str, list[MappingField]] = {}
    by_proxy: dict[str, MappingField] = {}
    for field in description.mapping_fields:
        by_qualified[field.qualified_key] = field
        by_canonical.setdefault(field.key, []).append(field)
        for proxy in field.proxies:
            by_proxy[proxy] = field

    resolved: dict[str, tuple[MappingField, str, Any]] = {}
    global_mapping: dict[str, Any] = {}
    for key, source in mapping.items():
        field = by_proxy.get(key)
        if field is None:
            field = by_qualified.get(key)
        if field is None and key in by_canonical:
            candidates = by_canonical[key]
            if len(candidates) > 1:
                available = sorted(
                    name
                    for candidate in candidates
                    for name in (candidate.qualified_key, *candidate.proxies)
                )
                raise ValueError(
                    f"ambiguous mapping for canonical key {key!r}: it is "
                    "declared on multiple layers; supply a qualified key or "
                    f"proxy instead: {', '.join(available)}"
                )
            field = candidates[0]

        if field is None:
            accepted = sorted(
                {
                    name
                    for candidate in description.mapping_fields
                    for name in (candidate.qualified_key, candidate.key, *candidate.proxies)
                }
            )
            raise ValueError(
                f"unknown mapping key {key!r} for template "
                f"{description.name!r}; declared mapping keys: "
                + ", ".join(accepted)
            )

        previous = resolved.get(field.qualified_key)
        if previous is not None:
            raise ValueError(
                f"ambiguous mapping for field {field.qualified_key!r}: "
                f"{previous[1]!r} and {key!r} both target it; supply one key "
                "per field"
            )
        resolved[field.qualified_key] = (field, key, source)

    scoped_mapping: dict[str, dict[str, Any]] = {}
    for field, _, source in resolved.values():
        if len(by_canonical[field.key]) == 1:
            global_mapping[field.key] = source
            continue
        if field.layer is None:
            raise ValueError(
                f"mapping field {field.key!r} is declared more than once but "
                "has no layer to disambiguate it"
            )
        scoped_mapping.setdefault(field.layer, {})[field.key] = source
    return global_mapping, scoped_mapping


def _flat_mapping(
    global_mapping: dict[str, Any],
    scoped_mapping: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    """Flatten global and layer-scoped bindings for builder/spec recipes."""
    if not global_mapping and not scoped_mapping:
        return None
    flat = dict(global_mapping)
    for layer, channels in scoped_mapping.items():
        for key, source in channels.items():
            flat[f"{layer}.{key}"] = source
    return flat


def build_template_specs(
    data: pd.DataFrame | DataProvider | np.ndarray,
    template: str | FigureTemplate,
    mapping: dict[str, Any] | None = None,
    settings: dict[str, Any] | None = None,
    iterators: list[DimensionIterator] | None = None,
    facet: Facet | None = None,
    coord: Coord | None = None,
) -> list[FigureSpec]:
    """Build the resolved ``FigureSpec`` list for a template without rendering.

    Args:
        data: ``DataProvider`` (passed through), ``pd.DataFrame`` (wrapped in
            ``DataFrameProvider``), or an ndarray (wrapped in a frame with
            positional columns — e.g. dendrogram linkage matrices).
        template: Registry key (``str``) resolved via ``get_template`` and
            called with ``mapping``/``settings``, or a ``FigureTemplate`` /
            duck-typed recipe adapted via ``recipe_from``.
        mapping: Per-layer mapping override, merged over the recipe layers for
            templates that do not consume it themselves. Declared canonical
            keys, layer-qualified keys, and proxies are resolved before the
            builder is called.
        settings: User settings merged on top of the recipe defaults (and
            passed to key builders as flat template-specific knobs).
        iterators: Optional dimension iterators for multi-figure expansion.
            Unsupported when the template declares ``iterators: False`` (for
            example ``piper`` / ``stiff``).
        facet: Optional facet spec; stamped on each spec for renderer-side
            panel expansion. Unsupported when the template declares
            ``facet: False``.
        coord: Overrides the recipe coord when given.

    Returns:
        ``list[FigureSpec]`` — one validated spec per iterator combination.
        A registry-key build stamps the key on each top-level spec and its
        children; a direct recipe keeps ``"custom"``.

    Raises:
        KeyError: Unknown template key (message lists the available keys).
        TypeError: Unsupported ``data`` or ``template`` type.
        ValueError: Unsupported ``iterators`` / ``facet`` for the template's
            declared capabilities, or missing required channels at spec-build
            time (informative message, not a traceback into generator
            internals).
    """
    # 1. Coerce data → provider
    provider = _wrap_data(data)

    # 2. Resolve template → unified recipe. Declared canonical, qualified, and
    #    proxy keys are resolved before a key builder sees them so
    #    mapping_consumed builders bind canonical channels themselves.
    effective_mapping = mapping
    global_mapping: dict[str, Any] | None = mapping
    scoped_mapping: dict[str, dict[str, Any]] = {}
    declared: TemplateDescription | None = None
    template_key: str | None = None
    stamp_name: str | None = None
    if isinstance(template, str):
        template_key = template
        stamp_name = template
        builder = get_template(template)
        declared = _declared_description(template, builder)
        global_mapping, scoped_mapping = _resolve_mapping(mapping, declared)
        effective_mapping = _flat_mapping(global_mapping, scoped_mapping)
        recipe = recipe_from(builder(mapping=effective_mapping, settings=settings))
    else:
        recipe = recipe_from(template)
        template_key = getattr(recipe, "name", None)

    # 3. Capability errors come from declared metadata (or the inferred
    #    contract), never from the recipe type.
    capabilities = (
        dict(declared.capabilities)
        if declared is not None
        else dict(
            _infer_description_from_recipe(
                recipe, template_key or recipe.name
            ).capabilities
        )
    )
    if iterators and not capabilities.get("iterators", True):
        raise ValueError(
            f"Unsupported combination: 'iterators' are not supported for "
            f"template '{template_key or recipe.name}' (declared capability)"
        )
    if facet is not None and not capabilities.get("facet", True):
        raise ValueError(
            f"Unsupported combination: 'facet' is not supported for template "
            f"'{template_key or recipe.name}' (declared capability)"
        )

    # 3b. Enforce declared data requirements (e.g. stiff's one-row contract)
    # through the shared metadata validator before any builder-specific work.
    if declared is not None:
        validate_data_contract(
            provider.expand(None)[0][0], declared, key=template_key
        )

    # 4. Merge user overrides with recipe defaults. Native builders already
    #    bound the mapping into their stats/layers, so skip the generic pass.
    merged_settings = {**recipe.default_settings, **(settings or {})}
    final_coord = coord if coord is not None else recipe.coord
    if recipe._plan is None:
        recipe_mapping = None if recipe.mapping_consumed else global_mapping
        recipe = replace(
            recipe,
            layers=_apply_mapping_override(
                recipe.layers, recipe_mapping, scoped_mapping
            ),
        )

    # 5. Build one context and delegate to the single generator build path.
    if isinstance(iterators, DimensionIterator):
        iterators = [iterators]
    context = BuildContext(
        provider=provider,
        mapping=dict(effective_mapping or {}),
        settings=merged_settings,
        coord=final_coord,
        iterators=tuple(iterators) if iterators else None,
        facet=facet,
    )
    return build_recipe_specs(recipe, context, template_name=stamp_name)


def render_template(
    data: pd.DataFrame | DataProvider,
    template: str | FigureTemplate,
    mapping: dict[str, Any] | None = None,
    settings: dict[str, Any] | None = None,
    iterators: list[DimensionIterator] | None = None,
    facet: Facet | None = None,
    coord: Coord | None = None,
    savedir: str | Path | None = None,
    renderer_name: str = "matplotlib",
) -> list[Any]:
    """Render a template to a list of figures (canonical Phase 15 entry).

    Spec construction is delegated to :func:`build_template_specs`; this entry
    point adds renderer dispatch, rendering, the optional legend figure, and
    optional persistence using the renderer's own file format.

    Args:
        data: ``DataProvider`` (passed through), ``pd.DataFrame`` (wrapped in
            ``DataFrameProvider``), or an ndarray (wrapped in a frame with
            positional columns — e.g. dendrogram linkage matrices).
        template: Registry key (``str``) resolved via ``get_template`` and
            called with ``mapping``/``settings``, or a ``FigureTemplate`` /
            duck-typed recipe adapted via ``recipe_from``.
        mapping: Per-layer mapping override, merged over the recipe layers for
            templates that do not consume it themselves. Declared canonical
            keys, layer-qualified keys, and proxies are resolved before the
            builder is called.
        settings: User settings merged on top of the recipe defaults (and
            passed to key builders as flat template-specific knobs).
        iterators: Optional dimension iterators for multi-figure expansion.
            Unsupported when the template declares ``iterators: False`` (for
            example ``piper`` / ``stiff``).
        facet: Optional facet spec; splits the data into panels within a
            single figure (renderer-side). One figure per iterator
            combination, each containing the full facet panel grid.
            Unsupported when the template declares ``facet: False``.
        coord: Overrides the recipe coord when given.
        savedir: If provided, each figure is persisted using the legacy naming
            convention (zero-padded index + iterator key parts) with the
            renderer's ``default_suffix`` (``.png`` for matplotlib, ``.html``
            for Bokeh). A ``legend<suffix>`` file is written only when the
            renderer exposes ``render_legend`` and it returns a figure.
        renderer_name: Registry key resolved via ``get_renderer`` —
            ``"matplotlib"`` (default) or the optional ``"bokeh"`` backend.

    Returns:
        ``list[Figure]`` — the rendered backend figures (matplotlib figures or
        Bokeh models, depending on ``renderer_name``). ``specs`` and the
        legend figure are **not** returned here; they live in the legacy path
        (``render_template_legacy``, ``15_wp5``).

    Raises:
        KeyError: Unknown template key (message lists the available keys).
        TypeError: Unsupported ``data`` or ``template`` type.
        ValueError: Unknown ``renderer_name``, unsupported ``iterators`` /
            ``facet`` for the template's declared capabilities, or missing
            required channels at spec-build time (informative message, not a
            traceback into generator internals).
        ImportError: ``renderer_name="bokeh"`` without the optional extra.
    """
    specs = build_template_specs(
        data=data,
        template=template,
        mapping=mapping,
        settings=settings,
        iterators=iterators,
        facet=facet,
        coord=coord,
    )

    # Renderer dispatch (lazy Bokeh import inside the registry)
    from geofig_engine.renderers import get_renderer

    renderer = get_renderer(renderer_name)

    # Render
    figures = list(renderer.render_all(specs))

    # Optional legend artifact (matplotlib has one; Bokeh legends are native)
    accumulator = LegendAccumulator()
    for spec in specs:
        accumulator.add_from_spec(spec)
    legend_fig = (
        renderer.render_legend(accumulator)
        if hasattr(renderer, "render_legend")
        else None
    )
    include_legend = not specs or any(
        resolve_legend_channels(spec.settings.get("legend")) for spec in specs
    )

    # Optional persistence — legacy naming + optional legend artifact
    if savedir is not None:
        save_dir = Path(savedir)
        save_dir.mkdir(parents=True, exist_ok=True)
        suffix = getattr(renderer, "default_suffix", "png")
        for idx, (spec, fig) in enumerate(zip(specs, figures), start=1):
            parts = [str(idx).zfill(3)]
            for key in spec.iterator_key:
                val = spec.context.get(key, "unknown")
                parts.append(str(val))
            filename = "_".join(parts) + f".{suffix}"
            renderer.save(fig, save_dir / filename, spec.settings)
        if include_legend and legend_fig is not None:
            legend_settings = specs[-1].settings if specs else {}
            renderer.save(
                legend_fig, save_dir / f"legend.{suffix}", legend_settings
            )

    return figures