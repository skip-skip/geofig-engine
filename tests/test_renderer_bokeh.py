"""Bokeh renderer contract (Phase 26.1 skeleton + Phase 26.2 cartesian geoms)."""

import math

import pandas as pd
import pytest

pytest.importorskip("bokeh")

from bokeh.core.enums import MarkerType
from bokeh.models import (
    DatetimeAxis,
    FactorRange,
    HoverTool,
    LogAxis,
    Range1d,
)
from bokeh.plotting import figure as bokeh_figure

from geofig_engine.core.coord import (
    CoordCartesian,
    CoordFixed,
    CoordFlipped,
    CoordGeo,
    CoordPolar,
    CoordTriaxis,
)
from geofig_engine.core.geom import (
    GeomAbline,
    GeomArea,
    GeomBar,
    GeomBox,
    GeomErrorbar,
    GeomFunctionLine,
    GeomHSpan,
    GeomLine,
    GeomPoint,
    GeomPolygon,
    GeomRect,
    GeomRibbon,
    GeomStepLine,
    GeomText,
    GeomVSpan,
)
from geofig_engine.core.layer import LayerSpec
from geofig_engine.core.spec import FigureSpec
from geofig_engine.core.stat import StatIdentity
from geofig_engine.renderers.bokeh import BokehRenderer
from geofig_engine.renderers.bokeh.util import (
    BOKEH_LINESTYLES,
    BOKEH_MARKERS,
    PT_TO_PX,
)


def make_spec(layers=None, settings=None, coord=None, children=None) -> FigureSpec:
    data = pd.DataFrame({"x": [1.0, 2.0, 3.0], "y": [2.0, 3.0, 4.0]})
    if layers is None:
        layers = [
            LayerSpec(
                geom=GeomPoint(),
                stat=StatIdentity(),
                visual_mapping={"x": data["x"], "y": data["y"]},
            )
        ]
    return FigureSpec(
        data=data,
        mappings={},
        settings=settings or {},
        context={},
        template_name="custom",
        coord=coord or CoordCartesian(),
        layers=layers,
        children=tuple(children or ()),
    )


def one_layer(geom, **mapping) -> list[LayerSpec]:
    return [
        LayerSpec(
            geom=geom,
            stat=StatIdentity(),
            visual_mapping={key: value for key, value in mapping.items()},
        )
    ]


def glyph_renderers(figure) -> list:
    return [model for model in figure.renderers if hasattr(model, "glyph")]


def glyph_classes(figure) -> list[str]:
    return [type(model.glyph).__name__ for model in glyph_renderers(figure)]


def make_model():
    model = bokeh_figure(title="demo")
    model.circle([1.0, 2.0], [3.0, 4.0])
    return model


class TestBokehPersistence:
    def test_default_suffix_is_html(self):
        assert BokehRenderer.default_suffix == "html"

    def test_save_writes_cdn_html_by_default(self, tmp_path):
        path = tmp_path / "plot.html"

        BokehRenderer().save(make_model(), path)

        html = path.read_text(encoding="utf-8")
        assert "<html" in html
        assert "cdn.bokeh.org" in html

    def test_save_inline_resources_embed_the_bundle(self, tmp_path):
        path = tmp_path / "plot.html"

        BokehRenderer().save(
            make_model(), path, {"bokeh": {"resources": "inline"}}
        )

        html = path.read_text(encoding="utf-8")
        assert "<html" in html
        assert "cdn.bokeh.org" not in html

    @pytest.mark.parametrize("resources", ["cdn", "server"])
    def test_save_non_inline_resources_use_cdn(self, tmp_path, resources):
        path = tmp_path / "plot.html"

        BokehRenderer().save(
            make_model(), path, {"bokeh": {"resources": resources}}
        )

        assert "cdn.bokeh.org" in path.read_text(encoding="utf-8")

    def test_save_title_comes_from_settings_or_file_stem(self, tmp_path):
        titled = tmp_path / "titled.html"
        BokehRenderer().save(make_model(), titled, {"title": "Spec title"})
        assert "<title>Spec title</title>" in titled.read_text(encoding="utf-8")

        stemmed = tmp_path / "file_stem.html"
        BokehRenderer().save(make_model(), stemmed)
        assert "<title>file_stem</title>" in stemmed.read_text(encoding="utf-8")

    def test_render_legend_returns_none(self):
        assert BokehRenderer().render_legend(None) is None


