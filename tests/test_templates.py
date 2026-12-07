"""
Tests for FigEngine template classes.
"""

import importlib

import pytest
import pandas as pd

from geofig_engine.templates import (
    FigureTemplate,
    anp_agp,
    anp_agp_builder,
    bivariate,
    histogram,
    histogram_builder,
    isotope,
    isotope_builder,
    nagph_nag,
    nagph_nag_builder,
    npr_nnp,
    npr_nnp_builder,
    pie,
    pie_builder,
    radar,
    radar_builder,
    timeseries,
    timeseries_builder,
)
from geofig_engine.templates.histogram import HISTOGRAM_DEFAULTS
from geofig_engine.core.geom import GeomPoint, GeomLine, GeomFunctionLine, GeomBar, GeomArea, GeomText
from geofig_engine.core.layer import Layer
from geofig_engine.core.coord import CoordPolar
from geofig_engine.core.stat import StatIdentity, StatSum, StatRadar, StatPie
from geofig_engine.core.scale import ScaleContinuous, ScaleOrdinal
from geofig_engine.core.stat import StatIdentity


FACTORY_BUILDER_CASES = [
    (histogram, histogram_builder),
    (pie, pie_builder),
    (radar, radar_builder),
    (timeseries, timeseries_builder),
    (isotope, isotope_builder),
    (npr_nnp, npr_nnp_builder),
    (anp_agp, anp_agp_builder),
    (nagph_nag, nagph_nag_builder),
]


class TestFigureTemplate:
    def test_requires_at_least_one_layer(self):
        with pytest.raises(ValueError, match="at least one Layer"):
            FigureTemplate(layers=[])

    def test_requires_layer_instances(self):
        with pytest.raises(TypeError, match="Layer instances"):
            FigureTemplate(layers=["not_a_layer"])

    def test_defaults(self):
        template = FigureTemplate(layers=[Layer(geom=GeomPoint())])
        assert len(template.layers) == 1
        assert template.default_settings == {}
        assert template.coord.name == "cartesian"

    def test_custom_settings_and_coord(self):
        from geofig_engine.core.coord import CoordPolar
        template = FigureTemplate(
            layers=[Layer(geom=GeomPoint())],
            default_settings={"figsize": (8, 8)},
            coord=CoordPolar(),
        )
        assert template.default_settings["figsize"] == (8, 8)
        assert template.coord.name == "polar"


class TestBivariateFactory:
    def test_returns_template_with_geom_point(self):
        template = bivariate()
        assert isinstance(template, FigureTemplate)
        assert len(template.layers) == 1
        assert isinstance(template.layers[0].geom, GeomPoint)
        assert isinstance(template.layers[0].stat, StatIdentity)

    def test_with_mapping(self):
        mapping = {"x": "chem1", "y": "chem2", "color": "group"}
        template = bivariate(mapping=mapping)
        assert template.layers[0].mapping["x"] == "chem1"
        assert template.layers[0].mapping["color"] == "group"

    def test_with_scales(self):
        scales = {"x": ScaleContinuous(), "color": ScaleOrdinal(palette=["red", "blue"])}
        template = bivariate(scales=scales)
        assert template.layers[0].scales["x"].name == "continuous"

    def test_default_settings(self):
        template = bivariate()
        assert template.default_settings["figsize"] == (10, 6)
        assert template.default_settings["grid"] is True


class TestTimeseriesFactory:
    def test_returns_two_layers(self):
        template = timeseries()
        assert len(template.layers) == 2

    def test_first_layer_is_line(self):
        template = timeseries()
        assert isinstance(template.layers[0].geom, GeomLine)
        assert isinstance(template.layers[0].stat, StatIdentity)

    def test_second_layer_is_point(self):
        template = timeseries()
        assert isinstance(template.layers[1].geom, GeomPoint)
        assert isinstance(template.layers[1].stat, StatIdentity)

    def test_mapping_shared_across_layers(self):
        mapping = {"x": "date", "y": "value"}
        template = timeseries(mapping=mapping)
        for layer in template.layers:
            assert layer.mapping["x"] == "date"

    def test_default_settings(self):
        template = timeseries()
        assert "time_format" in template.default_settings


