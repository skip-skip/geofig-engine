"""
Tests for legend data model, extraction, and figure rendering.
"""

import pandas as pd
import pytest

from geofig_engine.core.channels import LINESTYLES, MARKER_STYLES
from geofig_engine.core.geom import Geom, GeomPoint, GeomLine
from geofig_engine.core.layer import LayerSpec
from geofig_engine.core.legend import (
    LEGEND_CHANNELS,
    resolve_legend_channels,
)
from geofig_engine.core.spec import FigureSpec
from geofig_engine.core.stat import StatIdentity
from geofig_engine.renderers.matplotlib.legend import (
    LegendAccumulator,
    LegendEntry,
    LegendGroup,
    render_legend_figure,
    build_dimension_legend,
    gen_markers,
    gen_markers_series,
    DEFAULT_MARKERS,
    DEFAULT_PALETTE,
    VISUAL_CHANNELS,
)
from geofig_engine.serialize._legend import extract_legend


def _all_channel_geom() -> Geom:
    return Geom(
        name="test",
        required_channels=("x", "y"),
        optional_channels=("color", "marker", "style", "alpha", "width"),
    )


def _three_channel_spec(settings: dict | None = None) -> FigureSpec:
    data = pd.DataFrame({
        "x": [1.0, 2.0, 3.0],
        "y": [4.0, 5.0, 6.0],
        "site": ["u", "v", "u"],
        "type": ["A", "B", "A"],
        "kind": ["obs", "model", "obs"],
        "conf": [0.5, 0.7, 0.9],
    })
    return FigureSpec(
        data=data,
        mappings={},
        settings=dict(settings or {}),
        context={},
        template_name="custom",
        layers=[
            LayerSpec(
                geom=_all_channel_geom(),
                stat=StatIdentity(),
                visual_mapping={
                    "x": data["x"],
                    "y": data["y"],
                    "color": pd.Series(["red", "blue", "red"], name="site"),
                    "marker": pd.Series(["A", "B", "A"], name="type"),
                    "style": pd.Series(["obs", "model", "obs"], name="kind"),
                    "alpha": pd.Series([0.5, 0.7, 0.5], name="conf"),
                },
            ),
        ],
    )



class TestLegendEntry:
    def test_defaults(self):
        entry = LegendEntry(label="A")
        assert entry.label == "A"
        assert entry.marker == "o"
        assert entry.color == "#888888"
        assert entry.linestyle == "-"
        assert entry.alpha == 1.0
        assert entry.width is None

    def test_custom_values(self):
        entry = LegendEntry(
            label="B", marker="s", color="red", linestyle="--", alpha=0.5, width=3.0
        )
        assert entry.label == "B"
        assert entry.marker == "s"
        assert entry.color == "red"
        assert entry.linestyle == "--"
        assert entry.alpha == 0.5
        assert entry.width == 3.0


class TestLegendGroup:
    def test_construction(self):
        entries = [LegendEntry("A"), LegendEntry("B")]
        group = LegendGroup(column="type", entries=entries)
        assert group.column == "type"
        assert len(group.entries) == 2


