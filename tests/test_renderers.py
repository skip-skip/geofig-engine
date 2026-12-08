"""
Tests for FigEngine renderers.
"""

import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import pytest

from geofig_engine.core.channels import SIZE_RAMP, resolve_alpha_values, resolve_style_values, resolve_width_values
from geofig_engine.core.coord import CoordCartesian, CoordFlipped, CoordFixed, CoordGeo, CoordPolar, CoordTriaxis
from geofig_engine.core.facet import FacetGrid, FacetNull, FacetWrap, facet_panels
from geofig_engine.core.geom import Geom, GeomAbline, GeomArea, GeomBar, GeomBoundary, GeomBox, GeomErrorbar, GeomFunctionLine, GeomHSpan, GeomImageInset, GeomLabel, GeomLine, GeomPoint, GeomPolygon, GeomRect, GeomRibbon, GeomSitePoint, GeomStepLine, GeomText, GeomViolin, GeomVSpan
from geofig_engine.core.layer import LayerSpec
from geofig_engine.core.spec import FigureSpec
from geofig_engine.core.stat import StatIdentity, StatPie
from geofig_engine.renderers import BaseRenderer, MatplotlibRenderer, available_renderers, get_renderer
from geofig_engine.renderers.matplotlib.handlers import (
    render_boundary,
    render_geo_label,
    render_image_inset,
    render_site_point,
)
from geofig_engine.renderers.matplotlib.renderer import _GEOM_HANDLERS


class DummyRenderer(BaseRenderer):
    def render(self, spec: FigureSpec) -> str:
        return f"rendered {spec.template_name}"


class TestRendererRegistry:
    @staticmethod
    def _point_spec() -> FigureSpec:
        data = pd.DataFrame({"x": [1.0, 2.0], "y": [2.0, 3.0]})
        return FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 4)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                )
            ],
        )

    @staticmethod
    def _block_bokeh(monkeypatch) -> None:
        for name in [
            key
            for key in sys.modules
            if key == "bokeh" or key.startswith("bokeh.")
        ]:
            monkeypatch.delitem(sys.modules, name, raising=False)
        monkeypatch.setitem(sys.modules, "bokeh", None)
        for name in (
            "geofig_engine.renderers.bokeh",
            "geofig_engine.renderers.bokeh.renderer",
        ):
            monkeypatch.delitem(sys.modules, name, raising=False)
        monkeypatch.delattr(
            sys.modules["geofig_engine.renderers"], "bokeh", raising=False
        )

    def test_available_renderers_lists_registry_keys(self):
        assert available_renderers() == ["matplotlib", "bokeh"]

    def test_get_renderer_returns_matplotlib(self):
        assert isinstance(get_renderer("matplotlib"), MatplotlibRenderer)

    def test_get_renderer_returns_bokeh(self):
        pytest.importorskip("bokeh")
        from geofig_engine.renderers.bokeh import BokehRenderer

        assert isinstance(get_renderer("bokeh"), BokehRenderer)

    def test_unknown_renderer_lists_available_names(self):
        with pytest.raises(ValueError, match="matplotlib") as excinfo:
            get_renderer("plotly")
        message = str(excinfo.value)
        assert "plotly" in message
        assert "bokeh" in message

    def test_matplotlib_works_with_bokeh_import_blocked(self, monkeypatch):
        self._block_bokeh(monkeypatch)

        renderer = get_renderer("matplotlib")
        figures = renderer.render_all([self._point_spec()])

        assert len(figures) == 1
        assert figures[0].axes

    def test_package_imports_without_bokeh(self):
        code = (
            "import sys\n"
            "sys.modules['bokeh'] = None\n"
            "import geofig_engine.renderers as r\n"
            "assert r.available_renderers() == ['matplotlib', 'bokeh']\n"
            "assert type(r.get_renderer('matplotlib')).__name__ == "
            "'MatplotlibRenderer'\n"
        )

        result = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            cwd=Path(__file__).resolve().parents[1],
            env={
                **os.environ,
                "PYTHONPATH": str(
                    Path(__file__).resolve().parents[1] / "src"
                ),
            },
        )

        assert result.returncode == 0, result.stderr

    def test_base_renderer_default_suffix_is_png(self):
        assert BaseRenderer.default_suffix == "png"
        assert MatplotlibRenderer.default_suffix == "png"

    def test_matplotlib_save_writes_png(self, tmp_path):
        figure = plt.figure()
        figure.add_subplot(111).plot([1, 2], [3, 4])
        path = tmp_path / "figure.png"

        try:
            MatplotlibRenderer().save(figure, path)

            assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
        finally:
            plt.close(figure)

    def test_bokeh_import_failure_hints_extra(self, monkeypatch):
        self._block_bokeh(monkeypatch)

        with pytest.raises(
            ImportError, match=r"pip install geofig-engine\[bokeh\]"
        ):
            get_renderer("bokeh")


def test_base_renderer_render_all():
    renderer = DummyRenderer()
    spec_a = FigureSpec(
        data=pd.DataFrame({"x": [1], "y": [2]}),
        mappings={"x": ["x"], "y": ["y"]},
        settings={},
        context={},
        template_name="a",
    )
    spec_b = FigureSpec(
        data=pd.DataFrame({"x": [3], "y": [4]}),
        mappings={"x": ["x"], "y": ["y"]},
        settings={},
        context={},
        template_name="b",
    )

    results = renderer.render_all([spec_a, spec_b])

    assert results == ["rendered a", "rendered b"]