class TestIsotopeFactory:
    def test_default_returns_point_layer(self):
        template = isotope()
        assert isinstance(template.layers[-1].geom, GeomPoint)

    def test_with_mapping(self):
        mapping = {"x": "d18O", "y": "dD"}
        template = isotope(mapping=mapping)
        assert template.layers[-1].mapping["x"] == "d18O"

    def test_auto_filter_loads_function_layers(self):
        pytest.importorskip("geofig_engine.data")
        template = isotope(auto_filter=True)
        assert len(template.layers) >= 2
        for layer in template.layers[:-1]:
            assert isinstance(layer.geom, GeomFunctionLine)
        assert isinstance(template.layers[-1].geom, GeomPoint)

    def test_default_settings(self):
        template = isotope()
        assert template.default_settings["figsize"] == (10, 6)


class TestPieTemplate:
    def test_requires_x(self):
        with pytest.raises(ValueError, match="requires 'x'"):
            pie(mapping={"y": "val"})

    def test_radius_is_optional(self):
        t = pie(mapping={"x": "cat"})
        assert isinstance(t.layers[0].stat, StatPie)
        assert t.layers[0].stat.radius is None

    def test_layers_include_bar(self):
        t = pie(mapping={"x": "cat", "y": "val"})
        assert len(t.layers) == 1
        assert isinstance(t.layers[0].geom, GeomBar)
        assert isinstance(t.layers[0].stat, StatPie)

    def test_bar_layer_has_label_in_mapping(self):
        t = pie(mapping={"x": "cat", "y": "val"})
        assert "label" in t.layers[0].mapping
        assert t.layers[0].mapping["label"] == "label"
        assert t.layers[0].mapping["width"] == "width"
        assert t.layers[0].mapping["y"] == "y"

    def test_color_defaults_to_label_and_column_binds_group(self):
        default = pie(mapping={"x": "cat", "y": "val"})
        assert default.layers[0].mapping["color"] == "label"
        assert default.layers[0].stat.groups == ()

        grouped = pie(mapping={"x": "cat", "y": "val", "color": "grade"})
        assert grouped.layers[0].mapping["color"] == "grade"
        assert grouped.layers[0].stat.groups == ("grade",)

    def test_alpha_column_binds_group_in_precedence_order(self):
        t = pie(
            mapping={
                "x": "cat",
                "y": "val",
                "alpha": "opacity",
                "color": "grade",
            }
        )
        assert t.layers[0].mapping["alpha"] == "opacity"
        assert t.layers[0].stat.groups == ("grade", "opacity")

    def test_coord_is_polar(self):
        t = pie(mapping={"x": "cat", "y": "val"})
        assert isinstance(t.coord, CoordPolar)
        assert t.coord.theta == "x"

    def test_default_settings(self):
        t = pie(mapping={"x": "cat", "y": "val"})
        assert t.default_settings["figsize"] == (8, 8)
        assert t.default_settings["polar_tick_labels"] is True


class TestRadarTemplate:
    def test_requires_x_and_y(self):
        with pytest.raises(ValueError, match="requires 'x'"):
            radar(mapping={"x": "axis"})
        with pytest.raises(ValueError, match="requires 'x'"):
            radar(mapping={"y": "val"})

    def test_layers_include_line_and_area(self):
        t = radar(mapping={"x": "axis", "y": "val"})
        assert any(isinstance(l.geom, GeomArea) for l in t.layers)
        assert any(isinstance(l.geom, GeomLine) for l in t.layers)

    def test_fill_false_omits_area(self):
        t = radar(mapping={"x": "axis", "y": "val"}, fill=False)
        assert not any(isinstance(l.geom, GeomArea) for l in t.layers)
        assert any(isinstance(l.geom, GeomLine) for l in t.layers)

    def test_coord_is_polar(self):
        t = radar(mapping={"x": "axis", "y": "val"})
        assert isinstance(t.coord, CoordPolar)
        assert t.coord.theta == "x"

    def test_default_settings(self):
        t = radar(mapping={"x": "axis", "y": "val"})
        assert t.default_settings["figsize"] == (8, 8)


