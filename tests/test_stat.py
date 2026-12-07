import json

import numpy as np
import pandas as pd
import pytest

from geofig_engine.core.stat import (
    Stat,
    StatIdentity,
    StatFn,
    StatBin,
    StatCount,
    StatSmooth,
    StatSum,
    StatPie,
    StatPieLabels,
    StatRadar,
    StatStiffVertices,
    StatTriaxisFractions,
)


class TestStatBase:
    def test_requires_non_empty_name(self):
        with pytest.raises(ValueError, match="non-empty string"):
            Stat(name="")

    def test_requires_dict_params(self):
        with pytest.raises(TypeError, match="params must be a dict"):
            Stat(name="test", params="not a dict")

    def test_compute_not_implemented(self):
        stat = Stat(name="abstract")
        with pytest.raises(NotImplementedError):
            stat.compute(pd.DataFrame())


class TestStatIdentity:
    def test_name(self):
        assert StatIdentity().name == "identity"

    def test_returns_same_dataframe(self):
        df = pd.DataFrame({"x": [1, 2], "y": [3, 4]})
        result = StatIdentity().compute(df)
        assert result is df


class TestStatFn:
    def test_name(self):
        assert StatFn().name == "fn"

    def test_with_func(self):
        df = pd.DataFrame({"x": [1, 2]})
        result = StatFn(func=lambda d: d.assign(y=d["x"] * 2)).compute(df)
        assert list(result["y"]) == [2, 4]

    def test_without_func_returns_data(self):
        df = pd.DataFrame({"x": [1]})
        result = StatFn().compute(df)
        assert result is df


class TestStatBin:
    def test_default_params(self):
        s = StatBin()
        assert s.params["bins"] == 10
        assert s.name == "bin"


class TestStatCount:
    def test_name(self):
        assert StatCount().name == "count"


class TestStatSmooth:
    def test_default_params(self):
        s = StatSmooth()
        assert s.params["method"] == "loess"
        assert s.params["span"] == 0.75


class TestStatSum:
    def test_sum_basic(self):
        df = pd.DataFrame({"cat": ["a", "a", "b"], "val": [1, 2, 5]})
        s = StatSum(column="val", group="cat")
        result = s.compute(df)
        assert "x" in result.columns
        assert "y" in result.columns
        assert "width" in result.columns
        assert "label" in result.columns
        assert result["label"].tolist() == ["b", "a"]
        assert result["y"].tolist() == [5, 3]

    def test_sum_angles_sum_to_2pi(self):
        df = pd.DataFrame({"cat": ["a", "b", "c"], "val": [1, 2, 3]})
        s = StatSum(column="val", group="cat")
        result = s.compute(df)
        assert abs(result["width"].sum() - 2 * np.pi) < 1e-10

    def test_sum_missing_column_returns_data(self):
        df = pd.DataFrame({"x": [1, 2]})
        s = StatSum(column="val", group="cat")
        result = s.compute(df)
        assert result is df


