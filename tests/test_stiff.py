"""Tests for the stiff-as-cartesian template (Phase 14.59 WP6).

Covers the spec-level contract of ``plot_stiff``: cartesian coord, symmetric
ab-ticks ruler, named cation/anion rows, raw signed meq/L polygon data,
decorative layers, serialization, and a render smoke test.
"""

import numpy as np
import pandas as pd
import pytest

import matplotlib
matplotlib.use("Agg")
from matplotlib.patches import Polygon as MplPolygon

from geofig_engine import render_template
from geofig_engine.core.axis import parse_axis_settings
from geofig_engine.core.coord import CoordCartesian
from geofig_engine.core.geom import GeomLine, GeomPolygon
from geofig_engine.core.layer import LayerSpec
from geofig_engine.core.spec import FigureSpec, build_spec
from geofig_engine.core.stat import StatIdentity, StatStiffVertices
from geofig_engine.engine.api import SpecRecipe, TemplateRecipe, build_template_specs
from geofig_engine.renderers import MatplotlibRenderer
from geofig_engine.renderers.matplotlib.renderer import _nice_tick_max
from geofig_engine.serialize import spec_from_json, spec_to_json
from geofig_engine.templates import plot_stiff, stiff_builder

CATIONS = {0: "Mg\u00b2\u207a", 1: "Ca\u00b2\u207a", 2: "Na\u207a+K\u207a"}
ANIONS = {0: "SO\u2084\u00b2\u207b", 1: "HCO\u2083\u207b", 2: "Cl\u207b"}
_GOLDEN_IONS = dict(ca=50, mg=20, na_k=30, cl=40, hco3=10, so4=30)


def _pre_wp_golden_spec():
    """The literal spec the pre-WP Stiff builder produced for ``_GOLDEN_IONS``."""
    values = _GOLDEN_IONS
    poly_x = [-values["na_k"], -values["ca"], -values["mg"]]
    poly_x += [values["cl"], values["hco3"], values["so4"], poly_x[0]]
    poly_y = [2, 1, 0, 0, 1, 2, 2]
    tick_max = _nice_tick_max(max(values.values()))
    ylo, yhi = -0.55, 2.5
    settings = {
        "figsize": (6, 6),
        "title": "",
        "xlim": (-1.5 * tick_max, 1.5 * tick_max),
        "ylim": (ylo, yhi),
        "tick_step": tick_max / 2.0,
        "grid": False,
        "label_offset": 0.15,
        "majortick_length": 0.06,
        "majortick_offset": 0,
        "abs_ticks": True,
        "xlabel": "meq/L",
        "y_tick_labels": dict(CATIONS),
        "secondary_y": {
            "range": [ylo, yhi],
            "tick_labels": dict(ANIONS),
        },
    }
    layers = [
        LayerSpec(
            geom=GeomPolygon(edgecolor="black", edgewidth=1.5),
            stat=StatIdentity(),
            visual_mapping={"x": poly_x, "y": poly_y, "color": "lightblue"},
        ),
        LayerSpec(
            geom=GeomLine(),
            stat=StatIdentity(),
            visual_mapping={
                "x": [0, 0],
                "y": [ylo, yhi],
                "color": "black",
                "style": "dashed",
            },
        ),
    ]
    return build_spec(
        data=pd.DataFrame({"x": poly_x, "y": poly_y}),
        mappings={},
        settings=settings,
        context={},
        template_name="stiff",
        coord=CoordCartesian(),
        layers=layers,
    )


class TestNiceTickMax:
    def test_typical_meq(self):
        assert _nice_tick_max(15) == 20

    def test_large_saline(self):
        assert _nice_tick_max(580) == 1000

    def test_small_fresh(self):
        assert _nice_tick_max(3) == 5

    def test_minimum_value(self):
        assert _nice_tick_max(1) == 1


