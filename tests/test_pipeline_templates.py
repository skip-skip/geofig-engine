"""
Phase 15 wp6 / 18.4 wp1-wp3: registry-templated rendering through ``render_template``.

Covers the pipeline builders plus the ten legacy keys. The eight
``FigureTemplate`` factories resolve to native ``*_builder`` functions;
``piper`` and ``stiff`` resolve to unified ``TemplateRecipe`` builders
(Phase 23 WP5 / WP6); no seeded key returns a live ``SpecRecipe``.
"""

import hashlib
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates
import numpy as np
import pytest
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import LineCollection

from geofig_engine import (
    TEMPLATES,
    build_template_specs,
    get_template,
    register_template,
    render_template,
)
from geofig_engine.core.channels import (
    LINESTYLES,
    MARKER_STYLES,
    SIZE_RAMP,
    resolve_alpha_values,
    resolve_style_values,
    resolve_width_values,
)
from geofig_engine.core.coord import CoordPolar, CoordTriaxis
from geofig_engine.core.geom import Geom, GeomPoint
from geofig_engine.core.layer import Layer
from geofig_engine.core.spec import FigureSpec
from geofig_engine.core.stat import StatIdentity, StatTriaxisFractions
from geofig_engine.engine.api import SpecRecipe, TemplateRecipe, recipe_from
from geofig_engine.engine.template_description import mapping_field, template_metadata
from geofig_engine.renderers.matplotlib.legend import (
    LegendAccumulator,
    render_legend_figure,
)
from geofig_engine.serialize.converters import figure_spec_to_dict
from geofig_engine.templates import (
    anp_agp,
    anp_agp_builder,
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
    piper_builder,
    radar,
    radar_builder,
    stiff_builder,
    timeseries,
    timeseries_builder,
    triaxis_builder,
)


def make_df():
    return pd.DataFrame(
        {
            "id": [1, 2, 3, 4],
            "x": [1.0, 2.0, 3.0, 4.0],
            "y": [2.0, 3.0, 5.0, 7.0],
            "group": ["A", "A", "B", "B"],
            "cat": ["a", "b", "c", "d"],
            "val": [4.0, 5.0, 6.0, 7.0],
            # per-point label series used by the ternary ARD templates
            "x_label": ["a", "b", "c", "d"],
            "y_label": ["A", "B", "C", "D"],
        }
    )


def make_piper_df():
    return pd.DataFrame(
        {
            "Ca": [1.0, 2.0],
            "Mg": [0.5, 1.0],
            "Na+K": [0.3, 0.5],
            "HCO3": [2.0, 3.0],
            "SO4": [0.2, 0.4],
            "Cl": [0.1, 0.2],
            "group": ["A", "B"],
        }
    )


def make_stiff_df():
    return pd.DataFrame(
        {
            "ca": [50.0],
            "mg": [20.0],
            "na_k": [30.0],
            "cl": [40.0],
            "hco3": [10.0],
            "so4": [30.0],
        }
    )


def scatter_offsets(fig):
    """The x/y scatter offsets of a rendered bivariate figure."""
    return fig.axes[0].collections[0].get_offsets()


LEGACY_RENDER_CASES = [
    ("histogram", {"x": "x"}),
    ("pie", {"x": "cat", "y": "val"}),
    ("radar", {"x": "x", "y": "y"}),
    ("timeseries", {"x": "x", "y": "y"}),
    ("isotope", {"x": "x", "y": "y"}),
    ("npr_nnp", {"x": "x", "y": "y"}),
    ("anp_agp", {"x": "x", "y": "y"}),
    ("nagph_nag", {"x": "x", "y": "y"}),
]

SPEC_RECIPE_KEYS: list[str] = []

#: Seeded keys whose builders return the deprecated ``SpecRecipe`` wrapper.
SPEC_RECIPE_BUILDERS: dict[str, object] = {}

#: Seeded keys whose builders return a unified ``TemplateRecipe`` (WP5+).
TEMPLATE_RECIPE_BUILDERS = {
    "piper": piper_builder,
    "stiff": stiff_builder,
}

#: Seeded keys that reject iterators/facets via declared capabilities.
CAPABILITY_KEYS = ["piper", "stiff"]

NATIVE_BUILDERS = {
    "histogram": histogram_builder,
    "pie": pie_builder,
    "radar": radar_builder,
    "timeseries": timeseries_builder,
    "isotope": isotope_builder,
    "npr_nnp": npr_nnp_builder,
    "anp_agp": anp_agp_builder,
    "nagph_nag": nagph_nag_builder,
}

NATIVE_FACTORIES = {
    "histogram": histogram,
    "pie": pie,
    "radar": radar,
    "timeseries": timeseries,
    "isotope": isotope,
    "npr_nnp": npr_nnp,
    "anp_agp": anp_agp,
    "nagph_nag": nagph_nag,
}

ALL_SEEDED_BUILDERS = {
    **NATIVE_BUILDERS,
    **SPEC_RECIPE_BUILDERS,
    **TEMPLATE_RECIPE_BUILDERS,
}

ALL_RENDER_CASES = [
    (key, make_df, mapping) for key, mapping in LEGACY_RENDER_CASES
] + [
    ("piper", make_piper_df, None),
    ("stiff", make_stiff_df, None),
]


class TestPipelineBuilders:
    def test_bivariate_key_renders_mapping_free(self):
        figures = render_template(data=make_df(), template="bivariate")
        assert len(figures) == 1
        offsets = scatter_offsets(figures[0])
        assert len(offsets) == 4
        assert math.isclose(sorted(offsets[:, 0])[0], 1.0)
        assert math.isclose(sorted(offsets[:, 1])[-1], 7.0)

    def test_bivariate_key_honors_mapping_override(self):
        figures = render_template(
            data=make_df(),
            template="bivariate",
            mapping={"x": "y", "y": "x"},
        )
        offsets = scatter_offsets(figures[0])
        # x-axis now holds the legacy y column values
        assert math.isclose(sorted(offsets[:, 0])[-1], 7.0)
        assert math.isclose(sorted(offsets[:, 1])[0], 1.0)

    def test_bivariate_key_honors_settings(self):
        figures = render_template(
            data=make_df(),
            template="bivariate",
            settings={"figsize": (6, 6)},
        )
        assert figures[0].get_size_inches().tolist() == [6.0, 6.0]

    def test_boxplot_with_points_key_renders_boxes_and_points(self):
        figures = render_template(
            data=make_df(),
            template="boxplot_with_points",
            mapping={"x": "x", "y": "y"},
        )
        assert len(figures) == 1
        # box rectangles (GeomBox) are drawn as ax patches
        assert len(figures[0].axes[0].patches) > 0
        # jittered points (GeomPoint overlay) are drawn as collections
        assert len(figures[0].axes[0].collections) > 0

    def test_boxplot_with_points_renders_on_bokeh_with_both_layers(self, tmp_path):
        pytest.importorskip("bokeh")

        figures = render_template(
            data=make_df(),
            template="boxplot_with_points",
            mapping={"x": "x", "y": "y"},
            renderer_name="bokeh",
        )
        assert len(figures) == 1
        glyphs = [
            type(renderer.glyph).__name__
            for renderer in figures[0].renderers
            if hasattr(renderer, "glyph")
        ]
        # one box layer set (rect + whisker/cap/median segments) ...
        assert glyphs.count("Rect") == len(make_df())
        assert glyphs.count("Segment") == 3 * len(make_df())
        # ... and the jittered point layer drawn last (on top).
        assert glyphs[-1] == "Scatter"

        render_template(
            data=make_df(),
            template="boxplot_with_points",
            mapping={"x": "x", "y": "y"},
            renderer_name="bokeh",
            savedir=tmp_path,
        )
        html_path = tmp_path / "001.html"
        assert html_path.is_file()
        assert "<html" in html_path.read_text(encoding="utf-8")

    def test_boxplot_categorical_x_documents_jitter_limitation(self):
        # Pre-existing renderer limitation (handlers.py): jittered points
        # add floats to the x series, so a non-numeric x column raises.
        with pytest.raises(TypeError, match="concatenate"):
            render_template(
                data=make_df(),
                template="boxplot_with_points",
                mapping={"x": "group", "y": "x"},
            )

    def test_missing_required_channel_raises_informative(self):
        # Mapping overrides merge per channel key, so a channel is only ever
        # missing when the recipe itself omits it. Pin the informative
        # spec-build error on such a recipe.
        from geofig_engine.core.geom import Geom, GeomPoint
        from geofig_engine.core.layer import Layer
        from geofig_engine.templates.base import FigureTemplate

        template = FigureTemplate(
            layers=[Layer(geom=GeomPoint(), mapping={"color": "group"})]
        )
        with pytest.raises(ValueError, match="requires channel"):
            render_template(data=make_df(), template=template)


