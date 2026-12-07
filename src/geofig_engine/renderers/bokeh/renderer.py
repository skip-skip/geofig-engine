"""
Bokeh renderer skeleton for FigEngine (Phase 26.1).

This WP lands the dispatch/persistence contract only: the glyph handlers arrive
in Phase 26.2. The module-level Bokeh imports are the optional-dependency gate
for ``renderers.get_renderer("bokeh")``; ``geofig_engine.renderers`` never
imports this package eagerly, so a core install does not need Bokeh.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from bokeh.embed import file_html
from bokeh.resources import CDN, INLINE

from geofig_engine.core.spec import FigureSpec
from geofig_engine.renderers.base import BaseRenderer


class BokehRenderer(BaseRenderer):
    """Bokeh backend skeleton: dispatch and persistence, no glyphs yet."""

    default_suffix = "html"

    def render(self, spec: FigureSpec) -> Any:
        """Render a single FigureSpec — not implemented until Phase 26.2."""
        geoms = sorted(
            {layer.geom.name for layer in spec.layers}
            | {
                layer.geom.name
                for child in spec.children
                for layer in child.layers
            }
        )
        raise NotImplementedError(
            "The Bokeh renderer does not support "
            f"geom(s) {', '.join(geoms) or 'none'} on coord "
            f"{spec.coord.name!r} yet; use renderer_name='matplotlib' until "
            "Phase 26.2 adds the cartesian handlers."
        )

    def supports(self, spec: FigureSpec) -> bool:
        """No spec is supported until the cartesian handlers land (26.2)."""
        return False

    def render_legend(self, legend_data: Any, fontsize: float = 9) -> None:
        """Bokeh legends are native per figure, so there is no legend artifact."""
        return None

    def save(
        self,
        figure: Any,
        path: str | Path,
        settings: dict[str, Any] | None = None,
    ) -> None:
        """Write ``figure`` to ``path`` as a standalone HTML document.

        ``settings["bokeh"]["resources"]`` selects the bundle: ``"cdn"``
        (default) keeps the file small, ``"inline"`` embeds Bokeh's JS/CSS, and
        ``"server"`` falls back to CDN resources for the static document. The
        document title comes from ``settings["title"]`` or the file stem.
        """
        options = (settings or {}).get("bokeh") or {}
        resources = options.get("resources", "cdn")
        bundle = INLINE if resources == "inline" else CDN
        title = (settings or {}).get("title") or Path(path).stem
        Path(path).write_text(file_html(figure, bundle, title), encoding="utf-8")
