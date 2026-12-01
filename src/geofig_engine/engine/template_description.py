"""Machine-readable template descriptions for front-service consumers.

This module defines a small, versioned metadata contract that answers:
"what mapping fields does this template expose, and what data does it need?"
The contract is deliberately data-free and renderer-free: describing a template
never touches a provider, a Matplotlib figure, or the network.

Builders opt in with :func:`template_metadata`, which stores a normalized
:class:`TemplateDescription` on the builder. ``engine.api.describe_template``
reads that declaration first and only falls back to recipe introspection for
third-party builders that have no declaration.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field, is_dataclass
from enum import Enum
from typing import Any, Callable, Mapping

TEMPLATE_DESCRIPTION_SCHEMA = "geofig-engine/template-description"
TEMPLATE_DESCRIPTION_SCHEMA_VERSION = 3

_MAPPING_BINDINGS = frozenset({
    "column",
    "columns",
    "value",
    "column_or_value",
    "selector",
    "any",
})
_CARDINALITIES = frozenset({"one", "list", "any"})
_RECIPE_KINDS = frozenset({"template", "spec"})


def _label(key: str) -> str:
    return key.replace("_", " ").strip().title() or key


def _as_tuple(value: Any) -> tuple[Any, ...]:
    if value is None:
        return ()
    if isinstance(value, (str, bytes)):
        return (value,)
    if isinstance(value, Mapping):
        return (value,)
    try:
        return tuple(value)
    except TypeError:
        return (value,)


def _json_safe(value: Any, seam: str = "value") -> Any:
    """Return a strict-JSON-compatible copy or raise a clear ``TypeError``."""
    if isinstance(value, Enum):
        return _json_safe(value.value, seam)
    if is_dataclass(value) and not isinstance(value, type):
        if hasattr(value, "to_dict"):
            return _json_safe(value.to_dict(), seam)
        return _json_safe(
            {key: getattr(value, key) for key in getattr(value, "__dataclass_fields__", {})},
            seam,
        )
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise TypeError(f"non-finite number in template description at {seam}")
        return value
    if isinstance(value, Mapping):
        return {
            str(key): _json_safe(item, f"{seam}.{key}")
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [
            _json_safe(item, f"{seam}[{index}]")
            for index, item in enumerate(value)
        ]
    if callable(value):
        raise TypeError(f"callable in template description at {seam}")
    raise TypeError(
        f"unsupported {type(value).__name__} in template description at {seam}"
    )


def json_safe(value: Any, seam: str = "value") -> Any:
    """Public wrapper around the description payload normalizer."""
    return _json_safe(value, seam)


def _validate_string(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError(f"{name} must be a non-empty string")
    return value


def _validate_bool(value: Any, name: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{name} must be a bool")
    return value


def _validate_proxies(value: Any) -> tuple[str, ...]:
    proxies = tuple(
        _validate_string(item, "mapping proxy") for item in _as_tuple(value)
    )
    if len(set(proxies)) != len(proxies):
        raise ValueError("mapping proxy names must be unique within a field")
    return proxies


def _validate_mapping_field_collisions(fields: tuple[MappingField, ...]) -> None:
    pairs: dict[tuple[str | None, str], MappingField] = {}
    for field in fields:
        pair = (field.layer, field.key)
        if pair in pairs:
            raise ValueError(
                f"mapping field {field.key!r} on layer {field.layer!r} is "
                "declared more than once; (layer, key) pairs must be unique "
                "across a template"
            )
        pairs[pair] = field

    qualified: dict[str, MappingField] = {}
    for field in fields:
        owner = qualified.get(field.qualified_key)
        if owner is not None:
            raise ValueError(
                f"mapping qualified key {field.qualified_key!r} collides with "
                f"field {owner.key!r} on layer {owner.layer!r}; qualified keys "
                "must be unique across a template"
            )
        qualified[field.qualified_key] = field

    canonical: dict[str, list[MappingField]] = {}
    for field in fields:
        canonical.setdefault(field.key, []).append(field)

    for field in fields:
        owner = qualified.get(field.key)
        if owner is not None and owner is not field:
            raise ValueError(
                f"mapping canonical key {field.key!r} collides with qualified "
                f"key {field.key!r} on field {owner.key!r} (layer "
                f"{owner.layer!r}); mapping keys must not be ambiguous"
            )

    proxies: dict[str, MappingField] = {}
    for field in fields:
        for proxy in field.proxies:
            owner = proxies.get(proxy)
            if owner is not None:
                raise ValueError(
                    f"mapping proxy {proxy!r} collides with proxy on field "
                    f"{owner.key!r}; mapping keys and proxies must be unique "
                    "across a template"
                )
            if proxy in canonical:
                owner_field = canonical[proxy][0]
                raise ValueError(
                    f"mapping proxy {proxy!r} collides with canonical key "
                    f"{proxy!r} on field {owner_field.key!r}; mapping keys and "
                    "proxies must be unique across a template"
                )
            if proxy in qualified:
                owner_field = qualified[proxy]
                raise ValueError(
                    f"mapping proxy {proxy!r} collides with qualified key "
                    f"{proxy!r} on field {owner_field.key!r}; mapping keys and "
                    "proxies must be unique across a template"
                )
            proxies[proxy] = field


@dataclass(frozen=True)
class MappingField:
    """One user-facing key accepted by ``render_template(mapping=...)``."""

    key: str
    label: str = ""
    required: bool = False
    default: Any = None
    binding: str = "column"
    cardinality: str = "one"
    accepted_types: tuple[str, ...] = ()
    candidates: tuple[str, ...] = ()
    description: str = ""
    layer: str | None = None
    proxies: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _validate_string(self.key, "mapping field key")
        _validate_bool(self.required, "mapping field required")
        if self.binding not in _MAPPING_BINDINGS:
            raise ValueError(
                f"invalid mapping binding {self.binding!r}; "
                f"expected one of {sorted(_MAPPING_BINDINGS)}"
            )
        if self.cardinality not in _CARDINALITIES:
            raise ValueError(
                f"invalid mapping cardinality {self.cardinality!r}; "
                f"expected one of {sorted(_CARDINALITIES)}"
            )
        object.__setattr__(self, "label", self.label or _label(self.key))
        object.__setattr__(
            self,
            "accepted_types",
            tuple(_validate_string(item, "accepted type") for item in _as_tuple(self.accepted_types)),
        )
        object.__setattr__(
            self,
            "candidates",
            tuple(_validate_string(item, "candidate") for item in _as_tuple(self.candidates)),
        )
        object.__setattr__(self, "default", _json_safe(self.default, f"mapping.{self.key}.default"))
        object.__setattr__(self, "proxies", _validate_proxies(self.proxies))
        if self.layer is not None:
            _validate_string(self.layer, "mapping field layer")

    @property
    def qualified_key(self) -> str:
        """Layer-qualified binding key (``layer.key``), or the canonical key."""
        return f"{self.layer}.{self.key}" if self.layer else self.key

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "qualified_key": self.qualified_key,
            "label": self.label,
            "required": self.required,
            "default": self.default,
            "binding": self.binding,
            "cardinality": self.cardinality,
            "accepted_types": list(self.accepted_types),
            "candidates": list(self.candidates),
            "description": self.description,
            "layer": self.layer,
            "proxies": list(self.proxies),
        }


@dataclass(frozen=True)
class DataRequirement:
    """A provider-frame column or shape requirement, distinct from mapping keys."""

    key: str
    required: bool = True
    columns: tuple[str, ...] = ()
    candidates: tuple[str, ...] = ()
    shape: str | None = None
    row_count: Mapping[str, int | None] | None = None
    source: str = "fixed"
    description: str = ""

    def __post_init__(self) -> None:
        _validate_string(self.key, "data requirement key")
        _validate_bool(self.required, "data requirement required")
        object.__setattr__(
            self,
            "columns",
            tuple(_validate_string(item, "column") for item in _as_tuple(self.columns)),
        )
        object.__setattr__(
            self,
            "candidates",
            tuple(_validate_string(item, "candidate") for item in _as_tuple(self.candidates)),
        )
        _validate_string(self.source, "data requirement source")
        if self.row_count is not None:
            normalized = _json_safe(self.row_count, f"data.{self.key}.row_count")
            if not isinstance(normalized, dict):
                raise ValueError(f"data.{self.key}.row_count must be a dict")
            object.__setattr__(self, "row_count", normalized)

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "required": self.required,
            "columns": list(self.columns),
            "candidates": list(self.candidates),
            "shape": self.shape,
            "row_count": dict(self.row_count) if self.row_count is not None else None,
            "source": self.source,
            "description": self.description,
        }


@dataclass(frozen=True)
class SettingField:
    """Reserved shape for future machine-readable renderer/template settings."""

    key: str
    label: str = ""
    default: Any = None
    binding: str = "value"
    options: tuple[Any, ...] = ()
    required: bool = False
    description: str = ""

    def __post_init__(self) -> None:
        _validate_string(self.key, "setting field key")
        _validate_bool(self.required, "setting field required")
        object.__setattr__(self, "label", self.label or _label(self.key))
        object.__setattr__(self, "default", _json_safe(self.default, f"settings.{self.key}.default"))
        object.__setattr__(
            self,
            "options",
            tuple(_json_safe(item, f"settings.{self.key}.options") for item in _as_tuple(self.options)),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "default": self.default,
            "binding": self.binding,
            "options": list(self.options),
            "required": self.required,
            "description": self.description,
        }


@dataclass(frozen=True)
class TemplateDescription:
    """Complete declarative contract for one registered template key."""

    name: str
    summary: str = ""
    recipe: str = "template"
    complete: bool = True
    notes: tuple[str, ...] = ()
    mapping_fields: tuple[MappingField, ...] = ()
    allow_additional: bool = True
    data_kind: str = "frame"
    data_requirements: tuple[DataRequirement, ...] = ()
    data_row_count: Mapping[str, int | None] | None = None
    setting_fields: tuple[SettingField, ...] = ()
    capabilities: Mapping[str, bool] = field(
        default_factory=lambda: {"iterators": True, "facet": True}
    )

    def __post_init__(self) -> None:
        _validate_string(self.name, "template name")
        if self.recipe not in _RECIPE_KINDS:
            raise ValueError(
                f"invalid recipe kind {self.recipe!r}; expected one of {sorted(_RECIPE_KINDS)}"
            )
        _validate_bool(self.complete, "template complete")
        _validate_bool(self.allow_additional, "template allow_additional")
        _validate_string(self.data_kind, "template data kind")
        object.__setattr__(
            self,
            "notes",
            tuple(_validate_string(item, "note") for item in _as_tuple(self.notes)),
        )
        object.__setattr__(self, "mapping_fields", tuple(self.mapping_fields))
        _validate_mapping_field_collisions(self.mapping_fields)
        object.__setattr__(self, "data_requirements", tuple(self.data_requirements))
        object.__setattr__(self, "setting_fields", tuple(self.setting_fields))
        if self.data_row_count is not None:
            normalized = _json_safe(self.data_row_count, "template.data.row_count")
            if not isinstance(normalized, dict):
                raise ValueError("template.data.row_count must be a dict")
            object.__setattr__(self, "data_row_count", normalized)
        caps = _json_safe(self.capabilities, "template.capabilities")
        if not isinstance(caps, dict) or not all(isinstance(v, bool) for v in caps.values()):
            raise ValueError("template.capabilities must map string keys to bool values")
        object.__setattr__(self, "capabilities", caps)

    def to_dict(self, key: str | None = None) -> dict[str, Any]:
        """Return a stable, JSON-safe descriptor dict."""
        return {
            "key": key or self.name,
            "name": self.name,
            "recipe": self.recipe,
            "summary": self.summary,
            "complete": self.complete,
            "notes": list(self.notes),
            "mapping": {
                "allow_additional": self.allow_additional,
                "fields": [item.to_dict() for item in self.mapping_fields],
            },
            "data": {
                "kind": self.data_kind,
                "requirements": [item.to_dict() for item in self.data_requirements],
                "row_count": dict(self.data_row_count) if self.data_row_count is not None else None,
            },
            "settings": {
                "fields": [item.to_dict() for item in self.setting_fields],
            },
            "capabilities": dict(self.capabilities),
        }


def mapping_field(
    key: str,
    *,
    label: str = "",
    required: bool = False,
    default: Any = None,
    binding: str = "column",
    cardinality: str = "one",
    accepted_types: tuple[str, ...] | list[str] = (),
    candidates: tuple[str, ...] | list[str] = (),
    description: str = "",
    layer: str | None = None,
    proxies: str | tuple[str, ...] | list[str] = (),
) -> MappingField:
    """Convenience constructor for :class:`MappingField`."""
    return MappingField(
        key=key,
        label=label,
        required=required,
        default=default,
        binding=binding,
        cardinality=cardinality,
        accepted_types=accepted_types,
        candidates=candidates,
        description=description,
        layer=layer,
        proxies=proxies,
    )


def data_requirement(
    key: str,
    *,
    required: bool = True,
    columns: tuple[str, ...] | list[str] = (),
    candidates: tuple[str, ...] | list[str] = (),
    shape: str | None = None,
    row_count: Mapping[str, int | None] | None = None,
    source: str = "fixed",
    description: str = "",
) -> DataRequirement:
    """Convenience constructor for :class:`DataRequirement`."""
    return DataRequirement(
        key=key,
        required=required,
        columns=columns,
        candidates=candidates,
        shape=shape,
        row_count=row_count,
        source=source,
        description=description,
    )


def _normalize_mapping_field(value: Any) -> MappingField:
    if isinstance(value, MappingField):
        return value
    if not isinstance(value, Mapping):
        raise TypeError(f"mapping field must be a MappingField or dict, got {type(value).__name__}")
    allowed = set(MappingField.__dataclass_fields__)
    unknown = set(value) - allowed
    if unknown:
        raise ValueError(f"unknown mapping field key(s): {', '.join(sorted(unknown))}")
    return MappingField(**dict(value))


def _normalize_data_requirement(value: Any) -> DataRequirement:
    if isinstance(value, DataRequirement):
        return value
    if not isinstance(value, Mapping):
        raise TypeError(
            f"data requirement must be a DataRequirement or dict, got {type(value).__name__}"
        )
    allowed = set(DataRequirement.__dataclass_fields__)
    unknown = set(value) - allowed
    if unknown:
        raise ValueError(f"unknown data requirement key(s): {', '.join(sorted(unknown))}")
    return DataRequirement(**dict(value))


def _normalize_setting_field(value: Any) -> SettingField:
    if isinstance(value, SettingField):
        return value
    if not isinstance(value, Mapping):
        raise TypeError(f"setting field must be a SettingField or dict, got {type(value).__name__}")
    allowed = set(SettingField.__dataclass_fields__)
    unknown = set(value) - allowed
    if unknown:
        raise ValueError(f"unknown setting field key(s): {', '.join(sorted(unknown))}")
    return SettingField(**dict(value))


def normalize_template_description(
    value: Any,
    *,
    key: str | None = None,
) -> TemplateDescription:
    """Normalize a ``TemplateDescription`` or wire-shaped dict."""
    if isinstance(value, TemplateDescription):
        return value
    if not isinstance(value, Mapping):
        raise TypeError(
            "template description must be a TemplateDescription or dict, "
            f"got {type(value).__name__}"
        )

    data = dict(value)
    nested_mapping = data.pop("mapping", None)
    if isinstance(nested_mapping, Mapping):
        if "fields" in nested_mapping:
            data.setdefault("mapping_fields", nested_mapping["fields"])
        if "allow_additional" in nested_mapping:
            data.setdefault("allow_additional", nested_mapping["allow_additional"])

    nested_data = data.pop("data", None)
    if isinstance(nested_data, Mapping):
        for source_key, target_key in (
            ("kind", "data_kind"),
            ("requirements", "data_requirements"),
            ("row_count", "data_row_count"),
        ):
            if source_key in nested_data:
                data.setdefault(target_key, nested_data[source_key])

    nested_settings = data.pop("settings", None)
    if isinstance(nested_settings, Mapping) and "fields" in nested_settings:
        data.setdefault("setting_fields", nested_settings["fields"])

    if not isinstance(data.get("name"), str) or not data["name"]:
        data["name"] = key or "template"

    allowed = set(TemplateDescription.__dataclass_fields__)
    unknown = set(data) - allowed
    if unknown:
        raise ValueError(f"unknown template description key(s): {', '.join(sorted(unknown))}")

    for field_name, normalizer in (
        ("mapping_fields", _normalize_mapping_field),
        ("data_requirements", _normalize_data_requirement),
        ("setting_fields", _normalize_setting_field),
    ):
        if field_name in data:
            data[field_name] = tuple(normalizer(item) for item in _as_tuple(data[field_name]))

    return TemplateDescription(**data)


def template_metadata(
    *,
    name: str | None = None,
    summary: str = "",
    recipe: str = "template",
    complete: bool = True,
    notes: tuple[str, ...] | list[str] = (),
    mapping_fields: tuple[Any, ...] | list[Any] = (),
    allow_additional: bool = True,
    data_kind: str = "frame",
    data_requirements: tuple[Any, ...] | list[Any] = (),
    data_row_count: Mapping[str, int | None] | None = None,
    setting_fields: tuple[Any, ...] | list[Any] = (),
    capabilities: Mapping[str, bool] | None = None,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Attach declarative template metadata to a registry builder.

    Downstream builders that cannot be decorated can pass the same payload to
    ``register_template(..., description=...)`` instead.
    """
    payload: dict[str, Any] = {
        "name": name,
        "summary": summary,
        "recipe": recipe,
        "complete": complete,
        "notes": notes,
        "mapping_fields": mapping_fields,
        "allow_additional": allow_additional,
        "data_kind": data_kind,
        "data_requirements": data_requirements,
        "data_row_count": data_row_count,
        "setting_fields": setting_fields,
        "capabilities": capabilities
        if capabilities is not None
        else {"iterators": recipe != "spec", "facet": recipe != "spec"},
    }
    payload = {key: value for key, value in payload.items() if value is not None}

    def decorate(builder: Callable[..., Any]) -> Callable[..., Any]:
        registry_name = name or getattr(builder, "__name__", "template")
        metadata = normalize_template_description(payload, key=registry_name)
        try:
            setattr(builder, "__geofig_template_metadata__", metadata)
        except (AttributeError, TypeError) as exc:
            raise TypeError(
                "builder does not support attached template metadata; "
                "pass description= to register_template instead"
            ) from exc
        return builder

    return decorate


