"""Bokeh renderer skeleton contract (Phase 26.1)."""

import pandas as pd
import pytest

pytest.importorskip("bokeh")

from bokeh.plotting import figure as bokeh_figure

from geofig_engine.core.coord import CoordCartesian
from geofig_engine.core.geom import GeomPoint
from geofig_engine.core.layer import LayerSpec
from geofig_engine.core.spec import FigureSpec
from geofig_engine.core.stat import StatIdentity
from geofig_engine.renderers.bokeh import BokehRenderer


def make_spec(**overrides) -> FigureSpec:
    data = pd.DataFrame({"x": [1.0, 2.0], "y": [2.0, 3.0]})
    settings = overrides.pop("settings", {})
    return FigureSpec(
        data=data,
        mappings={},
        settings=settings,
        context={},
        template_name="custom",
        coord=CoordCartesian(),
        layers=[
            LayerSpec(
                geom=GeomPoint(),
                stat=StatIdentity(),
                visual_mapping={"x": data["x"], "y": data["y"]},
            )
        ],
        **overrides,
    )


def make_model():
    model = bokeh_figure(title="demo")
    model.circle([1.0, 2.0], [3.0, 4.0])
    return model


class TestBokehRendererSkeleton:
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

    def test_render_raises_naming_geom_and_coord(self):
        with pytest.raises(NotImplementedError) as excinfo:
            BokehRenderer().render(make_spec())

        message = str(excinfo.value)
        assert "point" in message
        assert "cartesian" in message

    def test_render_names_child_layer_geoms(self):
        child = make_spec()
        parent = FigureSpec(
            data=pd.DataFrame({"x": [1.0], "y": [2.0]}),
            mappings={},
            settings={},
            context={},
            template_name="parent",
            children=(child,),
        )

        with pytest.raises(NotImplementedError, match="point"):
            BokehRenderer().render(parent)

    def test_supports_is_false_until_cartesian_handlers_land(self):
        renderer = BokehRenderer()

        assert renderer.supports(make_spec()) is False

    def test_render_legend_returns_none(self):
        assert BokehRenderer().render_legend(None) is None