class TestStatPie:
    def test_numeric_theta_grouped_by_color(self):
        df = pd.DataFrame(
            {
                "cat": ["a", "b", "c", "d"],
                "val": [1.0, 2.0, 3.0, 4.0],
                "r": [2.0, 4.0, 6.0, 8.0],
            }
        )
        result = StatPie(theta="val", radius="r", groups=("cat",)).compute(df)
        assert result["cat"].tolist() == ["a", "b", "c", "d"]
        assert result["width"].tolist() == pytest.approx(
            2 * np.pi * np.array([1.0, 2.0, 3.0, 4.0]) / 10.0
        )
        assert result["width"].sum() == pytest.approx(2 * np.pi)
        starts = result["width"].cumsum().shift(1).fillna(0)
        assert result["x"].tolist() == pytest.approx(
            (starts + result["width"] / 2).tolist()
        )
        assert result["y"].tolist() == pytest.approx([2.0, 4.0, 6.0, 8.0])
        assert result["label"].tolist() == ["a", "b", "c", "d"]

    def test_radius_is_theta_weighted_mean(self):
        df = pd.DataFrame(
            {
                "cat": ["a", "a", "b"],
                "val": [1.0, 2.0, 3.0],
                "r": [2.0, 10.0, 6.0],
            }
        )
        result = StatPie(theta="val", radius="r", groups=("cat",)).compute(df)
        # slice a: (1*2 + 2*10) / 3 == 22/3
        assert result["y"].tolist() == pytest.approx([22.0 / 3.0, 6.0])

    def test_categorical_theta_uses_counts_and_plain_mean(self):
        df = pd.DataFrame(
            {
                "cat": ["a", "a", "b"],
                "r": [1.0, 3.0, 5.0],
            }
        )
        result = StatPie(theta="cat", radius="r").compute(df)
        assert result["cat"].tolist() == ["a", "b"]
        assert result["width"].tolist() == pytest.approx(
            [2 * np.pi * 2 / 3, 2 * np.pi * 1 / 3]
        )
        assert result["y"].tolist() == pytest.approx([2.0, 5.0])

    def test_composite_color_and_alpha_groups(self):
        df = pd.DataFrame(
            {
                "cat": ["a", "b", "c", "d"],
                "val": [1.0, 1.0, 2.0, 2.0],
                "grade": ["low", "high", "low", "high"],
                "opacity": [0.2, 0.8, 0.2, 0.8],
            }
        )
        result = StatPie(
            theta="val", groups=("grade", "opacity")
        ).compute(df)
        assert len(result) == 2
        assert list(zip(result["grade"], result["opacity"])) == [
            ("low", 0.2),
            ("high", 0.8),
        ]
        assert result["width"].tolist() == pytest.approx(
            [np.pi, np.pi]
        )

    def test_numeric_theta_without_group_is_full_disk(self):
        df = pd.DataFrame({"theta": [1.0, 2.0, 3.0]})
        result = StatPie(theta="theta").compute(df)
        assert len(result) == 1
        assert result["width"].iloc[0] == pytest.approx(2 * np.pi)
        assert result["x"].iloc[0] == pytest.approx(np.pi)
        assert result["y"].iloc[0] == 1.0

    def test_no_radius_mapping_defaults_to_unit(self):
        df = pd.DataFrame({"cat": ["a", "b"], "val": [1.0, 3.0]})
        result = StatPie(theta="val", groups=("cat",)).compute(df)
        assert result["y"].tolist() == [1.0, 1.0]

    def test_missing_radius_values_use_non_null_mean(self):
        df = pd.DataFrame(
            {
                "cat": ["a", "a", "b", "b"],
                "val": [1.0, 1.0, 1.0, 1.0],
                "r": [np.nan, 4.0, np.nan, np.nan],
            }
        )
        result = StatPie(theta="val", radius="r", groups=("cat",)).compute(df)
        assert result["y"].tolist() == pytest.approx([4.0, 1.0])

    def test_sort_orders_by_weight_descending(self):
        df = pd.DataFrame({"cat": ["a", "b"], "val": [1.0, 3.0]})
        result = StatPie(
            theta="val", groups=("cat",), sort=True
        ).compute(df)
        assert result["cat"].tolist() == ["b", "a"]
        assert result["x"].iloc[0] == pytest.approx(
            2 * np.pi * 3 / 4 / 2
        )

    def test_negative_theta_raises(self):
        df = pd.DataFrame({"theta": [1.0, -1.0]})
        with pytest.raises(ValueError, match="non-negative"):
            StatPie(theta="theta").compute(df)

    def test_non_finite_theta_raises(self):
        df = pd.DataFrame({"theta": [1.0, np.inf]})
        with pytest.raises(ValueError, match="finite"):
            StatPie(theta="theta").compute(df)

    def test_non_positive_total_raises(self):
        df = pd.DataFrame({"theta": [0.0, 0.0]})
        with pytest.raises(ValueError, match="positive theta total"):
            StatPie(theta="theta").compute(df)

    def test_missing_keys_are_dropped(self):
        df = pd.DataFrame(
            {
                "cat": ["a", np.nan, "b"],
                "val": [1.0, 2.0, 3.0],
            }
        )
        result = StatPie(theta="val", groups=("cat",)).compute(df)
        assert result["cat"].tolist() == ["a", "b"]

    def test_label_modes(self):
        df = pd.DataFrame({"cat": ["a", "b", "b"], "val": [1.0, 1.0, 1.0]})
        result = StatPie(
            theta="val",
            groups=("cat",),
            show_percent=True,
            show_count=True,
        ).compute(df)
        assert result["label"].tolist() == ["a\nn=1\n33.3%", "b\nn=2\n66.7%"]

    def test_reserved_grouping_column_raises(self):
        df = pd.DataFrame({"theta": [1.0, 2.0], "x": ["a", "b"]})
        with pytest.raises(ValueError, match="collide"):
            StatPie(theta="theta", groups=("x",)).compute(df)

    def test_missing_theta_column_raises(self):
        df = pd.DataFrame({"a": [1.0]})
        with pytest.raises(ValueError, match="theta column 'theta' is missing"):
            StatPie(theta="theta").compute(df)

    def test_missing_radius_column_raises(self):
        df = pd.DataFrame({"theta": [1.0]})
        with pytest.raises(ValueError, match="radius column 'r' is missing"):
            StatPie(theta="theta", radius="r").compute(df)


