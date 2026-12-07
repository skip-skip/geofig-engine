"""
Renderers for FigEngine.

This package exposes renderer implementations used by the engine. Matplotlib is
a required dependency and is exported eagerly; Bokeh is an optional extra and is
imported lazily through :func:`get_renderer`, so a core install never imports
it.
"""

from .base import BaseRenderer
from .matplotlib import MatplotlibRenderer


def available_renderers() -> list[str]:
    """Return the registry keys accepted by :func:`get_renderer`."""
    return ["matplotlib", "bokeh"]


def get_renderer(name: str) -> BaseRenderer:
    """Instantiate a registered renderer by its ``renderer_name`` spelling.

    ``"matplotlib"`` is always available. ``"bokeh"`` imports
    ``renderers.bokeh`` on demand and turns a missing optional dependency into
    an error naming the install command. Unknown names raise ``ValueError``
    listing the available names.
    """
    if name == "matplotlib":
        return MatplotlibRenderer()
    if name == "bokeh":
        try:
            from .bokeh import BokehRenderer
        except ImportError as exc:
            raise ImportError(
                "The Bokeh renderer requires the optional dependency: "
                "pip install geofig-engine[bokeh]"
            ) from exc
        return BokehRenderer()
    raise ValueError(
        f"Unsupported renderer: {name!r}. Available: {available_renderers()}"
    )


__all__ = [
    "BaseRenderer",
    "MatplotlibRenderer",
    "available_renderers",
    "get_renderer",
]
