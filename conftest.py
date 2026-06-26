"""Make the repo root importable so tests under tests/ can `import notify_mcp`
and `import server` regardless of the working directory pytest runs from.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
