"""
This module provides private data for the base implementation for the
:module:`hyperscan` library.

WARNING: The *pathspec._backends.hyperscan* package is not part of the public
API. Its contents and structure are likely to change.
"""
from __future__ import annotations

import re
import threading
from dataclasses import (
	dataclass)
from typing import (
	Optional,  # Replaced by `X | None` in 3.10.
	cast)

try:
	import hyperscan
except Exception:
	hyperscan = None  # type: ignore[assignment]
	HS_FLAGS = 0
	HS_VERSION = (-1, -1, -1)
else:
	HS_FLAGS = hyperscan.HS_FLAG_SINGLEMATCH | hyperscan.HS_FLAG_UTF8
	HS_VERSION = cast(tuple[int, int, int], tuple(map(int, hyperscan.__version__.split('.')[:3])))  # type: ignore[attr-defined]

from .._utils import (
	SURROGATES_TO_PRIVATE_USE)

_COMPAT_CONVERT_UNICODE = re.compile(r'\\(.)|([^\x00-\x7F])', re.DOTALL)
"""
Regex to match non-ASCII characters, and escaped characters.
"""

HS_FLAGS: int  # type: ignore[no-redef]
"""
The hyperscan flags to use:

-	HS_FLAG_SINGLEMATCH is needed to ensure the partial patterns only match once.

-	HS_FLAG_UTF8 is required to support unicode paths.
"""

HS_VERSION: tuple[int, int, int]  # type: ignore[no-redef]
"""
The hyperscan version tuple.
"""

HS_VERSION_0_7_23 = (0, 7, 23)
"""
The hyperscan version tuple for version 0.7.23. This is the first version to
bundle Vectorscan 5.4.12, which misses matches for end-anchored patterns in
block mode (double-shufti bug). The last good version is 0.7.21 (0.7.22 was not
released).

See <https://github.com/cpburnz/python-pathspec/issues/196>.
"""

HS_VERSION_0_9_1 = (0, 9, 1)
"""
The hyperscan version tuple for version 0.9.1.
"""

HS_USE_VECTORED_MODE: bool = HS_VERSION >= HS_VERSION_0_7_23
"""
Whether to use vectored mode instead of block mode for the Hyperscan database.
Vectored mode is used for hyperscan versions affected by the Vectorscan 5.4.12
double-shufti bug because it avoids the bug. Unaffected versions use block mode.

TODO: Once a hyperscan release bundles Vectorscan 5.4.13+, exclude its version
from this guard (see <https://github.com/darvid/python-hyperscan/pull/278>).
"""


def compat_convert_utf8(regex: str) -> bytes:
	"""
	Encode unicode characters to an encoded representation. This is needed because
	hyperscan versions before 0.9.1 on Linux fail on multibyte UTF-8 characters.

	See <https://github.com/darvid/python-hyperscan/issues/274>.

	*regex* (:class:`str`) is the unicode regex.

	Returns the ASCII regex (:class:`bytes`).
	"""
	return _COMPAT_CONVERT_UNICODE.sub(_replace_unicode, regex).encode('ascii')


def _encode_uchar(uchar: str) -> str:
	"""
	Encode the unicode character.

	*uchar* (:class:`str`) is the unicode character.

	Returns the encoded string (:class:`str`).
	"""
	# Surrogates must be encoded the same way as in file paths.
	cp = ord(uchar)
	cp = SURROGATES_TO_PRIVATE_USE.get(cp, cp)
	if cp <= 0xFF:
		return f'\\x{{{cp:02X}}}'
	else:
		return f'\\x{{{cp:04X}}}'


def _replace_unicode(match: re.Match) -> str:
	"""
	Replaces the matched unicode character with an encoded representation, handling
	potential invalid byte sequences gracefully by substituting them with the
	replacement character.

	*match* (:class:`re.Match`) is the match object.

	Returns the string replacement (:class:`str`).
	"""
	escaped, uchar = match.groups()
	if uchar is not None:
		# Unicode character.
		return _encode_uchar(uchar)
	elif escaped.isascii():
		# Escaped ASCII character.
		return match[0]
	else:
		# Escaped unicode character.
		return _encode_uchar(escaped)


@dataclass(frozen=True)
class HyperscanExprDat(object):
	"""
	The :class:`HyperscanExprDat` class is used to store data related to an
	expression.
	"""

	# The slots argument is not supported until Python 3.10.
	__slots__ = [
		'include',
		'index',
		'is_dir_pattern',
	]

	include: bool
	"""
	*include* (:class:`bool`) is whether is whether the matched files should be
	included (:data:`True`), or excluded (:data:`False`).
	"""

	index: int
	"""
	*index* (:class:`int`) is the pattern index.
	"""

	is_dir_pattern: bool
	"""
	*is_dir_pattern* (:class:`bool`) is whether the pattern is a directory
	pattern for gitignore.
	"""


@dataclass(frozen=True)
class HyperscanExprDebug(HyperscanExprDat):
	"""
	The :class:`HyperscanExprDebug` class stores additional debug information
	related to an expression.
	"""

	# The slots argument is not supported until Python 3.10.
	__slots__ = ['regex']

	regex: str
	"""
	*regex* (:class:`str`) is the regular expression.
	"""


class HyperscanThreadLocal(threading.local):
	"""
	The :class:`HyperscanThreadLocal` class stores the data each thread needs for
	scanning. Python calls :meth:`__init__` again, with the same arguments, in each
	thread which uses the instance.
	"""

	def __init__(self, db: Optional[hyperscan.Database]) -> None:  # type: ignore
		"""
		Initialize the :class:`HyperscanThreadLocal` instance for the current thread.

		*db* (:class:`hyperscan.Database` or :data:`None`) is the Hyperscan database.
		"""

		self.scratch: Optional[hyperscan.Scratch] = (  # type: ignore
			hyperscan.Scratch(db) if db is not None else None
		)
		"""
		*scratch* (:class:`hyperscan.Scratch` or :data:`None`) is the Hyperscan
		scratch space. It can only be used by one scan at a time, so each thread needs
		its own.
		"""