def description_from_builder(
    builder: Callable[..., Any],
    *,
    key: str | None = None,
) -> TemplateDescription | None:
    """Return metadata attached by :func:`template_metadata`, if present."""
    metadata = getattr(builder, "__geofig_template_metadata__", None)
    if metadata is None:
        return None
    if isinstance(metadata, TemplateDescription):
        return metadata
    return normalize_template_description(metadata, key=key)


def validate_data_contract(
    frame: Any,
    description: TemplateDescription,
    *,
    key: str | None = None,
) -> None:
    """Enforce the row-count constraints declared by a template description.

    The renderer-independent validator is shared by every registered template
    key; it no-ops for descriptions that declare no row-count contract.
    """
    label = key or description.name
    rows = len(frame)
    constraints: list[tuple[str, Mapping[str, int | None]]] = []
    if description.data_row_count:
        constraints.append(("data.row_count", description.data_row_count))
    for requirement in description.data_requirements:
        if requirement.row_count:
            constraints.append(
                (
                    f"data.requirements.{requirement.key}.row_count",
                    requirement.row_count,
                )
            )

    for path, declared in constraints:
        exact = declared.get("exact")
        minimum = declared.get("min")
        maximum = declared.get("max")
        if exact is not None and rows != exact:
            raise ValueError(
                f"Data contract violation for template '{label}': {path} "
                f"requires exactly {exact} row(s); got {rows}"
            )
        if minimum is not None and rows < minimum:
            raise ValueError(
                f"Data contract violation for template '{label}': {path} "
                f"requires at least {minimum} row(s); got {rows}"
            )
        if maximum is not None and rows > maximum:
            raise ValueError(
                f"Data contract violation for template '{label}': {path} "
                f"requires at most {maximum} row(s); got {rows}"
            )