class TestPointGlyph:
    def test_renders_scatter(self):
        figure = BokehRenderer().render(make_spec())
        assert glyph_classes(figure) == ["Scatter"]

    def test_marker_is_translated(self):
        layers = one_layer(
            GeomPoint(), x=pd.Series([1.0, 2.0]), y=pd.Series([3.0, 4.0]), marker="^"
        )
        figure = BokehRenderer().render(make_spec(layers=layers))
        assert glyph_renderers(figure)[0].glyph.marker == "triangle"

    def test_size_is_converted_from_area_to_screen_diameter(self):
        layers = one_layer(
            GeomPoint(), x=pd.Series([1.0, 2.0]), y=pd.Series([3.0, 4.0]), size=100
        )
        figure = BokehRenderer().render(make_spec(layers=layers))
        glyph = glyph_renderers(figure)[0].glyph
        expected = 2.0 * math.sqrt(100.0 / math.pi) * PT_TO_PX
        assert glyph.size == pytest.approx(expected)

    def test_fill_colour_and_alpha_come_from_channels(self):
        layers = one_layer(
            GeomPoint(),
            x=pd.Series([1.0, 2.0]),
            y=pd.Series([3.0, 4.0]),
            color="red",
            alpha=0.4,
        )
        figure = BokehRenderer().render(make_spec(layers=layers))
        glyph = glyph_renderers(figure)[0].glyph
        assert glyph.fill_color == "red"
        assert glyph.fill_alpha == pytest.approx(0.4)

    def test_categorical_colour_splits_sources(self):
        data = pd.DataFrame(
            {"x": [1.0, 2.0, 3.0, 4.0], "y": [1.0, 2.0, 3.0, 4.0],
             "group": ["A", "A", "B", "B"]}
        )
        layers = [
            LayerSpec(
                geom=GeomPoint(),
                stat=StatIdentity(),
                visual_mapping={
                    "x": data["x"],
                    "y": data["y"],
                    "color": data["group"],
                },
            )
        ]
        figure = BokehRenderer().render(make_spec(layers=layers))
        renderers = glyph_renderers(figure)
        assert len(renderers) == 2
        assert [r.glyph.fill_color for r in renderers] == ["#1f77b4", "#ff7f0e"]
        assert [len(r.data_source.data["x"]) for r in renderers] == [2, 2]

    def test_marker_mapping_is_one_to_one_and_in_marker_type(self):
        assert len(BOKEH_MARKERS) == 15
        assert len(set(BOKEH_MARKERS.values())) == 15
        assert set(BOKEH_MARKERS.values()) <= set(MarkerType)