class TestLegacyRegistryKeys:
    def test_all_ten_legacy_keys_registered(self):
        keys = {
            "histogram",
            "pie",
            "radar",
            "timeseries",
            "isotope",
            "npr_nnp",
            "anp_agp",
            "nagph_nag",
            "piper",
            "stiff",
        }
        assert keys <= set(TEMPLATES)
        for key in keys:
            assert callable(get_template(key))

    @pytest.mark.parametrize("key,data_factory,mapping", ALL_RENDER_CASES)
    def test_seeded_key_renders_through_canonical_path(self, key, data_factory, mapping):
        assert get_template(key) is ALL_SEEDED_BUILDERS[key]
        figures = render_template(data=data_factory(), template=key, mapping=mapping)
        assert len(figures) == 1

    @pytest.mark.parametrize("key,data_factory,mapping", ALL_RENDER_CASES)
    def test_seeded_key_builds_specs_without_rendering(
        self, key, data_factory, mapping, monkeypatch
    ):
        import geofig_engine.renderers as renderers

        monkeypatch.setattr(
            renderers,
            "MatplotlibRenderer",
            lambda *args, **kwargs: pytest.fail("renderer must not be instantiated"),
        )

        specs = build_template_specs(
            data=data_factory(), template=key, mapping=mapping
        )

        assert specs
        assert all(isinstance(spec, FigureSpec) for spec in specs)

    @pytest.mark.parametrize("key,builder", NATIVE_BUILDERS.items())
    def test_factory_keys_seed_native_builders(self, key, builder):
        assert get_template(key) is builder

    def test_registry_seed_has_no_legacy_adapter(self):
        import inspect

        from geofig_engine.engine import api

        source = inspect.getsource(api)
        assert "legacy_adapter" not in source
        assert "not registry-adaptable" not in source

    @pytest.mark.parametrize("key,builder", TEMPLATE_RECIPE_BUILDERS.items())
    def test_template_recipe_keys_seed_native_builders(self, key, builder):
        assert get_template(key) is builder

    def test_no_seeded_keys_are_declared_as_spec_recipes(self):
        assert SPEC_RECIPE_KEYS == []
        assert SPEC_RECIPE_BUILDERS == {}

    @pytest.mark.parametrize("key", list(TEMPLATE_RECIPE_BUILDERS))
    def test_template_recipe_key_returns_template_recipe(self, key):
        recipe = get_template(key)()
        assert isinstance(recipe, TemplateRecipe)
        assert not isinstance(recipe, SpecRecipe)
        assert recipe.name == key
        assert recipe.children or recipe.derived

    def test_no_seeded_key_returns_a_live_spec_recipe(self):
        for key, builder in ALL_SEEDED_BUILDERS.items():
            recipe = builder()
            assert not isinstance(recipe, SpecRecipe), key
            assert isinstance(recipe_from(recipe), TemplateRecipe)

    def test_recipe_from_error_mentions_spec_recipe(self):
        with pytest.raises(TypeError, match="SpecRecipe"):
            recipe_from(object())

    @pytest.mark.parametrize("key,data_factory,mapping", ALL_RENDER_CASES)
    def test_seeded_specs_carry_registry_key(self, key, data_factory, mapping):
        specs = build_template_specs(data_factory(), key, mapping=mapping)

        assert specs
        for spec in specs:
            assert spec.template_name == key
            assert all(child.template_name == key for child in spec.children)

    def test_triaxis_seeded_spec_carries_registry_key(self):
        specs = build_template_specs(
            make_df(), "triaxis", mapping={"x": "x", "y": "y", "z": "val"}
        )
        assert specs[0].template_name == "triaxis"

    def test_direct_recipe_keeps_custom_identity(self):
        recipe = TemplateRecipe(
            name="unregistered",
            layers=[Layer(geom=GeomPoint(), mapping={"x": "x", "y": "y"})],
        )
        specs = build_template_specs(make_df(), recipe)
        assert specs[0].template_name == "custom"

    def test_renderer_facet_with_children_names_template(self):
        from geofig_engine.core.facet import FacetWrap
        from geofig_engine.renderers import MatplotlibRenderer

        data = make_df()
        child = FigureSpec(
            data=data, mappings={}, settings={}, context={},
            template_name="composite",
        )
        spec = FigureSpec(
            data=data, mappings={}, settings={}, context={},
            template_name="composite", facet=FacetWrap(by="group"),
            children=(child,),
        )

        with pytest.raises(NotImplementedError, match="composite") as excinfo:
            MatplotlibRenderer().render(spec)
        assert "capability" in str(excinfo.value)
        assert "facets" in str(excinfo.value)

    @pytest.mark.parametrize("key,mapping", LEGACY_RENDER_CASES)
    def test_legacy_factory_renders_via_pipeline(self, key, mapping):
        figures = render_template(data=make_df(), template=key, mapping=mapping)
        assert len(figures) == 1

    @pytest.mark.parametrize("key,mapping", LEGACY_RENDER_CASES)
    def test_legacy_keys_honor_settings(self, key, mapping):
        figures = render_template(
            data=make_df(), template=key, mapping=mapping,
            settings={"title": "T"},
        )
        assert figures[0].axes[0].get_title() == "T"

    def test_histogram_settings_honor_bins(self):
        figures = render_template(
            data=make_df(), template="histogram", mapping={"x": "x"},
            settings={"bins": 5},
        )
        assert len(figures[0].axes[0].patches) == 5

    def test_histogram_mapping_bins_mapped_column(self):
        df = make_df()
        df["other_col"] = [10.0, 20.0, 30.0, 40.0]
        figures = render_template(
            data=df, template="histogram", mapping={"x": "other_col"},
            settings={"bins": 4},
        )
        centers = [
            patch.get_x() + patch.get_width() / 2
            for patch in figures[0].axes[0].patches
        ]
        assert min(centers) > 5.0
        assert max(centers) < 45.0

    def test_piper_key_renders_linked_spec(self):
        recipe = get_template("piper")()
        specs = build_template_specs(make_piper_df(), recipe)
        assert len(specs) == 1
        assert len(specs[0].children) == 3

        figures = render_template(data=make_piper_df(), template="piper")
        assert len(figures) == 1
        assert len(figures[0].axes) == 1

    def test_stiff_key_renders_one_figure(self):
        figures = render_template(data=make_stiff_df(), template="stiff")
        assert len(figures) == 1
        assert len(figures[0].axes) == 1

    def test_spec_recipe_uses_savedir_persistence(self, tmp_path):
        render_template(data=make_stiff_df(), template="stiff", savedir=tmp_path)
        assert (tmp_path / "001.png").is_file()
        assert (tmp_path / "legend.png").is_file()

    def test_piper_settings_override_reaches_render(self):
        figures = render_template(
            data=make_piper_df(), template="piper", settings={"title": "Piper T"}
        )
        assert figures[0]._suptitle.get_text() == "Piper T"

    def test_stiff_settings_override_reaches_render(self):
        figures = render_template(
            data=make_stiff_df(),
            template="stiff",
            settings={"title": "Stiff T", "figsize": (7, 5)},
        )
        assert figures[0]._suptitle.get_text() == "Stiff T"
        assert figures[0].get_size_inches().tolist() == [7.0, 5.0]

    @pytest.mark.parametrize("key", CAPABILITY_KEYS)
    def test_capability_keys_reject_iterators(self, key):
        from geofig_engine.core.iterator import DimensionIterator

        iterator = DimensionIterator(channel="group", dimensions=["group"])
        with pytest.raises(
            ValueError, match=r"Unsupported combination.*declared capability"
        ) as excinfo:
            render_template(data=make_df(), template=key, iterators=[iterator])
        assert "SpecRecipe" not in str(excinfo.value)
        assert "v0.4.0" not in str(excinfo.value)

    @pytest.mark.parametrize("key", CAPABILITY_KEYS)
    def test_capability_keys_reject_facets(self, key):
        from geofig_engine.core.facet import Facet

        facet = Facet(name="group", by=("group",))
        with pytest.raises(
            ValueError, match=r"Unsupported combination.*declared capability"
        ) as excinfo:
            render_template(data=make_df(), template=key, facet=facet)
        assert "SpecRecipe" not in str(excinfo.value)
        assert "v0.4.0" not in str(excinfo.value)


