"""AMW A1 vision analyst (owner order 14): the vision model does the whole Elliott analysis, the marking and the Marathi report.

This package is plumbing only. It loads the private runtime prompt and the reference images from AMW_VISION_DIR (a folder in a
trade-data checkout on the host), renders clean bar-numbered charts with an OHLC table, calls the model (the caller passes the
client), parses the JSON mechanically, draws exactly what the model returned and builds the Telegram album + report.
No Elliott logic, no rule and no level is computed here. There is no fallback prompt in code: a missing folder means the
vision read is unavailable.
"""
from .run import Settings, read

__all__ = ["Settings", "read"]