class TestLineGlyph:
    @staticmethod
    def _line_spec(**mapping) -> FigureSpec:
        data = pd.DataFrame({"x": [1.0, 2.0, 3.0], "y": [4.0, 2.0, 5.0]})
        mapping.setdefault("x", data["x"])
        mapping.setdefault("y", data["y"])
        return make_spec(layers=[LayerSpec(
            geom=GeomLine(), stat=StatIdentity(), visual_mapping=mapping
        )])

    def test_line_maps_style_width_and_alpha(self):
        figure = BokehRenderer().render(
            self._line_spec(style=":", width=2.0, alpha=0.4)
        )
        glyph = glyph_renderers(figure)[0].glyph
        # Bokeh stores "dotted" as its DashPattern.
        assert list(glyph.line_dash) == [2, 4]
        assert glyph.line_width == pytest.approx(2.0 * PT_TO_PX)
        assert glyph.line_alpha == pytest.approx(0.4)

    def test_mapped_linestyles_are_valid(self):
        assert set(BOKEH_LINESTYLES.values()) <= {
            "solid", "dashed", "dashdot", "dotted"
        }

    def test_varying_width_uses_segments(self):
        figure = BokehRenderer().render(
            self._line_spec(width=pd.Series([1.0, 2.0, 3.0]))
        )
        assert glyph_classes(figure) == ["Segment"]
        source = glyph_renderers(figure)[0].data_source
        assert "g_width" in source.data

    def test_varying_style_uses_segments(self):
        figure = BokehRenderer().render(
            self._line_spec(style=pd.Series(["-", "--", ":"], index=[0, 1, 2]))
        )
        assert glyph_classes(figure) == ["Segment"]

    def test_categorical_colour_groups_lines(self):
        data = pd.DataFrame(
            {"x": [1.0, 2.0, 3.0, 4.0], "y": [1.0, 2.0, 3.0, 4.0],
             "kind": ["a", "a", "b", "b"]}
        )
        figure = BokehRenderer().render(
            make_spec(layers=[LayerSpec(
                geom=GeomLine(),
                stat=StatIdentity(),
                visual_mapping={"x": data["x"], "y": data["y"], "color": data["kind"]},
            )])
        )
        assert len(glyph_renderers(figure)) == 2


class TestOtherGeoms:
    def test_step_line_renders_step_with_mode(self):
        layers = one_layer(
            GeomStepLine(where="mid"),
            x=pd.Series([1.0, 2.0]),
            y=pd.Series([3.0, 4.0]),
        )
        figure = BokehRenderer().render(make_spec(layers=layers))
        glyph = glyph_renderers(figure)[0].glyph
        assert type(glyph).__name__ == "Step"
        assert glyph.mode == "center"

    def test_area_renders_varea(self):
        layers = one_layer(
            GeomArea(), x=pd.Series([1.0, 2.0]), y=pd.Series([3.0, 4.0])
        )
        assert glyph_classes(BokehRenderer().render(make_spec(layers=layers))) == ["VArea"]

    def test_ribbon_renders_varea_with_bounds(self):
        layers = one_layer(
            GeomRibbon(),
            x=pd.Series([1.0, 2.0]),
            ymin=pd.Series([1.0, 2.0]),
            ymax=pd.Series([5.0, 6.0]),
        )
        figure = BokehRenderer().render(make_spec(layers=layers))
        assert glyph_classes(figure) == ["VArea"]
        source = glyph_renderers(figure)[0].data_source
        assert list(source.data["ymin"]) == [1.0, 2.0]
        assert list(source.data["ymax"]) == [5.0, 6.0]

    def test_polygon_renders_patch_and_splits_nan_parts(self):
        layers = one_layer(
            GeomPolygon(edgecolor="navy", edgewidth=2.0),
            x=pd.Series([0.0, 1.0, 1.0, float("nan"), 2.0, 3.0, 3.0]),
            y=pd.Series([0.0, 0.0, 1.0, float("nan"), 0.0, 0.0, 1.0]),
        )
        figure = BokehRenderer().render(make_spec(layers=layers))
        assert glyph_classes(figure) == ["Patch", "Patch"]
        glyph = glyph_renderers(figure)[0].glyph
        assert glyph.line_color == "navy"
        assert glyph.line_width == pytest.approx(2.0 * PT_TO_PX)

    def test_text_renders_text_with_rotation_and_size(self):
        layers = one_layer(
            GeomText(),
            x=pd.Series([1.0, 2.0]),
            y=pd.Series([3.0, 4.0]),
            label=pd.Series(["a", "b"]),
            size=12,
            angle=90,
            color="black",
        )
        figure = BokehRenderer().render(make_spec(layers=layers))
        glyph = glyph_renderers(figure)[0].glyph
        assert type(glyph).__name__ == "Text"
        assert glyph.text_font_size == "12pt"
        assert glyph.angle == pytest.approx(math.pi / 2)
        source = glyph_renderers(figure)[0].data_source
        assert list(source.data["text"]) == ["a", "b"]

    def test_errorbar_renders_bar_and_cap_segments(self):
        layers = one_layer(
            GeomErrorbar(),
            x=pd.Series([1.0, 2.0]),
            y=pd.Series([2.0, 2.0]),
            ymin=pd.Series([1.0, 1.0]),
            ymax=pd.Series([3.0, 3.0]),
            width=0.2,
        )
        figure = BokehRenderer().render(make_spec(layers=layers))
        assert glyph_classes(figure) == ["Segment", "Segment"]

    def test_abline_renders_line(self):
        layers = one_layer(GeomAbline(slope=2.0, intercept=1.0))
        assert glyph_classes(BokehRenderer().render(make_spec(layers=layers))) == ["Line"]

    def test_function_line_renders_line(self):
        layers = one_layer(GeomFunctionLine(func="x**2"))
        figure = BokehRenderer().render(
            make_spec(layers=layers, settings={"xlim": (0, 3), "ylim": (0, 9)})
        )
        assert glyph_classes(figure) == ["Line"]

    def test_hspan_renders_two_hspans(self):
        layers = one_layer(
            GeomHSpan(), ymin=1.0, ymax=2.0, color="grey", alpha=0.3
        )
        figure = BokehRenderer().render(make_spec(layers=layers))
        assert glyph_classes(figure) == ["HSpan", "HSpan"]

    def test_vspan_renders_two_vspans(self):
        layers = one_layer(GeomVSpan(), xmin=1.0, xmax=2.0)
        figure = BokehRenderer().render(make_spec(layers=layers))
        assert glyph_classes(figure) == ["VSpan", "VSpan"]

    def test_rect_renders_rect(self):
        layers = one_layer(GeomRect(), xmin=0.0, xmax=1.0, ymin=2.0, ymax=3.0)
        figure = BokehRenderer().render(make_spec(layers=layers))
        glyph = glyph_renderers(figure)[0].glyph
        assert type(glyph).__name__ == "Rect"
        assert glyph.width == pytest.approx(1.0)
        assert glyph.height == pytest.approx(1.0)