class TestLegendAccumulator:
    def test_add_from_spec_with_color_group(self):
        data = pd.DataFrame({
            "x": [1, 2, 3],
            "y": [4, 5, 6],
            "location": ["site1", "site2", "site1"],
        })
        accumulator = LegendAccumulator()
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={
                        "x": data["x"],
                        "y": data["y"],
                        "color": pd.Series(["red", "blue", "red"], name="location"),
                    },
                ),
            ],
        )
        accumulator.add_from_spec(spec)
        groups = accumulator.groups
        assert len(groups) == 1
        assert groups[0].column == "location"
        assert len(groups[0].entries) == 2
        labels = {e.label for e in groups[0].entries}
        assert labels == {"site1", "site2"}

    def test_add_from_spec_no_visual_channels(self):
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4]})
        accumulator = LegendAccumulator()
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={"x": data["x"], "y": data["y"]},
                ),
            ],
        )
        accumulator.add_from_spec(spec)
        assert len(accumulator.groups) == 0

    def test_add_from_spec_color_and_marker_different_columns(self):
        data = pd.DataFrame({
            "x": [1, 2],
            "y": [3, 4],
            "location": ["site1", "site2"],
            "type": ["well", "spring"],
        })
        accumulator = LegendAccumulator()
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={
                        "x": data["x"],
                        "y": data["y"],
                        "color": pd.Series(["red", "blue"], name="location"),
                        "marker": pd.Series(["o", "s"], name="type"),
                    },
                ),
            ],
        )
        accumulator.add_from_spec(spec)
        groups = accumulator.groups
        assert len(groups) == 2
        col_names = {g.column for g in groups}
        assert col_names == {"location", "type"}

        # location group should have color info
        loc_group = next(g for g in groups if g.column == "location")
        assert loc_group.entries[0].color == "red"
        assert loc_group.entries[1].color == "blue"
        # location group should have default marker
        assert loc_group.entries[0].marker == "o"

        # type group should have marker info
        type_group = next(g for g in groups if g.column == "type")
        assert type_group.entries[0].marker == "o"
        assert type_group.entries[1].marker == "s"
        # type group should have default color
        assert type_group.entries[0].color == "#888888"

    def test_add_from_spec_consolidated_column(self):
        data = pd.DataFrame({
            "x": [1, 2],
            "y": [3, 4],
            "group": ["A", "B"],
        })
        accumulator = LegendAccumulator()
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={
                        "x": data["x"],
                        "y": data["y"],
                        "color": pd.Series(["red", "blue"], name="group"),
                        "marker": pd.Series(["o", "s"], name="group"),
                    },
                ),
            ],
        )
        accumulator.add_from_spec(spec)
        groups = accumulator.groups
        assert len(groups) == 1
        assert groups[0].column == "group"
        assert len(groups[0].entries) == 2

        entry_a = next(e for e in groups[0].entries if e.label == "A")
        assert entry_a.color == "red"
        assert entry_a.marker == "o"

        entry_b = next(e for e in groups[0].entries if e.label == "B")
        assert entry_b.color == "blue"
        assert entry_b.marker == "s"

    def test_accumulation_across_multiple_specs(self):
        accumulator = LegendAccumulator()
        data1 = pd.DataFrame({"x": [1], "y": [2], "location": ["site1"]})
        spec1 = FigureSpec(
            data=data1, mappings={}, settings={}, context={}, template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(), stat=StatIdentity(),
                    visual_mapping={
                        "x": data1["x"], "y": data1["y"],
                        "color": pd.Series(["red"], name="location"),
                    },
                ),
            ],
        )
        accumulator.add_from_spec(spec1)
        assert len(accumulator.groups) == 1
        assert len(accumulator.groups[0].entries) == 1

        data2 = pd.DataFrame({"x": [1], "y": [2], "location": ["site2"]})
        spec2 = FigureSpec(
            data=data2, mappings={}, settings={}, context={}, template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(), stat=StatIdentity(),
                    visual_mapping={
                        "x": data2["x"], "y": data2["y"],
                        "color": pd.Series(["blue"], name="location"),
                    },
                ),
            ],
        )
        accumulator.add_from_spec(spec2)
        assert len(accumulator.groups) == 1
        assert len(accumulator.groups[0].entries) == 2

    def test_accumulation_does_not_duplicate(self):
        accumulator = LegendAccumulator()
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4], "location": ["site1", "site2"]})
        spec = FigureSpec(
            data=data, mappings={}, settings={}, context={}, template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(), stat=StatIdentity(),
                    visual_mapping={
                        "x": data["x"], "y": data["y"],
                        "color": pd.Series(["red", "blue"], name="location"),
                    },
                ),
            ],
        )
        accumulator.add_from_spec(spec)
        accumulator.add_from_spec(spec)
        assert len(accumulator.groups) == 1
        assert len(accumulator.groups[0].entries) == 2

    def test_clear(self):
        data = pd.DataFrame({"x": [1], "y": [2], "location": ["site1"]})
        spec = FigureSpec(
            data=data, mappings={}, settings={}, context={}, template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(), stat=StatIdentity(),
                    visual_mapping={
                        "x": data["x"], "y": data["y"],
                        "color": pd.Series(["red"], name="location"),
                    },
                ),
            ],
        )
        accumulator = LegendAccumulator()
        accumulator.add_from_spec(spec)
        assert len(accumulator.groups) == 1
        accumulator.clear()
        assert len(accumulator.groups) == 0

    def test_colors_are_distinct_for_different_values(self):
        data = pd.DataFrame({
            "x": [1, 2, 3],
            "y": [4, 5, 6],
            "loc": ["A", "B", "C"],
        })
        accumulator = LegendAccumulator()
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={
                        "x": data["x"], "y": data["y"],
                        "color": data["loc"],
                    },
                ),
            ],
        )
        accumulator.add_from_spec(spec)
        group = accumulator.groups[0]
        colors = {e.color for e in group.entries}
        assert len(colors) == 3, f"Expected 3 distinct colors, got {len(colors)}: {colors}"

    def test_skip_constants_without_name(self):
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4]})
        accumulator = LegendAccumulator()
        spec = FigureSpec(
            data=data, mappings={}, settings={}, context={}, template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(), stat=StatIdentity(),
                    visual_mapping={
                        "x": data["x"], "y": data["y"],
                        "color": "red",
                    },
                ),
            ],
        )
        accumulator.add_from_spec(spec)
        # Constant "red" has no name attribute, so no group is created
        assert len(accumulator.groups) == 0


