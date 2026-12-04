"""Shared resolvers for column-bound visual channels (renderer-free).

A ``marker`` / ``style`` / ``alpha`` / ``width`` channel may be bound to a data
column. The plot path and the legend path must agree on the resulting glyphs
and numeric values, so the normalization rules live here instead of being
duplicated per consumer. Only ``pandas`` / ``numpy`` are used; this module
never imports a renderer.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


#: Marker glyphs used for categorical marker columns (first-occurrence order).
MARKER_STYLES: list[str] = [
    "o", "s", "D", "^", "v", "<", ">", "P", "*", "X",
    "p", "h", "H", "d", "8",
]

#: Linestyles used for categorical style columns (first-occurrence order).
LINESTYLES: tuple[str, ...] = ("-", "--", "-.", ":")

#: Linestyle spellings accepted as already-resolved values.
_VALID_LINESTYLES = frozenset(LINESTYLES) | {"none", " ", ""}

_ARRAY_TYPES = (pd.Series, pd.Index, np.ndarray, list, tuple)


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


def resolve_alpha_values(values: Any) -> Any:
    """Normalize alpha input into floats in ``0..1``.

    Values already inside ``0..1`` pass through unchanged. Values outside the
    range are min-max scaled across the finite values, so the smallest becomes
    ``0.0`` and the largest ``1.0``; a constant out-of-range value is clipped to
    the nearest bound. Missing values become ``1.0`` (opaque). Non-numeric input
    raises ``ValueError`` naming the offending values.
    """
    if values is None:
        return None
    numeric, is_scalar = _numeric(values, "alpha")
    if is_scalar:
        if pd.isna(numeric):
            return 1.0
        return float(min(max(numeric, 0.0), 1.0))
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


__all__ = [
    "MARKER_STYLES",
    "LINESTYLES",
    "resolve_marker_values",
    "resolve_style_values",
    "resolve_alpha_values",
    "resolve_width_values",
]