class TestLegacyVisualParity:
    """Rendered output of the legacy factories is unchanged on the new path."""

    @staticmethod
    def _png_hashes(directory: Path):
        hashes = {}
        for path in sorted(Path(directory).glob("*.png")):
            digest = hashlib.sha256()
            with open(path, "rb") as handle:
                digest.update(handle.read())
            hashes[path.name] = digest.hexdigest()
        return hashes

    @pytest.mark.parametrize("key,mapping", LEGACY_RENDER_CASES)
    def test_factory_key_output_unchanged_vs_legacy_path(self, key, mapping, tmp_path):
        from geofig_engine.core.dataset import Dataset
        from geofig_engine.engine.entry import render_template_legacy

        canonical_dir = tmp_path / f"{key}_canonical"
        legacy_dir = tmp_path / f"{key}_legacy"

        render_template(
            data=make_df(),
            template=key,
            mapping=mapping,
            savedir=str(canonical_dir),
        )
        with pytest.warns(DeprecationWarning, match="render_template_legacy"):
            render_template_legacy(
                dataset=Dataset(dataframe=make_df(), key_column="id"),
                template=NATIVE_FACTORIES[key](mapping=mapping),
                savedir=str(legacy_dir),
            )

        assert self._png_hashes(canonical_dir) == self._png_hashes(legacy_dir)

    def test_stiff_specs_render_deterministically(self, tmp_path):
        # The registry recipe reuses this same spec path; pin determinism so
        # renderer changes are caught.
        from io import BytesIO

        from geofig_engine.renderers import MatplotlibRenderer
        from geofig_engine.templates import plot_stiff

        renderer = MatplotlibRenderer()
        renders = []
        for _ in range(2):
            figures = renderer.render_all([plot_stiff(50, 20, 30, 40, 10, 30)])
            buffer = BytesIO()
            figures[0].savefig(buffer, format="png")
            renders.append(buffer.getvalue())
        assert renders[0] == renders[1]


class TestMappingProxyAliases:
    @staticmethod
    def _spec_dicts(template: str, mapping: dict):
        return [
            figure_spec_to_dict(spec)
            for spec in build_template_specs(make_df(), template, mapping=mapping)
        ]

    @pytest.mark.parametrize(
        "key,canonical",
        [
            ("pie", {"x": "cat", "y": "val"}),
            ("radar", {"x": "x", "y": "y"}),
        ],
    )
    def test_proxy_and_canonical_mappings_produce_identical_specs(self, key, canonical):
        proxied = {
            ("theta" if channel == "x" else "r"): source
            for channel, source in canonical.items()
        }
        assert self._spec_dicts(key, proxied) == self._spec_dicts(key, canonical)

    @pytest.mark.parametrize("key", ["pie", "radar"])
    def test_canonical_mapping_still_works(self, key):
        specs = build_template_specs(make_df(), key, mapping={"x": "x", "y": "y"})
        assert len(specs) == 1
        assert len(specs[0].layers) >= 1

    @pytest.mark.parametrize(
        "mapping",
        [
            {"x": "cat", "theta": "cat", "y": "val"},
            {"theta": "cat", "x": "cat", "y": "val"},
        ],
    )
    def test_proxy_plus_canonical_is_ambiguous(self, mapping):
        with pytest.raises(ValueError, match="ambiguous mapping"):
            build_template_specs(make_df(), "pie", mapping=mapping)

    def test_two_proxies_for_one_key_are_ambiguous(self):
        @template_metadata(
            name="custom_proxy",
            mapping_fields=[
                mapping_field("x", required=True, default="x", proxies=("theta", "angle")),
                mapping_field("y", required=True, default="y", proxies=("r",)),
            ],
        )
        def builder(mapping=None, settings=None, **_):
            return TemplateRecipe(
                name="custom_proxy",
                layers=[
                    Layer(
                        geom=GeomPoint(),
                        stat=StatIdentity(),
                        mapping={"x": mapping["x"], "y": mapping["y"]},
                    )
                ],
                mapping_consumed=True,
            )

        register_template("custom_proxy", builder)
        try:
            with pytest.raises(ValueError, match="ambiguous mapping"):
                build_template_specs(
                    make_df(), "custom_proxy", mapping={"theta": "x", "angle": "y"}
                )
        finally:
            TEMPLATES.pop("custom_proxy", None)

    def test_direct_polar_recipe_does_not_infer_proxies(self):
        frame = make_df()
        recipe = TemplateRecipe(
            name="direct_polar",
            layers=[
                Layer(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    mapping={"x": "x", "y": "y"},
                )
            ],
            coord=CoordPolar(theta="x"),
        )
        specs = build_template_specs(frame, recipe, mapping={"theta": "y"})
        assert list(specs[0].layers[0].visual_mapping["x"]) == list(frame["x"])
        assert list(specs[0].layers[0].visual_mapping["y"]) == list(frame["y"])


