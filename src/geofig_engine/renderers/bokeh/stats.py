"""Statistical helpers for composed Bokeh box/violin glyphs (Phase 26.4).

Bokeh has no statistical box or violin glyph, so the handlers compose the
bodies from primitive glyphs. This module computes the numbers they draw: the
five-number summary with 1.5-IQR whiskers, a Gaussian KDE matching matplotlib's
Scott-factor evaluation, and the per-series dodge slot.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from geofig_engine.core.position import dodge_positions

#: Number of points matplotlib evaluates a violin KDE at.
KDE_POINTS = 100


@dataclass(frozen=True)
class BoxSummary:
    """Five-number summary plus fliers for one box."""

    q1: float
    median: float
    q3: float
    whisker_low: float
    whisker_high: float
    mean: float
    fliers: np.ndarray
    n: int


@dataclass(frozen=True)
class DodgeSlot:
    """Numeric position and full slot width for one dodged series."""

    position: float
    width: float


def summarize(values: Any) -> BoxSummary:
    """Compute the matplotlib ``bxp`` summary for one group's observations.

    Quartiles use ``np.percentile`` (linear interpolation); whiskers sit at the
    most extreme observations within ``1.5 * IQR`` of the box, and everything
    beyond them is a flier.
    """
    data = np.asarray(values, dtype=float)
    data = data[np.isfinite(data)]
    q1, median, q3 = np.percentile(data, [25, 50, 75])
    iqr = q3 - q1
    inside = data[(data >= q1 - 1.5 * iqr) & (data <= q3 + 1.5 * iqr)]
    whisker_low = float(inside.min())
    whisker_high = float(inside.max())
    fliers = data[(data < whisker_low) | (data > whisker_high)]
    return BoxSummary(
        q1=float(q1),
        median=float(median),
        q3=float(q3),
        whisker_low=whisker_low,
        whisker_high=whisker_high,
        mean=float(np.mean(data)),
        fliers=fliers,
        n=int(data.size),
    )


def kde_values(
    values: Any, points: int = KDE_POINTS
) -> tuple[np.ndarray, np.ndarray]:
    """Evaluate a Gaussian KDE on matplotlib's violin grid.

    Mirrors matplotlib's ``GaussianKDE`` with Scott's factor
    (``n ** -0.2 * std``) evaluated over
    ``[min - 0.5 * bw, max + 0.5 * bw]``. A single unique value falls back to
    a delta centred on that value, so the caller can still scale a body.
    Returns ``(coords, density)`` with the density left unnormalised.
    """
    data = np.asarray(values, dtype=float)
    data = data[np.isfinite(data)]
    low = float(data.min())
    high = float(data.max())
    if data.size < 2 or high == low:
        coords = np.linspace(low, high, points)
        return coords, (coords == data[0]).astype(float)

    bandwidth = data.size ** (-1.0 / 5.0) * float(np.std(data, ddof=1))
    if bandwidth <= 0.0 or not np.isfinite(bandwidth):
        coords = np.linspace(low, high, points)
        return coords, (coords == data[0]).astype(float)

    coords = np.linspace(
        low - 0.5 * bandwidth, high + 0.5 * bandwidth, points
    )
    diffs = (coords[:, None] - data[None, :]) / bandwidth
    density = np.exp(-0.5 * diffs**2).sum(axis=1)
    density /= data.size * bandwidth * np.sqrt(2.0 * np.pi)
    return coords, density


def violin_half_widths(density: np.ndarray, width: float) -> np.ndarray:
    """Scale a density to matplotlib's ``0.5 * width * vals / vals.max()``."""
    peak = float(np.max(density))
    if peak <= 0.0:
        return np.zeros_like(density)
    return 0.5 * width * density / peak


def dodge_slot(
    group_center: float,
    series_idx: int,
    n_series: int,
    total_width: float,
) -> DodgeSlot:
    """Position and slot width for one series within a dodge group."""
    position, _ = dodge_positions(
        group_center, series_idx, n_series, total_width
    )
    return DodgeSlot(position=position, width=total_width / n_series)


__all__ = [
    "KDE_POINTS",
    "BoxSummary",
    "DodgeSlot",
    "summarize",
    "kde_values",
    "violin_half_widths",
    "dodge_slot",
]
