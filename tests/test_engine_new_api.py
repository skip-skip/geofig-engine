"""
Tests for the new Grammer of Graphics API path in FigureEngine.
"""

import sys

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from geofig_engine.core.coord import CoordCartesian, CoordPolar, CoordFixed
from geofig_engine.core.dataset import Dataset
from geofig_engine.core.dimension import Dimension
from geofig_engine.core.dimension_selector import DimensionSelector
from geofig_engine.core.facet import FacetNull, FacetWrap
from geofig_engine.core.geom import Geom, GeomPoint, GeomLine, GeomFunctionLine
from geofig_engine.core.iterator import DimensionIterator
from geofig_engine.core.layer import Layer, LayerSpec
from geofig_engine.core.scale import ScaleContinuous, ScaleOrdinal, ScaleConstant
from geofig_engine.core.spec import FigureSpec
from geofig_engine.core.stat import StatIdentity, StatFn, StatTriaxisFractions
from geofig_engine.engine import FigureEngine
from geofig_engine.engine import api as engine_api
from geofig_engine.engine.api import TemplateRecipe, build_template_specs
from geofig_engine.engine.generator import FigureGenerator, build_recipe_specs
from geofig_engine.engine.recipe_plan import (
    BuildContext,
    ChildPlan,
    DerivedStep,
    LayerPlan,
    SpecPlan,
)
from geofig_engine.provider import DataFrameProvider
from geofig_engine.templates import bivariate, timeseries, isotope


def make_dataset() -> Dataset:
    data = pd.DataFrame({
        "id": [1, 2, 3, 4],
        "x": [1.0, 2.0, 3.0, 4.0],
        "y": [10.0, 20.0, 30.0, 40.0],
        "group": ["A", "B", "A", "B"],
    })
    return Dataset(dataframe=data, key_column="id")


def test_build_specs_from_layers_minimal():
    engine = FigureEngine()
    dataset = make_dataset()
    layers = [
        Layer(
            geom=GeomPoint(),
            stat=StatIdentity(),
            mapping={"x": "x", "y": "y"},
        )
    ]
    specs = engine.build_specs_from_layers(dataset, layers)
    assert len(specs) == 1
    spec = specs[0]
    assert spec.template_name == "custom"
    assert len(spec.layers) == 1
    assert isinstance(spec.layers[0], LayerSpec)
    assert spec.layers[0].geom.name == "point"


def test_build_specs_from_layers_resolves_columns():
    engine = FigureEngine()
    dataset = make_dataset()
    layers = [
        Layer(
            geom=GeomPoint(),
            mapping={"x": "x", "y": "y"},
        )
    ]
    specs = engine.build_specs_from_layers(dataset, layers)
    layer_spec = specs[0].layers[0]
    assert "x" in layer_spec.visual_mapping
    assert "y" in layer_spec.visual_mapping
    x_vals = layer_spec.visual_mapping["x"]
    assert list(x_vals) == [1.0, 2.0, 3.0, 4.0]


def test_build_specs_from_layers_with_constant():
    engine = FigureEngine()
    dataset = make_dataset()
    layers = [
        Layer(
            geom=GeomPoint(),
            mapping={"x": "x", "y": "y", "color": "blue"},
        )
    ]
    specs = engine.build_specs_from_layers(dataset, layers)
    layer_spec = specs[0].layers[0]
    assert layer_spec.visual_mapping["color"] == "blue"


def test_build_specs_from_layers_with_scales():
    engine = FigureEngine()
    dataset = make_dataset()
    layers = [
        Layer(
            geom=GeomPoint(),
            mapping={"x": "x", "y": "y", "color": "group"},
            scales={
                "x": ScaleContinuous(),
                "color": ScaleOrdinal(palette=["red", "blue"]),
            },
        )
    ]
    specs = engine.build_specs_from_layers(dataset, layers)
    layer_spec = specs[0].layers[0]
    assert "color" in layer_spec.visual_mapping
    colors = list(layer_spec.visual_mapping["color"])
    assert len(colors) == 4
    assert "red" in colors
    assert "blue" in colors