class TestRenderLegendFigure:
    def test_empty_legend_returns_figure(self):
        accumulator = LegendAccumulator()
        fig = render_legend_figure(accumulator)
        assert fig is not None

    def test_single_group_has_one_column(self):
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4], "loc": ["A", "B"]})
        accumulator = LegendAccumulator()
        spec = FigureSpec(
            data=data, mappings={}, settings={}, context={}, template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(), stat=StatIdentity(),
                    visual_mapping={
                        "x": data["x"], "y": data["y"],
                        "color": pd.Series(["red", "blue"], name="loc"),
                    },
                ),
            ],
        )
        accumulator.add_from_spec(spec)
        fig = render_legend_figure(accumulator)
        assert len(fig.axes) == 1

    def test_two_groups_have_two_columns(self):
        data = pd.DataFrame({
            "x": [1, 2], "y": [3, 4],
            "loc": ["A", "B"], "typ": ["X", "Y"],
        })
        accumulator = LegendAccumulator()
        spec = FigureSpec(
            data=data, mappings={}, settings={}, context={}, template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(), stat=StatIdentity(),
                    visual_mapping={
                        "x": data["x"], "y": data["y"],
                        "color": pd.Series(["red", "blue"], name="loc"),
                        "marker": pd.Series(["o", "s"], name="typ"),
                    },
                ),
            ],
        )
        accumulator.add_from_spec(spec)
        fig = render_legend_figure(accumulator)
        assert len(fig.axes) == 2

    def test_header_is_column_name(self):
        data = pd.DataFrame({"x": [1], "y": [2], "loc": ["A"]})
        accumulator = LegendAccumulator()
        spec = FigureSpec(
            data=data, mappings={}, settings={}, context={}, template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(), stat=StatIdentity(),
                    visual_mapping={
                        "x": data["x"], "y": data["y"],
                        "color": pd.Series(["red"], name="loc"),
                    },
                ),
            ],
        )
        accumulator.add_from_spec(spec)
        fig = render_legend_figure(accumulator)
        legend = fig.axes[0].get_legend()
        assert legend is not None
        texts = legend.get_texts()
        assert any("loc" in t.get_text() for t in texts)

    def test_entries_have_labels(self):
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4], "loc": ["A", "B"]})
        accumulator = LegendAccumulator()
        spec = FigureSpec(
            data=data, mappings={}, settings={}, context={}, template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(), stat=StatIdentity(),
                    visual_mapping={
                        "x": data["x"], "y": data["y"],
                        "color": pd.Series(["red", "blue"], name="loc"),
                    },
                ),
            ],
        )
        accumulator.add_from_spec(spec)
        fig = render_legend_figure(accumulator)
        legend = fig.axes[0].get_legend()
        assert legend is not None
        texts = legend.get_texts()
        entry_labels = [t.get_text() for t in texts[1:]]
        assert "A" in entry_labels
        assert "B" in entry_labels

    def test_fontsize_propagates(self):
        data = pd.DataFrame({"x": [1, 2], "y": [3, 4], "loc": ["A", "B"]})
        accumulator = LegendAccumulator()
        spec = FigureSpec(
            data=data, mappings={}, settings={}, context={}, template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(), stat=StatIdentity(),
                    visual_mapping={
                        "x": data["x"], "y": data["y"],
                        "color": pd.Series(["red", "blue"], name="loc"),
                    },
                ),
            ],
        )
        accumulator.add_from_spec(spec)
        fig = render_legend_figure(accumulator, fontsize=14)
        legend = fig.axes[0].get_legend()
        assert legend is not None
        assert all(abs(t.get_fontsize() - 14) < 1e-6 for t in legend.get_texts())


class TestLegendIntegration:
    """End-to-end: engine → specs → legend rendering."""

    def test_engine_accumulates_legend_data(self):
        from geofig_engine.core.dataset import Dataset
        from geofig_engine.engine import FigureEngine
        from geofig_engine.templates import bivariate

        data = pd.DataFrame({
            "id": [1, 2, 3],
            "x": [1.0, 2.0, 3.0],
            "y": [4.0, 5.0, 6.0],
            "loc": ["A", "B", "A"],
        })
        dataset = Dataset(dataframe=data, key_column="id")
        engine = FigureEngine()
        template = bivariate(mapping={"x": "x", "y": "y", "color": "loc"})
        specs = engine.build_specs_from_template(dataset, template)

        from geofig_engine.renderers import MatplotlibRenderer
        renderer = MatplotlibRenderer()
        fig = engine.render_legend(renderer)
        assert fig is not None
        assert len(fig.axes) == 1
        legend = fig.axes[0].get_legend()
        assert legend is not None
        texts = legend.get_texts()
        assert any("A" in t.get_text() for t in texts)
        assert any("B" in t.get_text() for t in texts)

    def test_engine_clear_legend(self):
        from geofig_engine.core.dataset import Dataset
        from geofig_engine.engine import FigureEngine
        from geofig_engine.templates import bivariate

        data = pd.DataFrame({
            "id": [1], "x": [1.0], "y": [2.0], "loc": ["A"],
        })
        dataset = Dataset(dataframe=data, key_column="id")
        engine = FigureEngine()
        template = bivariate(mapping={"x": "x", "y": "y", "color": "loc"})
        engine.build_specs_from_template(dataset, template)
        assert len(engine._legend_accumulator.groups) == 1
        engine.clear_legend()
        assert len(engine._legend_accumulator.groups) == 0

    def test_legend_accumulates_across_iterations(self):
        from geofig_engine.core.dataset import Dataset
        from geofig_engine.engine import FigureEngine
        from geofig_engine.templates import bivariate

        data = pd.DataFrame({
            "id": [1], "x": [1.0], "y": [2.0], "loc": ["A"],
        })
        dataset = Dataset(dataframe=data, key_column="id")
        engine = FigureEngine()
        template = bivariate(mapping={"x": "x", "y": "y", "color": "loc"})

        engine.build_specs_from_template(dataset, template)

        data2 = pd.DataFrame({
            "id": [2], "x": [3.0], "y": [4.0], "loc": ["B"],
        })
        dataset2 = Dataset(dataframe=data2, key_column="id")
        engine.build_specs_from_template(dataset2, template)

        assert len(engine._legend_accumulator.groups) == 1
        assert len(engine._legend_accumulator.groups[0].entries) == 2


