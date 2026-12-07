"""The solver's stages ported to cssgraph (shared/py/cssgraph/DESIGN.md §8); rigid3d.py calls them."""
import os
import sys

_SHARED_PY = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', 'shared', 'py')
if _SHARED_PY not in sys.path:
    sys.path.insert(0, _SHARED_PY)