class TestStatPieLabels:
    def test_show_percent(self):
        df = pd.DataFrame({"cat": ["a", "b"], "val": [1, 3]})
        s = StatPieLabels(column="val", group="cat", show_percent=True, show_count=False)
        result = s.compute(df)
        assert "x" in result.columns
        assert "y" in result.columns
        assert "label_text" in result.columns
        assert "25.0%" in result["label_text"].iloc[0] or "75.0%" in result["label_text"].iloc[0]

    def test_show_count_and_percent(self):
        df = pd.DataFrame({"cat": ["a", "b"], "val": [1, 3]})
        s = StatPieLabels(column="val", group="cat", show_percent=True, show_count=True)
        result = s.compute(df)
        assert "(" in result["label_text"].iloc[0]

    def test_missing_column_returns_data(self):
        df = pd.DataFrame({"x": [1, 2]})
        s = StatPieLabels(column="val", group="cat")
        result = s.compute(df)
        assert result is df


class TestStatRadar:
    def test_radar_basic(self):
        df = pd.DataFrame({"x": ["A", "B", "C"], "y": [1, 2, 3]})
        s = StatRadar()
        result = s.compute(df)
        assert "x" in result.columns
        assert "y" in result.columns
        assert len(result) == 3

    def test_preserves_raw_values(self):
        df = pd.DataFrame({"x": ["A", "B"], "y": [10, 20]})
        s = StatRadar()
        result = s.compute(df)
        assert list(result["y"]) == [10, 20]

    def test_missing_column_returns_data(self):
        df = pd.DataFrame({"a": [1, 2]})
        s = StatRadar()
        result = s.compute(df)
        assert result is df