class TestGenMarkers:
    def test_returns_dict(self):
        result = gen_markers(["A", "B", "C"])
        assert isinstance(result, dict)
        assert set(result.keys()) == {"A", "B", "C"}

    def test_each_entry_has_marker_and_color(self):
        result = gen_markers(["A", "B"])
        for v in ("A", "B"):
            assert "marker" in result[v]
            assert "color" in result[v]

    def test_cycles_through_markers_and_palette(self):
        values = [f"v{i}" for i in range(5)]
        result = gen_markers(values, markers=("o", "s"), palette=("#a", "#b"))
        combos = [result[f"v{i}"] for i in range(4)]
        assert combos == [
            {"marker": "o", "color": "#a"},
            {"marker": "o", "color": "#b"},
            {"marker": "s", "color": "#a"},
            {"marker": "s", "color": "#b"},
        ]

    def test_limited_values(self):
        result = gen_markers(["only"])
        assert len(result) == 1


class TestGenMarkersSeries:
    def test_returns_series_with_same_name(self):
        s = pd.Series(["A", "B", "A"], name="group")
        result = gen_markers_series(s)
        assert isinstance(result, pd.Series)
        assert result.name == "group"

    def test_unique_values_mapped(self):
        s = pd.Series(["A", "B", "C"], name="g")
        result = gen_markers_series(s)
        assert len(result) == 3
        assert isinstance(result["A"], str)


class TestBuildDimensionLegend:
    def test_color_col_creates_group(self):
        data = pd.DataFrame({"x": [1, 2], "color_group": ["A", "B"]})
        groups = build_dimension_legend(data, color_col="color_group")
        assert len(groups) == 1
        assert groups[0].column == "color_group"
        assert len(groups[0].entries) == 2

    def test_multiple_cols_create_multiple_groups(self):
        data = pd.DataFrame({
            "c": ["A", "B"], "m": ["X", "Y"], "s": ["1", "2"],
        })
        groups = build_dimension_legend(data, color_col="c", marker_col="m", linetype_col="s")
        assert len(groups) == 3
        assert [g.column for g in groups] == ["c", "m", "s"]

    def test_subgroup_col_adds_subgroup_to_entries(self):
        data = pd.DataFrame({
            "color_group": ["A", "B", "C"],
            "category": ["surface", "surface", "groundwater"],
        })
        groups = build_dimension_legend(data, color_col="color_group", subgroup_col="category")
        assert len(groups) == 1
        subgroups = {e.subgroup for e in groups[0].entries if e.subgroup}
        assert subgroups == {"surface", "groundwater"}

    def test_nonexistent_col_returns_empty(self):
        data = pd.DataFrame({"x": [1]})
        groups = build_dimension_legend(data, color_col="missing")
        assert len(groups) == 0


class TestLegendGroupOrdering:
    def test_set_order(self):
        entries = [LegendEntry("B"), LegendEntry("A"), LegendEntry("C")]
        group = LegendGroup(column="g", entries=entries)
        reordered = group.set_order(["A", "B", "C"])
        assert [e.label for e in reordered.entries] == ["A", "B", "C"]

    def test_set_order_partial(self):
        entries = [LegendEntry("B"), LegendEntry("A"), LegendEntry("C")]
        group = LegendGroup(column="g", entries=entries)
        reordered = group.set_order(["C"])
        assert reordered.entries[0].label == "C"
        assert reordered.entries[0].label == "C"

    def test_filter_entries_keep(self):
        entries = [LegendEntry("A"), LegendEntry("B"), LegendEntry("C")]
        group = LegendGroup(column="g", entries=entries)
        filtered = group.filter_entries(keep_labels={"A", "C"})
        assert {e.label for e in filtered.entries} == {"A", "C"}

    def test_filter_entries_drop(self):
        entries = [LegendEntry("A"), LegendEntry("B"), LegendEntry("C")]
        group = LegendGroup(column="g", entries=entries)
        filtered = group.filter_entries(drop_labels={"B"})
        assert {e.label for e in filtered.entries} == {"A", "C"}

    def test_filter_entries_keep_wins_over_drop(self):
        entries = [LegendEntry("A"), LegendEntry("B")]
        group = LegendGroup(column="g", entries=entries)
        filtered = group.filter_entries(keep_labels={"A"}, drop_labels={"A"})
        assert len(filtered.entries) == 0


