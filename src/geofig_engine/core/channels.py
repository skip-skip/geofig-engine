"""Shared resolvers for column-bound visual channels (renderer-free).

A ``marker`` / ``style`` / ``alpha`` / ``width`` / ``size`` channel may be bound
to a data column. The plot path and the legend path must agree on the resulting
glyphs and numeric values, so the normalization rules live here instead of
being duplicated per consumer. Only ``pandas`` / ``numpy`` are used; this
module never imports a renderer.
"""

from __future__ import annotations

from typing import Any, Callable, Sequence

import numpy as np
import pandas as pd


#: Marker glyphs used for categorical marker columns (first-occurrence order).
MARKER_STYLES: list[str] = [
    "o", "s", "D", "^", "v", "<", ">", "P", "*", "X",
    "p", "h", "H", "d", "8",
]

#: Linestyles used for categorical style columns (first-occurrence order).
LINESTYLES: tuple[str, ...] = ("-", "--", "-.", ":")

#: Marker-area ramp (points²) for categorical ``size`` columns.
SIZE_RAMP: tuple[float, float] = (20.0, 200.0)

#: Alpha ramp for categorical ``alpha`` columns. The lower bound stays above
#: zero so the first category is never rendered fully transparent.
_ALPHA_RAMP: tuple[float, float] = (0.1, 1.0)

#: Linestyle spellings accepted as already-resolved values.
_VALID_LINESTYLES = frozenset(LINESTYLES) | {"none", " ", ""}

_ARRAY_TYPES = (pd.Series, pd.Index, np.ndarray, list, tuple)


def resolve_color_values(
    color_data: Any,
    palette: Sequence[str],
    *,
    is_color_like: Callable[[Any], bool],
    extended_sampler: Callable[[int], list[str]] | None = None,
) -> Any:
    """Normalize colour input into backend-compatible colour values.

    Rules (identical to the historical matplotlib renderer helper, which now
    delegates here so both backends agree):

    - ``None`` -> ``None``; a scalar valid colour -> that colour;
    - an array whose values are all valid colours passes through unchanged;
    - otherwise unique values map to ``palette`` in first-occurrence order;
    - when the category count exceeds the palette, ``extended_sampler`` is
      called with the number of colours still needed and its result is
      appended. Without a sampler the palette simply cycles.

    ``is_color_like`` and ``extended_sampler`` are backend hooks: matplotlib
    supplies :func:`matplotlib.colors.is_color_like` and a ``gist_rainbow``
    sampler, Bokeh a hex/CSS-name predicate and an HSV sampler.
    """
    if color_data is None:
        return None
    # Scalar colour (the historical path only recognised ``str`` here).
    if isinstance(color_data, str) and is_color_like(color_data):
        return color_data

    color_series = pd.Series(color_data)
    unique_values = list(color_series.dropna().unique())
    # Already valid colours pass through unchanged.
    if all(is_color_like(value) for value in unique_values):
        return color_series

    base_palette = [str(color) for color in palette]
    n_unique = len(unique_values)
    if n_unique <= len(base_palette):
        mapping = {
            value: base_palette[index]
            for index, value in enumerate(unique_values)
        }
        return color_series.map(mapping)

    colors = list(base_palette)
    remaining = n_unique - len(base_palette)
    if extended_sampler is not None:
        colors.extend(extended_sampler(remaining))
    else:
        colors.extend(
            base_palette[index % len(base_palette)]
            for index in range(remaining)
        )
    mapping = {
        value: colors[index]
        for index, value in enumerate(unique_values)
    }
    return color_series.map(mapping)


def resolve_marker_values(values: Any) -> Any:
    """Normalize marker input into marker glyphs.

    Rules (identical to the historical renderer helper):

    - ``None`` -> ``None``; a ``str`` -> that string (constant glyph);
    - a single unique valid glyph passes through unchanged;
    - otherwise unique values map to ``MARKER_STYLES`` in first-occurrence
      order (cycling when there are more values than glyphs).
    """
    if values is None:
        return None
    if isinstance(values, str):
        return values
    series = pd.Series(values)
    unique = list(series.dropna().unique())
    if not unique:
        return series
    if (
        len(unique) == 1
        and isinstance(unique[0], str)
        and unique[0] in MARKER_STYLES
    ):
        return series
    mapping = {
        value: MARKER_STYLES[index % len(MARKER_STYLES)]
        for index, value in enumerate(unique)
    }
    return series.map(mapping)