def _validate_descriptor(descriptor: Any, seam: str) -> None:
    required_keys = {
        "key",
        "name",
        "recipe",
        "summary",
        "complete",
        "notes",
        "mapping",
        "data",
        "settings",
        "capabilities",
    }
    if not isinstance(descriptor, Mapping):
        raise ValueError(f"{seam} must be a dict")
    missing = required_keys - set(descriptor)
    if missing:
        raise ValueError(f"{seam} missing key(s): {', '.join(sorted(missing))}")
    if not isinstance(descriptor["key"], str) or not isinstance(descriptor["name"], str):
        raise ValueError(f"{seam}.key and {seam}.name must be strings")
    if descriptor["recipe"] not in _RECIPE_KINDS:
        raise ValueError(f"{seam}.recipe is invalid")
    if not isinstance(descriptor["complete"], bool):
        raise ValueError(f"{seam}.complete must be a bool")
    for key in ("mapping", "data", "settings", "capabilities"):
        if not isinstance(descriptor[key], Mapping):
            raise ValueError(f"{seam}.{key} must be a dict")
    mapping_section = descriptor["mapping"]
    if not isinstance(mapping_section.get("fields"), list):
        raise ValueError(f"{seam}.mapping.fields must be a list")
    if not isinstance(mapping_section.get("allow_additional"), bool):
        raise ValueError(f"{seam}.mapping.allow_additional must be a bool")
    for index, item in enumerate(mapping_section["fields"]):
        if not isinstance(item, Mapping) or not isinstance(item.get("key"), str):
            raise ValueError(f"{seam}.mapping.fields[{index}] is invalid")
        if not isinstance(item.get("required"), bool):
            raise ValueError(f"{seam}.mapping.fields[{index}].required must be a bool")
        proxies = item.get("proxies")
        if not isinstance(proxies, list) or not all(
            isinstance(proxy, str) and proxy for proxy in proxies
        ):
            raise ValueError(f"{seam}.mapping.fields[{index}].proxies must be a list of strings")
        qualified_key = item.get("qualified_key")
        if not isinstance(qualified_key, str) or not qualified_key:
            raise ValueError(
                f"{seam}.mapping.fields[{index}].qualified_key must be a non-empty string"
            )
    if not isinstance(descriptor["data"].get("requirements"), list):
        raise ValueError(f"{seam}.data.requirements must be a list")
    if not isinstance(descriptor["settings"].get("fields"), list):
        raise ValueError(f"{seam}.settings.fields must be a list")
    if not all(isinstance(value, bool) for value in descriptor["capabilities"].values()):
        raise ValueError(f"{seam}.capabilities values must be bools")


def validate_template_description(payload: Any) -> None:
    """Validate a template-description envelope and strict JSON compatibility."""
    if not isinstance(payload, Mapping):
        raise ValueError("template description envelope must be a dict")
    if payload.get("schema") != TEMPLATE_DESCRIPTION_SCHEMA:
        raise ValueError(f"unsupported template description schema: {payload.get('schema')!r}")
    version = payload.get("schema_version")
    if version != TEMPLATE_DESCRIPTION_SCHEMA_VERSION or isinstance(version, bool):
        raise ValueError(f"unsupported template description schema_version: {version!r}")
    if not isinstance(payload.get("engine_version"), str):
        raise ValueError("template description engine_version must be a string")

    if "template" in payload:
        _validate_descriptor(payload["template"], "template")
    elif "templates" in payload:
        templates = payload["templates"]
        if not isinstance(templates, list):
            raise ValueError("template description templates must be a list")
        for index, descriptor in enumerate(templates):
            _validate_descriptor(descriptor, f"templates[{index}]")
    else:
        raise ValueError("template description envelope must contain template or templates")

    try:
        json.dumps(payload, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"template description payload is not strict JSON: {exc}") from exc