class TestLegendEntrySubgroup:
    def test_default_subgroup_is_none(self):
        entry = LegendEntry(label="A")
        assert entry.subgroup is None

    def test_custom_subgroup(self):
        entry = LegendEntry(label="A", subgroup="surface")
        assert entry.subgroup == "surface"


class TestLegendAccumulatorSubgroup:
    def test_subgroup_visual_mapping(self):
        data = pd.DataFrame({
            "x": [1, 2], "y": [3, 4],
            "loc": ["A", "B"],
            "cat": ["surface", "groundwater"],
        })
        accumulator = LegendAccumulator()
        spec = FigureSpec(
            data=data, mappings={}, settings={}, context={}, template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(), stat=StatIdentity(),
                    visual_mapping={
                        "x": data["x"], "y": data["y"],
                        "color": pd.Series(["red", "blue"], name="loc"),
                        "subgroup": data["cat"],
                    },
                ),
            ],
        )
        accumulator.add_from_spec(spec)
        groups = accumulator.groups
        assert len(groups) == 1
        entry_a = next(e for e in groups[0].entries if e.label == "A")
        assert entry_a.subgroup == "surface"
        entry_b = next(e for e in groups[0].entries if e.label == "B")
        assert entry_b.subgroup == "groundwater"


class TestResolveLegendChannels:
    def test_default_selects_every_groupable_channel(self):
        assert resolve_legend_channels(None) == LEGEND_CHANNELS
        assert resolve_legend_channels(True) == LEGEND_CHANNELS

    def test_false_selects_nothing(self):
        assert resolve_legend_channels(False) == ()
        assert resolve_legend_channels([]) == ()

    def test_single_name(self):
        assert resolve_legend_channels("color") == ("color",)

    def test_sequence_keeps_order_and_dedupes(self):
        assert resolve_legend_channels(["marker", "color"]) == ("marker", "color")
        assert resolve_legend_channels(("color", "color", "marker")) == (
            "color",
            "marker",
        )

    @pytest.mark.parametrize("name", ["size", "x", "y", "shape", "bogus"])
    def test_ungroupable_names_raise(self, name):
        with pytest.raises(ValueError, match="color"):
            resolve_legend_channels(name)
        with pytest.raises(ValueError, match="color"):
            resolve_legend_channels(["color", name])

    @pytest.mark.parametrize("name", ["alpha", "width"])
    def test_continuous_channels_are_selectable(self, name):
        assert resolve_legend_channels(name) == (name,)
        assert resolve_legend_channels(["color", name]) == ("color", name)
        assert resolve_legend_channels((name, name, "style")) == (name, "style")

    @pytest.mark.parametrize("value", [3.5, {"color"}, {"color": True}])
    def test_unsupported_types_raise(self, value):
        with pytest.raises(ValueError, match="must be True, False"):
            resolve_legend_channels(value)


class TestSelectedLegendChannels:
    def test_default_groups_follow_channel_order(self):
        accumulator = LegendAccumulator()
        accumulator.add_from_spec(_three_channel_spec())
        assert [g.column for g in accumulator.groups] == [
            "site",
            "type",
            "kind",
        ]

    def test_sequence_selection_produces_exactly_those_groups(self):
        spec = _three_channel_spec({"legend": ["color", "marker"]})

        accumulator = LegendAccumulator()
        accumulator.add_from_spec(spec)
        assert [g.column for g in accumulator.groups] == ["site", "type"]

        assert [g.column for g in extract_legend([spec])] == ["site", "type"]

    def test_marker_color_order_is_respected(self):
        spec = _three_channel_spec({"legend": ["marker", "color"]})
        accumulator = LegendAccumulator()
        accumulator.add_from_spec(spec)
        assert [g.column for g in accumulator.groups] == ["type", "site"]

    def test_single_name_selection(self):
        spec = _three_channel_spec({"legend": "marker"})
        accumulator = LegendAccumulator()
        accumulator.add_from_spec(spec)
        assert [g.column for g in accumulator.groups] == ["type"]

    @pytest.mark.parametrize("declared", [False, []])
    def test_opt_out_produces_no_groups(self, declared):
        spec = _three_channel_spec({"legend": declared})
        accumulator = LegendAccumulator()
        accumulator.add_from_spec(spec)
        assert accumulator.groups == []
        assert extract_legend([spec]) == []

    def test_explicit_channels_override_spec_settings(self):
        spec = _three_channel_spec({"legend": ["color"]})
        accumulator = LegendAccumulator(channels=["marker"])
        accumulator.add_from_spec(spec)
        assert [g.column for g in accumulator.groups] == ["type"]

        assert [g.column for g in extract_legend([spec], channels=["style"])] == [
            "kind"
        ]

    def test_invalid_settings_selection_raises(self):
        spec = _three_channel_spec({"legend": "size"})
        with pytest.raises(ValueError, match="color"):
            LegendAccumulator().add_from_spec(spec)
        with pytest.raises(ValueError, match="color"):
            extract_legend([spec])