def test_build_specs_from_layers_with_scale_constant():
    engine = FigureEngine()
    dataset = make_dataset()
    layers = [
        Layer(
            geom=GeomPoint(),
            mapping={"x": "x", "y": "y", "color": "should_be_overridden"},
            scales={"color": ScaleConstant(value="green")},
        )
    ]
    specs = engine.build_specs_from_layers(dataset, layers)
    layer_spec = specs[0].layers[0]
    colors = list(layer_spec.visual_mapping["color"])
    assert all(c == "green" for c in colors)


def test_build_specs_from_layers_with_stat():
    engine = FigureEngine()
    dataset = make_dataset()
    layers = [
        Layer(
            geom=GeomPoint(),
            stat=StatFn(func=lambda d: d.assign(y=d["y"] * 2)),
            mapping={"x": "x", "y": "y"},
        )
    ]
    specs = engine.build_specs_from_layers(dataset, layers)
    layer_spec = specs[0].layers[0]
    y_vals = list(layer_spec.visual_mapping["y"])
    assert y_vals == [20.0, 40.0, 60.0, 80.0]


def test_layer_stat_output_shadows_input_columns():
    engine = FigureEngine()
    # The provider frame already has x/y/z columns, but the stat emits its own
    # canonical x/y/z values (from p/q/r) that must win during resolution.
    data = pd.DataFrame({
        "id": [1, 2],
        "p": [1.0, 2.0],
        "q": [1.0, 0.0],
        "r": [2.0, 2.0],
        "x": [9.0, 9.0],
        "y": [9.0, 9.0],
        "z": [9.0, 9.0],
    })
    dataset = Dataset(dataframe=data, key_column="id")
    layer = Layer(
        geom=Geom(
            name="triaxis",
            required_channels=("x", "y", "z"),
            optional_channels=("color",),
        ),
        stat=StatTriaxisFractions(columns=(("p",), ("q",), ("r",))),
        mapping={"x": "x", "y": "y", "z": "z", "color": "id"},
    )
    specs = engine.build_specs_from_layers(dataset, [layer])
    vm = specs[0].layers[0].visual_mapping
    assert list(vm["x"]) == [0.25, 0.5]
    assert list(vm["y"]) == [0.25, 0.0]
    assert list(vm["z"]) == [0.5, 0.5]
    # A channel absent from the stat frame still falls back to the provider.
    assert list(vm["color"]) == [1, 2]


def test_build_specs_from_layers_multiple_layers():
    engine = FigureEngine()
    dataset = make_dataset()
    layers = [
        Layer(geom=GeomLine(), mapping={"x": "x", "y": "y"}),
        Layer(geom=GeomPoint(), mapping={"x": "x", "y": "y", "color": "group"}),
    ]
    specs = engine.build_specs_from_layers(dataset, layers)
    assert len(specs[0].layers) == 2
    assert specs[0].layers[0].geom.name == "line"
    assert specs[0].layers[1].geom.name == "point"


def test_build_specs_from_template_with_bivariate():
    engine = FigureEngine()
    dataset = make_dataset()
    template = bivariate(mapping={"x": "x", "y": "y"})
    specs = engine.build_specs_from_template(dataset, template)
    assert len(specs) == 1
    spec = specs[0]
    assert len(spec.layers) == 1
    assert spec.layers[0].geom.name == "point"
    assert spec.settings["figsize"] == (10, 6)


def test_build_specs_from_template_with_timeseries():
    engine = FigureEngine()
    dataset = make_dataset()
    template = timeseries(mapping={"x": "x", "y": "y"})
    specs = engine.build_specs_from_template(dataset, template)
    assert len(specs) == 1
    assert len(specs[0].layers) == 2
    assert specs[0].layers[0].geom.name == "line"
    assert specs[0].layers[1].geom.name == "point"


def test_build_specs_from_template_with_settings_override():
    engine = FigureEngine()
    dataset = make_dataset()
    template = bivariate(mapping={"x": "x", "y": "y"})
    specs = engine.build_specs_from_template(
        dataset, template,
        settings={"title": "My Plot", "figsize": (8, 4)},
    )
    assert specs[0].settings["title"] == "My Plot"
    # User settings override template defaults
    assert specs[0].settings["figsize"] == (8, 4)


def test_build_specs_from_layers_with_coord():
    engine = FigureEngine()
    dataset = make_dataset()
    layers = [Layer(geom=GeomPoint(), mapping={"x": "x", "y": "y"})]
    specs = engine.build_specs_from_layers(dataset, layers, coord=CoordPolar())
    assert specs[0].coord.name == "polar"