def resolve_style_values(values: Any) -> Any:
    """Normalize linestyle input into matplotlib linestyle glyphs.

    Rules mirror :func:`resolve_marker_values`: a valid single value passes
    through, otherwise unique values map to :data:`LINESTYLES` in
    first-occurrence order.
    """
    if values is None:
        return None
    if isinstance(values, str):
        return values
    series = pd.Series(values)
    unique = list(series.dropna().unique())
    if not unique:
        return series
    if (
        len(unique) == 1
        and isinstance(unique[0], str)
        and unique[0] in _VALID_LINESTYLES
    ):
        return series
    mapping = {
        value: LINESTYLES[index % len(LINESTYLES)]
        for index, value in enumerate(unique)
    }
    return series.map(mapping)


def _numeric(values: Any, channel: str) -> tuple[Any, bool]:
    """Coerce ``values`` to floats, returning ``(values, is_scalar)``."""
    if isinstance(values, _ARRAY_TYPES):
        series = pd.Series(values)
        converted = pd.to_numeric(series, errors="coerce")
        invalid = series[converted.isna() & series.notna()]
        if len(invalid):
            offending = sorted({str(value) for value in invalid})
            raise ValueError(
                f"{channel} values must be numeric; got {offending}"
            )
        return converted.astype(float), False
    try:
        return float(values), True
    except (TypeError, ValueError) as exc:
        raise ValueError(
            f"{channel} must be numeric; got {values!r}"
        ) from exc


def _categorical_ramp(
    series: pd.Series,
    low: float,
    high: float,
    missing: float,
) -> pd.Series:
    """Map unique non-missing values onto an evenly spaced numeric ramp.

    Values are ranked in first-occurrence order (the ordering
    :func:`resolve_marker_values` and :func:`resolve_style_values` use) and
    assigned ``np.linspace(low, high, n)``; a single unique value takes the
    ramp maximum so it never becomes invisible. ``missing`` fills rows whose
    value is missing.
    """
    unique = list(series.dropna().unique())
    if not unique:
        return series.astype(float)
    values = (
        np.array([high], dtype=float)
        if len(unique) == 1
        else np.linspace(low, high, len(unique))
    )
    mapping = {value: values[index] for index, value in enumerate(unique)}
    return series.map(mapping).astype(float).fillna(missing)


def resolve_alpha_values(values: Any) -> Any:
    """Normalize alpha input into floats in ``0..1``.

    Values already inside ``0..1`` pass through unchanged. Values outside the
    range are min-max scaled across the finite values, so the smallest becomes
    ``0.0`` and the largest ``1.0``; a constant out-of-range value is clipped to
    the nearest bound. Missing values become ``1.0`` (opaque). A non-numeric
    constant raises ``ValueError``; a non-numeric column is ranked in
    first-occurrence order and mapped onto a linear ramp across
    ``0.1..1.0`` (a single category takes ``1.0``), so categorical columns
    never disappear entirely.
    """
    if values is None:
        return None
    if not isinstance(values, _ARRAY_TYPES):
        numeric, _ = _numeric(values, "alpha")
        if pd.isna(numeric):
            return 1.0
        return float(min(max(numeric, 0.0), 1.0))

    series = pd.Series(values)
    converted = pd.to_numeric(series, errors="coerce")
    if len(series[converted.isna() & series.notna()]):
        return _categorical_ramp(series, *_ALPHA_RAMP, missing=1.0)
    numeric = converted.astype(float)
    finite = numeric.dropna()
    if finite.empty:
        return numeric.fillna(1.0)
    low = float(finite.min())
    high = float(finite.max())
    if low >= 0.0 and high <= 1.0:
        return numeric.fillna(1.0)
    span = high - low
    if span == 0.0:
        clipped = 1.0 if low > 1.0 else 0.0
        return numeric.where(numeric.isna(), clipped).fillna(1.0)
    scaled = (numeric - low) / span
    return scaled.fillna(1.0)