class TestMatplotlibRendererLayerSpec:
    def test_supports_layer_spec_layers(self):
        renderer = MatplotlibRenderer()
        spec = FigureSpec(
            data=pd.DataFrame({"x": [1, 2], "y": [3, 4]}),
            mappings={},
            settings={},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={"x": pd.Series([1, 2]), "y": pd.Series([3, 4])},
                ),
            ],
        )
        assert renderer.supports(spec) is True

    def test_supports_unknown_geom_returns_false(self):
        renderer = MatplotlibRenderer()
        spec = FigureSpec(
            data=pd.DataFrame(),
            mappings={},
            settings={},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=Geom(name="unknown_geom", required_channels=("x",)),
                    stat=StatIdentity(),
                    visual_mapping={},
                ),
            ],
        )
        assert renderer.supports(spec) is False

    def test_render_point(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"], "color": "red"},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes[0].collections) == 1

    def test_render_line(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomLine(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes[0].lines) == 1

    def test_render_function_line(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [0, 1, 2]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomFunctionLine(func="2 * x + 1"),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes[0].lines) == 1

    def test_unsupported_geom_not_supported(self):
        renderer = MatplotlibRenderer()
        spec = FigureSpec(
            data=pd.DataFrame(),
            mappings={},
            settings={},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=Geom(name="unknown_geom", required_channels=("x",)),
                    stat=StatIdentity(),
                    visual_mapping={},
                ),
            ],
        )
        assert renderer.supports(spec) is False

    def test_render_point_categorical_color(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({
            "x": [1, 2, 3, 4],
            "y": [5, 6, 7, 8],
            "group": ["A", "A", "B", "B"],
        })
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"], "color": data["group"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes[0].collections) == 1

    def test_render_point_missing_channel_raises(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"]},
                ),
            ],
        )
        with pytest.raises(ValueError, match="requires both x and y"):
            renderer.render(spec)


    def test_render_bar(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": ["A", "B", "C"], "y": [3, 5, 2]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomBar(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes[0].containers) == 1

    def test_render_bar_missing_channel_raises(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomBar(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"]},
                ),
            ],
        )
        with pytest.raises(ValueError, match="requires both x and y"):
            renderer.render(spec)

    def test_render_bar_with_color(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": ["A", "B"], "y": [3, 5], "g": ["red", "blue"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomBar(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"], "color": data["g"]},
                ),
            ],
        )
        fig = renderer.render(spec)

    def test_render_bar_with_width(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": ["A", "B"], "y": [3, 5]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomBar(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"], "width": pd.Series([0.5, 0.5])},
                ),
            ],
        )
        fig = renderer.render(spec)

    def test_render_area(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2, 3], "y": [3, 5, 2]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomArea(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes[0].collections) == 1

    def test_render_area_missing_channel_raises(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomArea(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"]},
                ),
            ],
        )
        with pytest.raises(ValueError, match="requires both x and y"):
            renderer.render(spec)

    def test_render_area_with_color(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2, 3], "y": [3, 5, 2]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomArea(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"], "color": "steelblue"},
                ),
            ],
        )
        fig = renderer.render(spec)

    def test_render_ribbon(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2, 3], "ymin": [2, 3, 1], "ymax": [4, 6, 3]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomRibbon(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "ymin": data["ymin"], "ymax": data["ymax"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes[0].collections) == 1

    def test_render_ribbon_missing_channel_raises(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomRibbon(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"]},
                ),
            ],
        )
        with pytest.raises(ValueError, match="requires x, ymin, and ymax"):
            renderer.render(spec)

    def test_render_ribbon_with_color(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2, 3], "ymin": [2, 3, 1], "ymax": [4, 6, 3]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomRibbon(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "ymin": data["ymin"], "ymax": data["ymax"], "color": "firebrick"},
                ),
            ],
        )
        fig = renderer.render(spec)


    def test_render_text(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4], "lbl": ["A", "B"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomText(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"], "label": data["lbl"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes[0].texts) == 2
        assert fig.axes[0].texts[0].get_text() == "A"
        assert fig.axes[0].texts[1].get_text() == "B"

    def test_render_text_missing_channel_raises(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomText(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        with pytest.raises(ValueError, match="requires x, y, and label"):
            renderer.render(spec)

    def test_render_text_with_color(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4], "lbl": ["A", "B"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomText(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"], "label": data["lbl"], "color": "red"},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert fig.axes[0].texts[0].get_color() == "red"

    def test_render_errorbar(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2], "y": [3, 5], "lo": [2, 4], "hi": [4, 6]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomErrorbar(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"], "ymin": data["lo"], "ymax": data["hi"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes[0].containers) >= 1

    def test_render_errorbar_missing_channel_raises(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2], "y": [3, 5]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomErrorbar(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        with pytest.raises(ValueError, match="requires x, y, ymin, and ymax"):
            renderer.render(spec)

    def test_render_errorbar_with_color(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2], "y": [3, 5], "lo": [2, 4], "hi": [4, 6]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomErrorbar(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"], "ymin": data["lo"], "ymax": data["hi"], "color": "blue"},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes[0].containers) >= 1

    def test_render_box(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": ["A", "A", "B", "B"], "y": [1, 2, 3, 4]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomBox(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)

    def test_render_box_missing_channel_raises(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomBox(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"]},
                ),
            ],
        )
        with pytest.raises(ValueError, match="requires both x and y"):
            renderer.render(spec)

    def test_render_box_with_show_n(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": ["A", "A", "A", "B", "B", "B"], "y": [1, 2, 3, 4, 5, 6]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomBox(show_n=True),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes[0].texts) == 2

    def test_render_point_with_jitter(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2, 3, 4], "y": [1.0, 2.0, 3.0, 4.0]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(jitter=0.1),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes[0].collections) >= 1

    def test_render_point_with_dodge_and_jitter(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({
            "x": ["A", "A", "B", "B"],
            "y": [1.0, 2.0, 3.0, 4.0],
            "g": ["X", "Y", "X", "Y"],
        })
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(jitter=0.05, dodge=0.8),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"], "color": data["g"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes[0].collections) >= 1

    def test_render_violin(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": ["A", "A", "B", "B"], "y": [1, 2, 3, 4]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomViolin(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)

    def test_render_violin_missing_channel_raises(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomViolin(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"]},
                ),
            ],
        )
        with pytest.raises(ValueError, match="requires both x and y"):
            renderer.render(spec)

    def test_render_step_line(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomStepLine(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes[0].lines) == 1

    def test_render_step_line_missing_channel_raises(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomStepLine(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"]},
                ),
            ],
        )
        with pytest.raises(ValueError, match="requires both x and y"):
            renderer.render(spec)

    def test_render_histogram(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 1, 2, 2, 2, 3]})
        from geofig_engine.core.stat import StatBin
        stat = StatBin(column="x", bins=3)
        stat_data = stat.compute(data)
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomBar(),
                    stat=stat,
                    visual_mapping={"x": stat_data["x"], "y": stat_data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes[0].patches) >= 1


def _patch_width(patch):
    """Width of a boxplot box patch, read from its path vertices."""
    vertices = patch.get_path().vertices
    return float(np.nanmax(vertices[:, 0]) - np.nanmin(vertices[:, 0]))


class TestColumnBoundChannels:
    """Column-bound ``alpha`` / ``width`` / ``style`` channels (23.2)."""

    @staticmethod
    def _render(geom, visual_mapping):
        data = pd.DataFrame(
            {
                key: value
                for key, value in visual_mapping.items()
                if isinstance(value, pd.Series)
            }
        )
        renderer = MatplotlibRenderer()
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=geom,
                    stat=StatIdentity(),
                    visual_mapping=visual_mapping,
                ),
            ],
        )
        return renderer.render(spec)

    def test_point_alpha_column_is_per_point(self):
        alpha = pd.Series([0.1, 0.5, 0.9])
        fig = self._render(
            GeomPoint(),
            {
                "x": pd.Series([1.0, 2.0, 3.0]),
                "y": pd.Series([2.0, 3.0, 4.0]),
                "alpha": alpha,
            },
        )
        try:
            collection = fig.axes[0].collections[0]
            assert list(collection.get_alpha()) == pytest.approx(alpha.tolist())
        finally:
            plt.close(fig)

    def test_site_point_alpha_column_is_per_point(self):
        alpha = pd.Series([0.2, 0.8])
        fig = self._render(
            GeomSitePoint(group="site"),
            {
                "x": pd.Series([1.0, 2.0]),
                "y": pd.Series([3.0, 4.0]),
                "alpha": alpha,
            },
        )
        try:
            collection = fig.axes[0].collections[0]
            assert list(collection.get_alpha()) == pytest.approx(alpha.tolist())
        finally:
            plt.close(fig)

    def test_point_categorical_alpha_column_is_ramped(self):
        alpha = pd.Series(["low", "mid", "high"])
        fig = self._render(
            GeomPoint(),
            {
                "x": pd.Series([1.0, 2.0, 3.0]),
                "y": pd.Series([2.0, 3.0, 4.0]),
                "alpha": alpha,
            },
        )
        try:
            collection = fig.axes[0].collections[0]
            assert list(collection.get_alpha()) == pytest.approx([0.1, 0.55, 1.0])
        finally:
            plt.close(fig)

    def test_site_point_categorical_alpha_column_is_ramped(self):
        alpha = pd.Series(["faint", "bold"])
        fig = self._render(
            GeomSitePoint(group="site"),
            {
                "x": pd.Series([1.0, 2.0]),
                "y": pd.Series([3.0, 4.0]),
                "alpha": alpha,
            },
        )
        try:
            collection = fig.axes[0].collections[0]
            assert list(collection.get_alpha()) == pytest.approx([0.1, 1.0])
        finally:
            plt.close(fig)

    def test_point_categorical_size_column_is_ramped(self):
        size = pd.Series(["small", "large", "small"])
        fig = self._render(
            GeomPoint(),
            {
                "x": pd.Series([1.0, 2.0, 3.0]),
                "y": pd.Series([2.0, 3.0, 4.0]),
                "size": size,
            },
        )
        try:
            collection = fig.axes[0].collections[0]
            assert list(collection.get_sizes()) == pytest.approx(
                [SIZE_RAMP[0], SIZE_RAMP[1], SIZE_RAMP[0]]
            )
        finally:
            plt.close(fig)

    def test_point_categorical_size_follows_the_marker_groups(self):
        marker = pd.Series(["well", "spring", "well"])
        size = pd.Series(["small", "large", "small"])
        fig = self._render(
            GeomPoint(),
            {
                "x": pd.Series([1.0, 2.0, 3.0]),
                "y": pd.Series([2.0, 3.0, 4.0]),
                "marker": marker,
                "size": size,
            },
        )
        try:
            collections = fig.axes[0].collections
            assert len(collections) == 2
            assert list(collections[0].get_sizes()) == pytest.approx(
                [SIZE_RAMP[0], SIZE_RAMP[0]]
            )
            assert list(collections[1].get_sizes()) == pytest.approx(
                [SIZE_RAMP[1]]
            )
        finally:
            plt.close(fig)

    def test_site_point_categorical_size_and_alpha_are_ramped(self):
        size = pd.Series(["small", "large"])
        alpha = pd.Series(["faint", "bold"])
        fig = self._render(
            GeomSitePoint(group="site"),
            {
                "x": pd.Series([1.0, 2.0]),
                "y": pd.Series([3.0, 4.0]),
                "size": size,
                "alpha": alpha,
            },
        )
        try:
            collection = fig.axes[0].collections[0]
            assert list(collection.get_sizes()) == pytest.approx(list(SIZE_RAMP))
            assert list(collection.get_alpha()) == pytest.approx([0.1, 1.0])
        finally:
            plt.close(fig)

    def test_bar_alpha_and_width_columns(self):
        alpha = pd.Series([0.2, 0.4, 0.6])
        width = pd.Series([0.5, 0.75, 1.0])
        fig = self._render(
            GeomBar(),
            {
                "x": pd.Series([1.0, 2.0, 3.0]),
                "y": pd.Series([2.0, 3.0, 4.0]),
                "alpha": alpha,
                "width": width,
            },
        )
        try:
            patches = fig.axes[0].patches
            assert [patch.get_alpha() for patch in patches] == pytest.approx(
                alpha.tolist()
            )
            assert [patch.get_width() for patch in patches] == pytest.approx(
                width.tolist()
            )
        finally:
            plt.close(fig)

    def test_bar_alpha_column_with_stacked_position(self):
        alpha = pd.Series([0.25, 0.5, 0.75])
        fig = self._render(
            GeomBar(position="stack"),
            {
                "x": pd.Series([1.0, 2.0, 3.0]),
                "y": pd.Series([2.0, 3.0, 4.0]),
                "alpha": alpha,
            },
        )
        try:
            assert [patch.get_alpha() for patch in fig.axes[0].patches] == pytest.approx(
                alpha.tolist()
            )
        finally:
            plt.close(fig)

    def test_box_alpha_and_width_columns_are_per_box(self):
        alpha = pd.Series([0.2, 0.3, 0.6, 0.7])
        width = pd.Series([2.0, 2.0, 4.0, 4.0])
        fig = self._render(
            GeomBox(),
            {
                "x": pd.Series([1.0, 1.0, 2.0, 2.0]),
                "y": pd.Series([1.0, 2.0, 3.0, 4.0]),
                "alpha": alpha,
                "width": width,
            },
        )
        try:
            patches = fig.axes[0].patches
            assert [patch.get_alpha() for patch in patches] == pytest.approx([0.2, 0.6])
            assert [_patch_width(patch) for patch in patches] == pytest.approx(
                [2.0 * 0.85, 4.0 * 0.85]
            )
        finally:
            plt.close(fig)

    def test_box_style_column_sets_linestyles(self):
        style = pd.Series(["a", "a", "b", "b"])
        fig = self._render(
            GeomBox(),
            {
                "x": pd.Series([1.0, 1.0, 2.0, 2.0]),
                "y": pd.Series([1.0, 2.0, 3.0, 4.0]),
                "style": style,
            },
        )
        try:
            linestyles = [line.get_linestyle() for line in fig.axes[0].lines]
            assert linestyles.count("--") == 5
        finally:
            plt.close(fig)

    def test_box_color_grouped_alpha_column(self):
        alpha = pd.Series([0.2, 0.3, 0.6, 0.7])
        fig = self._render(
            GeomBox(),
            {
                "x": pd.Series([1.0, 1.0, 2.0, 2.0]),
                "y": pd.Series([1.0, 2.0, 3.0, 4.0]),
                "color": pd.Series(["A", "A", "B", "B"]),
                "alpha": alpha,
            },
        )
        try:
            patches = fig.axes[0].patches
            assert [patch.get_alpha() for patch in patches] == pytest.approx(
                [0.2, 0.6]
            )
        finally:
            plt.close(fig)

    def test_violin_alpha_column_is_per_body(self):
        alpha = pd.Series([0.2, 0.3, 0.6, 0.8])
        fig = self._render(
            GeomViolin(),
            {
                "x": pd.Series([1.0, 1.0, 2.0, 2.0]),
                "y": pd.Series([1.0, 2.0, 3.0, 4.0]),
                "alpha": alpha,
            },
        )
        try:
            bodies = fig.axes[0].collections[:2]
            assert [body.get_alpha() for body in bodies] == pytest.approx(
                [0.2, 0.6]
            )
        finally:
            plt.close(fig)

    def test_area_alpha_column_is_per_vertex(self):
        alpha = pd.Series([0.2, 0.4, 0.6])
        fig = self._render(
            GeomArea(),
            {
                "x": pd.Series([1.0, 2.0, 3.0]),
                "y": pd.Series([3.0, 5.0, 2.0]),
                "alpha": alpha,
            },
        )
        try:
            collection = fig.axes[0].collections[0]
            assert list(collection.get_alpha()) == pytest.approx(alpha.tolist())
        finally:
            plt.close(fig)

    def test_ribbon_alpha_column_is_per_vertex(self):
        alpha = pd.Series([0.2, 0.4, 0.6])
        fig = self._render(
            GeomRibbon(),
            {
                "x": pd.Series([1.0, 2.0, 3.0]),
                "ymin": pd.Series([2.0, 3.0, 1.0]),
                "ymax": pd.Series([4.0, 6.0, 3.0]),
                "alpha": alpha,
            },
        )
        try:
            collection = fig.axes[0].collections[0]
            assert list(collection.get_alpha()) == pytest.approx(alpha.tolist())
        finally:
            plt.close(fig)

    def test_line_varying_channels_use_line_collection(self):
        alpha = pd.Series([0.1, 0.2, 0.3, 0.4, 0.5, 0.6])
        width = pd.Series([1.0, 2.0, 3.0, 1.5, 2.5, 3.5])
        style = pd.Series(["a", "b", "a", "b", "a", "b"])
        fig = self._render(
            GeomLine(),
            {
                "x": pd.Series([1.0, 2.0, 3.0, 1.5, 2.5, 3.5]),
                "y": pd.Series([2.0, 3.0, 5.0, 1.0, 2.0, 4.0]),
                "color": pd.Series(["A", "A", "A", "B", "B", "B"]),
                "alpha": alpha,
                "width": width,
                "style": style,
            },
        )
        try:
            assert len(fig.axes[0].lines) == 0
            assert len(fig.axes[0].collections) == 2
            assert list(fig.axes[0].collections[0].get_alpha()) == pytest.approx(
                [0.1, 0.2]
            )
            assert list(
                fig.axes[0].collections[0].get_linewidths()
            ) == pytest.approx([1.0, 2.0])
            assert list(fig.axes[0].collections[1].get_alpha()) == pytest.approx(
                [0.4, 0.5]
            )
            assert list(
                fig.axes[0].collections[1].get_linewidths()
            ) == pytest.approx([1.5, 2.5])
        finally:
            plt.close(fig)

    def test_line_segment_styles_follow_resolver(self):
        style = pd.Series(["a", "b", "c"])
        resolved = resolve_style_values(style)
        assert list(resolved) == ["-", "--", "-."]
        fig = self._render(
            GeomLine(),
            {
                "x": pd.Series([1.0, 2.0, 3.0]),
                "y": pd.Series([2.0, 3.0, 5.0]),
                "style": style,
            },
        )
        try:
            linestyles = fig.axes[0].collections[0].get_linestyles()
            assert len(linestyles) == 2
            assert linestyles[0] == (0.0, None)
            assert linestyles[1][1] is not None
        finally:
            plt.close(fig)

    def test_line_constant_channels_keep_line2d(self):
        fig = self._render(
            GeomLine(),
            {
                "x": pd.Series([1.0, 2.0, 3.0]),
                "y": pd.Series([2.0, 3.0, 5.0]),
                "alpha": 0.4,
                "width": 2.0,
                "style": "--",
            },
        )
        try:
            assert len(fig.axes[0].lines) == 1
            assert len(fig.axes[0].collections) == 0
            line = fig.axes[0].lines[0]
            assert line.get_alpha() == pytest.approx(0.4)
            assert line.get_linewidth() == pytest.approx(2.0)
            assert line.get_linestyle() == "--"
        finally:
            plt.close(fig)

    def test_line_varying_channels_skip_nan_segments(self):
        width = pd.Series([1.0, 2.0, 3.0, 4.0])
        fig = self._render(
            GeomLine(),
            {
                "x": pd.Series([1.0, 2.0, 3.0, 4.0]),
                "y": pd.Series([1.0, 2.0, np.nan, 4.0]),
                "width": width,
            },
        )
        try:
            collection = fig.axes[0].collections[0]
            assert len(collection.get_segments()) == 1
            assert list(collection.get_linewidths()) == pytest.approx([1.0])
        finally:
            plt.close(fig)

    def test_step_line_varying_width_uses_line_collection(self):
        width = pd.Series([1.0, 2.0, 3.0])
        fig = self._render(
            GeomStepLine(),
            {
                "x": pd.Series([1.0, 2.0, 3.0]),
                "y": pd.Series([2.0, 3.0, 5.0]),
                "width": width,
            },
        )
        try:
            assert len(fig.axes[0].lines) == 0
            collection = fig.axes[0].collections[0]
            assert len(collection.get_segments()) == 4
            assert list(collection.get_linewidths()) == pytest.approx(
                [1.0, 1.0, 2.0, 2.0]
            )
        finally:
            plt.close(fig)

    def test_step_line_constant_style_keeps_line2d(self):
        fig = self._render(
            GeomStepLine(),
            {
                "x": pd.Series([1.0, 2.0, 3.0]),
                "y": pd.Series([2.0, 3.0, 5.0]),
                "style": "--",
            },
        )
        try:
            assert len(fig.axes[0].lines) == 1
            assert fig.axes[0].lines[0].get_linestyle() == "--"
        finally:
            plt.close(fig)

    @pytest.mark.parametrize(
        "geom_factory, base_mapping",
        [
            (lambda: GeomPolygon(), {"x": [1.0, 2.0, 3.0], "y": [1.0, 2.0, 1.0]}),
            (lambda: GeomBoundary(), {"x": [0.0, 1.0, 2.0], "y": [0.0, 1.0, 0.0]}),
            (lambda: GeomHSpan(), {"ymin": [1.0, 2.0], "ymax": [2.0, 3.0]}),
            (lambda: GeomVSpan(), {"xmin": [1.0, 2.0], "xmax": [2.0, 3.0]}),
            (
                lambda: GeomRect(),
                {"xmin": [1.0, 2.0], "xmax": [2.0, 3.0], "ymin": [1.0, 2.0], "ymax": [2.0, 3.0]},
            ),
            (
                lambda: GeomErrorbar(),
                {
                    "x": [1.0, 2.0],
                    "y": [1.0, 2.0],
                    "ymin": [0.5, 1.5],
                    "ymax": [1.5, 2.5],
                },
            ),
            (lambda: GeomAbline(slope=1.0, intercept=0.0), {}),
            (lambda: GeomFunctionLine(func="x"), {"x": [1.0, 2.0]}),
        ],
    )
    def test_single_artist_geoms_reject_varying_alpha(self, geom_factory, base_mapping):
        visual_mapping = {
            key: pd.Series(value) for key, value in base_mapping.items()
        }
        visual_mapping["alpha"] = pd.Series(
            [0.2, 0.8] + [0.5] * (len(base_mapping.get("x", [0, 0])) - 2)
        )
        geom = geom_factory()
        with pytest.raises(
            ValueError,
            match=rf"'alpha' cannot vary per row for {type(geom).__name__}",
        ):
            self._render(geom, visual_mapping)

    def test_single_artist_geom_rejects_varying_width(self):
        with pytest.raises(
            ValueError, match="'width' cannot vary per row for GeomErrorbar"
        ):
            self._render(
                GeomErrorbar(),
                {
                    "x": pd.Series([1.0, 2.0]),
                    "y": pd.Series([1.0, 2.0]),
                    "ymin": pd.Series([0.5, 1.5]),
                    "ymax": pd.Series([1.5, 2.5]),
                    "width": pd.Series([1.0, 2.0]),
                },
            )

    @pytest.mark.parametrize(
        "geom, visual_mapping",
        [
            (GeomAbline(slope=1.0, intercept=0.0), {"style": "varying"}),
            (GeomFunctionLine(func="x"), {"style": "varying"}),
        ],
    )
    def test_single_artist_geom_rejects_varying_style(self, geom, visual_mapping):
        mapping = {key: pd.Series([value, "other"]) for key, value in visual_mapping.items()}
        if geom.name == "function_line":
            mapping["x"] = pd.Series([1.0, 2.0])
        with pytest.raises(
            ValueError,
            match=rf"'style' cannot vary per row for {type(geom).__name__}",
        ):
            self._render(geom, mapping)

    def test_single_artist_geoms_accept_constant_channels(self):
        alpha = resolve_alpha_values(0.5)
        width = resolve_width_values(1.5)
        style = resolve_style_values("--")
        fig = self._render(
            GeomPolygon(),
            {
                "x": pd.Series([1.0, 2.0, 3.0]),
                "y": pd.Series([1.0, 2.0, 1.0]),
                "alpha": alpha,
            },
        )
        try:
            assert fig.axes[0].patches[0].get_alpha() == pytest.approx(0.5)
        finally:
            plt.close(fig)

        fig = self._render(
            GeomAbline(slope=1.0, intercept=0.0),
            {"style": style, "width": width, "alpha": alpha},
        )
        try:
            line = fig.axes[0].lines[0]
            assert line.get_linestyle() == "--"
            assert line.get_linewidth() == pytest.approx(1.5)
            assert line.get_alpha() == pytest.approx(0.5)
        finally:
            plt.close(fig)

    @pytest.mark.parametrize(
        "visual_mapping, match",
        [
            ({"style": "wavy"}, "'style' must be a matplotlib linestyle"),
            ({"width": -1.0}, "width values must be non-negative"),
            ({"alpha": "high"}, "alpha must be numeric"),
        ],
    )
    def test_invalid_channel_constants_raise(self, visual_mapping, match):
        mapping = {
            "x": pd.Series([1.0, 2.0, 3.0]),
            "y": pd.Series([2.0, 3.0, 5.0]),
            **visual_mapping,
        }
        with pytest.raises(ValueError, match=match):
            self._render(GeomLine(), mapping)

    def test_out_of_range_alpha_constant_is_clipped(self):
        fig = self._render(
            GeomLine(),
            {
                "x": pd.Series([1.0, 2.0, 3.0]),
                "y": pd.Series([2.0, 3.0, 5.0]),
                "alpha": 1.5,
            },
        )
        try:
            assert fig.axes[0].lines[0].get_alpha() == pytest.approx(1.0)
        finally:
            plt.close(fig)

    def test_out_of_range_alpha_series_is_normalized(self):
        fig = self._render(
            GeomLine(),
            {
                "x": pd.Series([1.0, 2.0, 3.0]),
                "y": pd.Series([2.0, 3.0, 5.0]),
                "alpha": pd.Series([10.0, 20.0, 30.0]),
            },
        )
        try:
            collection = fig.axes[0].collections[0]
            assert list(collection.get_alpha()) == pytest.approx([0.0, 0.5])
        finally:
            plt.close(fig)


class TestMatplotlibRendererCoord:
    def test_coord_polar(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            coord=CoordPolar(),
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert fig.axes[0].name == "polar"

    def test_coord_flipped_swaps_labels(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3), "xlabel": "X", "ylabel": "Y"},
            context={},
            template_name="custom",
            coord=CoordFlipped(),
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert fig.axes[0].get_xlabel() == "Y"
        assert fig.axes[0].get_ylabel() == "X"

    def test_coord_fixed_sets_aspect(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            coord=CoordFixed(ratio=2.0),
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert fig.axes[0].get_aspect() == 2.0

    def test_supports_polar_coord(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={},
            context={},
            template_name="custom",
            coord=CoordPolar(),
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={"x": pd.Series([1, 2]), "y": pd.Series([3, 4])},
                ),
            ],
        )
        assert renderer.supports(spec) is True


class TestMatplotlibRendererPie:
    def test_polar_bars_match_theta_shares_and_radius(self):
        data = pd.DataFrame(
            {
                "cat": ["a", "b", "c", "d"],
                "val": [1.0, 2.0, 3.0, 4.0],
                "r": [2.0, 4.0, 6.0, 8.0],
            }
        )
        stat_out = StatPie(theta="val", radius="r", groups=("cat",)).compute(data)
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 4)},
            context={},
            template_name="custom",
            coord=CoordPolar(theta="x"),
            layers=[
                LayerSpec(
                    geom=GeomBar(),
                    stat=StatIdentity(),
                    visual_mapping={
                        "x": stat_out["x"],
                        "y": stat_out["y"],
                        "width": stat_out["width"],
                    },
                ),
            ],
        )
        fig = MatplotlibRenderer().render(spec)
        patches = fig.axes[0].patches
        assert [patch.get_height() for patch in patches] == pytest.approx(
            stat_out["y"].tolist()
        )
        assert [patch.get_width() for patch in patches] == pytest.approx(
            stat_out["width"].tolist()
        )
        assert [
            patch.get_x() + patch.get_width() / 2 for patch in patches
        ] == pytest.approx(stat_out["x"].tolist())
        assert sum(patch.get_width() for patch in patches) == pytest.approx(
            2 * np.pi
        )


class TestMatplotlibRendererFacet:
    def test_facet_wrap_point(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2, 3, 4], "y": [5, 6, 7, 8], "g": ["A", "A", "B", "B"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (6, 3)},
            context={},
            template_name="custom",
            facet=FacetWrap(by="g"),
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes) == 2

    def test_facet_grid_point(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({
            "x": [1, 2, 3, 4],
            "y": [5, 6, 7, 8],
            "row": ["A", "A", "B", "B"],
            "col": ["X", "Y", "X", "Y"],
        })
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (6, 3)},
            context={},
            template_name="custom",
            facet=FacetGrid(row="row", col="col"),
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes) == 4

    def test_facet_wrap_bar(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": ["a", "b", "c", "d"], "y": [3, 5, 2, 4], "g": ["A", "A", "B", "B"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (6, 3)},
            context={},
            template_name="custom",
            facet=FacetWrap(by="g"),
            layers=[
                LayerSpec(
                    geom=GeomBar(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes) == 2

    def test_facet_wrap_line(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2, 3, 4], "y": [5, 6, 7, 8], "g": ["A", "A", "B", "B"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (6, 3)},
            context={},
            template_name="custom",
            facet=FacetWrap(by="g"),
            layers=[
                LayerSpec(
                    geom=GeomLine(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes) == 2

    def test_facet_wrap_with_function_line(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [0, 1, 2], "y": [1, 3, 5], "g": ["A", "A", "B"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (6, 3)},
            context={},
            template_name="custom",
            facet=FacetWrap(by="g"),
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
                LayerSpec(
                    geom=GeomFunctionLine(func="2*x + 1"),
                    stat=StatIdentity(),
                    visual_mapping={"color": "red", "label": "ref"},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes) == 2

    def test_facet_wrap_panel_data(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2, 3, 4], "y": [5, 6, 7, 8], "g": ["A", "A", "B", "B"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (6, 3)},
            context={},
            template_name="custom",
            facet=FacetWrap(by="g"),
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes) == 2
        # Panel A should have 2 points, panel B should have 2 points
        for ax in fig.axes:
            n_pts = sum(len(coll.get_offsets()) for coll in ax.collections)
            assert n_pts == 2

    def test_facet_panels_match_rendered_axes_titles(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame(
            {"x": [1, 2, 3, 4], "y": [5, 6, 7, 8], "g": ["B", "A", "B", "A"]}
        )
        facet = FacetWrap(by="g")
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (6, 3)},
            context={},
            template_name="custom",
            facet=facet,
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        expected = [
            ", ".join(f"{key}={value}" for key, value in ctx.items())
            for _, ctx in facet_panels(facet, data)
        ]
        assert [ax.get_title() for ax in fig.axes] == expected

    def test_facet_wrap_fixed_scales(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 100], "y": [50, 5], "g": ["A", "B"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (6, 3)},
            context={},
            template_name="custom",
            facet=FacetWrap(by="g", scales="fixed"),
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        xlims = [ax.get_xlim() for ax in fig.axes]
        ylims = [ax.get_ylim() for ax in fig.axes]
        assert xlims[0] == xlims[1]
        assert ylims[0] == ylims[1]

    def test_facet_wrap_free_scales(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 100], "y": [50, 5], "g": ["A", "B"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (6, 3)},
            context={},
            template_name="custom",
            facet=FacetWrap(by="g", scales="free"),
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        xlims = [ax.get_xlim() for ax in fig.axes]
        ylims = [ax.get_ylim() for ax in fig.axes]
        assert xlims[0] != xlims[1]
        assert ylims[0] != ylims[1]

    def test_facet_single_panel(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2, 3], "y": [4, 5, 6], "g": ["A", "A", "A"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (6, 3)},
            context={},
            template_name="custom",
            facet=FacetWrap(by="g"),
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes) == 1

    def test_facet_grid_panel_labels(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({
            "x": [1, 2, 3, 4],
            "y": [5, 6, 7, 8],
            "row": ["A", "A", "B", "B"],
            "col": ["X", "Y", "X", "Y"],
        })
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (6, 3)},
            context={},
            template_name="custom",
            facet=FacetGrid(row="row", col="col"),
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes) == 4

    def test_facet_supports(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4], "g": ["A", "B"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={},
            context={},
            template_name="custom",
            facet=FacetWrap(by="g"),
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={"x": pd.Series([1, 2]), "y": pd.Series([3, 4])},
                ),
            ],
        )
        assert renderer.supports(spec) is True

    def test_facet_shared_x_suppresses_inner_ticks_2x2(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({
            "x": [1, 2, 3, 4], "y": [5, 6, 7, 8],
            "row": ["A", "A", "B", "B"], "col": ["X", "Y", "X", "Y"],
        })
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (6, 3)},
            context={},
            template_name="custom",
            facet=FacetGrid(row="row", col="col"),
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        # 2x2 grid: [0,0]=top-left, [0,1]=top-right, [1,0]=bottom-left, [1,1]=bottom-right
        # With sharex=True, sharey=True:
        # bottom row (indices 2,3) show x-labels; left column (indices 0,2) show y-labels
        # top row (indices 0,1) hide x-labels; right column (indices 1,3) hide y-labels
        for idx, ax in enumerate(fig.axes):
            xtl = [t.get_text() for t in ax.get_xticklabels() if t.get_text()]
            ytl = [t.get_text() for t in ax.get_yticklabels() if t.get_text()]
            if idx in (2, 3):  # bottom row
                assert len(xtl) > 0, f"axis[{idx}] should have x-labels (bottom row)"
            else:
                assert len(xtl) == 0, f"axis[{idx}] should NOT have x-labels (top row)"
            if idx in (0, 2):  # left column
                assert len(ytl) > 0, f"axis[{idx}] should have y-labels (left column)"
            else:
                assert len(ytl) == 0, f"axis[{idx}] should NOT have y-labels (right column)"
        plt.close(fig)


# ---------------------------------------------------------------------------
# Tests for GeomBar stacking
# ---------------------------------------------------------------------------

class TestGeomBarStacking:
    def test_stacked_bar(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": ["A", "A", "B", "B"], "y": [1, 2, 3, 4], "g": ["a", "b", "a", "b"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomBar(position="stack"),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"], "color": data["g"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        assert len(fig.axes[0].containers) == 1
        bars = fig.axes[0].containers[0]
        bottoms = [b.get_y() for b in bars]
        assert any(b > 0 for b in bottoms)
        plt.close(fig)

    def test_fill_bar(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": ["A", "A", "B", "B"], "y": [1, 2, 3, 4], "g": ["a", "b", "a", "b"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomBar(position="fill"),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"], "color": data["g"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        bars = fig.axes[0].containers[0]
        tops = [b.get_y() + b.get_height() for b in bars]
        assert all(t <= 1.0 + 1e-10 for t in tops)
        assert any(abs(t - 1.0) < 1e-10 for t in tops)
        plt.close(fig)

    def test_identity_bar_no_bottom(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": ["A", "B"], "y": [1, 2]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomBar(position="identity"),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        bars = fig.axes[0].containers[0]
        bottoms = [b.get_y() for b in bars]
        assert all(b == 0.0 for b in bottoms)
        plt.close(fig)


# ---------------------------------------------------------------------------
# Tests for polar text alignment
# ---------------------------------------------------------------------------

class TestPolarTextAlignment:
    def test_polar_text_ha_right_on_left_side(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [3.0], "y": [1.0], "l": ["left-side"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            coord=CoordPolar(),
            layers=[
                LayerSpec(
                    geom=GeomText(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"], "label": data["l"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        txt = fig.axes[0].texts[0]
        assert txt.get_ha() == "right"
        plt.close(fig)

    def test_polar_text_ha_left_on_right_side(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [0.5], "y": [1.0], "l": ["right-side"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            coord=CoordPolar(),
            layers=[
                LayerSpec(
                    geom=GeomText(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"], "label": data["l"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        txt = fig.axes[0].texts[0]
        assert txt.get_ha() == "left"
        plt.close(fig)

    def test_cartesian_text_unchanged(self):
        renderer = MatplotlibRenderer()
        data = pd.DataFrame({"x": [0.5], "y": [1.0], "l": ["label"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomText(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"], "label": data["l"]},
                ),
            ],
        )
        fig = renderer.render(spec)
        txt = fig.axes[0].texts[0]
        assert txt.get_ha() == "left"
        assert txt.get_va() == "baseline"
        plt.close(fig)


class TestGeoGeomHandlers:
    def _spec(self, geom, vm, coord=None):
        return FigureSpec(
            data=pd.DataFrame(),
            mappings={},
            settings={},
            context={},
            template_name="custom",
            coord=coord if coord is not None else CoordCartesian(),
            layers=[LayerSpec(geom=geom, stat=StatIdentity(), visual_mapping=vm)],
        )

    def test_geo_geoms_registered(self):
        for name in ("site_point", "boundary", "geo_label", "image_inset"):
            assert name in _GEOM_HANDLERS

    def test_supports_geo_geoms(self):
        renderer = MatplotlibRenderer()
        assert renderer.supports(
            self._spec(GeomSitePoint(), {"x": pd.Series([1.0]), "y": pd.Series([2.0])})
        ) is True
        assert renderer.supports(
            self._spec(GeomBoundary(), {"x": pd.Series([1.0]), "y": pd.Series([2.0])})
        ) is True
        assert renderer.supports(
            self._spec(
                GeomLabel(),
                {"x": pd.Series([1.0]), "y": pd.Series([2.0]), "label": pd.Series(["a"])},
            )
        ) is True
        assert renderer.supports(
            self._spec(
                GeomImageInset(),
                {
                    "x": pd.Series([1.0]),
                    "y": pd.Series([2.0]),
                    "image": pd.Series([np.zeros((4, 4))]),
                },
            )
        ) is True

    def test_render_site_point_with_coord_geo(self):
        renderer = MatplotlibRenderer()
        spec = self._spec(
            GeomSitePoint(group="Facilities"),
            {
                "x": pd.Series([-122.4, -121.9]),
                "y": pd.Series([37.8, 37.3]),
                "color": pd.Series(["active", "inactive"]),
            },
            coord=CoordGeo(),
        )
        fig = renderer.render(spec)
        coll = fig.axes[0].collections[0]
        assert len(coll.get_offsets()) == 2
        assert coll.get_label() == "Facilities"
        plt.close(fig)

    def test_render_boundary_closes_ring(self):
        renderer = MatplotlibRenderer()
        spec = self._spec(
            GeomBoundary(edgecolor="navy", edgewidth=2.0),
            {"x": pd.Series([0.0, 1.0, 1.0, 0.0]), "y": pd.Series([0.0, 0.0, 1.0, 1.0])},
            coord=CoordGeo(),
        )
        fig = renderer.render(spec)
        line = fig.axes[0].lines[0]
        assert len(line.get_xdata()) == 5  # 4 vertices + closing vertex
        assert line.get_color() == "navy"
        plt.close(fig)

    def test_render_boundary_multipart_keeps_nan_gaps(self):
        renderer = MatplotlibRenderer()
        spec = self._spec(
            GeomBoundary(),
            {
                "x": pd.Series([0.0, 1.0, np.nan, 3.0, 4.0]),
                "y": pd.Series([0.0, 1.0, np.nan, 1.0, 2.0]),
            },
        )
        fig = renderer.render(spec)
        line = fig.axes[0].lines[0]
        assert len(line.get_xdata()) == 5  # NaN gap, no closing vertex appended
        plt.close(fig)

    def test_render_geo_label(self):
        renderer = MatplotlibRenderer()
        spec = self._spec(
            GeomLabel(size=14, rotation=-30),
            {
                "x": pd.Series([1.0, 2.0]),
                "y": pd.Series([3.0, 4.0]),
                "label": pd.Series(["Site A", "Site B"]),
            },
            coord=CoordGeo(),
        )
        fig = renderer.render(spec)
        assert [t.get_text() for t in fig.axes[0].texts] == ["Site A", "Site B"]
        assert fig.axes[0].texts[0].get_fontsize() == 14
        plt.close(fig)

    def test_render_image_inset(self):
        renderer = MatplotlibRenderer()
        img = np.zeros((8, 8, 4))
        img[..., 2] = 1.0
        spec = self._spec(
            GeomImageInset(zoom=0.5),
            {
                "x": pd.Series([1.0, 2.0]),
                "y": pd.Series([3.0, 4.0]),
                "image": pd.Series([img, img]),
            },
            coord=CoordGeo(),
        )
        fig = renderer.render(spec)
        assert len(fig.axes[0].artists) == 2  # one AnnotationBbox per anchor
        plt.close(fig)

    def test_render_image_inset_rejects_1d_image(self):
        renderer = MatplotlibRenderer()
        spec = self._spec(
            GeomImageInset(),
            {
                "x": pd.Series([1.0]),
                "y": pd.Series([3.0]),
                "image": pd.Series([np.zeros(4)]),
            },
        )
        with pytest.raises(ValueError, match="2-D/3-D"):
            renderer.render(spec)

    @pytest.mark.parametrize(
        "handler,geom",
        [
            (render_site_point, GeomSitePoint()),
            (render_boundary, GeomBoundary()),
            (render_geo_label, GeomLabel()),
            (render_image_inset, GeomImageInset()),
        ],
    )
    def test_unsupported_polar_returns_not_implemented(self, handler, geom):
        vm = {"x": pd.Series([1.0, 2.0]), "y": pd.Series([3.0, 4.0])}
        if geom.name == "geo_label":
            vm["label"] = pd.Series(["a", "b"])
        if geom.name == "image_inset":
            vm["image"] = pd.Series([np.zeros((4, 4)), np.zeros((4, 4))])
        layer = LayerSpec(geom=geom, stat=StatIdentity(), visual_mapping=vm)
        fig, ax = plt.subplots()
        try:
            assert handler(ax, layer, 1, coord=CoordPolar()) is NotImplemented
        finally:
            plt.close(fig)


class TestTriaxisFrame:
    @staticmethod
    def _spec(settings=None):
        layer = LayerSpec(
            geom=GeomPoint(),
            stat=StatIdentity(),
            visual_mapping={
                "x": pd.Series([1.0, 0.0]),
                "y": pd.Series([0.0, 1.0]),
                "z": pd.Series([0.0, 0.0]),
            },
        )
        return FigureSpec(
            data=pd.DataFrame({"v": [0.0, 1.0]}),
            mappings={},
            settings=settings or {},
            context={},
            template_name="triaxis",
            coord=CoordTriaxis(),
            layers=[layer],
        )

    def test_renders_equilateral_triangle_frame(self):
        fig = MatplotlibRenderer().render(self._spec())
        ax = fig.axes[0]
        assert ax.get_aspect() == 1
        texts = [t.get_text() for t in ax.texts]
        for label in ("x", "y", "z"):
            assert label in texts
        # Outline + four interior grid steps x three families.
        assert len(ax.lines) == 13

    def test_grid_step_settings_change_spacing(self):
        fig = MatplotlibRenderer().render(self._spec({"grid_step": 0.5}))
        ax = fig.axes[0]
        # Outline + one interior step x three families.
        assert len(ax.lines) == 4

    def test_child_triaxis_honors_link_transform(self):
        import dataclasses

        from geofig_engine.core.link import LinkTransform

        child = dataclasses.replace(
            self._spec(), transform=LinkTransform().translate(10.0, 5.0)
        )
        parent = FigureSpec(
            data=pd.DataFrame({"v": []}, dtype=float),
            mappings={},
            settings={"figsize": (8, 8)},
            context={},
            template_name="parent",
            children=(child,),
        )
        ax = MatplotlibRenderer().render(parent).axes[0]
        xlo, xhi = ax.get_xlim()
        ylo, yhi = ax.get_ylim()
        height = np.sqrt(3.0) / 2.0
        # Local triangle bbox [0, 1] x [0, height] translated by (10, 5).
        assert 9.5 < xlo < 10.0 < xhi
        assert ylo < 5.0 and yhi > 5.0 + height


class TestSharedColourResolver:
    """The matplotlib and Bokeh renderers share one categorical colour rule."""

    @staticmethod
    def _point_spec() -> FigureSpec:
        data = pd.DataFrame(
            {
                "x": [1, 2, 3, 4],
                "y": [5, 6, 7, 8],
                "group": ["A", "A", "B", "B"],
            }
        )
        return FigureSpec(
            data=data,
            mappings={},
            settings={"figsize": (4, 3)},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={
                        "x": data["x"],
                        "y": data["y"],
                        "color": data["group"],
                    },
                )
            ],
        )

    def test_matplotlib_categorical_colours_use_the_base_palette(self):
        from matplotlib.colors import to_hex

        fig = MatplotlibRenderer().render(self._point_spec())
        facecolors = fig.axes[0].collections[0].get_facecolors()
        assert [to_hex(colour) for colour in facecolors] == [
            "#1f77b4",
            "#1f77b4",
            "#ff7f0e",
            "#ff7f0e",
        ]

    def test_bokeh_resolver_matches_the_first_ten_matplotlib_colours(self):
        pytest.importorskip("bokeh")

        from matplotlib.colors import to_hex

        from geofig_engine.core.channels import resolve_color_values
        from geofig_engine.io.markers import DEFAULT_PALETTE
        from geofig_engine.renderers.bokeh.util import bokeh_is_color_like

        categories = pd.Series([f"c{i}" for i in range(10)])
        bokeh_colours = list(
            resolve_color_values(
                categories,
                DEFAULT_PALETTE,
                is_color_like=bokeh_is_color_like,
            )
        )
        assert bokeh_colours == [
            to_hex(colour) for colour in plt.get_cmap("tab10").colors[:10]
        ]

    def test_bokeh_extended_sampler_adds_backend_specific_colours(self):
        pytest.importorskip("bokeh")

        from geofig_engine.core.channels import resolve_color_values
        from geofig_engine.io.markers import DEFAULT_PALETTE
        from geofig_engine.renderers.bokeh.util import (
            bokeh_extended_sampler,
            bokeh_is_color_like,
        )

        categories = pd.Series([f"c{i}" for i in range(12)])
        colours = list(
            resolve_color_values(
                categories,
                DEFAULT_PALETTE,
                is_color_like=bokeh_is_color_like,
                extended_sampler=bokeh_extended_sampler,
            )
        )
        assert colours[:10] == list(DEFAULT_PALETTE)
        assert len(set(colours)) == 12