class TestBarGlyph:
    @staticmethod
    def _bar_spec(x, y, **mapping) -> FigureSpec:
        mapping.setdefault("x", pd.Series(x))
        mapping.setdefault("y", pd.Series(y))
        return make_spec(layers=[LayerSpec(
            geom=GeomBar(), stat=StatIdentity(), visual_mapping=mapping
        )])

    def test_renders_vbar(self):
        figure = BokehRenderer().render(self._bar_spec([1, 1, 2], [2.0, 3.0, 4.0]))
        assert glyph_classes(figure) == ["VBar"]

    def test_stack_produces_cumulative_top_and_bottom(self):
        spec = make_spec(layers=[LayerSpec(
            geom=GeomBar(position="stack"),
            stat=StatIdentity(),
            visual_mapping={"x": pd.Series([1, 1, 2]),
                            "y": pd.Series([2.0, 3.0, 4.0])},
        )])
        source = glyph_renderers(BokehRenderer().render(spec))[0].data_source
        assert list(source.data["top"]) == [2.0, 5.0, 4.0]
        assert list(source.data["bottom"]) == [0.0, 2.0, 0.0]

    def test_fill_normalises_each_group_to_one(self):
        spec = make_spec(layers=[LayerSpec(
            geom=GeomBar(position="fill"),
            stat=StatIdentity(),
            visual_mapping={"x": pd.Series([1, 1]),
                            "y": pd.Series([2.0, 3.0])},
        )])
        source = glyph_renderers(BokehRenderer().render(spec))[0].data_source
        assert list(source.data["top"]) == pytest.approx([0.4, 1.0])
        assert list(source.data["bottom"]) == pytest.approx([0.0, 0.4])

    def test_width_channel_and_per_bar_colour_alpha(self):
        spec = make_spec(layers=[LayerSpec(
            geom=GeomBar(),
            stat=StatIdentity(),
            visual_mapping={
                "x": pd.Series([1, 2, 3]),
                "y": pd.Series([2.0, 3.0, 4.0]),
                "color": pd.Series(["red", "green", "red"]),
                "alpha": pd.Series([0.2, 0.5, 0.9]),
                "width": 0.5,
            },
        )])
        figure = BokehRenderer().render(spec)
        assert len(glyph_renderers(figure)) == 2
        widths = [r.glyph.width for r in glyph_renderers(figure)]
        assert all(value == pytest.approx(0.5) for value in widths)