class TestStiffSpecContract:
    _SAMPLE = dict(ca=10, mg=5, na_k=8, cl=12, hco3=15, so4=3)

    def _spec(self, **kw):
        return plot_stiff(**{**self._SAMPLE, **kw})

    def test_returns_figure_spec_with_unchanged_template_name(self):
        spec = self._spec()
        assert isinstance(spec, FigureSpec)
        assert spec.template_name == "stiff"

    def test_coord_is_cartesian(self):
        spec = self._spec()
        assert isinstance(spec.coord, CoordCartesian)
        assert spec.coord.name == "cartesian"

    def test_symmetric_xlim_about_zero(self):
        spec = self._spec()
        xlo, xhi = spec.settings["xlim"]
        assert xlo == pytest.approx(-xhi)
        assert xlo < 0.0 < xhi

    def test_x_ruler_uses_half_tick_max(self):
        spec = self._spec()
        tick_max = _nice_tick_max(max(self._SAMPLE.values()))
        assert spec.settings["xlim"] == (-1.5 * tick_max, 1.5 * tick_max)
        assert spec.settings["tick_step"] == pytest.approx(tick_max / 2.0)
        assert spec.settings["abs_ticks"] is True
        assert spec.settings["xlabel"] == "meq/L"

    def test_row_grid_off(self):
        spec = self._spec()
        assert spec.settings["grid"] is False

    def test_ylim_room_above_and_below_rows(self):
        assert self._spec().settings["ylim"] == (-0.55, 2.5)

    def test_cation_labels_declared_on_left_y(self):
        spec = self._spec()
        assert spec.settings["y_tick_labels"] == CATIONS

    def test_fontsize_opt_in(self):
        spec = self._spec(fontsize=13)
        assert spec.settings["fontsize"] == 13

    def test_fontsize_absent_by_default(self):
        assert "fontsize" not in self._spec().settings

    def test_anion_labels_declared_on_secondary_y(self):
        spec = self._spec()
        assert spec.settings["secondary_y"]["tick_labels"] == ANIONS

    def test_secondary_y_range_matches_ylim_for_row_alignment(self):
        spec = self._spec()
        assert spec.settings["secondary_y"]["range"] == list(spec.settings["ylim"])


