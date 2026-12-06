"""TaoTell read-only product surface: dataset reader, JSON API, static site.

``docs/product.md`` calls the web "the window, not the subnet". This package is
that window: it only reads ``data/`` and never writes a record.
"""

from .consensus import consensus_bp, display_consensus
from .dataset import Dataset
from .render import site_pages
from .server import ApiError, handle, make_handler, serve
from .static_api import static_api_files

__all__ = [
    "ApiError",
    "Dataset",
    "consensus_bp",
    "display_consensus",
    "handle",
    "make_handler",
    "serve",
    "site_pages",
    "static_api_files",
]
