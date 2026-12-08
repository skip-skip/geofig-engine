"""Shared visual-channel resolvers used by plot handlers and the legend."""

import math
from pathlib import Path

import pandas as pd
import pytest

from geofig_engine.core.channels import (
    LINESTYLES,
    MARKER_STYLES,
    SIZE_RAMP,
    resolve_alpha_values,
    resolve_color_values,
    resolve_group_order,
    resolve_marker_values,
    resolve_size_values,
    resolve_style_values,
    resolve_width_values,
)
from geofig_engine.io.markers import DEFAULT_PALETTE
from geofig_engine.renderers.matplotlib.util import resolve_marker_series


def _is_hex(value) -> bool:
    return isinstance(value, str) and value.startswith("#")


class TestResolveColorValues:
    def test_none_returns_none(self):
        assert (
            resolve_color_values(None, DEFAULT_PALETTE, is_color_like=_is_hex)
            is None
        )

    def test_scalar_valid_colour_passes_through(self):
        assert (
            resolve_color_values("#ff0000", DEFAULT_PALETTE, is_color_like=_is_hex)
            == "#ff0000"
        )

    def test_valid_colour_array_passes_through(self):
        series = pd.Series(["#ff0000", "#00ff00"], name="colour")
        result = resolve_color_values(series, DEFAULT_PALETTE, is_color_like=_is_hex)
        assert list(result) == ["#ff0000", "#00ff00"]

    def test_categorical_values_map_in_first_occurrence_order(self):
        series = pd.Series(["A", "B", "A"], name="group")
        result = resolve_color_values(series, DEFAULT_PALETTE, is_color_like=_is_hex)
        assert list(result) == [DEFAULT_PALETTE[0], DEFAULT_PALETTE[1], DEFAULT_PALETTE[0]]
        assert result.iloc[0] == "#1f77b4"

    def test_first_ten_categories_use_the_base_palette(self):
        series = pd.Series([f"c{i}" for i in range(10)])
        result = resolve_color_values(series, DEFAULT_PALETTE, is_color_like=_is_hex)
        assert list(result) == list(DEFAULT_PALETTE[:10])

    def test_extended_sampler_fills_beyond_the_palette(self):
        calls: dict[str, int] = {}

        def sampler(n: int) -> list[str]:
            calls["n"] = n
            return [f"#10000{i}" for i in range(n)]

        series = pd.Series([f"c{i}" for i in range(5)])
        result = resolve_color_values(
            series,
            ["#000001", "#000002"],
            is_color_like=_is_hex,
            extended_sampler=sampler,
        )
        assert calls["n"] == 3
        assert list(result)[:2] == ["#000001", "#000002"]
        assert list(result)[2:] == ["#100000", "#100001", "#100002"]

    def test_without_sampler_the_palette_cycles(self):
        series = pd.Series([f"c{i}" for i in range(4)])
        result = resolve_color_values(
            series, ["#000001", "#000002"], is_color_like=_is_hex
        )
        assert list(result) == ["#000001", "#000002", "#000001", "#000002"]



class TestResolveMarkerValues:
    def test_none_passes_through(self):
        assert resolve_marker_values(None) is None

    def test_string_passes_through(self):
        assert resolve_marker_values("^") == "^"

    def test_single_valid_glyph_passes_through(self):
        series = pd.Series(["s", "s"], name="marker")
        result = resolve_marker_values(series)
        assert list(result) == ["s", "s"]

    def test_categorical_values_map_in_first_occurrence_order(self):
        series = pd.Series(["well", "spring", "well"], name="type")
        result = resolve_marker_values(series)
        assert list(result) == [MARKER_STYLES[0], MARKER_STYLES[1], MARKER_STYLES[0]]

    def test_numeric_values_map_to_glyphs(self):
        series = pd.Series([1, 2, 1], name="cls")
        result = resolve_marker_values(series)
        assert list(result) == [MARKER_STYLES[0], MARKER_STYLES[1], MARKER_STYLES[0]]

    def test_values_cycle_when_more_than_glyphs(self):
        values = [f"v{i}" for i in range(len(MARKER_STYLES) + 1)]
        result = resolve_marker_values(pd.Series(values))
        assert list(result)[-1] == MARKER_STYLES[0]

    def test_missing_values_stay_missing(self):
        result = resolve_marker_values(pd.Series(["A", None, "B"]))
        assert result.iloc[0] == MARKER_STYLES[0]
        assert pd.isna(result.iloc[1])
        assert result.iloc[2] == MARKER_STYLES[1]

    def test_renderer_helper_delegates(self):
        series = pd.Series(["well", "spring", "well"], name="type")
        assert list(resolve_marker_series(series)) == list(
            resolve_marker_values(series)
        )
        assert resolve_marker_series("o") == "o"
        assert resolve_marker_series(None) is None


