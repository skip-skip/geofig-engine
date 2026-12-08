"""Position adjustment utilities for MatplotlibRenderer.

Kept as a re-export so existing imports keep working; the implementation lives
in :mod:`geofig_engine.core.position` and is shared with the Bokeh backend.
"""

from __future__ import annotations

from geofig_engine.core.position import dodge_positions

__all__ = ["dodge_positions"]
