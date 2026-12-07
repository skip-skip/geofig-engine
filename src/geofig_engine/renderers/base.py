"""
Renderer contract for FigEngine.

Renderers consume fully resolved FigureSpec objects and produce backend-specific
visual artifacts. The base renderer provides the minimal renderer interface and
default batch rendering support.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Iterable

from geofig_engine.core.spec import FigureSpec


class BaseRenderer(ABC):
    """Abstract base class for FigEngine renderers."""

    #: File extension used by :meth:`save` and ``render_template``'s
    #: ``savedir`` persistence (without the leading dot).
    default_suffix: str = "png"

    @abstractmethod
    def render(self, spec: FigureSpec) -> Any:
        """Render a single FigureSpec and return a backend object."""
        raise NotImplementedError

    def save(
        self,
        figure: Any,
        path: str | Path,
        settings: dict[str, Any] | None = None,
    ) -> None:
        """Persist a rendered figure to ``path``.

        ``settings`` carries the spec's settings so a backend can read
        persistence options (for example Bokeh's resource bundle) without
        holding state. Backends that write a file must override this; the
        default raises so a new backend cannot silently write the wrong format.
        """
        raise NotImplementedError(
            f"{type(self).__name__} does not implement save(); it cannot write "
            f"{self.default_suffix!r} output"
        )

    def render_all(self, specs: Iterable[FigureSpec]) -> list[Any]:
        """Render multiple FigureSpecs in deterministic order."""
        return [self.render(spec) for spec in specs]

    def close(self) -> None:
        """Optional cleanup for stateful renderers."""
        return None

    def supports(self, spec: FigureSpec) -> bool:
        """Return whether this renderer supports the given spec."""
        return True

    # ``render_legend`` is optional: renderers with a separate legend figure
    # expose it (matplotlib); renderers with native legends omit it (Bokeh).