class TestPlotStiffLayersAndData:
    def test_figsize_honored(self):
        spec = plot_stiff(ca=1, mg=1, na_k=1, cl=1, hco3=1, so4=1, figsize=(8, 8))
        assert spec.settings["figsize"] == (8, 8)

    def test_title_lands_in_settings(self):
        spec = plot_stiff(ca=1, mg=1, na_k=1, cl=1, hco3=1, so4=1, title="Test")
        assert spec.settings["title"] == "Test"

    def test_polygon_raw_signed_meq_coordinates(self):
        spec = plot_stiff(ca=10, mg=5, na_k=8, cl=12, hco3=15, so4=3)
        x = spec.data["x"].tolist()
        y = spec.data["y"].tolist()
        assert len(x) == len(y) == 7
        # Cations on the left are negative (-na_k, -ca, -mg) at y = 2, 1, 0.
        assert x[:3] == [-8, -10, -5]
        assert y[:3] == [2, 1, 0]
        # Anions on the right are positive (+cl, +hco3, +so4) at y = 0, 1, 2.
        assert x[3:6] == [12, 15, 3]
        assert y[3:6] == [0, 1, 2]
        # Closing back to the first vertex (-na_k, y=2).
        assert x[6] == -8 and y[6] == 2

    def test_polygon_vertices_signed_by_side(self):
        spec = plot_stiff(ca=10, mg=5, na_k=8, cl=12, hco3=15, so4=3)
        x = spec.data["x"].tolist()
        assert all(v < 0 for v in x[:3])
        assert all(v > 0 for v in x[3:6])

    def test_layers_are_polygon_and_clipped_dashed_center(self):
        spec = plot_stiff(ca=10, mg=5, na_k=8, cl=12, hco3=15, so4=3)
        assert [layer.geom.name for layer in spec.layers] == ["polygon", "line"]
        polygon = spec.layers[0].geom
        assert isinstance(polygon, GeomPolygon)
        assert polygon.edgecolor == "black"
        assert polygon.edgewidth == 1.5
        assert spec.layers[0].visual_mapping["color"] == "lightblue"
        divider = spec.layers[1]
        assert isinstance(divider.geom, GeomLine)
        assert divider.visual_mapping["x"] == [0, 0]
        # The segment spans exactly the frame box so it never leaks past the
        # axis bounds into the caption strip or above the box.
        assert divider.visual_mapping["y"] == list(spec.settings["ylim"])
        assert divider.visual_mapping["style"] == "dashed"

    def test_serialization_roundtrip_preserves_data_and_settings(self):
        spec = plot_stiff(ca=10, mg=5, na_k=8, cl=12, hco3=15, so4=3, title="Well 1")
        restored = spec_from_json(spec_to_json(spec))
        assert restored.template_name == "stiff"
        pd.testing.assert_frame_equal(restored.data, spec.data)
        assert restored.settings["title"] == "Well 1"
        assert restored.settings["xlabel"] == "meq/L"
        assert isinstance(restored.coord, CoordCartesian)
        axis = parse_axis_settings(restored.settings, restored.coord)
        source = parse_axis_settings(spec.settings, spec.coord)
        assert axis.xlim == source.xlim
        assert axis.tick_step == source.tick_step
        assert axis.abs_ticks is True
        # JSON normalizes dict keys to strings; compare after casting back.
        cation_labels = {int(k): v for k, v in restored.settings["y_tick_labels"].items()}
        assert cation_labels == CATIONS
        anion_labels = {
            int(k): v
            for k, v in restored.settings["secondary_y"]["tick_labels"].items()
        }
        assert anion_labels == ANIONS

    def test_serialization_roundtrip_preserves_layers(self):
        spec = plot_stiff(ca=1, mg=1, na_k=1, cl=8, hco3=1, so4=1)
        restored = spec_from_json(spec_to_json(spec))
        assert [layer.geom.name for layer in restored.layers] == ["polygon", "line"]
        assert isinstance(restored.layers[0].geom, GeomPolygon)