def resolve_width_values(values: Any) -> Any:
    """Normalize width input into non-negative floats.

    Missing values stay ``NaN`` so callers can fall back to their default.
    Negative or non-numeric input raises ``ValueError`` naming the offending
    values.
    """
    if values is None:
        return None
    numeric, is_scalar = _numeric(values, "width")
    if is_scalar:
        if pd.isna(numeric):
            return float("nan")
        if numeric < 0.0:
            raise ValueError(
                f"width values must be non-negative; got {[numeric]}"
            )
        return float(numeric)
    negative = numeric[numeric < 0.0]
    if len(negative):
        offending = sorted({float(value) for value in negative})
        raise ValueError(
            f"width values must be non-negative; got {offending}"
        )
    return numeric


def resolve_size_values(
    values: Any, ramp: tuple[float, float] = SIZE_RAMP
) -> Any:
    """Normalize size input into marker areas in points².

    Numeric input passes through unchanged (missing values stay ``NaN`` so the
    caller can fall back to its default); a negative value raises
    ``ValueError``. A non-numeric column is ranked in first-occurrence order and
    mapped onto ``ramp`` (:data:`SIZE_RAMP` by default), with missing values
    left ``NaN``; a single category takes the ramp maximum. A non-numeric
    constant raises ``ValueError``.
    """
    if values is None:
        return None
    if not isinstance(values, _ARRAY_TYPES):
        try:
            numeric = float(values)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"size must be numeric; got {values!r}"
            ) from exc
        if pd.isna(numeric):
            return float("nan")
        if numeric < 0.0:
            raise ValueError(
                f"size values must be non-negative; got {[numeric]}"
            )
        return numeric

    series = pd.Series(values)
    converted = pd.to_numeric(series, errors="coerce")
    if len(series[converted.isna() & series.notna()]):
        return _categorical_ramp(series, ramp[0], ramp[1], missing=float("nan"))
    numeric = converted.astype(float)
    negative = numeric[numeric < 0.0]
    if len(negative):
        offending = sorted({float(value) for value in negative})
        raise ValueError(
            f"size values must be non-negative; got {offending}"
        )
    return numeric


def resolve_group_order(
    x_series: pd.Series,
    sort_mode: str,
    smush: bool,
    y_series: pd.Series | None = None,
) -> list:
    """Sort unique x-group labels by sort_mode, optionally filtering empty groups.

    Parameters
    ----------
    x_series : pd.Series
        Categorical x-values used for grouping.
    sort_mode : str
        One of ``"none"``, ``"forward"``, ``"reverse"``, ``"value_forward"``,
        or ``"value_reverse"``.
    smush : bool
        If True, groups with no data are omitted.
    y_series : pd.Series or None
        Numeric y-values. Required for ``value_forward`` / ``value_reverse``.
    """
    if len(x_series) == 0:
        return []
    unique = list(x_series.unique())
    if sort_mode == "forward":
        return sorted(unique)
    elif sort_mode == "reverse":
        return sorted(unique, reverse=True)
    elif sort_mode in ("value_forward", "value_reverse"):
        if y_series is None:
            return unique
        meds = {g: float(y_series[x_series == g].median()) for g in unique}
        rev = sort_mode == "value_reverse"
        return sorted(unique, key=lambda g: meds.get(g, 0), reverse=rev)
    return unique  # none


__all__ = [
    "MARKER_STYLES",
    "LINESTYLES",
    "SIZE_RAMP",
    "resolve_color_values",
    "resolve_marker_values",
    "resolve_style_values",
    "resolve_alpha_values",
    "resolve_width_values",
    "resolve_size_values",
    "resolve_group_order",
]
