"""Tests for the data-free template description API.

Covers the versioned envelope, declared contracts for every seeded key,
strict-JSON safety, registration/override semantics, and the clearly marked
inference fallback for builders without metadata.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import geofig_engine
from geofig_engine import TEMPLATES, describe_template, describe_templates, register_template
from geofig_engine.core.coord import CoordCartesian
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
    template_metadata,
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

    def test_validator_rejects_wrong_schema_version(self):
        payload = describe_template("bivariate")
        payload["schema_version"] = 2
        with pytest.raises(ValueError, match="schema_version"):
            validate_template_description(payload)


class TestDeclaredContracts:
    def test_every_seeded_key_is_declared_and_json_safe(self):
        for key in TEMPLATES:
            payload = describe_template(key)
            descriptor = payload["template"]
            assert descriptor["source"] == "declared"
            assert descriptor["complete"] is True
            json.dumps(payload, allow_nan=False)

    def test_catalog_lists_all_registered_keys_sorted(self):
        catalog = describe_templates()
        assert [item["key"] for item in catalog["templates"]] == sorted(TEMPLATES)
        json.dumps(catalog, allow_nan=False)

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

    def test_spec_recipes_publish_data_columns_without_layer_mappings(self):
        piper = describe_template("piper")["template"]
        assert piper["recipe"] == "spec"
        assert piper["capabilities"] == {"iterators": False, "facet": False}
        assert piper["data"]["requirements"][0]["source"].startswith("settings.")

        stiff = describe_template("stiff")["template"]
        assert stiff["recipe"] == "spec"
        assert stiff["data"]["requirements"][0]["row_count"] == {"exact": 1}
        assert not stiff["mapping"]["fields"]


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