class TestStiffRenderSmoke:
    def _render(self):
        from geofig_engine.renderers import MatplotlibRenderer

        renderer = MatplotlibRenderer()
        spec = plot_stiff(ca=10, mg=5, na_k=8, cl=12, hco3=15, so4=3, title="Smoke")
        assert renderer.supports(spec) is True
        return renderer.render(spec), spec

    def test_single_axes_with_filled_polygon(self):
        fig, _ = self._render()
        assert len(fig.axes) == 1
        ax = fig.axes[0]
        assert any(isinstance(p, MplPolygon) for p in ax.patches)

    def test_cation_and_anion_labels_render(self):
        fig, _ = self._render()
        texts = [t.get_text() for t in fig.axes[0].texts]
        for label in (*CATIONS.values(), *ANIONS.values()):
            assert label in texts

    def test_meq_caption_renders(self):
        fig, _ = self._render()
        texts = {t.get_text() for t in fig.axes[0].texts}
        assert "meq/L" in texts

    def test_abs_x_tick_labels(self):
        fig, _ = self._render()
        ticks = {
            t.get_text()
            for t in fig.axes[0].texts
            if t.get_text().isdigit() and np.asarray(t.get_position())[1] < 0
        }
        assert ticks == {"0", "10", "20"}

    def test_x_labels_and_caption_within_viewport(self):
        """Regression: the x-scale and meq/L caption must not clip off-canvas."""
        fig, _ = self._render()
        ax = fig.axes[0]
        ymin = ax.get_ylim()[0]
        labels = {t.get_text(): t for t in ax.texts}
        for text in (labels.get("meq/L"), labels.get("10"), labels.get("20")):
            assert text is not None
            assert text.get_position()[1] >= ymin - 1e-9

    def test_no_interior_grid_or_mid_line(self):
        fig, _ = self._render()
        ax = fig.axes[0]
        assert not any(line.get_linestyle() == ":" for line in ax.lines)

    def test_x_axis_majorticks_at_interval_numbers(self):
        fig, spec = self._render()
        ax = fig.axes[0]
        ylo, yhi = spec.settings["ylim"]
        length = spec.settings["majortick_length"]
        nubs = {}
        for line in ax.lines:
            xs = np.asarray(line.get_xdata())
            ys = np.asarray(line.get_ydata())
            if len(xs) == 2 and np.allclose(xs, xs[0]) and abs(ys[1] - ys[0]) == pytest.approx(length):
                nubs[round(float(xs[0]), 6)] = line
        for tx in (-20, -10, 0, 10, 20):
            assert tx in nubs, f"missing majortick at x={tx}"
            line = nubs[tx]
            ys = np.asarray(line.get_ydata())
            # majortick_offset 0 -> entirely exterior, below the frame edge.
            assert float(min(ys)) == pytest.approx(ylo - length, abs=1e-9)
            assert float(max(ys)) == pytest.approx(ylo, abs=1e-9)
            assert line.get_linewidth() == pytest.approx(
                spec.settings.get("majortick_width", 1.0)
            )
            assert line.get_color() == spec.settings.get("majortick_color", "black")

    def test_named_rows_get_majorticks_on_both_flanks(self):
        fig, spec = self._render()
        ax = fig.axes[0]
        length = spec.settings["majortick_length"]
        xlo, xhi = spec.settings["xlim"]
        left_rows, right_rows = set(), set()
        for line in ax.lines:
            xs = np.asarray(line.get_xdata())
            ys = np.asarray(line.get_ydata())
            if len(xs) != 2 or not np.allclose(ys, ys[0]):
                continue
            if abs(xs[1] - xs[0]) != pytest.approx(length):
                continue
            y = round(float(ys[0]), 6)
            if min(xs) == pytest.approx(xlo - length) and max(xs) == pytest.approx(xlo):
                left_rows.add(y)
            if min(xs) == pytest.approx(xhi) and max(xs) == pytest.approx(xhi + length):
                right_rows.add(y)
        # Named rows are interior labels, so only y = 0, 1, 2 get ticks.
        assert left_rows == {0.0, 1.0, 2.0}
        assert right_rows == {0.0, 1.0, 2.0}

    def test_title_renders_as_suptitle(self):
        fig, _ = self._render()
        assert fig._suptitle.get_text() == "Smoke"

    def test_y_limits_are_not_collapsed_by_equal_aspect(self):
        """Regression: the wide stiff frame must not squash the y range."""
        fig, _ = self._render()
        ax = fig.axes[0]
        y0, y1 = ax.get_ylim()
        assert y1 - y0 < 8  # aspect-equal would expand this to ~50+
        assert ax.get_aspect() != 1


# ---------------------------------------------------------------------------
# Registry template recipe (Phase 23 WP6)
# ---------------------------------------------------------------------------


