"""
Stat: Statistical transformations for data before visual encoding.

Stats are pure functions that transform a DataFrame into a new DataFrame,
preserving or deriving columns needed for downstream channel mapping.
They must not depend on rendering or scale logic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Stat:
    name: str
    params: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name:
            raise ValueError("Stat name must be a non-empty string")
        if not isinstance(self.params, dict):
            raise TypeError("params must be a dict")

    def compute(self, data: pd.DataFrame) -> pd.DataFrame:
        raise NotImplementedError("Stats must implement compute()")


@dataclass(frozen=True)
class StatIdentity(Stat):
    def __init__(self) -> None:
        super().__init__(name="identity")

    def compute(self, data: pd.DataFrame) -> pd.DataFrame:
        return data


@dataclass(frozen=True)
class StatFn(Stat):
    func: Callable[[pd.DataFrame], pd.DataFrame] | None = None

    def __init__(
        self,
        func: Callable[[pd.DataFrame], pd.DataFrame] | None = None,
        params: dict[str, Any] | None = None,
    ) -> None:
        object.__setattr__(self, "func", func)
        super().__init__(name="fn", params=params or {})

    def compute(self, data: pd.DataFrame) -> pd.DataFrame:
        if self.func is not None:
            return self.func(data)
        return data


@dataclass(frozen=True)
class StatBin(Stat):
    bins: int | str = 10
    range: tuple[float, float] | None = None
    density: bool = False
    cumulative: bool = False

    def __init__(
        self,
        column: str | None = None,
        bins: int | str = 10,
        range: tuple[float, float] | None = None,
        density: bool = False,
        cumulative: bool = False,
    ) -> None:
        object.__setattr__(self, "bins", bins)
        object.__setattr__(self, "range", range)
        object.__setattr__(self, "density", density)
        object.__setattr__(self, "cumulative", cumulative)
        super().__init__(
            name="bin",
            params={"column": column, "bins": bins, "range": range, "density": density, "cumulative": cumulative},
        )

    def compute(self, data: pd.DataFrame) -> pd.DataFrame:
        column = self.params.get("column")
        if column is None or column not in data.columns:
            return data

        vals = data[column].dropna()
        bins = self.params.get("bins", 10)
        range_param = self.params.get("range")
        density = self.params.get("density", False)
        cumulative = self.params.get("cumulative", False)

        counts, bin_edges = np.histogram(vals, bins=bins, range=range_param, density=density)

        if cumulative:
            counts = np.cumsum(counts)

        bin_centers = (bin_edges[:-1] + bin_edges[1:]) / 2
        widths = bin_edges[1:] - bin_edges[:-1]

        return pd.DataFrame({
            "x": bin_centers,
            "y": counts,
            "width": widths,
        })


@dataclass(frozen=True)
class StatCount(Stat):
    def __init__(self) -> None:
        super().__init__(name="count")

    def compute(self, data: pd.DataFrame) -> pd.DataFrame:
        return data


@dataclass(frozen=True)
class StatSmooth(Stat):
    method: str = "loess"
    span: float = 0.75
    degree: int = 2

    def __init__(
        self, method: str = "loess", span: float = 0.75, degree: int = 2
    ) -> None:
        super().__init__(
            name="smooth",
            params={"method": method, "span": span, "degree": degree},
        )

    def compute(self, data: pd.DataFrame) -> pd.DataFrame:
        return data


@dataclass(frozen=True)
class StatSum(Stat):
    column: str | None = None
    group: str | None = None
    sort: bool = True
    show_percent: bool = False
    show_count: bool = False
    show_name: bool = True

    def __init__(
        self,
        column: str | None = None,
        group: str | None = None,
        sort: bool = True,
        show_percent: bool = False,
        show_count: bool = False,
        show_name: bool = True,
    ) -> None:
        object.__setattr__(self, "column", column)
        object.__setattr__(self, "group", group)
        object.__setattr__(self, "sort", sort)
        object.__setattr__(self, "show_percent", show_percent)
        object.__setattr__(self, "show_count", show_count)
        object.__setattr__(self, "show_name", show_name)
        super().__init__(
            name="sum",
            params={"column": column, "group": group, "sort": sort,
                    "show_percent": show_percent, "show_count": show_count,
                    "show_name": show_name},
        )

    def compute(self, data: pd.DataFrame) -> pd.DataFrame:
        column = self.params.get("column")
        group = self.params.get("group")
        if column is None or column not in data.columns:
            return data
        if group is None or group not in data.columns:
            return data

        result = data.groupby(group, observed=True)[column].sum().reset_index()
        result.columns = ["label", "y"]
        total = result["y"].sum()
        result["width"] = result["y"] / total * 2 * np.pi
        if self.params.get("sort", True):
            result = result.sort_values("y", ascending=False).reset_index(drop=True)

        show_pct = self.params.get("show_percent", False)
        show_cnt = self.params.get("show_count", False)
        show_nm = self.params.get("show_name", True)
        if show_pct or show_cnt or not show_nm:
            parts: list[str] = []
            for _, row in result.iterrows():
                pct = row["y"] / total * 100
                cnt = int(row["y"])
                name = row["label"]
                sub: list[str] = []
                if show_nm:
                    sub.append(str(name))
                if show_cnt:
                    sub.append(f"n={cnt}")
                if show_pct:
                    sub.append(f"{pct:.1f}%")
                parts.append("\n".join(sub) if sub else str(name))
            result["label"] = parts

        starts = result["y"].cumsum().shift(1).fillna(0) / total * 2 * np.pi
        result["x"] = starts + result["width"] / 2
        return result[["x", "y", "width", "label"]]


@dataclass(frozen=True)
class StatPie(Stat):
    """Derive genuine-radius polar slices from a theta column.

    Each slice is one unique combination of the categorical ``theta`` column
    (when present) and the ``groups`` columns, in first-occurrence order. A
    slice's angular width is ``2π · S_i / Σ S`` where ``S_i`` is the summed
    theta (numeric) or the non-null row count (categorical); ``x`` is the
    derived width midpoint and ``y`` is the radius sampled for the slice.

    Radius aggregation uses the theta-weighted mean of the non-null radius
    values, falling back to the plain mean for categorical theta or a zero
    theta total, and to ``1.0`` when a slice has no radius data. ``show_name``
    / ``show_count`` / ``show_percent`` compose the slice label.
    """

    theta: str | None = None
    radius: str | None = None
    groups: tuple[str, ...] = ()
    sort: bool = False
    show_percent: bool = False
    show_count: bool = False
    show_name: bool = True

    def __init__(
        self,
        theta: str | None = None,
        radius: str | None = None,
        groups: tuple[str, ...] | list[str] = (),
        sort: bool = False,
        show_percent: bool = False,
        show_count: bool = False,
        show_name: bool = True,
    ) -> None:
        group_tuple = tuple(groups) if groups else ()
        object.__setattr__(self, "theta", theta)
        object.__setattr__(self, "radius", radius)
        object.__setattr__(self, "groups", group_tuple)
        object.__setattr__(self, "sort", sort)
        object.__setattr__(self, "show_percent", show_percent)
        object.__setattr__(self, "show_count", show_count)
        object.__setattr__(self, "show_name", show_name)
        super().__init__(
            name="pie",
            params={
                "theta": theta,
                "radius": radius,
                "groups": list(group_tuple),
                "sort": sort,
                "show_percent": show_percent,
                "show_count": show_count,
                "show_name": show_name,
            },
        )

    def compute(self, data: pd.DataFrame) -> pd.DataFrame:
        theta_col = self.params.get("theta")
        if theta_col is None or theta_col not in data.columns:
            raise ValueError(
                f"StatPie theta column {theta_col!r} is missing from the data"
            )
        radius_col = self.params.get("radius")
        if radius_col is not None and radius_col not in data.columns:
            raise ValueError(
                f"StatPie radius column {radius_col!r} is missing from the data"
            )
        groups = tuple(self.params.get("groups") or ())

        theta_series = data[theta_col]
        numeric_theta = pd.api.types.is_numeric_dtype(theta_series)
        if numeric_theta:
            theta_vals = theta_series.astype(float)
            non_null = theta_vals.dropna()
            if not np.isfinite(non_null.to_numpy(dtype=float)).all():
                raise ValueError("StatPie theta values must be finite")
            if (non_null < 0).any():
                raise ValueError("StatPie theta values must be non-negative")
            row_weight = theta_vals
        else:
            row_weight = theta_series.notna().astype(float)
        row_count = theta_series.notna().astype(float)

        key_cols: list[str] = []
        if not numeric_theta:
            key_cols.append(theta_col)
        for group in groups:
            if group not in key_cols:
                key_cols.append(group)

        reserved = {"x", "y", "width", "label"}
        collisions = [column for column in key_cols if column in reserved]
        if collisions:
            raise ValueError(
                f"StatPie grouping column(s) {collisions} collide with the "
                "stat's x/y/width/label outputs; rename the source column"
            )

        if radius_col is not None:
            radius_vals = pd.to_numeric(data[radius_col], errors="coerce")
        else:
            radius_vals = pd.Series(np.nan, index=data.index)

        work = pd.DataFrame(
            {
                "__weight": row_weight,
                "__count": row_count,
                "__radius": radius_vals,
            },
            index=data.index,
        )
        for column in key_cols:
            work[column] = data[column]

        if key_cols:
            work = work.dropna(subset=key_cols)
            keys = work[key_cols].drop_duplicates()
        else:
            keys = pd.DataFrame([{}], index=[0])

        records: list[dict[str, Any]] = []
        for _, key_row in keys.iterrows():
            if key_cols:
                mask = np.ones(len(work), dtype=bool)
                for column in key_cols:
                    mask &= (work[column].to_numpy() == key_row[column])
                sub = work[mask]
                key_values = tuple(key_row[column] for column in key_cols)
            else:
                sub = work
                key_values = ()

            weight = float(sub["__weight"].sum())
            count = float(sub["__count"].sum())

            radius_mask = sub["__radius"].notna()
            if radius_mask.any():
                radius_values = sub.loc[radius_mask, "__radius"]
                weights = sub.loc[radius_mask, "__weight"]
                denominator = float(weights.sum())
                if denominator > 0:
                    radius = float(
                        (weights * radius_values).sum() / denominator
                    )
                else:
                    radius = float(radius_values.mean())
            else:
                radius = 1.0

            records.append(
                {
                    "key": key_values,
                    "name": " / ".join(str(value) for value in key_values),
                    "weight": weight,
                    "count": count,
                    "radius": radius,
                }
            )

        total = sum(record["weight"] for record in records)
        if not total > 0:
            raise ValueError(
                "StatPie requires a positive theta total (sum or count)"
            )

        for record in records:
            record["width"] = 2 * np.pi * record["weight"] / total
        if self.params.get("sort", False):
            records.sort(key=lambda record: record["weight"], reverse=True)

        show_pct = self.params.get("show_percent", False)
        show_cnt = self.params.get("show_count", False)
        show_nm = self.params.get("show_name", True)

        start = 0.0
        xs: list[float] = []
        ys: list[float] = []
        widths: list[float] = []
        labels: list[str] = []
        for record in records:
            width = record["width"]
            xs.append(start + width / 2)
            ys.append(record["radius"])
            widths.append(width)
            start += width

            parts: list[str] = []
            if show_nm and record["name"]:
                parts.append(record["name"])
            if show_cnt:
                parts.append(f"n={int(record['count'])}")
            if show_pct:
                pct = record["weight"] / total * 100
                parts.append(f"{pct:.1f}%")
            labels.append("\n".join(parts))

        result = pd.DataFrame(
            {"x": xs, "y": ys, "width": widths, "label": labels}
        )
        for index, column in enumerate(key_cols):
            result[column] = [record["key"][index] for record in records]
        return result


@dataclass(frozen=True)
class StatPieLabels(Stat):
    column: str | None = None
    group: str | None = None
    show_percent: bool = True
    show_count: bool = False
    label_distance: float = 1.3
    sort: bool = True

    def __init__(
        self,
        column: str | None = None,
        group: str | None = None,
        show_percent: bool = True,
        show_count: bool = False,
        label_distance: float = 1.3,
        sort: bool = True,
    ) -> None:
        object.__setattr__(self, "column", column)
        object.__setattr__(self, "group", group)
        object.__setattr__(self, "show_percent", show_percent)
        object.__setattr__(self, "show_count", show_count)
        object.__setattr__(self, "label_distance", label_distance)
        object.__setattr__(self, "sort", sort)
        super().__init__(
            name="pie_labels",
            params={
                "column": column,
                "group": group,
                "show_percent": show_percent,
                "show_count": show_count,
                "label_distance": label_distance,
                "sort": sort,
            },
        )

    def compute(self, data: pd.DataFrame) -> pd.DataFrame:
        column = self.params.get("column")
        group = self.params.get("group")
        if column is None or column not in data.columns:
            return data
        if group is None or group not in data.columns:
            return data

        total = data[column].sum()
        result = data.groupby(group, observed=True)[column].sum().reset_index()
        result.columns = ["label", "count"]
        if self.params.get("sort", True):
            result = result.sort_values("count", ascending=False).reset_index(drop=True)

        result["prop"] = result["count"] / total
        result["angle"] = result["prop"].cumsum() * 2 * np.pi - result["prop"] * np.pi
        result["x"] = result["angle"]
        result["y"] = self.params.get("label_distance", 1.3)

        parts: list[str] = []
        for _, row in result.iterrows():
            label = row["label"]
            pct = row["prop"] * 100
            cnt = int(row["count"])
            if self.params.get("show_count") and self.params.get("show_percent"):
                parts.append(f"{cnt} ({pct:.1f}%)")
            elif self.params.get("show_percent"):
                parts.append(f"{pct:.1f}%")
            elif self.params.get("show_count"):
                parts.append(str(cnt))
            else:
                parts.append(str(label))
        result["label_text"] = parts
        return result[["x", "y", "label_text"]]


@dataclass(frozen=True)
class StatRadar(Stat):
    shared_axes: bool = True

    def __init__(self, shared_axes: bool = True, x_col: str = "x", y_col: str = "y", color_col: str | None = None) -> None:
        object.__setattr__(self, "shared_axes", shared_axes)
        super().__init__(
            name="radar",
            params={"shared_axes": shared_axes, "x_col": x_col, "y_col": y_col, "color_col": color_col},
        )

    def compute(self, data: pd.DataFrame) -> pd.DataFrame:
        x_col = self.params.get("x_col", "x")
        y_col = self.params.get("y_col", "y")
        color_col = self.params.get("color_col")
        required = {x_col, y_col}
        if not required.issubset(data.columns):
            return data

        result = data.copy()
        result["x_label"] = result[x_col]
        result["x"] = result[x_col]
        result["y"] = result[y_col]

        if color_col is not None and color_col in result.columns:
            result = result.sort_values(color_col)
        return result


# ---------------------------------------------------------------------------
# Ion-fraction stat (Phase 14.5) — chemistry-to-geometry for Piper diagrams
# ---------------------------------------------------------------------------

_ION_SLOT_DEFAULTS = {
    "cations": (("Ca",), ("Mg",), ("Na", "K")),
    "anions": (("HCO3", "CO3"), ("SO4",), ("Cl",)),
}


def _normalize_ion_slots(value, label: str) -> tuple[tuple[str, ...], ...]:
    """Normalize 3 slots of ``str | Sequence[str]`` into tuples of name-tuples."""
    if isinstance(value, str) or not isinstance(value, (tuple, list)):
        raise TypeError(f"{label} must be a sequence of three slots")
    if len(value) != 3:
        raise ValueError(f"{label} must contain exactly three slots, got {value!r}")
    slots = []
    for slot in value:
        if isinstance(slot, str):
            names = (slot,)
        elif isinstance(slot, (tuple, list)) and slot and all(
            isinstance(n, str) and n.strip() for n in slot
        ):
            names = tuple(slot)
        else:
            raise ValueError(
                f"{label} slots must be a column name or a sequence of "
                f"column names to sum, got {slot!r}"
            )
        slots.append(names)
    return tuple(slots)


@dataclass(frozen=True)
class StatIonFractions(Stat):
    """
    Concentration addition + percent normalization for Piper-style diagrams.

    Consumes meq/L ion columns and emits fixed-slot fraction columns plus
    derived diamond coordinates. Unit conversion (mg/L → meq/L) is out of
    scope: inputs must arrive pre-converted.

    Slot semantics (matching the legacy piper template math): each side has
    three fraction slots ``f0/f1/f2`` where **f0 = bottom-left**,
    **f1 = apex**, **f2 = bottom-right** of the ternary triangle.

    Each slot is a single column name or a sequence of column names whose
    values are summed per row (concentration addition, e.g. Na+K or
    HCO3+CO3 grouping).

    Missing values behave as zeros (pandas skipna sums). Rows whose total
    is zero produce all-zero fractions — mirroring the legacy template's
    ``fillna(0)``/``nan_to_num`` behavior, so degenerate samples land at a
    deterministic position instead of propagating NaN.
    """

    def __init__(
        self,
        cations=_ION_SLOT_DEFAULTS["cations"],
        anions=_ION_SLOT_DEFAULTS["anions"],
    ) -> None:
        cats = _normalize_ion_slots(cations, "cations")
        anions_norm = _normalize_ion_slots(anions, "anions")
        super().__init__(
            name="ion_fractions",
            params={
                # JSON-safe: lists of lists; each inner list sums into one slot
                "cations": [list(g) for g in cats],
                "anions": [list(g) for g in anions_norm],
            },
        )

    @property
    def cation_groups(self) -> tuple[tuple[str, ...], ...]:
        return tuple(tuple(g) for g in self.params["cations"])

    @property
    def anion_groups(self) -> tuple[tuple[str, ...], ...]:
        return tuple(tuple(g) for g in self.params["anions"])

    def compute(self, data: pd.DataFrame) -> pd.DataFrame:
        cat_groups = self.cation_groups
        an_groups = self.anion_groups

        required = [c for g in (*cat_groups, *an_groups) for c in g]
        missing = [c for c in dict.fromkeys(required) if c not in data.columns]
        if missing:
            raise ValueError(f"StatIonFractions requires missing columns: {missing}")

        def _slots(groups):
            sums = [data[list(g)].sum(axis=1) for g in groups]
            total = sums[0].add(sums[1]).add(sums[2])
            fracs = []
            for s in sums:
                with np.errstate(invalid="ignore", divide="ignore"):
                    f = s / total.replace(0.0, np.nan)
                fracs.append(f.fillna(0.0))
            return fracs

        cat_f = _slots(cat_groups)  # (f0=left, f1=apex, f2=right)
        an_f = _slots(an_groups)

        # Percentage data for diamond axes: [0,100]²
        # Cation %: (Ca+Mg) / (Ca+Mg+Na+K) * 100
        cat_total = cat_f[0] + cat_f[1] + cat_f[2]
        dia_cation_pct = (cat_f[0] + cat_f[1]) / cat_total.replace(0.0, np.nan) * 100
        dia_cation_pct = dia_cation_pct.fillna(0.0)
        # Anion %: (SO4+Cl) / (HCO3+SO4+Cl) * 100
        an_total = an_f[0] + an_f[1] + an_f[2]
        dia_anion_pct = (an_f[1] + an_f[2]) / an_total.replace(0.0, np.nan) * 100
        dia_anion_pct = dia_anion_pct.fillna(0.0)

        out = pd.DataFrame(index=data.index)
        out["cation_f0"] = cat_f[0].to_numpy()
        out["cation_f1"] = cat_f[1].to_numpy()
        out["cation_f2"] = cat_f[2].to_numpy()
        out["anion_f0"] = an_f[0].to_numpy()
        out["anion_f1"] = an_f[1].to_numpy()
        out["anion_f2"] = an_f[2].to_numpy()
        out["dia_anion_pct"] = dia_anion_pct.to_numpy()
        out["dia_cation_pct"] = dia_cation_pct.to_numpy()
        return out


# ---------------------------------------------------------------------------
# Generic triaxis fraction stat (Phase 23 WP1)
# ---------------------------------------------------------------------------

_TRIAXIS_SCALES = ("fraction", "percent")
_TRIAXIS_ZERO_TOTAL = ("zero", "nan")


def _normalize_triaxis_columns(value, label: str) -> tuple[tuple[str, ...], ...]:
    """Normalize exactly three slots of ``str | Sequence[str]`` into name-tuples."""
    if isinstance(value, str) or not isinstance(value, (tuple, list)):
        raise TypeError(f"{label} must be a sequence of three slots")
    if len(value) != 3:
        raise ValueError(f"{label} must contain exactly three slots, got {value!r}")
    slots = []
    for slot in value:
        if isinstance(slot, str):
            names = (slot,)
        elif isinstance(slot, (tuple, list)) and slot and all(
            isinstance(n, str) and n.strip() for n in slot
        ):
            names = tuple(slot)
        else:
            raise ValueError(
                f"{label} slots must be a column name or a sequence of "
                f"column names to sum, got {slot!r}"
            )
        slots.append(names)
    return tuple(slots)


def _normalize_triaxis_output(value) -> tuple[str, ...]:
    """Normalize the three output column names to a tuple of unique strings."""
    if isinstance(value, str) or not isinstance(value, (tuple, list)):
        raise TypeError("output must be a sequence of three column names")
    if len(value) != 3:
        raise ValueError(f"output must contain exactly three names, got {value!r}")
    names = []
    for name in value:
        if not isinstance(name, str) or not name.strip():
            raise ValueError(
                f"output entries must be non-empty strings, got {name!r}"
            )
        names.append(name)
    if len(set(names)) != 3:
        raise ValueError(f"output names must be distinct, got {value!r}")
    return tuple(names)


@dataclass(frozen=True)
class StatTriaxisFractions(Stat):
    """
    Generic three-slot fraction/percent normalization for triaxis figures.

    Each of the three ``columns`` slots is a single column name or a sequence of
    column names whose values are summed per row (grouped concentration
    addition). The three slot sums are normalized by their row total into the
    three canonical ``output`` columns (``x`` / ``y`` / ``z`` by default), so a
    generic triaxis coord can consume canonical channels without naming domain
    columns itself.

    ``scale="fraction"`` emits values in ``[0, 1]``; ``scale="percent"`` emits
    ``[0, 100]``. ``zero_total`` selects the degenerate-row policy:
    ``"zero"`` emits all zeros (matching :class:`StatIonFractions`), while
    ``"nan"`` propagates NaN for generic use. Missing values behave as zeros
    (pandas skipna sums).
    """

    def __init__(
        self,
        columns,
        output=("x", "y", "z"),
        scale: str = "fraction",
        zero_total: str = "zero",
    ) -> None:
        groups = _normalize_triaxis_columns(columns, "columns")
        output_names = _normalize_triaxis_output(output)
        if scale not in _TRIAXIS_SCALES:
            raise ValueError(
                f"scale must be one of {list(_TRIAXIS_SCALES)}, got {scale!r}"
            )
        if zero_total not in _TRIAXIS_ZERO_TOTAL:
            raise ValueError(
                f"zero_total must be one of {list(_TRIAXIS_ZERO_TOTAL)}, "
                f"got {zero_total!r}"
            )
        super().__init__(
            name="triaxis_fractions",
            params={
                # JSON-safe: lists of lists; each inner list sums into one slot
                "columns": [list(g) for g in groups],
                "output": list(output_names),
                "scale": scale,
                "zero_total": zero_total,
            },
        )

    @property
    def column_groups(self) -> tuple[tuple[str, ...], ...]:
        return tuple(tuple(g) for g in self.params["columns"])

    @property
    def output_columns(self) -> tuple[str, ...]:
        return tuple(self.params["output"])

    def compute(self, data: pd.DataFrame) -> pd.DataFrame:
        groups = self.column_groups
        outputs = self.output_columns

        required = [c for g in groups for c in g]
        missing = [c for c in dict.fromkeys(required) if c not in data.columns]
        if missing:
            raise ValueError(
                f"StatTriaxisFractions requires missing columns: {missing}"
            )

        sums = [data[list(g)].sum(axis=1) for g in groups]
        total = sums[0].add(sums[1]).add(sums[2])
        factor = 100.0 if self.params["scale"] == "percent" else 1.0

        out = pd.DataFrame(index=data.index)
        for column, slot_sum in zip(outputs, sums):
            with np.errstate(invalid="ignore", divide="ignore"):
                values = slot_sum / total.replace(0.0, np.nan) * factor
            if self.params["zero_total"] == "zero":
                values = values.fillna(0.0)
            out[column] = values.to_numpy()
        return out


# ---------------------------------------------------------------------------
# Stiff vertex stat (Phase 23 WP6) — ion concentrations to polygon geometry
# ---------------------------------------------------------------------------

_STIFF_IONS = ("ca", "mg", "na_k", "cl", "hco3", "so4")
_STIFF_YLIM = (-0.55, 2.5)


@dataclass(frozen=True)
class StatStiffVertices(Stat):
    """Derive Stiff polygon and divider vertices from ion concentrations.

    ``ions`` names the six meq/L columns in canonical order
    ``(ca, mg, na_k, cl, hco3, so4)``. Each source row produces seven
    indexed vertex rows: cations on the left at ``y = 2, 1, 0``, anions on
    the right at ``y = 0, 1, 2``, and a repeat of the first vertex to close
    the polygon. ``divider_x`` / ``divider_y`` carry the two divider
    endpoints (the remaining rows are NaN) so callers can derive the frame
    bounds from the stat output itself.
    """

    def __init__(
        self,
        ions: tuple[str, ...] | list[str] = _STIFF_IONS,
        ylim: tuple[float, float] | list[float] = _STIFF_YLIM,
    ) -> None:
        names = tuple(ions)
        if len(names) != 6 or not all(
            isinstance(name, str) and name.strip() for name in names
        ):
            raise ValueError("ions must contain exactly six non-empty column names")
        bounds = tuple(float(value) for value in ylim)
        if len(bounds) != 2 or bounds[1] <= bounds[0]:
            raise ValueError("ylim must be an increasing pair of bounds")
        super().__init__(
            name="stiff_vertices",
            params={"ions": list(names), "ylim": list(bounds)},
        )

    @property
    def ions(self) -> tuple[str, ...]:
        return tuple(self.params["ions"])

    @property
    def ylim(self) -> tuple[float, float]:
        return tuple(self.params["ylim"])

    def compute(self, data: pd.DataFrame) -> pd.DataFrame:
        ions = self.ions
        missing = [column for column in ions if column not in data.columns]
        if missing:
            raise ValueError(
                f"StatStiffVertices requires missing columns: {missing}"
            )

        ylo, yhi = self.ylim
        frames: list[pd.DataFrame] = []
        for position, (index, row) in enumerate(data.iterrows()):
            ca, mg, na_k, cl, hco3, so4 = (
                value.item() if hasattr(value, "item") else value
                for value in (row[column] for column in ions)
            )
            left_vals = [-na_k, -ca, -mg]
            right_vals = [cl, hco3, so4]
            base = index if isinstance(index, (int, np.integer)) else position
            frames.append(
                pd.DataFrame(
                    {
                        "x": left_vals + right_vals + [left_vals[0]],
                        "y": [2, 1, 0, 0, 1, 2, 2],
                        "divider_x": [0.0, 0.0] + [np.nan] * 5,
                        "divider_y": [ylo, yhi] + [np.nan] * 5,
                    },
                    index=[base + offset for offset in range(7)],
                )
            )
        if not frames:
            return pd.DataFrame(columns=["x", "y", "divider_x", "divider_y"])
        return pd.concat(frames)