class TestStatTriaxisFractions:
    def _frame(self):
        # Row 0: (a+b)=2, c=2, d=0 -> (.5, .5, 0)
        # Row 1: all zero -> zero-total policy
        # Row 2: (a+b)=2, c=0, d=4 -> (1/3, 0, 2/3)
        return pd.DataFrame({
            "a": [1.0, 0.0, 2.0],
            "b": [1.0, 0.0, 0.0],
            "c": [2.0, 0.0, 0.0],
            "d": [0.0, 0.0, 4.0],
        })

    def _stat(self, **kwargs):
        return StatTriaxisFractions(columns=(("a", "b"), "c", "d"), **kwargs)

    def test_default_names(self):
        stat = self._stat()
        assert stat.name == "triaxis_fractions"
        assert stat.output_columns == ("x", "y", "z")
        assert stat.column_groups == (("a", "b"), ("c",), ("d",))

    def test_fraction_sums_to_one_per_non_degenerate_row(self):
        out = self._stat().compute(self._frame())
        assert out.loc[0].sum() == pytest.approx(1.0)
        assert out.loc[2].sum() == pytest.approx(1.0)
        assert out.loc[0, "x"] == pytest.approx(0.5)
        assert out.loc[0, "y"] == pytest.approx(0.5)
        assert out.loc[0, "z"] == pytest.approx(0.0)
        assert out.loc[2, "x"] == pytest.approx(1.0 / 3.0)
        assert out.loc[2, "z"] == pytest.approx(2.0 / 3.0)

    def test_percent_scale_sums_to_hundred(self):
        out = self._stat(scale="percent").compute(self._frame())
        assert out.loc[0].sum() == pytest.approx(100.0)
        assert out.loc[2].sum() == pytest.approx(100.0)
        assert out.loc[0, "x"] == pytest.approx(50.0)
        assert out.loc[2, "x"] == pytest.approx(100.0 / 3.0)

    def test_grouped_columns_are_summed(self):
        out = self._stat().compute(self._frame())
        # Slot 0 is a+b in row 0 (2 of total 4).
        assert out.loc[0, "x"] == pytest.approx(0.5)

    def test_only_output_columns_are_emitted(self):
        out = self._stat().compute(self._frame())
        assert list(out.columns) == ["x", "y", "z"]
        custom = StatTriaxisFractions(
            columns=("a", "b", "c"), output=("u", "v", "w")
        ).compute(self._frame())
        assert list(custom.columns) == ["u", "v", "w"]

    def test_index_preserved(self):
        frame = self._frame()
        frame.index = pd.Index([7, 8, 9])
        out = self._stat().compute(frame)
        assert list(out.index) == [7, 8, 9]

    def test_zero_total_zero_policy(self):
        out = self._stat(zero_total="zero").compute(self._frame())
        assert out.loc[1].tolist() == [0.0, 0.0, 0.0]

    def test_zero_total_nan_policy(self):
        out = self._stat(zero_total="nan").compute(self._frame())
        assert out.loc[1].isna().all()
        # Non-degenerate rows are unaffected by the policy.
        assert out.loc[0].sum() == pytest.approx(1.0)

    def test_missing_columns_raise(self):
        frame = self._frame().drop(columns=["c"])
        with pytest.raises(ValueError, match=r"missing columns.*\['c'\]"):
            self._stat().compute(frame)

    def test_wrong_slot_count_raises(self):
        with pytest.raises(ValueError, match="exactly three"):
            StatTriaxisFractions(columns=("a", "b"))

    def test_bad_slot_value_raises(self):
        with pytest.raises(ValueError, match="slots must be"):
            StatTriaxisFractions(columns=("a", "b", 42))

    def test_non_sequence_columns_raises(self):
        with pytest.raises(TypeError, match="sequence of three"):
            StatTriaxisFractions(columns="a")

    def test_wrong_output_count_raises(self):
        with pytest.raises(ValueError, match="exactly three names"):
            StatTriaxisFractions(columns=("a", "b", "c"), output=("x", "y"))

    def test_non_string_output_raises(self):
        with pytest.raises(ValueError, match="non-empty strings"):
            StatTriaxisFractions(columns=("a", "b", "c"), output=("x", "y", 3))

    def test_duplicate_output_raises(self):
        with pytest.raises(ValueError, match="distinct"):
            StatTriaxisFractions(columns=("a", "b", "c"), output=("x", "x", "z"))

    def test_invalid_scale_raises(self):
        with pytest.raises(ValueError, match="scale must be"):
            StatTriaxisFractions(columns=("a", "b", "c"), scale="ratio")

    def test_invalid_zero_total_raises(self):
        with pytest.raises(ValueError, match="zero_total must be"):
            StatTriaxisFractions(columns=("a", "b", "c"), zero_total="drop")

    def test_params_are_json_safe_lists(self):
        params = self._stat().params
        assert params["columns"] == [["a", "b"], ["c"], ["d"]]
        assert params["output"] == ["x", "y", "z"]
        assert params["scale"] == "fraction"
        assert params["zero_total"] == "zero"

    def test_compute_is_pure(self):
        stat = self._stat()
        frame = self._frame()
        snapshot = frame.copy(deep=True)
        first = stat.compute(frame)
        second = stat.compute(frame)
        pd.testing.assert_frame_equal(first, second)
        pd.testing.assert_frame_equal(frame, snapshot)