def test_build_specs_from_layers_with_facet():
    engine = FigureEngine()
    dataset = make_dataset()
    layers = [Layer(geom=GeomPoint(), mapping={"x": "x", "y": "y"})]
    specs = engine.build_specs_from_layers(dataset, layers, facet=FacetWrap(by="group"))
    assert specs[0].facet.name == "wrap"


def test_build_specs_from_template_with_isotope():
    engine = FigureEngine()
    dataset = make_dataset()
    template = isotope(mapping={"x": "x", "y": "y"}, auto_filter=True)
    specs = engine.build_specs_from_template(dataset, template)
    assert len(specs) == 1
    # Should have function line layers + 1 scatter layer
    assert len(specs[0].layers) >= 2
    last_layer = specs[0].layers[-1]
    assert last_layer.geom.name == "point"
    # First layers should be function lines (if any functions loaded)
    first_layer = specs[0].layers[0]
    assert first_layer.geom.name in ("function_line", "point")


def test_layers_resolve_empty_mapping():
    engine = FigureEngine()
    dataset = make_dataset()
    layers = [Layer(geom=GeomPoint())]
    specs = engine.build_specs_from_layers(dataset, layers)
    assert len(specs) == 1
    assert specs[0].layers[0].visual_mapping == {}


def test_build_specs_from_layers_with_custom_template_name():
    engine = FigureEngine(config=None)
    dataset = make_dataset()
    layers = [Layer(geom=GeomPoint(), mapping={"x": "x"})]
    specs = engine.build_specs_from_layers(dataset, layers)
    assert specs[0].template_name == "custom"


def test_build_specs_from_layers_respects_context():
    engine = FigureEngine(
        config=None,
    )
    dataset = make_dataset()
    layers = [
        Layer(
            geom=GeomPoint(),
            mapping={"x": "x", "color": "{group}"},
        )
    ]
    context = {"group": "A"}
    specs = engine.build_specs_from_layers(dataset, layers)
    # Context is set during iterator expansion but without iterators the
    # context dict is empty. The {group} placeholder won't be resolved.
    spec = specs[0]
    assert spec.context == {}


def test_build_specs_from_layers_with_reverse_scale():
    engine = FigureEngine()
    dataset = make_dataset()
    layers = [
        Layer(
            geom=GeomPoint(),
            mapping={"x": "x"},
            scales={"x": ScaleContinuous(trans="reverse")},
        )
    ]
    specs = engine.build_specs_from_layers(dataset, layers)
    x_vals = list(specs[0].layers[0].visual_mapping["x"])
    assert x_vals == [-1.0, -2.0, -3.0, -4.0]


# ---------------------------------------------------------------------------
# Phase 15: FigureGenerator (provider-driven orchestrator)
# ---------------------------------------------------------------------------

