"""Tests for the data-free template description API.

Covers the versioned envelope, declared contracts for every seeded key,
strict-JSON safety, registration/override semantics, and the clearly marked
inference fallback for builders without metadata.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pandas as pd

import pytest

import geofig_engine
from geofig_engine import TEMPLATES, describe_template, describe_templates, register_template
from geofig_engine.core.coord import CoordCartesian, CoordPolar
from geofig_engine.core.geom import GeomPoint
from geofig_engine.core.layer import Layer
from geofig_engine.core.stat import StatIdentity
from geofig_engine.engine import api as api_module
from geofig_engine.engine import template_description as schema_module
from geofig_engine.engine.api import (
    SpecRecipe,
    TemplateRecipe,
    _TEMPLATE_DESCRIPTIONS,
)
from geofig_engine.engine.template_description import (
    TEMPLATE_DESCRIPTION_SCHEMA,
    TEMPLATE_DESCRIPTION_SCHEMA_VERSION,
    TemplateDescription,
    mapping_field,
    template_metadata,
    validate_data_contract,
    validate_template_description,
)
from geofig_engine.serialize.dashboard import ENGINE_VERSION


@pytest.fixture
def registry_snapshot():
    """Restore the global registry and description overrides after each test."""
    saved_templates = dict(TEMPLATES)
    saved_descriptions = dict(_TEMPLATE_DESCRIPTIONS)
    yield
    TEMPLATES.clear()
    TEMPLATES.update(saved_templates)
    _TEMPLATE_DESCRIPTIONS.clear()
    _TEMPLATE_DESCRIPTIONS.update(saved_descriptions)


def _fields(key: str) -> dict[str, dict]:
    return {
        item["key"]: item
        for item in describe_template(key)["template"]["mapping"]["fields"]
    }


EXPECTED_PROXIES: dict[str, dict[str, list[str]]] = {
    "pie": {"x": ["theta"], "y": ["r"]},
    "radar": {"x": ["theta"], "y": ["r"]},
    "isotope": {"x": ["d18O"], "y": ["dD", "deuterium"]},
    "timeseries": {"x": ["time", "date"], "y": ["value"]},
    "site_map": {"x": ["longitude", "lon", "easting"], "y": ["latitude", "lat", "northing"], "marker": ["shape"]},
    "boxplot_with_points": {"x": ["group"], "y": ["value"]},
    "histogram": {"x": ["value"]},
    "anp_agp": {"x": ["agp"], "y": ["anp"]},
    "npr_nnp": {"x": ["npr"], "y": ["nnp"]},
    "nagph_nag": {"x": ["nag_ph"], "y": ["nag"]},
    "particle_overlay": {
        "x": ["centroid_x"],
        "y": ["centroid_y"],
        "class": ["particle_class"],
        "area": ["particle_area"],
    },
    "triaxis": {"x": ["a"], "y": ["b"], "z": ["c"]},
}


def _simple_builder(name: str = "custom"):
    def builder(mapping=None, settings=None, **_):
        return TemplateRecipe(
            name=name,
            layers=[
                Layer(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    mapping={"x": "x", "y": "y"},
                )
            ],
            coord=CoordCartesian(),
        )

    return builder


class TestEnvelope:
    def test_exports_are_available_from_root(self):
        assert geofig_engine.describe_template is describe_template
        assert geofig_engine.describe_templates is describe_templates

    def test_envelope_is_versioned(self):
        payload = describe_template("bivariate")
        assert payload["schema"] == TEMPLATE_DESCRIPTION_SCHEMA
        assert payload["schema_version"] == TEMPLATE_DESCRIPTION_SCHEMA_VERSION
        assert payload["engine_version"] == ENGINE_VERSION
        assert payload["template"]["key"] == "bivariate"

    def test_schema_version_is_three(self):
        assert TEMPLATE_DESCRIPTION_SCHEMA_VERSION == 3

    def test_validator_rejects_wrong_schema_version(self):
        payload = describe_template("bivariate")
        payload["schema_version"] = TEMPLATE_DESCRIPTION_SCHEMA_VERSION - 1
        with pytest.raises(ValueError, match="schema_version"):
            validate_template_description(payload)


class TestMappingProxies:
    def test_mapping_field_proxies_default_and_normalization(self):
        field = mapping_field("x")
        assert field.proxies == ()
        assert field.to_dict()["proxies"] == []

        single = mapping_field("x", proxies="theta")
        assert single.proxies == ("theta",)

        multiple = mapping_field("x", proxies=["theta", "angle"])
        assert multiple.proxies == ("theta", "angle")
        assert multiple.to_dict()["proxies"] == ["theta", "angle"]
        json.dumps(multiple.to_dict(), allow_nan=False)

    @pytest.mark.parametrize(
        "proxies",
        ["", 3, ["theta", ""], ["theta", 3], ["theta", "theta"]],
    )
    def test_invalid_proxy_values_raise(self, proxies):
        with pytest.raises(ValueError, match="mapping proxy"):
            mapping_field("x", proxies=proxies)

    @pytest.mark.parametrize(
        "fields",
        [
            [mapping_field("x", proxies=("y",)), mapping_field("y")],
            [mapping_field("x", proxies=("angle",)), mapping_field("y", proxies=("angle",))],
            [mapping_field("x", proxies=("x",))],
        ],
    )
    def test_proxy_collisions_are_rejected_at_declaration(self, fields):
        with pytest.raises(ValueError, match="collides"):
            TemplateDescription(name="collision", mapping_fields=fields)

    def test_polar_templates_expose_proxies(self):
        for key in ("pie", "radar"):
            fields = _fields(key)
            assert fields["x"]["key"] == "x"
            assert fields["x"]["proxies"] == ["theta"]
            assert fields["y"]["key"] == "y"
            assert fields["y"]["proxies"] == ["r"]
            payload = describe_template(key)
            assert payload["template"]["source"] == "declared"
            assert payload["template"]["complete"] is True
            json.dumps(payload, allow_nan=False)

    def test_pie_declares_theta_radius_and_visual_channels(self):
        payload = describe_template("pie")
        descriptor = payload["template"]
        assert descriptor["mapping"]["allow_additional"] is False
        fields = _fields("pie")
        assert fields["x"]["required"] is True
        assert fields["x"]["default"] == "x"
        assert fields["x"]["proxies"] == ["theta"]
        assert fields["x"]["accepted_types"] == ["number", "category"]
        assert fields["y"]["required"] is False
        assert fields["y"]["default"] is None
        assert fields["y"]["proxies"] == ["r"]
        assert fields["color"]["binding"] == "column_or_value"
        assert fields["alpha"]["binding"] == "column_or_value"

    def test_exact_proxy_catalog(self):
        for descriptor in describe_templates()["templates"]:
            fields = {
                field["key"]: field["proxies"]
                for field in descriptor["mapping"]["fields"]
                if field["proxies"]
            }
            expected = EXPECTED_PROXIES.get(descriptor["key"], {})
            assert fields == expected, descriptor["key"]
            assert all(key in _fields(descriptor["key"]) for key in expected)
            json.dumps(describe_template(descriptor["key"]), allow_nan=False)

    def test_descriptor_validator_requires_proxy_lists(self):
        payload = describe_template("pie")
        payload["template"]["mapping"]["fields"][0].pop("proxies")
        with pytest.raises(ValueError, match="proxies"):
            validate_template_description(payload)

    def test_builder_without_metadata_has_no_inferred_proxies(self, registry_snapshot):
        def polar_builder(mapping=None, settings=None, **_):
            recipe = _simple_builder("polar_custom")(mapping, settings, **_)
            return replace(recipe, coord=CoordPolar(theta="x"))

        register_template("polar_custom", polar_builder)
        descriptor = describe_template("polar_custom")["template"]
        assert descriptor["source"] == "inferred"
        assert all(not field["proxies"] for field in descriptor["mapping"]["fields"])


class TestLayerScopedKeys:
    def test_qualified_key_defaults_to_canonical(self):
        field = mapping_field("x")
        assert field.qualified_key == "x"
        assert field.to_dict()["qualified_key"] == "x"

    def test_qualified_key_uses_declared_layer(self):
        field = mapping_field("x", layer="cation")
        assert field.qualified_key == "cation.x"
        payload = field.to_dict()
        assert payload["qualified_key"] == "cation.x"
        json.dumps(payload, allow_nan=False)

    def test_every_seeded_field_emits_qualified_key(self):
        for descriptor in describe_templates()["templates"]:
            for item in descriptor["mapping"]["fields"]:
                expected = (
                    f"{item['layer']}.{item['key']}"
                    if item["layer"]
                    else item["key"]
                )
                assert item["qualified_key"] == expected
        json.dumps(describe_templates(), allow_nan=False)

    def test_duplicate_canonical_keys_are_valid_across_layers(self):
        description = TemplateDescription(
            name="scoped",
            mapping_fields=[
                mapping_field("x", layer="cation"),
                mapping_field("x", layer="anion"),
            ],
        )
        assert [field.qualified_key for field in description.mapping_fields] == [
            "cation.x",
            "anion.x",
        ]

    @pytest.mark.parametrize(
        "fields, match",
        [
            (
                [
                    mapping_field("x", layer="cation"),
                    mapping_field("x", layer="cation"),
                ],
                "must be unique",
            ),
            (
                [
                    mapping_field("cation.x"),
                    mapping_field("x", layer="cation"),
                ],
                "qualified key",
            ),
            (
                [
                    mapping_field("x", layer="cation", proxies=("anion.x",)),
                    mapping_field("x", layer="anion"),
                ],
                "qualified key",
            ),
        ],
    )
    def test_scoped_collisions_are_rejected_at_declaration(self, fields, match):
        with pytest.raises(ValueError, match=match):
            TemplateDescription(name="collision", mapping_fields=fields)

    def test_descriptor_validator_requires_qualified_key(self):
        payload = describe_template("pie")
        payload["template"]["mapping"]["fields"][0].pop("qualified_key")
        with pytest.raises(ValueError, match="qualified_key"):
            validate_template_description(payload)


class TestDeclaredContracts:
    def test_every_seeded_key_is_declared_and_json_safe(self):
        for key in TEMPLATES:
            payload = describe_template(key)
            descriptor = payload["template"]
            assert descriptor["source"] == "declared"
            assert descriptor["recipe"] == "template"
            assert descriptor["complete"] is True
            json.dumps(payload, allow_nan=False)

    def test_catalog_lists_all_registered_keys_sorted(self):
        catalog = describe_templates()
        assert [item["key"] for item in catalog["templates"]] == sorted(TEMPLATES)
        json.dumps(catalog, allow_nan=False)

    def test_phase23_catalog_snapshot(self):
        catalog = describe_templates()

        assert catalog["schema_version"] == 3
        json.dumps(catalog, allow_nan=False)
        for key in TEMPLATES:
            descriptor = describe_template(key)["template"]
            assert descriptor["recipe"] == "template"
            assert descriptor["complete"] is True
            assert descriptor["capabilities"] == (
                {"iterators": False, "facet": False}
                if key in {"piper", "stiff"}
                else {"iterators": True, "facet": True}
            )
            json.dumps(describe_template(key), allow_nan=False)

    def test_bivariate_declares_required_xy_with_defaults(self):
        fields = _fields("bivariate")
        assert fields["x"]["required"] is True
        assert fields["x"]["default"] == "x"
        assert fields["x"]["binding"] == "column"
        assert fields["y"]["required"] is True
        assert fields["y"]["default"] == "y"
        assert "color" in fields

    def test_histogram_hides_stat_internal_channels(self):
        fields = _fields("histogram")
        assert fields["x"]["required"] is True
        assert "color" in fields
        assert "alpha" in fields
        assert "y" not in fields
        assert "width" not in fields

    def test_site_map_publishes_auto_detection_candidates(self):
        fields = _fields("site_map")
        assert fields["x"]["candidates"][0] == "longitude"
        assert fields["y"]["candidates"][0] == "latitude"
        assert "boundary" in fields
        assert "label" in fields

    def test_triaxis_exposes_canonical_xyz_with_abc_proxies(self):
        fields = _fields("triaxis")
        assert fields["x"]["key"] == "x"
        assert fields["x"]["proxies"] == ["a"]
        assert fields["y"]["key"] == "y"
        assert fields["y"]["proxies"] == ["b"]
        assert fields["z"]["key"] == "z"
        assert fields["z"]["proxies"] == ["c"]
        payload = describe_template("triaxis")
        assert payload["template"]["source"] == "declared"
        assert payload["template"]["complete"] is True
        json.dumps(payload, allow_nan=False)

    def test_piper_and_stiff_publish_data_columns_without_layer_mappings(self):
        piper = describe_template("piper")["template"]
        assert piper["recipe"] == "template"
        assert piper["complete"] is True
        assert piper["capabilities"] == {"iterators": False, "facet": False}
        assert piper["data"]["requirements"][0]["source"].startswith("settings.")
        assert [field["key"] for field in piper["mapping"]["fields"]] == [
            "color",
            "marker",
            "size",
            "alpha",
        ]

        stiff = describe_template("stiff")["template"]
        assert stiff["recipe"] == "template"
        assert stiff["complete"] is True
        assert stiff["data"]["row_count"] == {"exact": 1}
        assert stiff["data"]["requirements"][0]["row_count"] == {"exact": 1}
        assert not stiff["mapping"]["fields"]

    def test_shared_validator_enforces_declared_row_count(self):
        from geofig_engine.engine.api import _declared_description, get_template

        description = _declared_description(
            "stiff", get_template("stiff")
        )
        assert description is not None
        frame = pd.DataFrame({"ca": [1], "mg": [2], "na_k": [3],
                              "cl": [4], "hco3": [5], "so4": [6]})
        validate_data_contract(frame, description, key="stiff")
        with pytest.raises(
            ValueError, match="data.row_count requires exactly 1 row"
        ):
            validate_data_contract(
                pd.concat([frame, frame], ignore_index=True),
                description,
                key="stiff",
            )


class TestRegistryIntegration:
    def test_unknown_key_lists_available_keys(self):
        with pytest.raises(KeyError) as excinfo:
            describe_template("no_such_template")
        message = str(excinfo.value)
        assert "no_such_template" in message
        assert "bivariate" in message

    def test_registered_description_is_returned(self, registry_snapshot):
        register_template(
            "custom",
            _simple_builder(),
            description={
                "summary": "Custom declared contract.",
                "mapping_fields": [{"key": "x", "required": True, "default": "x"}],
            },
        )
        descriptor = describe_template("custom")["template"]
        assert descriptor["source"] == "declared"
        assert descriptor["summary"] == "Custom declared contract."
        assert descriptor["mapping"]["fields"][0]["key"] == "x"

    def test_decorator_can_infer_builder_name(self, registry_snapshot):
        @template_metadata(summary="Decorated without an explicit name.")
        def decorated_builder(mapping=None, settings=None, **_):
            return _simple_builder("decorated")(mapping, settings, **_)

        register_template("decorated", decorated_builder)
        descriptor = describe_template("decorated")["template"]
        assert descriptor["source"] == "declared"
        assert descriptor["name"] == "decorated_builder"
        assert descriptor["summary"] == "Decorated without an explicit name."

    def test_override_without_description_clears_stale_metadata(self, registry_snapshot):
        register_template(
            "custom",
            _simple_builder(),
            description={"summary": "Old contract."},
        )
        register_template("custom", _simple_builder())
        descriptor = describe_template("custom")["template"]
        assert descriptor["source"] == "inferred"
        assert descriptor["summary"] != "Old contract."

    def test_custom_builder_gets_inferred_description(self, registry_snapshot):
        register_template("custom", _simple_builder())
        descriptor = describe_template("custom")["template"]
        assert descriptor["source"] == "inferred"
        assert descriptor["complete"] is True
        fields = {item["key"]: item for item in descriptor["mapping"]["fields"]}
        assert fields["x"]["required"] is True
        assert fields["x"]["default"] == "x"

    def test_spec_recipe_inference_is_marked_incomplete(self, registry_snapshot):
        def spec_builder(mapping=None, settings=None, **_):
            return SpecRecipe(
                name="custom_spec",
                default_settings={},
                build_specs=lambda *args: [],
            )

        register_template("custom_spec", spec_builder)
        descriptor = describe_template("custom_spec")["template"]
        assert descriptor["source"] == "inferred"
        assert descriptor["recipe"] == "spec"
        assert descriptor["complete"] is False
        assert descriptor["notes"]

    def test_recipe_object_can_be_described(self):
        recipe = TemplateRecipe(
            name="direct",
            layers=[
                Layer(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    mapping={"x": "x", "y": "y"},
                )
            ],
            coord=CoordCartesian(),
        )
        descriptor = describe_template(recipe)["template"]
        assert descriptor["key"] == "direct"
        assert descriptor["source"] == "inferred"
        assert descriptor["mapping"]["fields"]


class TestNoUpstreamImports:
    @pytest.mark.parametrize("module", [api_module, schema_module])
    def test_no_upstream_imports_in_description_modules(self, module):
        source_path = Path(module.__file__)
        assert source_path.exists()
        source = source_path.read_text(encoding="utf-8")
        assert "import geodata" not in source
        assert "from geodata" not in source
        assert "import geochemmodel" not in source
        assert "from geochemmodel" not in source

    def test_description_modules_do_not_add_runtime_dependencies(self):
        source = Path(schema_module.__file__).read_text(encoding="utf-8")
        assert "import matplotlib" not in source
        assert "import pandas" not in source


class TestDeclaredPointChannels:
    @pytest.mark.parametrize(
        ("key", "layer", "channels"),
        [
            ("triaxis", "point", ("color", "marker", "size", "alpha")),
            ("boxplot_with_points", "point", ("marker", "size")),
            ("radar", "line", ("style", "width", "alpha")),
            (
                "site_map",
                "points",
                ("marker", "size", "alpha"),
            ),
            ("particle_overlay", "points", ("marker", "alpha")),
        ],
    )
    def test_channels_are_declared_on_their_layer(self, key, layer, channels):
        fields = _fields(key)
        for channel in channels:
            assert channel in fields
            assert fields[channel]["layer"] == layer
            assert fields[channel]["qualified_key"] == f"{layer}.{channel}"
            assert fields[channel]["binding"] == "column_or_value"

    def test_site_map_marker_proxy(self):
        assert _fields("site_map")["marker"]["proxies"] == ["shape"]

    def test_seeded_canonical_keys_are_unique_per_template(self):
        for descriptor in describe_templates()["templates"]:
            keys = [
                field["key"] for field in descriptor["mapping"]["fields"]
            ]
            assert len(keys) == len(set(keys)), descriptor["key"]