class TestLegacyAdapter:
    def test_wraps_factory_into_existing_template(self):
        from geofig_engine.engine.api import recipe_from
        from geofig_engine.templates import histogram
        from geofig_engine.templates.legacy import legacy_adapter

        with pytest.warns(DeprecationWarning, match="legacy_adapter"):
            recipe = recipe_from(legacy_adapter(histogram)(mapping={"x": "x"}))
        assert recipe.name == "histogram"
        assert len(recipe.layers) >= 1

    def test_forwards_factory_kwargs(self):
        from geofig_engine.engine.api import recipe_from
        from geofig_engine.templates import histogram
        from geofig_engine.templates.legacy import legacy_adapter

        with pytest.warns(DeprecationWarning, match="legacy_adapter"):
            recipe = recipe_from(
                legacy_adapter(histogram)(mapping={"x": "x"}, bins=5)
            )
        stat = recipe.layers[0].stat
        assert getattr(stat, "bins", None) == 5

    def test_merges_settings_into_recipe_defaults(self):
        from geofig_engine.engine.api import recipe_from
        from geofig_engine.templates import bivariate
        from geofig_engine.templates.legacy import legacy_adapter

        with pytest.warns(DeprecationWarning, match="legacy_adapter"):
            recipe = recipe_from(
                legacy_adapter(bivariate)(mapping={"x": "x", "y": "y"}, settings={"title": "T"})
            )
        assert recipe.default_settings["title"] == "T"

    def test_spec_builder_result_rejected_with_guidance(self):
        from geofig_engine.templates.legacy import legacy_adapter
        from geofig_engine.templates.stiff import plot_stiff

        with pytest.warns(DeprecationWarning, match="legacy_adapter"):
            with pytest.raises(TypeError, match="not registry-adaptable"):
                legacy_adapter(plot_stiff)()


class TestNativeBuilders:
    @pytest.mark.parametrize("factory,builder", FACTORY_BUILDER_CASES)
    def test_factory_delegates_to_native_builder(self, monkeypatch, factory, builder):
        mapping = {"x": "x", "y": "y"}
        module = importlib.import_module(builder.__module__)
        real_builder = getattr(module, builder.__name__)
        calls = []

        def recording_builder(**kwargs):
            calls.append(kwargs)
            return real_builder(**kwargs)

        monkeypatch.setattr(module, builder.__name__, recording_builder)
        template = factory(mapping=mapping)
        expected = real_builder(mapping=mapping, _legacy_factory=True)

        assert len(calls) == 1
        assert calls[0]["_legacy_factory"] is True
        assert isinstance(template, FigureTemplate)
        assert template.name == expected.name
        assert template.coord == expected.coord
        assert template.layers == expected.layers
        assert template.default_settings == expected.default_settings

    def test_histogram_builder_uses_declared_defaults(self):
        recipe = histogram_builder(mapping={"x": "x"})
        assert recipe.default_settings == HISTOGRAM_DEFAULTS

    def test_factory_keeps_required_mapping_validation(self):
        with pytest.raises(ValueError, match="requires 'x'"):
            histogram()
        # Registry builders fill the x/y stub so keys work mapping-free.
        recipe = histogram_builder()
        assert recipe.layers[0].stat.params["column"] == "x"
        assert recipe.mapping_consumed is True

    def test_builder_flat_settings_are_template_kwargs_and_defaults(self):
        recipe = histogram_builder(
            mapping={"x": "x"}, settings={"bins": 7, "title": "T"}
        )
        assert recipe.layers[0].stat.params["bins"] == 7
        assert recipe.default_settings["bins"] == 7
        assert recipe.default_settings["title"] == "T"