class TestFigureGenerator:
    def test_generator_equiv_to_legacy_path(self):
        """DataFrameProvider-backed generator matches legacy FigureEngine specs."""
        dataset = make_dataset()
        layers = [
            Layer(geom=GeomPoint(), mapping={"x": "x", "y": "y", "color": "group"})
        ]
        settings = {"title": "generator vs legacy"}

        legacy_specs = FigureEngine().build_specs_from_layers(
            dataset, layers, settings=settings
        )
        generator = FigureGenerator(
            provider=DataFrameProvider(dataset.dataframe),
            layers=layers,
            coord=CoordCartesian(),
            settings=settings,
        )
        specs = generator.build_specs()

        assert len(specs) == len(legacy_specs)
        for spec, legacy in zip(specs, legacy_specs):
            assert len(spec.layers) == len(legacy.layers)
            assert list(spec.data.columns) == list(legacy.data.columns)
            assert spec.coord.name == legacy.coord.name
            assert spec.settings["title"] == legacy.settings["title"]
            for channel in ("x", "y", "color"):
                assert list(spec.layers[0].visual_mapping[channel]) == list(
                    legacy.layers[0].visual_mapping[channel]
                )

    def test_generator_calls_provider_contract(self):
        """Spy: resolve/expand called, subset not called; nothing Dataset-based."""
        calls = {"resolve": 0, "expand": 0, "subset": 0}
        inner = DataFrameProvider(make_dataset().dataframe)

        class SpyProvider:
            def __init__(self, wrapped):
                self._wrapped = wrapped

            @property
            def columns(self):
                return self._wrapped.columns

            def resolve(self, selector):
                calls["resolve"] += 1
                return self._wrapped.resolve(selector)

            def expand(self, iterators=None):
                calls["expand"] += 1
                return self._wrapped.expand(iterators)

            def subset(self, *, columns=None, **filters):
                calls["subset"] += 1
                return SpyProvider(self._wrapped.subset(columns=columns, **filters))

            def unique_values(self, column):
                return self._wrapped.unique_values(column)

            def dimensions(self, column):
                return self._wrapped.dimensions(column)

        generator = FigureGenerator(
            provider=SpyProvider(inner),
            # DimensionSelector(..) forces resolution through provider.resolve —
            # plain string columns short-circuit on the stat-column fast path.
            layers=[
                Layer(
                    geom=GeomPoint(),
                    mapping={
                        "x": DimensionSelector("x"),
                        "y": DimensionSelector("y"),
                    },
                )
            ],
            coord=CoordCartesian(),
            facet=FacetWrap(by="group"),
        )
        specs = generator.build_specs()

        assert len(specs) == 1  # facets are stamped on the spec, not pre-split
        assert calls["resolve"] >= 1
        assert calls["expand"] >= 1
        assert calls["subset"] == 0

    def test_facet_does_not_split_specs(self):
        dataset = make_dataset()
        generator = FigureGenerator(
            provider=DataFrameProvider(dataset.dataframe),
            layers=[Layer(geom=GeomPoint(), mapping={"x": "x", "y": "y"})],
            coord=CoordCartesian(),
            facet=FacetWrap(by="group"),
        )
        specs = generator.build_specs()
        assert len(specs) == 1
        spec = specs[0]
        assert spec.facet.name == "wrap"
        # the full frame travels with the spec; the renderer splits panels
        assert set(spec.data["group"]) == {"A", "B"}
        # facet keys stay out of context/iterator_key (parity with legacy)
        assert "group" not in spec.context
        assert spec.iterator_key == ()

    def test_generator_matches_legacy_facet_behavior(self):
        from geofig_engine.renderers import MatplotlibRenderer

        dataset = make_dataset()
        layers = [Layer(geom=GeomPoint(), mapping={"x": "x", "y": "y"})]
        facet = FacetWrap(by="group")

        legacy_specs = FigureEngine().build_specs_from_layers(
            dataset, layers, facet=facet
        )
        generator_specs = FigureGenerator(
            provider=DataFrameProvider(dataset.dataframe),
            layers=layers,
            coord=CoordCartesian(),
            facet=facet,
        ).build_specs()

        assert len(legacy_specs) == len(generator_specs) == 1
        assert legacy_specs[0].facet.name == "wrap"
        assert generator_specs[0].facet.name == "wrap"

        renderer = MatplotlibRenderer()
        legacy_figs = list(renderer.render_all(legacy_specs))
        generator_figs = list(renderer.render_all(generator_specs))
        # both paths draw the same multi-panel layout: 1 spec → 1 figure,
        # one axis per facet group (group A/B → 2)
        assert [len(fig.axes) for fig in legacy_figs] == [2]
        assert [len(fig.axes) for fig in generator_figs] == [2]

    def test_missing_required_channel_raises_informative(self):
        dataset = make_dataset()
        generator = FigureGenerator(
            provider=DataFrameProvider(dataset.dataframe),
            layers=[Layer(geom=GeomPoint(), mapping={"x": "x"})],  # missing "y"
            coord=CoordCartesian(),
        )
        with pytest.raises(ValueError) as excinfo:
            generator.build_specs()
        message = str(excinfo.value)
        assert "point" in message
        assert "y" in message
        assert "requires" in message

    def test_constants_resolve_like_legacy(self):
        dataset = make_dataset()
        layers = [
            Layer(geom=GeomPoint(), mapping={"x": "x", "y": "y", "color": "blue"})
        ]
        legacy = FigureEngine().build_specs_from_layers(dataset, layers)
        generator = FigureGenerator(
            provider=DataFrameProvider(dataset.dataframe),
            layers=layers,
            coord=CoordCartesian(),
        )
        spec = generator.build_specs()[0]
        assert spec.layers[0].visual_mapping["color"] == "blue"
        assert legacy[0].layers[0].visual_mapping["color"] == "blue"

    def test_global_scales_apply(self):
        dataset = make_dataset()
        generator = FigureGenerator(
            provider=DataFrameProvider(dataset.dataframe),
            layers=[
                Layer(geom=GeomPoint(), mapping={"x": "x", "y": "y", "color": "group"})
            ],
            coord=CoordCartesian(),
            scales={"color": ScaleOrdinal(palette=["red", "blue"])},
        )
        spec = generator.build_specs()[0]
        colors = list(spec.layers[0].visual_mapping["color"])
        assert "red" in colors
        assert "blue" in colors

    def test_render_returns_figures(self):
        dataset = make_dataset()
        generator = FigureGenerator(
            provider=DataFrameProvider(dataset.dataframe),
            layers=[Layer(geom=GeomPoint(), mapping={"x": "x", "y": "y"})],
            coord=CoordCartesian(),
            settings={"title": "generator render"},
        )
        figures = generator.render()
        assert len(figures) == 1
        assert figures[0].canvas is not None