class TestAxes:
    def test_categorical_x_uses_factor_range_and_factor_coordinates(self):
        layers = one_layer(
            GeomPoint(),
            x=pd.Series(["a", "b", "a"]),
            y=pd.Series([1.0, 2.0, 3.0]),
        )
        figure = BokehRenderer().render(make_spec(layers=layers))
        assert isinstance(figure.x_range, FactorRange)
        assert list(figure.x_range.factors) == ["a", "b"]
        assert list(glyph_renderers(figure)[0].data_source.data["x"]) == ["a", "b", "a"]

    def test_log_scale_sets_axis_type(self):
        figure = BokehRenderer().render(
            make_spec(settings={"xscale": "log"})
        )
        assert isinstance(figure.xaxis[0], LogAxis)

    def test_datetime_scale_sets_axis_type(self):
        data = pd.DataFrame(
            {"x": pd.to_datetime(["2020-01-01", "2020-01-02"]), "y": [1.0, 2.0]}
        )
        layers = [LayerSpec(
            geom=GeomPoint(),
            stat=StatIdentity(),
            visual_mapping={"x": data["x"], "y": data["y"]},
        )]
        figure = BokehRenderer().render(make_spec(layers=layers))
        assert isinstance(figure.xaxis[0], DatetimeAxis)

    def test_explicit_limits_become_ranges(self):
        figure = BokehRenderer().render(
            make_spec(settings={"xlim": (0, 10), "ylim": (-5, 5)})
        )
        assert isinstance(figure.x_range, Range1d)
        assert (figure.x_range.start, figure.x_range.end) == (0.0, 10.0)
        assert (figure.y_range.start, figure.y_range.end) == (-5.0, 5.0)

    def test_axis_format_sets_title_labels_grid_and_fonts(self):
        figure = BokehRenderer().render(
            make_spec(
                settings={
                    "title": "Demo",
                    "xlabel": "X label",
                    "ylabel": "Y label",
                    "grid": False,
                    "fontsize": 20,
                }
            )
        )
        assert figure.title.text == "Demo"
        assert figure.xaxis[0].axis_label == "X label"
        assert figure.yaxis[0].axis_label == "Y label"
        assert figure.xgrid.grid_line_color is None
        assert figure.ygrid.grid_line_color is None
        assert figure.xaxis[0].major_label_text_font_size == "20pt"

    def test_flipped_coord_swaps_labels_and_limits(self):
        figure = BokehRenderer().render(
            make_spec(
                settings={"xlim": (0, 10), "ylim": (-5, 5),
                          "xlabel": "X", "ylabel": "Y"},
                coord=CoordFlipped(),
            )
        )
        assert figure.xaxis[0].axis_label == "Y"
        assert figure.yaxis[0].axis_label == "X"
        assert (figure.x_range.start, figure.x_range.end) == (-5.0, 5.0)
        assert (figure.y_range.start, figure.y_range.end) == (0.0, 10.0)

    def test_fixed_ratio_one_sets_match_aspect(self):
        figure = BokehRenderer().render(make_spec(coord=CoordFixed(1.0)))
        assert figure.match_aspect is True