class TestMarkerAndStyleResolution:
    def test_categorical_marker_column_is_resolved(self):
        spec = _three_channel_spec({"legend": ["marker"]})
        accumulator = LegendAccumulator()
        accumulator.add_from_spec(spec)
        entries = accumulator.groups[0].entries
        assert [e.marker for e in entries] == [MARKER_STYLES[0], MARKER_STYLES[1]]

    def test_numeric_marker_column_is_resolved(self):
        data = pd.DataFrame({"x": [1.0, 2.0], "y": [1.0, 2.0], "cls": [1, 2]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={
                        "x": data["x"],
                        "y": data["y"],
                        "marker": data["cls"],
                    },
                ),
            ],
        )
        accumulator = LegendAccumulator()
        accumulator.add_from_spec(spec)
        entries = accumulator.groups[0].entries
        assert [e.marker for e in entries] == [MARKER_STYLES[0], MARKER_STYLES[1]]

    def test_already_resolved_single_glyph_passes_through(self):
        data = pd.DataFrame({"x": [1.0, 2.0], "y": [1.0, 2.0], "typ": ["X", "Y"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={
                        "x": data["x"],
                        "y": data["y"],
                        "marker": pd.Series(["s", "s"], name="typ"),
                    },
                ),
            ],
        )
        accumulator = LegendAccumulator()
        accumulator.add_from_spec(spec)
        assert [e.marker for e in accumulator.groups[0].entries] == ["s", "s"]

    def test_categorical_style_column_is_resolved(self):
        data = pd.DataFrame({"x": [1.0, 2.0], "y": [1.0, 2.0], "kind": ["A", "B"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomLine(),
                    stat=StatIdentity(),
                    visual_mapping={
                        "x": data["x"],
                        "y": data["y"],
                        "style": data["kind"],
                    },
                ),
            ],
        )
        accumulator = LegendAccumulator()
        accumulator.add_from_spec(spec)
        entries = accumulator.groups[0].entries
        assert [e.linestyle for e in entries] == [LINESTYLES[0], LINESTYLES[1]]

        # Raw category labels never reach Line2D.
        fig = render_legend_figure(accumulator)
        handles = fig.axes[0].get_legend().legend_handles
        assert [h.get_linestyle() for h in handles[1:]] == ["-", "--"]

    def test_color_only_group_keeps_default_marker(self):
        data = pd.DataFrame({"x": [1.0], "y": [1.0], "loc": ["A"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={
                        "x": data["x"],
                        "y": data["y"],
                        "color": pd.Series(["red"], name="loc"),
                    },
                ),
            ],
        )
        accumulator = LegendAccumulator()
        accumulator.add_from_spec(spec)
        assert accumulator.groups[0].entries[0].marker == "o"


class TestAlphaLegend:
    def test_constant_alpha_is_copied_to_entries(self):
        data = pd.DataFrame({"x": [1.0, 2.0], "y": [1.0, 2.0], "loc": ["A", "B"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={
                        "x": data["x"],
                        "y": data["y"],
                        "color": data["loc"],
                        "alpha": 0.35,
                    },
                ),
            ],
        )
        accumulator = LegendAccumulator()
        accumulator.add_from_spec(spec)
        assert [e.alpha for e in accumulator.groups[0].entries] == [0.35, 0.35]

    def test_per_row_alpha_follows_the_entries(self):
        spec = _three_channel_spec({"legend": ["color"]})
        accumulator = LegendAccumulator()
        accumulator.add_from_spec(spec)
        entries = accumulator.groups[0].entries
        assert [e.label for e in entries] == ["u", "v"]
        assert [e.alpha for e in entries] == [0.5, 0.7]

    def test_alpha_never_forms_a_group_by_default(self):
        spec = _three_channel_spec()
        accumulator = LegendAccumulator()
        accumulator.add_from_spec(spec)
        assert "conf" not in {g.column for g in accumulator.groups}
        assert "alpha: conf" not in {g.column for g in accumulator.groups}

    def test_handle_is_drawn_with_entry_alpha(self):
        spec = _three_channel_spec({"legend": ["color"]})
        accumulator = LegendAccumulator()
        accumulator.add_from_spec(spec)
        fig = render_legend_figure(accumulator)
        handles = fig.axes[0].get_legend().legend_handles
        assert [h.get_alpha() for h in handles[1:]] == [0.5, 0.7]