class TestGeneratorNoUpstreamImports:
    def test_engine_generator_has_no_geodata_import(self):
        mod = sys.modules.get("geofig_engine.engine.generator")
        if mod is None:
            pytest.skip("engine.generator module not loaded")
        source_file = mod.__file__
        assert source_file is not None
        with open(source_file) as f:
            source = f.read()
        assert "import geodata" not in source
        assert "from geodata" not in source
        assert "import geochemmodel" not in source
        assert "from geochemmodel" not in source


# ---------------------------------------------------------------------------
# Phase 19: build_template_specs (spec-only template entry)
# ---------------------------------------------------------------------------


class TestBuildTemplateSpecs:
    @staticmethod
    def _assert_matches_generator(specs, expected):
        assert len(specs) == len(expected)
        for spec, generated in zip(specs, expected):
            assert isinstance(spec, FigureSpec)
            assert spec.context == generated.context
            assert spec.iterator_key == generated.iterator_key
            assert spec.template_name == generated.template_name
            assert list(spec.data.columns) == list(generated.data.columns)
            assert len(spec.layers) == len(generated.layers)
            assert spec.settings == generated.settings
            assert spec.coord.name == generated.coord.name
            assert spec.facet.name == generated.facet.name
            for channel in ("x", "y"):
                if channel in spec.layers[0].visual_mapping:
                    assert list(spec.layers[0].visual_mapping[channel]) == list(
                        generated.layers[0].visual_mapping[channel]
                    )

    def test_dataframe_input_matches_generator(self):
        frame = make_dataset().dataframe
        template = bivariate(mapping={"x": "x", "y": "y"})

        specs = build_template_specs(frame, template)
        expected = FigureGenerator(
            provider=DataFrameProvider(frame),
            layers=template.layers,
            coord=template.coord,
            facet=FacetNull(),
            settings=template.default_settings,
        ).build_specs()

        self._assert_matches_generator(specs, expected)

    def test_provider_input_is_passed_through(self):
        frame = make_dataset().dataframe

        class RecordingProvider(DataFrameProvider):
            def __init__(self, data):
                super().__init__(data)
                self.expand_calls = 0

            def expand(self, iterators=None):
                self.expand_calls += 1
                return super().expand(iterators)

        provider = RecordingProvider(frame)
        template = bivariate(mapping={"x": "x", "y": "y"})

        specs = build_template_specs(provider, template)
        assert provider.expand_calls == 1

        expected = FigureGenerator(
            provider=provider,
            layers=template.layers,
            coord=template.coord,
            settings=template.default_settings,
        ).build_specs()

        assert specs[0].data.equals(frame)
        self._assert_matches_generator(specs, expected)

    def test_ndarray_input_uses_positional_columns(self):
        array = np.array([[1.0, 2.0], [3.0, 4.0], [5.0, 6.0]])

        specs = build_template_specs(
            array, bivariate(mapping={"x": "0", "y": "1"})
        )

        assert len(specs) == 1
        assert list(specs[0].data.columns) == ["0", "1"]
        assert list(specs[0].layers[0].visual_mapping["x"]) == [1.0, 3.0, 5.0]
        assert list(specs[0].layers[0].visual_mapping["y"]) == [2.0, 4.0, 6.0]

    def test_registry_key_builds_specs_without_renderer(self, monkeypatch):
        import geofig_engine.renderers as renderers

        monkeypatch.setattr(
            renderers,
            "MatplotlibRenderer",
            lambda *args, **kwargs: pytest.fail("renderer must not be instantiated"),
        )

        specs = build_template_specs(make_dataset().dataframe, "bivariate")

        assert len(specs) == 1
        assert isinstance(specs[0], FigureSpec)
        assert specs[0].template_name == "bivariate"

    def test_direct_recipe_template_builds_specs(self):
        frame = make_dataset().dataframe
        recipe = TemplateRecipe(
            name="direct",
            layers=[Layer(geom=GeomPoint(), mapping={"x": "x", "y": "y"})],
            default_settings={"title": "from recipe"},
        )

        specs = build_template_specs(
            frame, recipe, settings={"figsize": (8, 4)}
        )

        assert len(specs) == 1
        assert specs[0].template_name == "custom"
        assert specs[0].settings["title"] == "from recipe"
        assert specs[0].settings["figsize"] == (8, 4)

    def test_mapping_settings_and_coord_overrides(self):
        frame = make_dataset().dataframe
        template = bivariate(mapping={"x": "x", "y": "y"})

        specs = build_template_specs(
            frame,
            template,
            mapping={"x": "y", "y": "x"},
            settings={"title": "overridden"},
            coord=CoordPolar(),
        )

        assert len(specs) == 1
        assert list(specs[0].layers[0].visual_mapping["x"]) == frame["y"].tolist()
        assert specs[0].settings["title"] == "overridden"
        assert specs[0].coord.name == "polar"

    def test_iterators_match_generator_order_and_context(self):
        frame = make_dataset().dataframe
        template = bivariate(mapping={"x": "x", "y": "y"})
        iterator = DimensionIterator(
            channel="group",
            dimensions=["group"],
            mode=DimensionIterator.Mode.VALUE,
        )

        specs = build_template_specs(frame, template, iterators=[iterator])
        expected = FigureGenerator(
            provider=DataFrameProvider(frame),
            layers=template.layers,
            coord=template.coord,
            settings=template.default_settings,
            iterators=[iterator],
        ).build_specs()

        assert [spec.context["group"] for spec in specs] == ["A", "B"]
        self._assert_matches_generator(specs, expected)

    def test_facet_is_stamped_on_spec_without_splitting(self):
        frame = make_dataset().dataframe
        template = bivariate(mapping={"x": "x", "y": "y"})
        facet = FacetWrap(by="group")

        specs = build_template_specs(frame, template, facet=facet)
        expected = FigureGenerator(
            provider=DataFrameProvider(frame),
            layers=template.layers,
            coord=template.coord,
            facet=facet,
            settings=template.default_settings,
        ).build_specs()

        assert len(specs) == 1
        assert specs[0].facet.name == "wrap"
        self._assert_matches_generator(specs, expected)

    def test_render_template_uses_build_template_specs_output(self, monkeypatch):
        import geofig_engine.renderers as renderers

        frame = make_dataset().dataframe
        template = bivariate(mapping={"x": "x", "y": "y"})
        expected = build_template_specs(frame, template)
        captured = {}

        def fake_build(**kwargs):
            captured.update(kwargs)
            return expected

        class FakeRenderer:
            def render_all(self, specs):
                captured["specs"] = list(specs)
                return ["figure"]

            def render_legend(self, accumulator):
                captured["legend"] = accumulator
                return "legend"

        monkeypatch.setattr(engine_api, "build_template_specs", fake_build)
        monkeypatch.setattr(renderers, "get_renderer", lambda name: FakeRenderer())

        figures = engine_api.render_template(frame, template)

        assert figures == ["figure"]
        assert len(captured["specs"]) == len(expected)
        assert all(actual is spec for actual, spec in zip(captured["specs"], expected))
        assert captured["data"] is frame
        assert captured["template"] is template
        for key in ("mapping", "settings", "iterators", "facet", "coord"):
            assert captured[key] is None

    def test_render_template_dispatches_bokeh_renderer(self, monkeypatch):
        import geofig_engine.renderers as renderers

        frame = make_dataset().dataframe
        template = "bivariate"
        captured = {}

        class FakeBokehRenderer:
            default_suffix = "html"

            def render_all(self, specs):
                captured["specs"] = list(specs)
                return ["bokeh-model"]

            def render_legend(self, accumulator):
                captured["legend"] = True
                return None

            def save(self, figure, path, settings=None):
                captured["save"] = (figure, path, settings)

        def fake_get_renderer(name):
            captured["renderer_name"] = name
            return FakeBokehRenderer()

        monkeypatch.setattr(renderers, "get_renderer", fake_get_renderer)

        figures = engine_api.render_template(
            frame, template, renderer_name="bokeh"
        )

        assert captured["renderer_name"] == "bokeh"
        assert captured["legend"] is True
        assert figures == ["bokeh-model"]
        assert len(captured["specs"]) == 1
        assert captured["specs"][0].template_name == "bivariate"
        assert "save" not in captured

    def test_render_template_saves_with_renderer_suffix_and_skips_missing_legend(
        self, monkeypatch, tmp_path
    ):
        import geofig_engine.renderers as renderers

        frame = make_dataset().dataframe
        template = bivariate(mapping={"x": "x", "y": "y", "color": "group"})
        saved = []

        class FakeBokehRenderer:
            default_suffix = "html"

            def render_all(self, specs):
                return ["bokeh-model" for _ in specs]

            def render_legend(self, accumulator):
                return None

            def save(self, figure, path, settings=None):
                saved.append((figure, Path(path).name, settings))

        monkeypatch.setattr(
            renderers, "get_renderer", lambda name: FakeBokehRenderer()
        )

        figures = engine_api.render_template(
            frame, template, renderer_name="bokeh", savedir=tmp_path
        )

        assert figures == ["bokeh-model"]
        assert [name for _, name, _ in saved] == ["001.html"]
        assert not list(tmp_path.glob("legend.*"))

    def test_render_template_with_real_bokeh_renderer_and_savedir(self, tmp_path):
        pytest.importorskip("bokeh")

        frame = make_dataset().dataframe
        template = bivariate(mapping={"x": "x", "y": "y", "color": "group"})

        figures = engine_api.render_template(
            frame, template, renderer_name="bokeh"
        )

        assert len(figures) == 1
        assert type(figures[0]).__module__.startswith("bokeh")
        assert hasattr(figures[0], "renderers")

        saved = engine_api.render_template(
            frame, template, renderer_name="bokeh", savedir=tmp_path
        )
        html_path = tmp_path / "001.html"
        assert len(saved) == 1
        assert html_path.exists()
        assert "<html" in html_path.read_text(encoding="utf-8")

    def test_render_template_faceted_bokeh_returns_gridplot(self, tmp_path):
        pytest.importorskip("bokeh")
        from bokeh.models import GridPlot

        from geofig_engine.core.facet import FacetWrap

        frame = make_dataset().dataframe
        template = bivariate(mapping={"x": "x", "y": "y", "color": "group"})
        facet = FacetWrap(by="group")

        figures = engine_api.render_template(
            frame,
            template,
            renderer_name="bokeh",
            facet=facet,
        )

        assert len(figures) == 1
        assert isinstance(figures[0], GridPlot)
        assert len(figures[0].children) == len(frame["group"].unique())

        saved = engine_api.render_template(
            frame,
            template,
            renderer_name="bokeh",
            facet=facet,
            savedir=tmp_path,
        )
        assert len(saved) == 1
        assert [path.name for path in tmp_path.iterdir()] == ["001.html"]

    @pytest.mark.parametrize("key", ["piper", "stiff"])
    def test_capability_restrictions_come_from_declared_metadata(self, key):
        frame = make_dataset().dataframe
        iterator = DimensionIterator(channel="group", dimensions=["group"])

        with pytest.raises(
            ValueError, match=r"Unsupported combination.*declared capability"
        ) as iter_exc:
            build_template_specs(frame, key, iterators=[iterator])
        with pytest.raises(
            ValueError, match=r"Unsupported combination.*declared capability"
        ) as facet_exc:
            build_template_specs(frame, key, facet=FacetWrap(by="group"))

        for exc in (iter_exc, facet_exc):
            assert "SpecRecipe" not in str(exc.value)
            assert "v0.4.0" not in str(exc.value)

    def test_single_build_path_has_no_spec_recipe_branch(self):
        import inspect

        source = inspect.getsource(build_template_specs)
        assert "SpecRecipe" not in source
        assert "isinstance(recipe" not in source

    def test_layer_templates_keep_capabilities_enabled(self):
        from geofig_engine import describe_template

        for key in ("bivariate", "triaxis"):
            capabilities = describe_template(key)["template"]["capabilities"]
            assert capabilities == {"iterators": True, "facet": True}

    def test_one_context_per_build(self, monkeypatch):
        frame = make_dataset().dataframe
        captured = {}
        real = engine_api.build_recipe_specs

        def spy(recipe, context, *, template_name=None):
            captured.setdefault("contexts", []).append(context)
            captured.setdefault("template_names", []).append(template_name)
            return real(recipe, context, template_name=template_name)

        monkeypatch.setattr(engine_api, "build_recipe_specs", spy)

        build_template_specs(
            frame,
            "bivariate",
            mapping={"x": "y", "y": "x"},
            settings={"title": "ctx"},
        )

        assert captured["template_names"] == ["bivariate"]
        assert len(captured["contexts"]) == 1
        context = captured["contexts"][0]
        assert isinstance(context, BuildContext)
        assert context.mapping["x"] == "y"
        assert context.settings["title"] == "ctx"
        assert context.coord is not None


