from typing import Any
import matplotlib.pyplot as plt
from matplotlib.colors import is_color_like, to_hex

from geofig_engine.core.channels import resolve_color_values, resolve_marker_values
from geofig_engine.io.markers import DEFAULT_PALETTE

### List of templates that have a valid implementation in this renderer.
IMPLEMENTED: list[str] = ["test", "bivariate", "isotope", "timeseries"]


def _gist_rainbow(n: int) -> list[str]:
    """Sample the ``gist_rainbow`` colormap at ``i / n`` for ``i`` in ``range(n)``."""
    cmap = plt.get_cmap("gist_rainbow")
    return [to_hex(cmap(index / n)) for index in range(n)]


def resolve_color_series(color_data: Any) -> Any:
    """
    Normalize color input into matplotlib-compatible format.

    Rules:
    - str → constant color
    - iterable of valid colors → preserved
    - categorical values → mapped to generated colors

    Color generation:
    - starts with the tab10 ``DEFAULT_PALETTE``
    - expands into continuous ``gist_rainbow`` sampling if needed

    Delegates to :func:`geofig_engine.core.channels.resolve_color_values` so
    the Bokeh renderer maps categories through the exact same rules.
    """
    return resolve_color_values(
        color_data,
        DEFAULT_PALETTE,
        is_color_like=is_color_like,
        extended_sampler=_gist_rainbow,
    )


def resolve_marker_series(marker_data: Any) -> Any:
    """
    Normalize marker input into matplotlib-compatible format.

    Rules:
    - valid marker string -> pass through
    - categorical values -> mapped to distinct marker styles

    Delegates to :func:`geofig_engine.core.channels.resolve_marker_values` so
    the legend and the plotted markers share one rule.
    """
    return resolve_marker_values(marker_data)