class TestPieGeometry:
    @staticmethod
    def _frame():
        return pd.DataFrame(
            {
                "cat": ["a", "b", "c", "d"],
                "val": [1.0, 2.0, 3.0, 4.0],
                "r": [2.0, 4.0, 6.0, 8.0],
            }
        )

    def test_grouped_slices_render_theta_shares_and_radius(self):
        frame = self._frame()
        figures = render_template(
            frame, "pie", mapping={"x": "val", "y": "r", "color": "cat"}
        )
        patches = figures[0].axes[0].patches
        assert len(patches) == len(frame)
        total = frame["val"].sum()
        widths = [2 * np.pi * value / total for value in frame["val"]]
        starts = np.concatenate([[0.0], np.cumsum(widths)[:-1]])
        for patch, start, width, radius in zip(
            patches, starts, widths, frame["r"]
        ):
            assert patch.get_width() == pytest.approx(width)
            assert patch.get_height() == pytest.approx(radius)
            assert patch.get_x() + patch.get_width() / 2 == pytest.approx(
                start + width / 2
            )
        assert sum(patch.get_width() for patch in patches) == pytest.approx(
            2 * np.pi
        )

    def test_composite_color_and_alpha_slices(self):
        frame = pd.DataFrame(
            {
                "cat": ["a", "b", "c", "d"],
                "val": [1.0, 1.0, 2.0, 2.0],
                "grade": ["low", "high", "low", "high"],
                "opacity": [0.2, 0.8, 0.2, 0.8],
            }
        )
        spec = build_template_specs(
            frame,
            "pie",
            mapping={"x": "val", "color": "grade", "alpha": "opacity"},
        )[0]
        stat = spec.layers[0].stat
        out = stat.compute(frame)
        assert list(zip(out["grade"], out["opacity"])) == [
            ("low", 0.2),
            ("high", 0.8),
        ]
        assert spec.layers[0].visual_mapping["color"].tolist() == [
            "low",
            "high",
        ]
        assert spec.layers[0].visual_mapping["alpha"].tolist() == pytest.approx(
            [0.2, 0.8]
        )

    def test_categorical_theta_weights_by_count(self):
        frame = pd.DataFrame({"cat": ["a", "a", "b"], "val": [1.0, 1.0, 1.0]})
        spec = build_template_specs(frame, "pie", mapping={"x": "cat"})[0]
        out = spec.layers[0].stat.compute(frame)
        assert out["cat"].tolist() == ["a", "b"]
        assert out["width"].tolist() == pytest.approx(
            [2 * np.pi * 2 / 3, 2 * np.pi * 1 / 3]
        )

    def test_radius_proxy_and_canonical_produce_identical_specs(self):
        frame = self._frame()
        canonical = {"x": "val", "y": "r", "color": "cat"}
        proxied = {"theta": "val", "r": "r", "color": "cat"}
        canonical_specs = [
            figure_spec_to_dict(spec)
            for spec in build_template_specs(frame, "pie", mapping=canonical)
        ]
        proxied_specs = [
            figure_spec_to_dict(spec)
            for spec in build_template_specs(frame, "pie", mapping=proxied)
        ]
        assert proxied_specs == canonical_specs


class TestProxyCatalog:
    SITE_MAP_SETTINGS = {"basemap": None, "contours": None, "streams": None}

    CASES = {
        "isotope": ({"x": "x", "y": "y"}, {"d18O": "x", "dD": "y"}),
        "timeseries": ({"x": "x", "y": "y"}, {"time": "x", "value": "y"}),
        "site_map": (
            {"x": "longitude", "y": "latitude"},
            {"longitude": "longitude", "latitude": "latitude"},
        ),
        "boxplot_with_points": (
            {"x": "group", "y": "x"},
            {"group": "group", "value": "x"},
        ),
        "histogram": ({"x": "x"}, {"value": "x"}),
        "anp_agp": ({"x": "x", "y": "y"}, {"agp": "x", "anp": "y"}),
        "npr_nnp": ({"x": "x", "y": "y"}, {"npr": "x", "nnp": "y"}),
        "nagph_nag": ({"x": "x", "y": "y"}, {"nag_ph": "x", "nag": "y"}),
        "particle_overlay": (
            {"x": "x", "y": "y", "class": "class", "area": "area"},
            {
                "centroid_x": "x",
                "centroid_y": "y",
                "particle_class": "class",
                "particle_area": "area",
            },
        ),
    }

    @staticmethod
    def _frame(key: str):
        if key == "site_map":
            return pd.DataFrame(
                {
                    "longitude": [-116.5, -116.4],
                    "latitude": [41.2, 41.1],
                    "facility": ["A", "B"],
                    "name": ["MW-1", "MW-2"],
                }
            )
        if key == "particle_overlay":
            image = np.arange(4).reshape(2, 2)
            return pd.DataFrame(
                {
                    "x": [1.0, 2.0],
                    "y": [3.0, 4.0],
                    "class": ["a", "b"],
                    "area": [10.0, 20.0],
                    "contour_x": [[0.0, 1.0, 1.0, 0.0], [2.0, 3.0, 3.0, 2.0]],
                    "contour_y": [[0.0, 0.0, 1.0, 0.0], [2.0, 2.0, 3.0, 2.0]],
                    "image": [image, image],
                }
            )
        return make_df()

    @classmethod
    def _snapshot(cls, key: str, mapping: dict) -> str:
        settings = cls.SITE_MAP_SETTINGS if key == "site_map" else None
        specs = build_template_specs(
            cls._frame(key), key, mapping=mapping, settings=settings
        )
        payload = [figure_spec_to_dict(spec) for spec in specs]
        return json.dumps(
            payload,
            sort_keys=True,
            default=lambda value: value.tolist()
            if hasattr(value, "tolist")
            else str(value),
        )

    @pytest.mark.parametrize("key", sorted(CASES))
    def test_proxy_matches_canonical(self, key):
        canonical, proxied = self.CASES[key]
        assert self._snapshot(key, proxied) == self._snapshot(key, canonical)


# ---------------------------------------------------------------------------
# Standalone generic triaxis key (Phase 23 WP2)
# ---------------------------------------------------------------------------


def make_triaxis_df():
    return pd.DataFrame(
        {
            "x": [1.0, 2.0, 3.0],
            "y": [2.0, 3.0, 1.0],
            "z": [1.0, 1.0, 2.0],
        }
    )


