"""Tests for Piper diagram — declarative triaxis child plans (Phase 23 WP5)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
import dataclasses
from collections import Counter

import matplotlib
matplotlib.use("Agg")

from geofig_engine import build_template_specs, get_template, render_template
from geofig_engine.core.coord import CoordCartesian, CoordTriaxis, TernaryCoord
from geofig_engine.core.geom import GeomPoint
from geofig_engine.engine.api import SpecRecipe, TemplateRecipe
from geofig_engine.templates import build_piper_specs, piper_builder
from geofig_engine.serialize import coord_to_dict, coord_from_dict


# ---------------------------------------------------------------------------
# Shared test data
# ---------------------------------------------------------------------------

_DATA = pd.DataFrame({
    "Ca": [1.0, 2.0], "Mg": [0.5, 1.0], "Na+K": [0.3, 0.5],
    "HCO3": [2.0, 3.0], "SO4": [0.2, 0.4], "Cl": [0.1, 0.2],
})


# ---------------------------------------------------------------------------
# build_piper_specs — declarative linked-axes structure
# ---------------------------------------------------------------------------


class TestBuildPiperSpecs:
    def test_returns_list_of_specs(self):
        specs = build_piper_specs(_DATA)
        assert len(specs) == 1

    def test_spec_has_children_not_piper_coord(self):
        specs = build_piper_specs(_DATA)
        spec = specs[0]
        assert isinstance(spec.coord, CoordCartesian)
        assert len(spec.children) == 3

    def test_child_names_and_types(self):
        specs = build_piper_specs(_DATA)
        spec = specs[0]
        # Children are unnamed FigureSpecs; check coords
        coords = [type(c.coord).__name__ for c in spec.children]
        assert coords == ["CoordTriaxis", "CoordTriaxis", "CoordCartesian"]

    def test_left_child_has_triaxis_coord_and_transform(self):
        specs = build_piper_specs(_DATA)
        left = specs[0].children[0]
        assert isinstance(left.coord, CoordTriaxis)
        assert not isinstance(left.coord, TernaryCoord)
        assert left.coord.handedness == "left"
        assert left.coord.channels == ("x", "y", "z")
        assert left.coord.labels == (r"$Ca^{++}$", r"$Mg^{++}$", r"$(Na+K)^{+}$")
        assert left.transform.ops == (("scale", (0.5, 0.5)),)


class TestBuildPiperSpecsStyle:
    def test_fontsize_threads_into_children_and_parent(self):
        specs = build_piper_specs(_DATA, fontsize=14)
        spec = specs[0]
        assert spec.settings["fontsize"] == 14
        for child in spec.children:
            assert child.settings["fontsize"] == 14

    def test_point_size_baked_into_point_layers(self):
        specs = build_piper_specs(_DATA, point_size=40)
        spec = specs[0]
        for child in spec.children:
            assert child.layers[0].visual_mapping["size"] == 40

    def test_style_knobs_absent_by_default(self):
        specs = build_piper_specs(_DATA)
        spec = specs[0]
        assert "fontsize" not in spec.settings
        for child in spec.children:
            assert "fontsize" not in child.settings
            assert "size" not in child.layers[0].visual_mapping

    def test_right_child_has_triaxis_coord_and_transform(self):
        specs = build_piper_specs(_DATA)
        right = specs[0].children[1]
        assert isinstance(right.coord, CoordTriaxis)
        assert not isinstance(right.coord, TernaryCoord)
        assert right.coord.handedness == "right"
        assert right.coord.channels == ("x", "y", "z")
        assert right.coord.labels == (
            r"$Cl^{-}$",
            r"$SO_4^{--}$",
            r"$HCO_3^{-} + CO_3^{--}$",
        )
        assert right.transform.ops == (
            ("scale", (-0.5, 0.5)),
            ("translate", (1.2, 0.0)),
        )

    def test_diamond_child_is_cartesian(self):
        specs = build_piper_specs(_DATA)
        dia = specs[0].children[2]
        assert isinstance(dia.coord, CoordCartesian)
        m = dia.transform.matrix()
        # translate=(0.6, 0.1), rotate=45, scale=(sqrt2/400, sqrt6/400)
        assert m[0, 2] == pytest.approx(0.6)
        assert m[1, 2] == pytest.approx(0.1)
        assert dia.transform.ops[0] == ("rotate", 45.0)

    def test_children_have_layers(self):
        specs = build_piper_specs(_DATA)
        for child in specs[0].children:
            assert len(child.layers) == 1
            assert isinstance(child.layers[0].geom, GeomPoint)

    def test_left_child_has_triaxis_channels(self):
        specs = build_piper_specs(_DATA)
        left = specs[0].children[0]
        vm = left.layers[0].visual_mapping
        for ch in ("x", "y", "z"):
            assert ch in vm

    def test_diamond_child_has_xy(self):
        specs = build_piper_specs(_DATA)
        dia = specs[0].children[2]
        vm = dia.layers[0].visual_mapping
        assert "x" in vm
        assert "y" in vm

    def test_children_have_settings(self):
        specs = build_piper_specs(_DATA)
        # Per-panel titles were dropped; left/right opt into ternary axis arrows.
        left = specs[0].children[0]
        right = specs[0].children[1]
        assert left.settings == {"axis_arrows": True, "axis_label_policy": "parallel"}
        assert right.settings == {"axis_arrows": True, "axis_label_policy": "parallel"}
        dia = specs[0].children[2]
        # Diamond primary axes are declared normalized (0 .. 100) and reversed via
        # explicit flags, so their arrows point inward toward the triangle's
        # shared base region (arrows always point toward increasing data).
        assert dia.settings["xlim"] == (0, 100)
        assert dia.settings["ylim"] == (0, 100)
        assert dia.settings["x_reversed"] is True
        assert dia.settings["y_reversed"] is True
        assert dia.settings["grid_step"] == 20
        # The diamond opts into cartesian axis arrows (all four edges).
        assert dia.settings.get("axis_arrows", False) is True
        # Secondary axes for the diamond's upper edges (identity mapping here).
        assert dia.settings["secondary_x"]["range"] == [0, 100]
        assert dia.settings["secondary_y"]["range"] == [0, 100]

    def test_custom_title(self):
        specs = build_piper_specs(_DATA, title="My Piper")
        assert specs[0].settings["title"] == "My Piper"

    def test_mapping_adds_color_channel(self):
        data = _DATA.copy()
        data["group"] = ["A", "B"]
        specs = build_piper_specs(data, mapping={"color": "group"})
        for child in specs[0].children:
            assert "color" in child.mappings

    def test_mapping_adds_marker_channel(self):
        data = _DATA.copy()
        data["group"] = ["A", "B"]
        specs = build_piper_specs(data, mapping={"color": "group",
                                                  "marker": "group"})
        for child in specs[0].children:
            assert "color" in child.mappings
            assert "marker" in child.mappings

    def test_missing_ion_column_raises(self):
        bad_data = pd.DataFrame({"Ca": [1], "Mg": [1]})
        with pytest.raises(ValueError, match="ion column"):
            build_piper_specs(bad_data)


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


class TestPiperRenderer:
    def test_render_piper_single_axes(self):
        from geofig_engine.renderers import MatplotlibRenderer
        renderer = MatplotlibRenderer()
        specs = build_piper_specs(_DATA)
        assert renderer.supports(specs[0]) is True
        fig = renderer.render(specs[0])
        assert fig is not None
        assert len(fig.axes) == 1

    def test_render_with_mapping(self):
        from geofig_engine.renderers import MatplotlibRenderer
        data = _DATA.copy()
        data["group"] = ["A", "B"]
        renderer = MatplotlibRenderer()
        specs = build_piper_specs(data, mapping={"color": "group"})
        fig = renderer.render(specs[0])
        assert fig is not None

    def test_diamond_renders_secondary_ticks(self):
        from geofig_engine.renderers import MatplotlibRenderer
        renderer = MatplotlibRenderer()
        specs = build_piper_specs(_DATA)
        fig = renderer.render(specs[0])
        ax = fig.axes[0]
        texts = [t.get_text() for t in ax.texts]
        # Upper-edge scales: interior ticks toward the apex.
        assert "80" in texts
        assert "60" in texts
        assert "40" in texts
        assert "20" in texts
        # Secondary axis titles (charge-bearing mathtext labels).
        assert "$SO_4^{--}$ + $Cl^{-}$" in texts
        assert "$Ca^{++}$ + $Mg^{++}$" in texts

    def test_diamond_has_majortick_stub_segments(self):
        """The piper diamond opts into majorticks (Phase 14.59).

        The diamond stamps its tick nubs through a 45-degree rotate + scale
        transform, so the nubs are diagonal 2-point segments whose display
        length is the local ``majortick_length`` (2.0) times the matrix scale.
        All four numeric edges tick at the four interior grid positions
        (20/40/60/80) => 16 nubs; everything else in the diagram is far
        longer.  The length threshold discriminates the stamped nubs from the
        ternary triangles' short axis segments.
        """
        from geofig_engine.renderers import MatplotlibRenderer
        renderer = MatplotlibRenderer()
        specs = build_piper_specs(_DATA)
        ax = renderer.render(specs[0]).axes[0]
        stub_lengths = []
        for line in ax.lines:
            xs = np.asarray(line.get_xdata())
            ys = np.asarray(line.get_ydata())
            if len(xs) != 2:
                continue
            length = np.hypot(xs[1] - xs[0], ys[1] - ys[0])
            if length < 0.1:
                stub_lengths.append(length)
        assert len(stub_lengths) == 16
        assert all(stub == pytest.approx(0.01, abs=1e-9) for stub in stub_lengths)

    def test_secondary_titles_use_axis_label_fontsize(self):
        from geofig_engine.renderers import MatplotlibRenderer
        renderer = MatplotlibRenderer()
        specs = build_piper_specs(_DATA)
        ax = renderer.render(specs[0]).axes[0]
        sizes = {
            t.get_text(): t.get_fontsize()
            for t in ax.texts
            if t.get_text() in ("$SO_4^{--}$ + $Cl^{-}$", "$Ca^{++}$ + $Mg^{++}$")
        }
        # Unified under axis_label (default 7): matches the ternary ion labels.
        assert sizes == {"$SO_4^{--}$ + $Cl^{-}$": 7.0, "$Ca^{++}$ + $Mg^{++}$": 7.0}

    def test_font_resolution_generic_and_per_element(self):
        from geofig_engine.renderers import MatplotlibRenderer
        renderer = MatplotlibRenderer()
        specs = build_piper_specs(_DATA)
        cartesian_children = []
        new_children = []
        for child in specs[0].children:
            if isinstance(child.coord, CoordCartesian):
                cartesian_children.append(child)
                child = dataclasses.replace(
                    child,
                    settings={**child.settings, "fontsize": 9, "tick_fontsize": 6},
                )
            new_children.append(child)
        assert len(cartesian_children) == 1

        spec = dataclasses.replace(specs[0], children=tuple(new_children))
        ax = renderer.render(spec).axes[0]

        secondary = {
            t.get_text(): t.get_fontsize()
            for t in ax.texts
            if t.get_text() in ("$SO_4^{--}$ + $Cl^{-}$", "$Ca^{++}$ + $Mg^{++}$")
        }
        # axis_label unset -> generic fontsize (9) fallback.
        assert secondary == {"$SO_4^{--}$ + $Cl^{-}$": 9.0, "$Ca^{++}$ + $Mg^{++}$": 9.0}

        # Cartesian child ticks use per-element tick_fontsize (6), beating generic.
        tick_sizes = Counter(
            t.get_fontsize()
            for t in ax.texts
            if t.get_text() in ("20", "40", "60", "80")
        )
        assert tick_sizes[6.0] > 0
        # Ternary children (untouched) keep the built-in tick default (5).
        assert tick_sizes[5.0] > 0


# ---------------------------------------------------------------------------
# Charge-bearing ion labels
# ---------------------------------------------------------------------------


class TestPiperChargeLabels:
    def test_ternary_ion_labels_show_charges_and_hco3_composite(self):
        from geofig_engine.renderers import MatplotlibRenderer
        specs = build_piper_specs(_DATA)
        ax = MatplotlibRenderer().render(specs[0]).axes[0]
        texts = set(t.get_text() for t in ax.texts)
        # Cation triangle vertices.
        assert r"$Mg^{++}$" in texts
        assert r"$Ca^{++}$" in texts
        assert r"$(Na+K)^{+}$" in texts
        # Anion triangle vertices (HCO3 shows the HCO3+CO3 compound label).
        assert r"$SO_4^{--}$" in texts
        assert r"$Cl^{-}$" in texts
        assert r"$HCO_3^{-} + CO_3^{--}$" in texts
        # Diamond axis titles summarize the two summed ions per axis.
        assert r"$SO_4^{--}$ + $Cl^{-}$" in texts
        assert r"$Ca^{++}$ + $Mg^{++}$" in texts

    def test_data_columns_unchanged_by_label_overrides(self):
        """Labels are display-only; data still flows through canonical channels."""
        specs = build_piper_specs(_DATA)
        left = specs[0].children[0]
        right = specs[0].children[1]
        assert left.coord.channels == ("x", "y", "z")
        assert right.coord.channels == ("x", "y", "z")
        assert left.coord.labels == (r"$Ca^{++}$", r"$Mg^{++}$", r"$(Na+K)^{+}$")
        assert right.coord.labels == (
            r"$Cl^{-}$",
            r"$SO_4^{--}$",
            r"$HCO_3^{-} + CO_3^{--}$",
        )

    def test_custom_label_override(self):
        specs = build_piper_specs(
            _DATA, labels={"Ca": r"$Ca^{2+}$", "HCO3": "Alkalinity"}
        )
        left = specs[0].children[0]
        right = specs[0].children[1]
        assert left.coord.labels == (r"$Ca^{2+}$", r"$Mg^{++}$", r"$(Na+K)^{+}$")
        assert right.coord.labels == (r"$Cl^{-}$", r"$SO_4^{--}$", "Alkalinity")

    def test_ternary_labels_serialize_roundtrip(self):
        coord = TernaryCoord(
            channels=("SO4", "Cl", "HCO3"),
            handedness="right",
            labels=(r"$SO_4^{--}$", r"$Cl^{-}$", r"$HCO_3^{-} + CO_3^{--}$"),
        )
        restored = coord_from_dict(coord_to_dict(coord))
        assert isinstance(restored, TernaryCoord)
        assert restored.channels == ("SO4", "Cl", "HCO3")
        assert restored.labels == coord.labels


# ---------------------------------------------------------------------------
# Axis label policy (parallel labels, upright tick labels)
# ---------------------------------------------------------------------------


class TestPiperAxisLabelPolicy:
    def test_default_is_parallel(self):
        specs = build_piper_specs(_DATA)
        for child in specs[0].children:
            assert child.settings["axis_label_policy"] == "parallel"
            assert "tick_label_policy" not in child.settings

    def test_parallel_only_axis_labels(self):
        specs = build_piper_specs(_DATA, axis_label_policy="parallel")
        for child in specs[0].children:
            assert child.settings["axis_label_policy"] == "parallel"
            assert "tick_label_policy" not in child.settings

    def test_invalid_policy_rejected(self):
        with pytest.raises(ValueError, match="axis_label_policy"):
            build_piper_specs(_DATA, axis_label_policy="diagonal")

    def test_parallel_rotates_ion_labels_ticks_upright(self):
        from geofig_engine.renderers import MatplotlibRenderer
        specs = build_piper_specs(_DATA, axis_label_policy="parallel")
        ax = MatplotlibRenderer().render(specs[0]).axes[0]
        rotations = {
            t.get_text(): round(t.get_rotation(), 6)
            for t in ax.texts
        }
        # Ion edge labels follow their own edge tangent, flipped to rightside-up
        # when the tangent angle is outside ±90° (rightside-up normalization).
        # Left triangle: Ca (apex) base 0°, Mg (bottom-left) left edge 60°,
        # Na+K (bottom-right) right edge 120°→-60°→300°.
        assert rotations[r"$Ca^{++}$"] == pytest.approx(0.0)
        assert rotations[r"$Mg^{++}$"] == pytest.approx(60.0)
        assert rotations[r"$(Na+K)^{+}$"] == pytest.approx(300.0)
        # Right triangle is x-flipped (mirror): Cl (apex) base 0° (via mirror
        # 180°→0°), SO4 (bottom-left) appears on the world-right at 300°,
        # HCO3 (bottom-right) appears on the world-left at 60°.
        assert rotations[r"$Cl^{-}$"] == pytest.approx(0.0)
        assert rotations[r"$SO_4^{--}$"] == pytest.approx(300.0)
        assert rotations[r"$HCO_3^{-} + CO_3^{--}$"] == pytest.approx(60.0)
        # Tick labels stay upright: all numeric % ticks rotate 0°.
        tick_rots = {
            r for text, r in rotations.items() if text in ("20", "40", "60", "80")
        }
        assert all(abs(r) < 1e-6 for r in tick_rots)
        assert len(tick_rots) == 1

    def test_parallel_rotates_diamond_titles(self):
        from geofig_engine.renderers import MatplotlibRenderer
        specs = build_piper_specs(_DATA, axis_label_policy="parallel")
        ax = MatplotlibRenderer().render(specs[0]).axes[0]
        rotations = {
            t.get_text(): round(t.get_rotation(), 6)
            for t in ax.texts
        }
        anion_title = "$SO_4^{--}$ + $Cl^{-}$"
        cation_title = "$Ca^{++}$ + $Mg^{++}$"
        # Diamond rotated 45°; the two titles rotate parallel to the x/y axes.
        assert anion_title in rotations
        assert cation_title in rotations
        assert abs(rotations[anion_title]) > 1e-6
        assert abs(rotations[cation_title]) > 1e-6


# ---------------------------------------------------------------------------
# Parity: new linked spec matches legacy ternary/diamond math
# ---------------------------------------------------------------------------


class TestPiperParity:
    """Verify the declarative spec produces the same point positions
    as the legacy template-side math."""

    def test_ternary_positions_match_legacy(self):
        """Left triangle ternary projection matches _ternary_x/y from legacy."""
        h = np.sqrt(3) / 2.0
        specs = build_piper_specs(_DATA)
        spec = specs[0]

        left = spec.children[0]
        left_layer = left.layers[0]
        vm = left.coord.transform_visual_mapping(
            dict(left_layer.visual_mapping), left_layer.geom)
        x_new = vm["x"].to_numpy()
        y_new = vm["y"].to_numpy()

        # Legacy math. Left triangle: apex=Ca, bottom-left=Mg, bottom-right=Na+K.
        def _fracs(cols):
            total = _DATA[list(cols)].sum(axis=1)
            return [_DATA[c] / total for c in cols]

        cat_f = _fracs(("Ca", "Mg", "Na+K"))
        legacy_x = cat_f[2].to_numpy() + 0.5 * cat_f[0].to_numpy()
        legacy_y = h * cat_f[0].to_numpy()

        np.testing.assert_allclose(x_new, legacy_x, atol=1e-12)
        np.testing.assert_allclose(y_new, legacy_y, atol=1e-12)

    def test_diamond_positions_match_legacy(self):
        """Diamond percentage data + LinkTransform maps [0,100]² to correct diamond vertices."""
        h = np.sqrt(3) / 2.0
        specs = build_piper_specs(_DATA)
        spec = specs[0]

        dia = spec.children[2]
        vm = dia.layers[0].visual_mapping
        x_new = vm["x"].to_numpy()
        y_new = vm["y"].to_numpy()

        def _fracs(cols):
            total = _DATA[list(cols)].sum(axis=1)
            return [_DATA[c] / total for c in cols]

        cat_f = _fracs(("Ca", "Mg", "Na+K"))
        an_f = _fracs(("HCO3", "SO4", "Cl"))
        expected_cation_pct = (cat_f[0] + cat_f[1]).to_numpy() * 100
        expected_anion_pct = (an_f[1] + an_f[2]).to_numpy() * 100

        np.testing.assert_allclose(x_new, expected_anion_pct, atol=1e-12)
        np.testing.assert_allclose(y_new, expected_cation_pct, atol=1e-12)

        # Verify LinkTransform maps corners to correct diamond vertices
        corners_pct = np.array([[0, 0], [100, 0], [100, 100], [0, 100]], dtype=float)
        corners_world = dia.transform.transform_points(corners_pct)

        expected_world = np.array([
            [0.6, 0.1],          # bottom vertex
            [0.85, h / 2.0 + 0.1],  # right vertex (≈0.433)
            [0.6, h + 0.1],      # top vertex (≈0.866)
            [0.35, h / 2.0 + 0.1],  # left vertex (≈0.433)
        ])
        np.testing.assert_allclose(corners_world, expected_world, atol=1e-10)

    def test_right_triangle_positions_match_legacy(self):
        """Right triangle ternary projection matches legacy _ternary_x/y."""
        h = np.sqrt(3) / 2.0
        specs = build_piper_specs(_DATA)
        spec = specs[0]

        right = spec.children[1]
        right_layer = right.layers[0]
        vm = right.coord.transform_visual_mapping(
            dict(right_layer.visual_mapping), right_layer.geom)
        x_new = vm["x"].to_numpy()
        y_new = vm["y"].to_numpy()

        # Legacy math. Right triangle (right-handed): apex=Cl, bottom-right=SO4,
        # bottom-left=HCO3; x = 0.5*Cl + SO4 after the handedness mirror.
        def _fracs(cols):
            total = _DATA[list(cols)].sum(axis=1)
            return [_DATA[c] / total for c in cols]

        an_f = _fracs(("HCO3", "SO4", "Cl"))
        legacy_x = 0.5 * an_f[2].to_numpy() + an_f[1].to_numpy()
        legacy_y = h * an_f[2].to_numpy()

        np.testing.assert_allclose(x_new, legacy_x, atol=1e-12)
        np.testing.assert_allclose(y_new, legacy_y, atol=1e-12)

    def test_zero_ions_produce_zero_diamond(self):
        """Rows with all-zero ions land at diamond origin."""
        zero_data = pd.DataFrame({
            "Ca": [0.0], "Mg": [0.0], "Na+K": [0.0],
            "HCO3": [0.0], "SO4": [0.0], "Cl": [0.0],
        })
        specs = build_piper_specs(zero_data)
        dia = specs[0].children[2]
        x = dia.layers[0].visual_mapping["x"].to_numpy()
        y = dia.layers[0].visual_mapping["y"].to_numpy()
        np.testing.assert_allclose(x, 0.0, atol=1e-12)
        np.testing.assert_allclose(y, 0.0, atol=1e-12)


# ---------------------------------------------------------------------------
# Registry template recipe (Phase 23 WP5)
# ---------------------------------------------------------------------------


class TestPiperRegistryRecipe:
    def test_builder_returns_template_recipe(self):
        recipe = piper_builder()
        assert isinstance(recipe, TemplateRecipe)
        assert not isinstance(recipe, SpecRecipe)
        assert recipe.name == "piper"

    def test_builder_returns_three_child_plans(self):
        recipe = piper_builder()
        assert [child.name for child in recipe.children] == [
            "cation",
            "anion",
            "diamond",
        ]
        assert len(recipe.derived) == 1
        assert recipe.derived[0].name == "ion_fractions"

    def test_build_specs_matches_build_piper_specs(self):
        specs = build_template_specs(_DATA, "piper")
        expected = build_piper_specs(_DATA)

        assert len(specs) == len(expected) == 1
        assert specs[0].settings == expected[0].settings
        assert len(specs[0].children) == len(expected[0].children) == 3
        for child, want in zip(specs[0].children, expected[0].children):
            assert child.coord == want.coord
            assert child.transform.ops == want.transform.ops
            assert child.settings == want.settings

    def test_settings_override_title_and_point_size(self):
        recipe = get_template("piper")(
            settings={"title": "Registry Piper", "point_size": 11}
        )
        specs = build_template_specs(_DATA, recipe)
        assert specs[0].settings["title"] == "Registry Piper"
        for child in specs[0].children:
            assert child.layers[0].visual_mapping["size"] == 11

    def test_render_template_honors_settings(self):
        figures = render_template(
            data=_DATA, template="piper", settings={"title": "Registry Piper"}
        )
        assert len(figures) == 1
        assert figures[0]._suptitle.get_text() == "Registry Piper"

    def test_render_template_matches_build_piper_specs_png(self):
        from io import BytesIO

        from geofig_engine.renderers import MatplotlibRenderer

        canonical = render_template(data=_DATA, template="piper")[0]
        direct = MatplotlibRenderer().render(build_piper_specs(_DATA)[0])

        payloads = []
        for fig in (canonical, direct):
            buffer = BytesIO()
            fig.savefig(buffer, format="png")
            payloads.append(buffer.getvalue())
        assert payloads[0] == payloads[1]

    def test_template_recipe_rejects_iterators(self):
        from geofig_engine.core.iterator import DimensionIterator

        iterator = DimensionIterator(channel="Ca", dimensions=["Ca"])
        with pytest.raises(ValueError, match="Unsupported combination"):
            render_template(data=_DATA, template="piper", iterators=[iterator])

    def test_template_recipe_rejects_facets(self):
        from geofig_engine.core.facet import Facet

        facet = Facet(name="ion", by=("Ca",))
        with pytest.raises(ValueError, match="Unsupported combination"):
            render_template(data=_DATA, template="piper", facet=facet)