class TestStatStiffVertices:
    def _frame(self):
        return pd.DataFrame({
            "ca": [10.0],
            "mg": [5.0],
            "na_k": [8.0],
            "cl": [12.0],
            "hco3": [15.0],
            "so4": [3.0],
        })

    def test_name_and_default_params_are_json_safe(self):
        stat = StatStiffVertices()
        assert stat.name == "stiff_vertices"
        assert stat.ions == ("ca", "mg", "na_k", "cl", "hco3", "so4")
        assert stat.ylim == (-0.55, 2.5)
        assert stat.params["ions"] == ["ca", "mg", "na_k", "cl", "hco3", "so4"]
        assert stat.params["ylim"] == [-0.55, 2.5]
        json.dumps(stat.params, allow_nan=False)

    def test_polygon_and_divider_coordinates_match_previous_builder(self):
        out = StatStiffVertices().compute(self._frame())
        assert list(out.columns) == ["x", "y", "divider_x", "divider_y"]
        assert len(out) == 7
        assert out["x"].tolist() == [-8, -10, -5, 12, 15, 3, -8]
        assert out["y"].tolist() == [2, 1, 0, 0, 1, 2, 2]
        assert out["divider_x"].dropna().tolist() == [0.0, 0.0]
        assert out["divider_y"].dropna().tolist() == [-0.55, 2.5]

    def test_custom_ion_names_and_ylim(self):
        frame = self._frame().rename(columns={
            "ca": "A", "mg": "B", "na_k": "C",
            "cl": "D", "hco3": "E", "so4": "F",
        })
        stat = StatStiffVertices(
            ions=("A", "B", "C", "D", "E", "F"), ylim=(-1.0, 3.0)
        )
        out = stat.compute(frame)
        assert out["x"].tolist() == [-8, -10, -5, 12, 15, 3, -8]
        assert out["divider_y"].dropna().tolist() == [-1.0, 3.0]

    def test_index_follows_source_row(self):
        frame = self._frame()
        frame.index = pd.Index([4])
        out = StatStiffVertices().compute(frame)
        assert list(out.index) == list(range(4, 11))

    def test_multiple_rows_expand_seven_vertices_each(self):
        frame = pd.concat([self._frame(), self._frame()], ignore_index=True)
        out = StatStiffVertices().compute(frame)
        assert len(out) == 14
        assert out["x"].tolist() == [-8, -10, -5, 12, 15, 3, -8] * 2

    def test_empty_frame_has_derived_columns(self):
        out = StatStiffVertices().compute(self._frame().iloc[0:0])
        assert out.empty
        assert list(out.columns) == ["x", "y", "divider_x", "divider_y"]

    def test_missing_columns_raise(self):
        frame = self._frame().drop(columns=["ca"])
        with pytest.raises(ValueError, match=r"missing columns.*\['ca'\]"):
            StatStiffVertices().compute(frame)

    @pytest.mark.parametrize(
        "kwargs, match",
        [
            ({"ions": ("a", "b")}, "exactly six"),
            ({"ions": ("a", "b", "c", "d", "e", "")}, "non-empty"),
            ({"ylim": (2.5, -0.55)}, "increasing pair"),
            ({"ylim": (1.0, 1.0)}, "increasing pair"),
        ],
    )
    def test_invalid_configuration_raises(self, kwargs, match):
        with pytest.raises(ValueError, match=match):
            StatStiffVertices(**kwargs)

    def test_compute_is_pure(self):
        stat = StatStiffVertices()
        frame = self._frame()
        snapshot = frame.copy(deep=True)
        first = stat.compute(frame)
        second = stat.compute(frame)
        pd.testing.assert_frame_equal(first, second)
        pd.testing.assert_frame_equal(frame, snapshot)