class TestResolveStyleValues:
    def test_none_passes_through(self):
        assert resolve_style_values(None) is None

    def test_string_passes_through(self):
        assert resolve_style_values("--") == "--"

    def test_single_valid_linestyle_passes_through(self):
        assert list(resolve_style_values(pd.Series([":", ":"]))) == [":", ":"]

    def test_categorical_values_map_to_linestyles(self):
        series = pd.Series(["obs", "model", "obs"], name="kind")
        result = resolve_style_values(series)
        assert list(result) == [LINESTYLES[0], LINESTYLES[1], LINESTYLES[0]]

    def test_values_cycle(self):
        values = [f"v{i}" for i in range(len(LINESTYLES) + 1)]
        result = resolve_style_values(pd.Series(values))
        assert list(result)[-1] == LINESTYLES[0]

    def test_raw_category_never_passes_through(self):
        result = resolve_style_values(pd.Series(["A", "B"]))
        assert set(result) <= set(LINESTYLES)


class TestResolveAlphaValues:
    def test_none_passes_through(self):
        assert resolve_alpha_values(None) is None

    def test_scalar_passes_through(self):
        assert resolve_alpha_values(0.4) == pytest.approx(0.4)

    def test_scalar_above_one_is_clipped(self):
        assert resolve_alpha_values(1.5) == 1.0

    def test_scalar_below_zero_is_clipped(self):
        assert resolve_alpha_values(-0.5) == 0.0

    def test_scalar_nan_becomes_opaque(self):
        assert resolve_alpha_values(float("nan")) == 1.0

    def test_series_missing_values_become_opaque(self):
        result = resolve_alpha_values(pd.Series([0.25, None]))
        assert list(result) == [0.25, 1.0]

    def test_series_within_range_passes_through(self):
        result = resolve_alpha_values(pd.Series([0.2, 0.6, 0.9]))
        assert list(result) == pytest.approx([0.2, 0.6, 0.9])

    def test_series_out_of_range_is_min_max_normalized(self):
        result = resolve_alpha_values(pd.Series([10.0, 20.0, 30.0]))
        assert list(result) == pytest.approx([0.0, 0.5, 1.0])

    def test_series_below_zero_is_min_max_normalized(self):
        result = resolve_alpha_values(pd.Series([-2.0, 0.0, 2.0]))
        assert list(result) == pytest.approx([0.0, 0.5, 1.0])

    def test_constant_out_of_range_series_is_clipped(self):
        result = resolve_alpha_values(pd.Series([2.0, 2.0]))
        assert list(result) == pytest.approx([1.0, 1.0])

    def test_normalization_keeps_missing_values_opaque(self):
        result = resolve_alpha_values(pd.Series([10.0, None, 30.0]))
        assert list(result) == pytest.approx([0.0, 1.0, 1.0])

    def test_categorical_values_ramp_in_first_occurrence_order(self):
        result = resolve_alpha_values(pd.Series(["low", "mid", "high"]))
        assert list(result) == pytest.approx([0.1, 0.55, 1.0])

    def test_reordered_categorical_column_reorders_the_ramp(self):
        result = resolve_alpha_values(pd.Series(["mid", "low", "high"]))
        assert list(result) == pytest.approx([0.1, 0.55, 1.0])

    def test_categorical_ramp_repeats_follow_their_category(self):
        result = resolve_alpha_values(pd.Series(["high", "low", "high", "mid"]))
        assert list(result) == pytest.approx([0.1, 0.55, 0.1, 1.0])

    def test_single_category_takes_the_ramp_maximum(self):
        result = resolve_alpha_values(pd.Series(["only", "only"]))
        assert list(result) == pytest.approx([1.0, 1.0])

    def test_categorical_ramp_keeps_missing_values_opaque(self):
        result = resolve_alpha_values(pd.Series(["low", None, "high"]))
        assert list(result) == pytest.approx([0.1, 1.0, 1.0])

    def test_non_numeric_scalar_raises(self):
        with pytest.raises(ValueError, match="alpha"):
            resolve_alpha_values("opaque")


