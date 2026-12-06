import os
import sys

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from mobile_app.server import MobileRequestHandler


class handler(MobileRequestHandler):
    """Vercel Python Serverless Function entrypoint for Music Searcher Mobile PWA."""
    pass