class TestTriaxisTemplate:
    def test_key_registered_with_native_builder(self):
        assert get_template("triaxis") is triaxis_builder

    def test_builds_stat_layer_without_domain_mapping(self):
        specs = build_template_specs(make_triaxis_df(), "triaxis")
        assert len(specs) == 1
        spec = specs[0]
        assert isinstance(spec.coord, CoordTriaxis)
        assert spec.coord.name == "triaxis"
        layer = spec.layers[0]
        assert isinstance(layer.stat, StatTriaxisFractions)
        assert layer.stat.column_groups == (("x",), ("y",), ("z",))
        assert set(layer.visual_mapping) == {"x", "y", "z"}

    def test_mapping_override_routes_source_columns(self):
        specs = build_template_specs(
            make_triaxis_df(), "triaxis", mapping={"x": "y", "y": "z", "z": "x"}
        )
        assert specs[0].layers[0].stat.column_groups == (("y",), ("z",), ("x",))

    def test_proxy_and_canonical_mappings_produce_identical_specs(self):
        frame = make_triaxis_df()
        canonical = {"x": "x", "y": "y", "z": "z"}
        proxied = {"a": "x", "b": "y", "c": "z"}
        assert json.dumps(
            figure_spec_to_dict(build_template_specs(frame, "triaxis", mapping=canonical)[0]),
            sort_keys=True,
            default=lambda value: value.tolist() if hasattr(value, "tolist") else str(value),
        ) == json.dumps(
            figure_spec_to_dict(build_template_specs(frame, "triaxis", mapping=proxied)[0]),
            sort_keys=True,
            default=lambda value: value.tolist() if hasattr(value, "tolist") else str(value),
        )

    def test_sequence_slot_sums_grouped_columns(self):
        frame = pd.DataFrame(
            {"ca": [1.0], "mg": [2.0], "na": [3.0], "cl": [4.0]}
        )
        specs = build_template_specs(
            frame,
            "triaxis",
            mapping={
                "x": ["ca", "mg"],
                "y": "na",
                "z": ["cl"],
            },
        )
        assert specs[0].layers[0].stat.column_groups == (
            ("ca", "mg"),
            ("na",),
            ("cl",),
        )

    def test_point_channels_reach_the_layer(self):
        data = make_triaxis_df().assign(
            group=["A", "A", "B"], size=[10.0, 20.0, 30.0], alpha=[0.2, 0.4, 0.6]
        )
        specs = build_template_specs(
            data,
            "triaxis",
            mapping={
                "x": "x",
                "y": "y",
                "z": "z",
                "color": "group",
                "marker": "group",
                "size": "size",
                "alpha": "alpha",
            },
        )
        visual = specs[0].layers[0].visual_mapping
        assert set(visual) == {"x", "y", "z", "color", "marker", "size", "alpha"}
        assert list(visual["marker"]) == ["A", "A", "B"]
        assert list(visual["size"]) == [10.0, 20.0, 30.0]
        assert list(visual["alpha"]) == [0.2, 0.4, 0.6]

    def test_qualified_point_marker_matches_canonical(self):
        data = make_triaxis_df().assign(group=["A", "A", "B"])

        def dump(mapping):
            return json.dumps(
                figure_spec_to_dict(
                    build_template_specs(data, "triaxis", mapping=mapping)[0]
                ),
                sort_keys=True,
                default=lambda value: (
                    value.tolist() if hasattr(value, "tolist") else str(value)
                ),
            )

        assert dump({"color": "group", "marker": "group"}) == dump(
            {"point.color": "group", "point.marker": "group"}
        )

    def test_renders_point_channels(self):
        data = make_triaxis_df().assign(
            group=["A", "A", "B"], size=[10.0, 20.0, 30.0], alpha=[0.2, 0.4, 0.6]
        )
        figures = render_template(
            data,
            "triaxis",
            mapping={
                "color": "group",
                "marker": "group",
                "size": "size",
                "alpha": "alpha",
            },
        )
        collections = figures[0].axes[0].collections
        assert sorted(
            size for collection in collections for size in collection.get_sizes()
        ) == [10.0, 20.0, 30.0]
        assert sorted(
            alpha for collection in collections for alpha in collection.get_alpha()
        ) == pytest.approx([0.2, 0.4, 0.6])
        accumulator = _legend_groups([build_template_specs(
            data,
            "triaxis",
            mapping={"color": "group", "marker": "group"},
        )[0]])
        assert [group.column for group in accumulator.groups] == ["group"]
        assert {entry.marker for entry in accumulator.groups[0].entries} == {
            MARKER_STYLES[0], MARKER_STYLES[1]
        }

    def test_renders_categorical_point_size_and_alpha(self):
        data = make_triaxis_df().assign(
            grade=["small", "large", "small"],
            opacity=["faint", "bold", "faint"],
        )
        figures = render_template(
            data,
            "triaxis",
            mapping={"size": "grade", "alpha": "opacity"},
        )
        collections = figures[0].axes[0].collections
        assert sorted(
            size for collection in collections for size in collection.get_sizes()
        ) == pytest.approx([SIZE_RAMP[0], SIZE_RAMP[0], SIZE_RAMP[1]])
        assert sorted(
            alpha for collection in collections for alpha in collection.get_alpha()
        ) == pytest.approx([0.1, 0.1, 1.0])

    def test_renders_equilateral_triangle(self):
        figures = render_template(make_triaxis_df(), "triaxis")
        assert len(figures) == 1
        ax = figures[0].axes[0]
        assert ax.get_aspect() == 1
        texts = [t.get_text() for t in ax.texts]
        for label in ("x", "y", "z"):
            assert label in texts
        assert any(text in ("20", "40", "60", "80") for text in texts)

    def test_default_zlabel_is_channel_name(self):
        specs = build_template_specs(make_triaxis_df(), "triaxis")
        assert isinstance(specs[0].coord, CoordTriaxis)
        assert specs[0].coord.labels == ("x", "y", "z")

    def test_zlabel_setting_overrides_only_z_edge(self):
        specs = build_template_specs(
            make_triaxis_df(), "triaxis", settings={"zlabel": "K"}
        )
        assert isinstance(specs[0].coord, CoordTriaxis)
        assert specs[0].coord.labels == ("x", "y", "K")

        figures = render_template(
            make_triaxis_df(), "triaxis", settings={"zlabel": "K"}
        )
        texts = [text.get_text() for text in figures[0].axes[0].texts]
        assert "K" in texts
        assert "z" not in texts
        for label in ("x", "y"):
            assert label in texts

    def test_grid_false_suppresses_interior_grid(self):
        default_ax = render_template(make_triaxis_df(), "triaxis")[0].axes[0]
        hidden_ax = render_template(
            make_triaxis_df(), "triaxis", settings={"grid": False}
        )[0].axes[0]
        assert len(default_ax.lines) > 1
        assert len(hidden_ax.lines) == 1
        assert any(
            text.get_text() in ("20", "40", "60", "80")
            for text in hidden_ax.texts
        )