class TestHoverAndSize:
    def test_hover_is_on_by_default_with_bound_channel_tooltips(self):
        data = pd.DataFrame(
            {"x": [1.0, 2.0], "y": [2.0, 3.0], "group": ["A", "B"]}
        )
        layers = [LayerSpec(
            geom=GeomPoint(),
            stat=StatIdentity(),
            visual_mapping={
                "x": data["x"], "y": data["y"], "color": data["group"]
            },
        )]
        figure = BokehRenderer().render(make_spec(layers=layers))
        hovers = [tool for tool in figure.tools if isinstance(tool, HoverTool)]
        assert len(hovers) == 1
        assert ("group", "@group") in hovers[0].tooltips

    def test_hover_can_be_disabled(self):
        figure = BokehRenderer().render(
            make_spec(settings={"bokeh": {"hover": False}})
        )
        assert not any(isinstance(tool, HoverTool) for tool in figure.tools)

    def test_hover_channel_list_limits_tooltips(self):
        data = pd.DataFrame(
            {"x": [1.0, 2.0], "y": [2.0, 3.0], "group": ["A", "B"]}
        )
        layers = [LayerSpec(
            geom=GeomPoint(),
            stat=StatIdentity(),
            visual_mapping={
                "x": data["x"], "y": data["y"], "color": data["group"]
            },
        )]
        figure = BokehRenderer().render(
            make_spec(layers=layers, settings={"bokeh": {"hover": ["color"]}})
        )
        hovers = [tool for tool in figure.tools if isinstance(tool, HoverTool)]
        assert hovers[0].tooltips == [("group", "@group")]

    def test_figsize_maps_to_pixels(self):
        figure = BokehRenderer().render(make_spec(settings={"figsize": (10, 6)}))
        assert (figure.width, figure.height) == (960, 576)

    def test_bokeh_size_settings_override_figsize(self):
        figure = BokehRenderer().render(
            make_spec(settings={"figsize": (10, 6),
                                "bokeh": {"width": 400, "height": 300}})
        )
        assert (figure.width, figure.height) == (400, 300)


class TestUnsupportedSurface:
    @pytest.mark.parametrize(
        "coord",
        [CoordPolar(), CoordTriaxis(), CoordGeo(), CoordFixed(2.0)],
    )
    def test_unsupported_coords_raise_and_report_unsupported(self, coord):
        renderer = BokehRenderer()
        spec = make_spec(coord=coord)
        assert renderer.supports(spec) is False
        with pytest.raises(NotImplementedError) as excinfo:
            renderer.render(spec)
        assert coord.name in str(excinfo.value)

    def test_excluded_geom_raises_naming_geom(self):
        layers = one_layer(
            GeomBox(), x=pd.Series([1.0, 2.0]), y=pd.Series([1.0, 2.0])
        )
        renderer = BokehRenderer()
        spec = make_spec(layers=layers)
        assert renderer.supports(spec) is False
        with pytest.raises(NotImplementedError, match="box"):
            renderer.render(spec)

    def test_linked_children_raise_naming_children(self):
        child = make_spec()
        parent = FigureSpec(
            data=pd.DataFrame({"x": [1.0], "y": [2.0]}),
            mappings={},
            settings={},
            context={},
            template_name="parent",
            children=(child,),
        )
        renderer = BokehRenderer()
        assert renderer.supports(parent) is False
        with pytest.raises(NotImplementedError, match="child"):
            renderer.render(parent)

    def test_supported_cartesian_spec_reports_supported(self):
        assert BokehRenderer().supports(make_spec()) is True

    def test_supported_flipped_and_fixed_one(self):
        renderer = BokehRenderer()
        assert renderer.supports(make_spec(coord=CoordFlipped())) is True
        assert renderer.supports(make_spec(coord=CoordFixed(1.0))) is True