class TestResolveSizeValues:
    def test_none_passes_through(self):
        assert resolve_size_values(None) is None

    def test_scalar_passes_through(self):
        assert resolve_size_values(30) == pytest.approx(30.0)

    def test_scalar_nan_is_left_to_caller(self):
        assert math.isnan(resolve_size_values(float("nan")))

    def test_series_numeric_passes_through(self):
        result = resolve_size_values(pd.Series([10.0, 20.0, 30.0]))
        assert list(result) == [10.0, 20.0, 30.0]

    def test_series_missing_values_stay_nan(self):
        result = resolve_size_values(pd.Series([10.0, None]))
        assert result.iloc[0] == 10.0
        assert pd.isna(result.iloc[1])

    def test_categorical_values_ramp_in_first_occurrence_order(self):
        result = resolve_size_values(pd.Series(["small", "large"]))
        assert list(result) == list(SIZE_RAMP)

    def test_reordered_categorical_column_reorders_the_ramp(self):
        result = resolve_size_values(pd.Series(["large", "small"]))
        assert list(result) == list(SIZE_RAMP)

    def test_single_category_takes_the_ramp_maximum(self):
        result = resolve_size_values(pd.Series(["only", "only"]))
        assert list(result) == [SIZE_RAMP[1], SIZE_RAMP[1]]

    def test_categorical_ramp_keeps_missing_values_nan(self):
        result = resolve_size_values(pd.Series(["small", None, "large"]))
        assert result.iloc[0] == SIZE_RAMP[0]
        assert pd.isna(result.iloc[1])
        assert result.iloc[2] == SIZE_RAMP[1]

    def test_negative_series_raises(self):
        with pytest.raises(ValueError, match="non-negative"):
            resolve_size_values(pd.Series([1.0, -2.0]))

    def test_negative_scalar_raises(self):
        with pytest.raises(ValueError, match="non-negative"):
            resolve_size_values(-1.0)

    def test_non_numeric_scalar_raises(self):
        with pytest.raises(ValueError, match="size"):
            resolve_size_values("big")


class TestResolveWidthValues:
    def test_none_passes_through(self):
        assert resolve_width_values(None) is None

    def test_scalar_passes_through(self):
        assert resolve_width_values(2) == pytest.approx(2.0)

    def test_scalar_nan_is_left_to_caller(self):
        assert math.isnan(resolve_width_values(float("nan")))

    def test_series_keeps_nan(self):
        result = resolve_width_values(pd.Series([1.0, None]))
        assert result.iloc[0] == 1.0
        assert pd.isna(result.iloc[1])

    def test_negative_raises(self):
        with pytest.raises(ValueError, match="non-negative"):
            resolve_width_values(pd.Series([1.0, -2.0]))

    def test_non_numeric_raises(self):
        with pytest.raises(ValueError, match="width"):
            resolve_width_values("thick")


class TestResolveGroupOrder:
    def test_empty_input_returns_empty_list(self):
        assert resolve_group_order(pd.Series([], dtype=object), "none", False) == []

    def test_none_preserves_first_occurrence_order(self):
        x = pd.Series(["B", "A", "B", "C"])
        assert resolve_group_order(x, "none", False) == ["B", "A", "C"]

    def test_forward_sorts_labels(self):
        x = pd.Series(["B", "A", "C"])
        assert resolve_group_order(x, "forward", False) == ["A", "B", "C"]

    def test_reverse_sorts_labels_descending(self):
        x = pd.Series(["B", "A", "C"])
        assert resolve_group_order(x, "reverse", False) == ["C", "B", "A"]

    def test_value_forward_orders_by_group_median(self):
        x = pd.Series(["A", "A", "B", "B"])
        y = pd.Series([9.0, 10.0, 1.0, 2.0])
        assert resolve_group_order(x, "value_forward", False, y_series=y) == ["B", "A"]

    def test_value_reverse_orders_by_group_median_descending(self):
        x = pd.Series(["A", "A", "B", "B"])
        y = pd.Series([9.0, 10.0, 1.0, 2.0])
        assert resolve_group_order(x, "value_reverse", False, y_series=y) == ["A", "B"]

    def test_value_modes_without_y_fall_back_to_first_occurrence(self):
        x = pd.Series(["B", "A"])
        assert resolve_group_order(x, "value_forward", False) == ["B", "A"]

    def test_smush_flag_does_not_reorder_groups(self):
        x = pd.Series(["B", "A", "B"])
        assert resolve_group_order(x, "none", True) == ["B", "A"]


class TestCoreModulesAreRendererFree:
    @pytest.mark.parametrize(
        "module_name",
        [
            "geofig_engine.core.channels",
            "geofig_engine.core.legend",
            "geofig_engine.core.position",
        ],
    )
    def test_no_renderer_or_matplotlib_import(self, module_name):
        module = __import__(module_name, fromlist=["__file__"])
        source = Path(module.__file__).read_text(encoding="utf-8")
        imports = [
            line.strip()
            for line in source.splitlines()
            if line.strip().startswith(("import ", "from "))
        ]
        assert not any("matplotlib" in line for line in imports)
        assert not any("geofig_engine.renderers" in line for line in imports)