class TestLayerScopedMappingBinding:
    @staticmethod
    def _register_scoped_template():
        @template_metadata(
            name="scoped_points",
            mapping_fields=[
                mapping_field(
                    "x", required=True, default="x", proxies=("left_x",), layer="left"
                ),
                mapping_field("y", required=True, default="y", layer="left"),
                mapping_field(
                    "x", required=True, default="x", proxies=("right_x",), layer="right"
                ),
                mapping_field("y", required=True, default="y", layer="right"),
            ],
        )
        def builder(mapping=None, settings=None, **_):
            return TemplateRecipe(
                name="scoped_points",
                layers=[
                    Layer(
                        geom=Geom(name="left", required_channels=("x", "y")),
                        stat=StatIdentity(),
                        mapping={"x": "x", "y": "y"},
                    ),
                    Layer(
                        geom=Geom(name="right", required_channels=("x", "y")),
                        stat=StatIdentity(),
                        mapping={"x": "x", "y": "y"},
                    ),
                ],
            )

        register_template("scoped_points", builder)

    @staticmethod
    def _frame():
        return pd.DataFrame(
            {
                "ax": [1.0, 2.0],
                "ay": [3.0, 4.0],
                "bx": [5.0, 6.0],
                "by": [7.0, 8.0],
            }
        )

    @staticmethod
    def _visuals(spec):
        return [
            (list(layer.visual_mapping["x"]), list(layer.visual_mapping["y"]))
            for layer in spec.layers
        ]

    @staticmethod
    def _triaxis_snapshot(frame, mapping):
        return json.dumps(
            [
                figure_spec_to_dict(spec)
                for spec in build_template_specs(frame, "triaxis", mapping=mapping)
            ],
            sort_keys=True,
            default=lambda value: value.tolist()
            if hasattr(value, "tolist")
            else str(value),
        )

    def test_unique_canonical_qualified_and_proxy_are_equivalent(self):
        frame = make_triaxis_df()
        canonical = self._triaxis_snapshot(frame, {"x": "x", "y": "y", "z": "z"})
        qualified = self._triaxis_snapshot(
            frame, {"point.x": "x", "point.y": "y", "point.z": "z"}
        )
        proxied = self._triaxis_snapshot(frame, {"a": "x", "b": "y", "c": "z"})
        assert canonical == qualified == proxied

    def test_duplicate_canonical_key_is_ambiguous(self):
        self._register_scoped_template()
        try:
            with pytest.raises(ValueError, match="ambiguous mapping") as excinfo:
                build_template_specs(
                    self._frame(), "scoped_points", mapping={"x": "ax", "y": "ay"}
                )
        finally:
            TEMPLATES.pop("scoped_points", None)
        message = str(excinfo.value)
        assert "left.x" in message and "right.x" in message
        assert "left_x" in message and "right_x" in message

    def test_qualified_keys_bind_to_their_own_layer(self):
        self._register_scoped_template()
        try:
            qualified = build_template_specs(
                self._frame(),
                "scoped_points",
                mapping={
                    "left.x": "ax",
                    "left.y": "ay",
                    "right.x": "bx",
                    "right.y": "by",
                },
            )[0]
            proxied = build_template_specs(
                self._frame(),
                "scoped_points",
                mapping={
                    "left_x": "ax",
                    "left.y": "ay",
                    "right_x": "bx",
                    "right.y": "by",
                },
            )[0]
        finally:
            TEMPLATES.pop("scoped_points", None)

        assert self._visuals(qualified) == [
            ([1.0, 2.0], [3.0, 4.0]),
            ([5.0, 6.0], [7.0, 8.0]),
        ]
        assert self._visuals(proxied) == self._visuals(qualified)


def _legend_groups(specs):
    accumulator = LegendAccumulator()
    for spec in specs:
        accumulator.add_from_spec(spec)
    return accumulator


class TestTemplateLegends:
    @pytest.mark.parametrize(
        "key",
        [
            "bivariate",
            "timeseries",
            "isotope",
            "npr_nnp",
            "anp_agp",
            "nagph_nag",
        ],
    )
    def test_marker_mapping_yields_resolved_glyphs(self, key):
        specs = build_template_specs(
            make_df(), key, mapping={"x": "x", "y": "y", "marker": "group"}
        )
        accumulator = _legend_groups(specs)

        assert [g.column for g in accumulator.groups] == ["group"]
        assert [e.marker for e in accumulator.groups[0].entries] == [
            MARKER_STYLES[0],
            MARKER_STYLES[1],
        ]
        # Raw category labels ("A"/"B") would raise inside Line2D.
        render_legend_figure(accumulator)

    def test_bivariate_style_channel_raises_clear_error(self):
        with pytest.raises(ValueError, match="unknown mapping key 'style'"):
            build_template_specs(
                make_df(), "bivariate", mapping={"x": "x", "y": "y", "style": "group"}
            )

    @pytest.mark.parametrize(
        ("key", "expected_keys"),
        [
            (
                "triaxis",
                ("point.marker", "marker", "point.size", "size", "point.alpha", "alpha"),
            ),
            ("boxplot_with_points", ("point.marker", "marker", "point.size", "size")),
            (
                "radar",
                ("line.style", "style", "line.width", "width", "line.alpha", "alpha"),
            ),
            (
                "site_map",
                (
                    "points.marker",
                    "marker",
                    "shape",
                    "points.size",
                    "size",
                    "points.alpha",
                    "alpha",
                ),
            ),
            ("particle_overlay", ("points.marker", "marker", "points.alpha", "alpha")),
        ],
    )
    def test_unknown_key_error_lists_new_channels(self, key, expected_keys):
        with pytest.raises(ValueError, match="unknown mapping key 'nope'") as excinfo:
            build_template_specs(make_df(), key, mapping={"nope": "x"})
        message = str(excinfo.value)
        for expected in expected_keys:
            assert expected in message

    def test_timeseries_style_channel_yields_linestyles(self):
        specs = build_template_specs(
            make_df(), "timeseries", mapping={"x": "x", "y": "y", "style": "group"}
        )
        accumulator = _legend_groups(specs)

        assert [g.column for g in accumulator.groups] == ["group"]
        assert [e.linestyle for e in accumulator.groups[0].entries] == [
            LINESTYLES[0],
            LINESTYLES[1],
        ]
        render_legend_figure(accumulator)

    def test_timeseries_width_channel_emits_scale_block(self):
        data = make_df().assign(width=[1.0, 2.0, 3.0, 4.0])
        specs = build_template_specs(
            data, "timeseries", mapping={"x": "x", "y": "y", "width": "width"}
        )
        accumulator = _legend_groups(specs)

        assert [g.column for g in accumulator.groups] == ["width: width"]
        assert [e.width for e in accumulator.groups[0].entries] == [1.0, 3.0, 4.0]
        render_legend_figure(accumulator)

    def test_timeseries_alpha_decorates_and_explicit_selection_emits_block(self):
        data = make_df().assign(alpha=[0.2, 0.4, 0.6, 0.8])
        mapping = {"x": "x", "y": "y", "color": "group", "alpha": "alpha"}

        default = _legend_groups(build_template_specs(data, "timeseries", mapping=mapping))
        assert [g.column for g in default.groups] == ["group"]
        assert [e.alpha for e in default.groups[0].entries] == [0.2, 0.6]

        explicit = _legend_groups(
            build_template_specs(
                data,
                "timeseries",
                mapping=mapping,
                settings={"legend": ["color", "alpha"]},
            )
        )
        assert [g.column for g in explicit.groups] == ["group", "alpha: alpha"]

    def test_boxplot_with_points_shared_width_mapping_emits_block(self):
        data = make_df().assign(width=[1.0, 2.0, 3.0, 4.0])
        specs = build_template_specs(
            data,
            "boxplot_with_points",
            mapping={"x": "group", "y": "x", "width": "width"},
        )
        accumulator = _legend_groups(specs)

        assert [g.column for g in accumulator.groups] == ["width: width"]
        assert [e.width for e in accumulator.groups[0].entries] == [1.0, 3.0, 4.0]

    def test_bivariate_selection_limits_groups(self):
        specs = build_template_specs(
            make_df(),
            "bivariate",
            mapping={"x": "x", "y": "y", "color": "group", "marker": "cat"},
            settings={"legend": ["marker"]},
        )
        accumulator = _legend_groups(specs)
        assert [g.column for g in accumulator.groups] == ["cat"]

    def test_piper_marker_groups_come_from_children(self):
        specs = build_template_specs(
            make_piper_df(),
            "piper",
            mapping={"color": "group", "marker": "group"},
        )
        accumulator = _legend_groups(specs)

        assert [g.column for g in accumulator.groups] == ["group"]
        assert [e.label for e in accumulator.groups[0].entries] == ["A", "B"]
        assert [e.marker for e in accumulator.groups[0].entries] == [
            MARKER_STYLES[0],
            MARKER_STYLES[1],
        ]
        render_legend_figure(accumulator)

    def test_piper_parent_selection_governs_children(self):
        specs = build_template_specs(
            make_piper_df(),
            "piper",
            mapping={"color": "group", "marker": "group"},
            settings={"legend": ["color"]},
        )
        accumulator = _legend_groups(specs)

        assert [g.column for g in accumulator.groups] == ["group"]
        assert {e.marker for e in accumulator.groups[0].entries} == {"o"}