class TestStiffRegistryRecipe:
    _SAMPLE = _GOLDEN_IONS

    @staticmethod
    def _frame(**overrides):
        values = {**TestStiffRegistryRecipe._SAMPLE, **overrides}
        return pd.DataFrame({key: [value] for key, value in values.items()})

    @staticmethod
    def _png_bytes(fig):
        from io import BytesIO

        buffer = BytesIO()
        fig.savefig(buffer, format="png")
        return buffer.getvalue()

    def test_builder_returns_template_recipe(self):
        recipe = stiff_builder()
        assert isinstance(recipe, TemplateRecipe)
        assert not isinstance(recipe, SpecRecipe)
        assert recipe.name == "stiff"

    def test_recipe_declares_derived_vertices_and_settings_hook(self):
        recipe = stiff_builder()
        assert [step.name for step in recipe.derived] == ["vertices"]
        assert isinstance(recipe.derived[0].stat, StatStiffVertices)
        assert set(recipe.derived[0].columns) == {"x", "y"}
        assert callable(recipe.settings_from_data)

    def test_build_specs_matches_plot_stiff(self):
        recipe = stiff_builder()
        specs = build_template_specs(self._frame(), recipe)
        assert len(specs) == 1

        spec = specs[0]
        expected = plot_stiff(**self._SAMPLE)
        pd.testing.assert_frame_equal(spec.data, expected.data)
        assert spec.settings == expected.settings
        assert [layer.geom.name for layer in spec.layers] == [
            layer.geom.name for layer in expected.layers
        ]

    def test_render_template_matches_plot_stiff_png(self):
        canonical = render_template(data=self._frame(), template="stiff")[0]
        direct = MatplotlibRenderer().render(plot_stiff(**self._SAMPLE))
        assert self._png_bytes(canonical) == self._png_bytes(direct)

    def test_render_template_matches_pre_wp_golden_png(self):
        canonical = render_template(data=self._frame(), template="stiff")[0]
        golden = MatplotlibRenderer().render(_pre_wp_golden_spec())
        assert self._png_bytes(canonical) == self._png_bytes(golden)

    def test_settings_override_reaches_render(self):
        recipe = stiff_builder(
            settings={"title": "Registry Stiff", "figsize": (7, 5), "fontsize": 12}
        )
        spec = build_template_specs(self._frame(), recipe)[0]
        assert spec.settings["title"] == "Registry Stiff"
        assert spec.settings["figsize"] == (7, 5)
        assert spec.settings["fontsize"] == 12

        figure = render_template(
            data=self._frame(),
            template="stiff",
            settings={"title": "Registry Stiff", "figsize": (7, 5)},
        )[0]
        assert figure._suptitle.get_text() == "Registry Stiff"
        assert figure.get_size_inches().tolist() == [7.0, 5.0]

    def test_user_presentation_wins_over_defaults(self):
        spec = build_template_specs(
            self._frame(),
            "stiff",
            settings={"title": "Mine", "figsize": (8, 4), "fontsize": 11},
        )[0]
        assert spec.settings["title"] == "Mine"
        assert spec.settings["figsize"] == (8, 4)
        assert spec.settings["fontsize"] == 11

    def test_data_derived_structural_settings_override_user_values(self):
        spec = build_template_specs(
            self._frame(),
            "stiff",
            settings={
                "title": "Mine",
                "xlim": (0, 0),
                "ylim": (0, 0),
                "tick_step": 999,
                "secondary_y": {"range": [0, 0], "tick_labels": {0: "wrong"}},
            },
        )[0]
        assert spec.settings["title"] == "Mine"
        assert spec.settings["xlim"] == (-75.0, 75.0)
        assert spec.settings["ylim"] == (-0.55, 2.5)
        assert spec.settings["tick_step"] == 25.0
        assert spec.settings["secondary_y"]["range"] == list(spec.settings["ylim"])
        assert spec.settings["secondary_y"]["tick_labels"] == ANIONS

    def test_missing_ion_column_raises(self):
        frame = self._frame().drop(columns=["ca"])
        with pytest.raises(ValueError, match=r"requires missing columns.*\['ca'\]"):
            build_template_specs(frame, "stiff")

    def test_multiple_rows_raise_shared_data_contract_error(self):
        frame = pd.concat([self._frame(), self._frame()], ignore_index=True)
        with pytest.raises(
            ValueError,
            match=r"Data contract violation for template 'stiff': data.row_count "
            r"requires exactly 1 row\(s\); got 2",
        ):
            build_template_specs(frame, "stiff")

    def test_declared_capabilities_reject_iterators(self):
        from geofig_engine.core.iterator import DimensionIterator

        iterator = DimensionIterator(channel="ca", dimensions=["ca"])
        with pytest.raises(ValueError, match="Unsupported combination"):
            render_template(data=self._frame(), template="stiff", iterators=[iterator])

    def test_declared_capabilities_reject_facets(self):
        from geofig_engine.core.facet import Facet

        facet = Facet(name="ion", by=("ca",))
        with pytest.raises(ValueError, match="Unsupported combination"):
            render_template(data=self._frame(), template="stiff", facet=facet)