"""
This module provides the base implementation for the :module:`hyperscan`
backend.

WARNING: The *pathspec._backends.hyperscan* package is not part of the public
API. Its contents and structure are likely to change.
"""
from __future__ import annotations

from typing import (
	Optional)  # Replaced by `X | None` in 3.10.

try:
	import hyperscan
	hyperscan_error = None
except Exception as e:
	# The library can be installed, but fail to import (e.g., it is incompatible
	# with this version of Python). That must not prevent using other backends.
	hyperscan = None  # type: ignore[assignment]
	hyperscan_error = e.with_traceback(None)

hyperscan_error: Optional[Exception]  # type: ignore[no-redef]
"""
*hyperscan_error* (:class:`Exception` or :data:`None`) is the hyperscan import
error.
"""