class TestCompositeLegendChildren:
    def _child(self, labels: list[str], *, marker: list[str] | None = None):
        data = pd.DataFrame({
            "x": [1.0, 2.0],
            "y": [1.0, 2.0],
            "site": labels,
        })
        visual = {"x": data["x"], "y": data["y"], "color": data["site"]}
        if marker is not None:
            visual["marker"] = pd.Series(marker, name="type")
        return FigureSpec(
            data=data,
            mappings={},
            settings={},
            context={},
            template_name="child",
            layers=[
                LayerSpec(
                    geom=GeomPoint(), stat=StatIdentity(), visual_mapping=visual
                ),
            ],
        )

    def _parent(self, settings: dict | None = None):
        return FigureSpec(
            data=pd.DataFrame({"x": [1.0], "y": [1.0]}),
            mappings={},
            settings=dict(settings or {}),
            context={},
            template_name="parent",
            children=(self._child(["A", "B"]), self._child(["A", "C"])),
        )

    def test_children_groups_are_included_and_deduped(self):
        accumulator = LegendAccumulator()
        accumulator.add_from_spec(self._parent())
        assert [g.column for g in accumulator.groups] == ["site"]
        assert [e.label for e in accumulator.groups[0].entries] == ["A", "B", "C"]

    def test_extract_legend_includes_children(self):
        groups = extract_legend([self._parent()])
        assert [g.column for g in groups] == ["site"]
        assert [e.label for e in groups[0].entries] == ["A", "B", "C"]

    def test_parent_selection_governs_children(self):
        parent = FigureSpec(
            data=pd.DataFrame({"x": [1.0], "y": [1.0]}),
            mappings={},
            settings={"legend": ["color"]},
            context={},
            template_name="parent",
            children=(
                self._child(["A", "B"], marker=["p", "q"]),
                self._child(["A", "C"], marker=["p", "r"]),
            ),
        )
        accumulator = LegendAccumulator()
        accumulator.add_from_spec(parent)
        assert [g.column for g in accumulator.groups] == ["site"]

        groups = extract_legend([parent])
        assert [g.column for g in groups] == ["site"]

    def test_parent_opt_out_skips_children(self):
        accumulator = LegendAccumulator()
        accumulator.add_from_spec(self._parent({"legend": False}))
        assert accumulator.groups == []


class TestGeomDeclarationRule:
    def test_undeclared_channel_produces_no_group(self):
        data = pd.DataFrame({"x": [1.0], "y": [1.0], "kind": ["A"]})
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomPoint(),
                    stat=StatIdentity(),
                    visual_mapping={
                        "x": data["x"],
                        "y": data["y"],
                        "style": data["kind"],
                    },
                ),
            ],
        )
        accumulator = LegendAccumulator()
        accumulator.add_from_spec(spec)
        assert accumulator.groups == []

    def test_declared_channels_still_group(self):
        spec = _three_channel_spec({"legend": ["color", "marker", "style"]})
        accumulator = LegendAccumulator()
        accumulator.add_from_spec(spec)
        assert [g.column for g in accumulator.groups] == ["site", "type", "kind"]