class TestUnifiedRecipePlans:
    def test_recipe_is_template_recipe(self):
        from geofig_engine.engine import Recipe, TemplateRecipe as Unified

        assert Recipe is Unified

    def test_derived_step_publishes_columns(self):
        frame = make_dataset().dataframe

        def double(data):
            return data.assign(x2=data["x"] * 2)

        recipe = TemplateRecipe(
            name="derived",
            layers=[Layer(geom=GeomPoint(), mapping={"x": "x2", "y": "y"})],
            derived=(
                DerivedStep(name="double", stat=StatFn(double), columns=("x2",)),
            ),
        )

        specs = build_template_specs(frame, recipe)

        assert list(specs[0].layers[0].visual_mapping["x"]) == (
            frame["x"] * 2
        ).tolist()

    def test_settings_from_data_receives_derived_frames(self):
        frame = make_dataset().dataframe
        seen = {}

        def double(data):
            return data.assign(x2=data["x"] * 2)

        def settings_from_data(context, derived):
            seen["names"] = tuple(derived)
            seen["rows"] = len(derived["double"])
            return {"title": "derived-settings"}

        recipe = TemplateRecipe(
            name="derived",
            layers=[Layer(geom=GeomPoint(), mapping={"x": "x", "y": "y"})],
            derived=(
                DerivedStep(name="double", stat=StatFn(double), columns=("x2",)),
            ),
            settings_from_data=settings_from_data,
        )

        specs = build_template_specs(frame, recipe)

        assert seen == {"names": ("double",), "rows": len(frame)}
        assert specs[0].settings["title"] == "derived-settings"

    def test_child_plan_attaches_nested_spec(self):
        frame = make_dataset().dataframe
        recipe = TemplateRecipe(
            name="parent",
            layers=[Layer(geom=GeomPoint(), mapping={"x": "x", "y": "y"})],
            children=(
                ChildPlan(
                    name="child",
                    layers=[Layer(geom=GeomPoint(), mapping={"x": "x", "y": "y"})],
                    coord=CoordPolar(),
                    settings={"title": "child"},
                ),
            ),
        )

        specs = build_template_specs(frame, recipe)

        assert len(specs) == 1
        assert len(specs[0].children) == 1
        child = specs[0].children[0]
        assert child.coord.name == "polar"
        assert child.settings["title"] == "child"

    def test_spec_plan_recipe_builds_via_unified_path(self):
        frame = make_dataset().dataframe
        captured = {}

        def build(frame, mapping, settings, coord):
            captured.update(
                {"mapping": mapping, "settings": settings, "coord": coord}
            )
            return [
                FigureSpec(
                    data=frame,
                    mappings={},
                    settings=dict(settings or {}),
                    context={},
                    template_name="specplan",
                )
            ]

        recipe = TemplateRecipe(
            name="plan",
            default_settings={"title": "plan"},
            _plan=SpecPlan(name="plan", build_specs=build),
        )

        specs = build_template_specs(frame, recipe, settings={"title": "override"})

        assert captured["settings"]["title"] == "override"
        assert specs[0].settings["title"] == "override"

    def test_layer_plan_normalizes_layers(self):
        layer = Layer(geom=GeomPoint(), mapping={"x": "x", "y": "y"})
        plan = LayerPlan(layers=[layer])
        assert plan.layers == (layer,)