class TestTemplateColumnBoundChannels:
    """Column-bound ``alpha`` / ``width`` / ``style`` channels (23.2)."""

    ALPHA_TEMPLATES = ["bivariate", "isotope", "npr_nnp", "anp_agp", "nagph_nag"]

    @pytest.mark.parametrize("key", ALPHA_TEMPLATES)
    def test_alpha_column_is_per_point(self, key):
        data = make_df().assign(alpha=[0.1, 0.2, 0.3, 0.4])
        figures = render_template(
            data=data,
            template=key,
            mapping={"x": "x", "y": "y", "color": "group", "alpha": "alpha"},
        )
        collection = figures[0].axes[0].collections[0]
        assert list(collection.get_alpha()) == pytest.approx([0.1, 0.2, 0.3, 0.4])

    def test_alpha_column_out_of_range_is_normalized(self):
        data = make_df().assign(alpha=[10.0, 20.0, 30.0, 40.0])
        figures = render_template(
            data=data,
            template="bivariate",
            mapping={"x": "x", "y": "y", "color": "group", "alpha": "alpha"},
        )
        collection = figures[0].axes[0].collections[0]
        assert list(collection.get_alpha()) == pytest.approx(
            [0.0, 1 / 3, 2 / 3, 1.0]
        )

    @pytest.mark.parametrize("key", ALPHA_TEMPLATES)
    def test_alpha_constant_renders(self, key):
        figures = render_template(
            data=make_df(),
            template=key,
            mapping={"x": "x", "y": "y", "color": "group", "alpha": 0.25},
        )
        assert figures[0].axes[0].collections[0].get_alpha() == pytest.approx(0.25)

    def test_timeseries_channel_columns_drive_line_segments(self):
        data = pd.DataFrame(
            {
                "x": [1.0, 2.0, 3.0, 1.5, 2.5, 3.5],
                "y": [2.0, 3.0, 5.0, 1.0, 2.0, 4.0],
                "group": ["A", "A", "A", "B", "B", "B"],
                "style": ["a", "b", "a", "b", "a", "b"],
                "width": [1.0, 2.0, 3.0, 1.5, 2.5, 3.5],
                "alpha": [0.1, 0.2, 0.3, 0.4, 0.5, 0.6],
            }
        )
        figures = render_template(
            data=data,
            template="timeseries",
            mapping={
                "x": "x",
                "y": "y",
                "color": "group",
                "style": "style",
                "width": "width",
                "alpha": "alpha",
            },
        )
        ax = figures[0].axes[0]
        collections = [
            collection
            for collection in ax.collections
            if type(collection).__name__ == "LineCollection"
        ]
        assert len(collections) == 2
        assert list(collections[0].get_linewidths()) == pytest.approx(
            resolve_width_values(data["width"]).iloc[:2].tolist()
        )
        assert list(collections[0].get_alpha()) == pytest.approx(
            [0.1, 0.2]
        )
        assert list(collections[1].get_linewidths()) == pytest.approx(
            resolve_width_values(data["width"]).iloc[3:5].tolist()
        )
        assert list(collections[1].get_alpha()) == pytest.approx([0.4, 0.5])
        expected = list(resolve_style_values(data["style"]))
        assert collections[0].get_linestyles()[0] == (0.0, None)
        assert expected[0] == "-"
        assert expected[1] == "--"

    def test_timeseries_constant_channels_keep_line2d(self):
        figures = render_template(
            data=make_df(),
            template="timeseries",
            mapping={
                "x": "x",
                "y": "y",
                "color": "group",
                "style": "--",
                "width": 2.0,
                "alpha": 0.3,
            },
        )
        ax = figures[0].axes[0]
        assert len(ax.lines) == 2
        for line in ax.lines:
            assert line.get_linestyle() == "--"
            assert line.get_linewidth() == pytest.approx(2.0)
            assert line.get_alpha() == pytest.approx(resolve_alpha_values(0.3))

    def test_boxplot_with_points_channel_columns(self):
        from geofig_engine.core.geom import GeomBox

        assert {"style", "width"} <= set(GeomBox().optional_channels)

        data = pd.DataFrame(
            {
                "x": [1.0, 2.0, 1.0, 2.0],
                "y": [1.0, 2.0, 3.0, 4.0],
                "group": ["A", "A", "B", "B"],
                "style": ["a", "a", "b", "b"],
                "width": [2.0, 2.0, 4.0, 4.0],
                "alpha": [0.2, 0.3, 0.6, 0.7],
            }
        )
        figures = render_template(
            data=data,
            template="boxplot_with_points",
            mapping={
                "x": "x",
                "y": "y",
                "color": "group",
                "style": "style",
                "width": "width",
                "alpha": "alpha",
            },
        )
        ax = figures[0].axes[0]
        assert [patch.get_alpha() for patch in ax.patches] == pytest.approx(
            [0.2, 0.6, 0.3, 0.7]
        )
        assert [
            float(np.nanmax(patch.get_path().vertices[:, 0])
                  - np.nanmin(patch.get_path().vertices[:, 0]))
            for patch in ax.patches
        ] == pytest.approx(
            [2.0 / 2 * 0.85, 4.0 / 2 * 0.85, 2.0 / 2 * 0.85, 4.0 / 2 * 0.85]
        )

        points = [
            collection
            for collection in ax.collections
            if type(collection).__name__ == "PathCollection"
        ]
        assert points
        assert list(points[0].get_alpha()) == pytest.approx([0.2, 0.3, 0.6, 0.7])

        linestyles = [line.get_linestyle() for line in ax.lines]
        assert linestyles.count("--") == 10
        assert linestyles.count("-") == 10

    def test_boxplot_with_points_marker_and_size(self):
        from geofig_engine.core.geom import GeomBox

        data = pd.DataFrame(
            {
                "x": [1.0, 2.0, 1.0, 2.0],
                "y": [1.0, 2.0, 3.0, 4.0],
                "group": ["A", "A", "B", "B"],
                "marker": ["a", "b", "a", "b"],
                "point_size": [10.0, 20.0, 30.0, 40.0],
            }
        )
        mapping = {
            "x": "x",
            "y": "y",
            "color": "group",
            "marker": "marker",
            "size": "point_size",
        }
        specs = build_template_specs(data, "boxplot_with_points", mapping=mapping)
        point_layer = next(
            layer for layer in specs[0].layers if isinstance(layer.geom, GeomPoint)
        )
        assert point_layer.visual_mapping["marker"].tolist() == ["a", "b", "a", "b"]
        assert point_layer.visual_mapping["size"].tolist() == [10.0, 20.0, 30.0, 40.0]
        assert any(
            isinstance(layer.geom, GeomBox) for layer in specs[0].layers
        )

        baseline = render_template(
            data, "boxplot_with_points", mapping={"x": "x", "y": "y", "color": "group"}
        )[0].axes[0]
        figures = render_template(data, "boxplot_with_points", mapping=mapping)
        ax = figures[0].axes[0]
        assert [
            np.asarray(patch.get_path().vertices).tolist() for patch in ax.patches
        ] == [
            np.asarray(patch.get_path().vertices).tolist()
            for patch in baseline.patches
        ]
        sizes = sorted(
            size for collection in ax.collections for size in collection.get_sizes()
        )
        assert sizes == [10.0, 20.0, 30.0, 40.0]

    def test_radar_line_channels(self):
        from geofig_engine.core.geom import GeomArea, GeomLine

        data = pd.DataFrame(
            {
                "x": ["a", "b", "c", "d"],
                "y": [1.0, 2.0, 3.0, 4.0],
                "style": ["a", "b", "a", "b"],
                "width": [1.0, 2.0, 3.0, 4.0],
                "alpha": [0.1, 0.2, 0.3, 0.4],
            }
        )
        mapping = {
            "x": "x",
            "y": "y",
            "style": "style",
            "width": "width",
            "alpha": "alpha",
        }
        specs = build_template_specs(data, "radar", mapping=mapping)
        area_layer, line_layer = specs[0].layers
        assert isinstance(area_layer.geom, GeomArea)
        assert isinstance(line_layer.geom, GeomLine)
        assert line_layer.visual_mapping["style"].tolist() == ["a", "b", "a", "b"]
        assert line_layer.visual_mapping["width"].tolist() == [1.0, 2.0, 3.0, 4.0]
        assert line_layer.visual_mapping["alpha"].tolist() == [0.1, 0.2, 0.3, 0.4]
        assert area_layer.visual_mapping["alpha"] == pytest.approx(0.7)

        figures = render_template(data, "radar", mapping=mapping)
        ax = figures[0].axes[0]
        collection = ax.collections[0]
        assert list(collection.get_linewidths()) == pytest.approx(
            resolve_width_values(data["width"]).tolist()
        )
        assert list(collection.get_alpha()) == pytest.approx(
            resolve_alpha_values(data["alpha"]).tolist()
        )
        linestyles = collection.get_linestyles()
        assert linestyles[0] == (0.0, None)
        assert linestyles[1] != (0.0, None)
        assert [patch.get_alpha() for patch in ax.patches] == pytest.approx([0.7])

    def test_radar_constant_line_channels_keep_line2d(self):
        data = pd.DataFrame(
            {"x": ["a", "b", "c", "d"], "y": [1.0, 2.0, 3.0, 4.0]}
        )
        figures = render_template(
            data,
            "radar",
            mapping={"x": "x", "y": "y", "style": "--", "width": 2.0, "alpha": 0.3},
        )
        ax = figures[0].axes[0]
        assert len(ax.lines) == 1
        line = ax.lines[0]
        assert line.get_linestyle() == "--"
        assert line.get_linewidth() == pytest.approx(2.0)
        assert line.get_alpha() == pytest.approx(resolve_alpha_values(0.3))
        assert [patch.get_alpha() for patch in ax.patches] == pytest.approx([0.7])

    @staticmethod
    def _datetime_frame(tz: str | None) -> pd.DataFrame:
        times = pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03"])
        if tz is not None:
            times = times.tz_localize(tz)
        return pd.DataFrame({"time": times, "value": [1.0, 2.0, 3.0]})

    @pytest.mark.parametrize("tz", [None, "UTC"])
    @pytest.mark.parametrize("channel", ["alpha", "width", "style"])
    def test_datetime_x_with_varying_channel_draws(self, tz, channel):
        values = {
            "alpha": [0.3, 0.6, 0.9],
            "width": [1.0, 2.0, 3.0],
            "style": ["a", "b", "a"],
        }[channel]
        data = self._datetime_frame(tz).assign(**{channel: values})
        figures = render_template(
            data,
            "timeseries",
            mapping={"x": "time", "y": "value", channel: channel},
        )
        ax = figures[0].axes[0]
        FigureCanvasAgg(figures[0]).draw()

        collections = [
            collection
            for collection in ax.collections
            if isinstance(collection, LineCollection)
        ]
        assert len(collections) == 1
        collection = collections[0]
        dates = mdates.date2num(data["time"])
        expected = [
            [[dates[index], data["value"].iloc[index]], [dates[index + 1], data["value"].iloc[index + 1]]]
            for index in range(len(data) - 1)
        ]
        np.testing.assert_allclose(collection.get_segments(), expected)
        assert np.isfinite(np.asarray(collection.get_segments())).all()
        assert np.isfinite(ax.get_xlim()).all()

        if channel == "alpha":
            assert list(collection.get_alpha()) == pytest.approx(values[:-1])
        elif channel == "width":
            assert list(collection.get_linewidths()) == pytest.approx(values[:-1])
        else:
            assert collection.get_linestyles()[0] == (0.0, None)
            assert collection.get_linestyles()[1] != (0.0, None)

    @pytest.mark.parametrize("tz", [None, "UTC"])
    def test_datetime_x_scatter_path_draws(self, tz):
        data = self._datetime_frame(tz).assign(alpha=[0.3, 0.6, 0.9])
        figures = render_template(
            data,
            "bivariate",
            mapping={"x": "time", "y": "value", "alpha": "alpha"},
        )
        FigureCanvasAgg(figures[0]).draw()
        ax = figures[0].axes[0]
        assert np.isfinite(ax.get_xlim()).all()

    def test_histogram_alpha_column_and_constant(self):
        data = make_df().assign(alpha=[0.1, 0.2, 0.3, 0.4])
        figures = render_template(
            data=data, template="histogram", mapping={"x": "x", "alpha": "alpha"}
        )
        assert figures[0].axes[0].patches[0].get_alpha() == pytest.approx(
            resolve_alpha_values(data["alpha"]).iloc[0]
        )

        figures = render_template(
            data=make_df(), template="histogram", mapping={"x": "x", "alpha": 0.4}
        )
        assert all(
            patch.get_alpha() == pytest.approx(0.4)
            for patch in figures[0].axes[0].patches
        )

    def test_piper_alpha_column_and_constant(self):
        data = make_piper_df().assign(alpha=[0.25, 0.75])
        figures = render_template(
            data=data, template="piper", mapping={"color": "group", "alpha": "alpha"}
        )
        markers = [
            collection
            for ax in figures[0].axes
            for collection in ax.collections
            if type(collection).__name__ == "PathCollection"
        ]
        assert len(markers) == 3
        for collection in markers:
            assert list(collection.get_alpha()) == pytest.approx([0.25, 0.75])

        figures = render_template(
            data=make_piper_df(), template="piper", mapping={"color": "group", "alpha": 0.5}
        )
        for ax in figures[0].axes:
            for collection in ax.collections:
                if type(collection).__name__ == "PathCollection":
                    assert collection.get_alpha() == pytest.approx(0.5)