class TestContinuousLegendChannels:
    def _spec(
        self,
        *,
        color=None,
        alpha=None,
        width=None,
        alpha_series=None,
        width_series=None,
        settings=None,
    ):
        data = pd.DataFrame({
            "x": [1.0, 2.0, 3.0, 4.0],
            "y": [1.0, 2.0, 3.0, 4.0],
            "site": ["A", "A", "B", "B"],
            "conf": [0.2, 0.4, 0.6, 0.8],
            "w": [1.0, 1.0, 2.0, 3.0],
        })
        mapping = {"x": data["x"], "y": data["y"]}
        if color is not None:
            mapping["color"] = data["site"] if color == "column" else color
        if alpha_series is not None:
            mapping["alpha"] = alpha_series
        elif alpha is not None:
            mapping["alpha"] = data["conf"] if alpha == "column" else alpha
        if width_series is not None:
            mapping["width"] = width_series
        elif width is not None:
            mapping["width"] = data["w"] if width == "column" else width
        return FigureSpec(
            data=data,
            mappings={},
            settings=dict(settings or {}),
            context={},
            template_name="custom",
            layers=[LayerSpec(geom=GeomLine(), stat=StatIdentity(), visual_mapping=mapping)],
        )

    def test_alpha_only_default_emits_scale_block(self):
        spec = self._spec(alpha="column")
        groups = extract_legend([spec])
        assert [g.column for g in groups] == ["alpha: conf"]
        assert [e.label for e in groups[0].entries] == ["0.2", "0.6", "0.8"]
        assert [e.alpha for e in groups[0].entries] == [0.2, 0.6, 0.8]

    def test_alpha_column_out_of_range_normalizes_scale_block(self):
        alpha_series = pd.Series([20.0, 40.0, 60.0, 80.0], name="conf_pct")
        groups = extract_legend([self._spec(alpha_series=alpha_series)])
        assert [g.column for g in groups] == ["alpha: conf_pct"]
        assert [e.alpha for e in groups[0].entries] == pytest.approx(
            [0.0, 2 / 3, 1.0]
        )

    def test_categorical_alpha_column_samples_the_ramp(self):
        alpha_series = pd.Series(["low", "mid", "low", "high"], name="grade")
        groups = extract_legend([self._spec(alpha_series=alpha_series)])
        assert [g.column for g in groups] == ["alpha: grade"]
        assert [e.alpha for e in groups[0].entries] == pytest.approx(
            [0.1, 0.55, 1.0]
        )

    def test_categorical_alpha_never_forms_a_categorical_group(self):
        alpha_series = pd.Series(["low", "mid", "low", "high"], name="grade")
        spec = self._spec(color="column", alpha_series=alpha_series)
        groups = extract_legend([spec])
        assert [g.column for g in groups] == ["site"]

    def test_width_only_default_emits_scale_block(self):
        spec = self._spec(width="column")
        groups = extract_legend([spec])
        assert [g.column for g in groups] == ["width: w"]
        assert [e.label for e in groups[0].entries] == ["1", "2", "3"]
        assert [e.width for e in groups[0].entries] == [1.0, 2.0, 3.0]

    def test_constant_alpha_default_does_not_emit_block(self):
        spec = self._spec(alpha=0.5)
        assert extract_legend([spec]) == []

    def test_constant_width_default_does_not_emit_block(self):
        spec = self._spec(width=2.0)
        assert extract_legend([spec]) == []

    @pytest.mark.parametrize("channel", ["alpha", "width"])
    def test_constant_column_default_does_not_emit_block(self, channel):
        series = pd.Series([0.3, 0.3, 0.3, 0.3], name="fixed")
        spec = self._spec(**{f"{channel}_series": series})
        assert extract_legend([spec]) == []

    def test_co_bound_continuous_decorates_without_default_block(self):
        spec = self._spec(color="column", alpha="column", width="column")
        groups = extract_legend([spec])
        assert [g.column for g in groups] == ["site"]
        entries = groups[0].entries
        assert [e.alpha for e in entries] == [0.2, 0.6]
        assert [e.width for e in entries] == [1.0, 2.0]

    def test_categorical_width_decoration_sets_handle_width(self):
        spec = self._spec(color="column", width="column")
        accumulator = LegendAccumulator()
        accumulator.add_from_spec(spec)
        fig = render_legend_figure(accumulator)
        handles = fig.axes[0].get_legend().legend_handles
        assert [h.get_linewidth() for h in handles[1:]] == [1.0, 2.0]

    def test_explicit_selection_emits_block_alongside_categorical(self):
        spec = self._spec(color="column", alpha="column")
        groups = extract_legend([spec], channels=["color", "alpha"])
        assert [g.column for g in groups] == ["site", "alpha: conf"]

    def test_explicit_settings_selection_emits_block(self):
        spec = self._spec(
            color="column",
            width="column",
            settings={"legend": ["color", "width"]},
        )
        groups = extract_legend([spec])
        assert [g.column for g in groups] == ["site", "width: w"]

    def test_width_handle_uses_entry_width(self):
        spec = self._spec(width="column", settings={"legend": "width"})
        accumulator = LegendAccumulator()
        accumulator.add_from_spec(spec)
        fig = render_legend_figure(accumulator)
        handles = fig.axes[0].get_legend().legend_handles
        assert [h.get_linewidth() for h in handles[1:]] == [1.0, 2.0, 3.0]

    def test_shape_channel_forms_marker_group_for_site_point(self):
        from geofig_engine.core.geom import GeomSitePoint

        data = pd.DataFrame({
            "x": [1.0, 2.0, 3.0],
            "y": [1.0, 2.0, 3.0],
            "kind": ["well", "spring", "well"],
        })
        spec = FigureSpec(
            data=data,
            mappings={},
            settings={},
            context={},
            template_name="custom",
            layers=[
                LayerSpec(
                    geom=GeomSitePoint(),
                    stat=StatIdentity(),
                    visual_mapping={
                        "x": data["x"],
                        "y": data["y"],
                        "shape": data["kind"],
                    },
                ),
            ],
        )
        groups = extract_legend([spec])
        assert [g.column for g in groups] == ["kind"]
        assert [e.marker for e in groups[0].entries] == [
            MARKER_STYLES[0],
            MARKER_STYLES[1],
        ]
