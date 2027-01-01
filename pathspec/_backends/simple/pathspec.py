"""
This module provides the simple backend for :class:`~pathspec.pathspec.PathSpec`.

WARNING: The *pathspec._backends.simple* package is not part of the public API.
Its contents and structure are likely to change.
"""

import re
from collections.abc import (
	Sequence)
from typing import (
	Optional)  # Replaced by `X | None` in 3.10.

from pathspec.backend import (
	_Backend)
from pathspec.pattern import (
	Pattern,
	RegexPattern)
from pathspec._typing import (
	override)  # Added in 3.12.

from .._utils import (
	enumerate_patterns)


class SimplePsBackend(_Backend):
	"""
	The :class:`SimplePsBackend` class is the default (or simple) implementation
	used by :class:`~pathspec.pathspec.PathSpec` for matching files.
	"""

	def __init__(
		self,
		patterns: Sequence[Pattern],
		*,
		no_filter: Optional[bool] = None,
		no_reverse: Optional[bool] = None,
	) -> None:
		"""
		Initialize the :class:`SimplePsBackend` instance.

		*patterns* (:class:`Sequence` of :class:`.Pattern`) contains the compiled
		patterns.

		*no_filter* (:class:`bool`) is whether to keep no-op patterns (:data:`True`),
		or remove them (:data:`False`).

		*no_reverse* (:class:`bool`) is whether to keep the pattern order
		(:data:`True`), or reverse the order (:data:`False`).
		"""

		prepared_patterns = [
			(index, pattern.include, _get_direct_regex(pattern), pattern)
			for index, pattern in enumerate_patterns(
				patterns, filter=not no_filter, reverse=not no_reverse,
			)
		]
		for index, include, regex, pattern in prepared_patterns:
			if (
				include is not None
				and regex is not None
				and not isinstance(regex.pattern, str)
			):
				raise TypeError((
					f"patterns[{index}]={pattern!r} is a bytes pattern which is not "
					f"supported. Decode it to str first."
				))

		self._is_reversed: bool = not no_reverse
		"""
		*_is_reversed* (:class:`bool`) is whether to the pattern order was reversed.
		"""

		self._patterns: list[
			tuple[int, Optional[bool], Optional[re.Pattern], Pattern]
		] = prepared_patterns
		"""
		*_patterns* (:class:`list` of :class:`tuple`) contains the index, include,
		regex, and pattern of each enumerated pattern. When the regex is set, it is
		searched directly to avoid creating a :class:`.RegexMatchResult`. When it is
		:data:`None`, :meth:`.Pattern.match_file` must be used.
		"""

	@override
	def match_file(self, file: str) -> tuple[Optional[bool], Optional[int]]:
		"""
		Check the file against the patterns.

		*file* (:class:`str`) is the normalized file path to check.

		Returns a :class:`tuple` containing whether to include *file* (:class:`bool`
		or :data:`None`), and the index of the last matched pattern (:class:`int` or
		:data:`None`).
		"""
		if self._is_reversed:
			# The first pattern that matches takes precedence.
			for index, include, regex, pattern in self._patterns:
				if include is not None and (
					regex.search(file) if regex is not None else pattern.match_file(file)
				) is not None:
					return (include, index)

			return (None, None)

		# The last pattern that matches takes precedence.
		out_include: Optional[bool] = None
		out_index: Optional[int] = None
		for index, include, regex, pattern in self._patterns:
			if include is not None and (
				regex.search(file) if regex is not None else pattern.match_file(file)
			) is not None:
				out_include = include
				out_index = index

		return (out_include, out_index)


def _get_direct_regex(pattern: Pattern) -> Optional[re.Pattern]:
	"""
	Get the regex which can be searched in place of calling the pattern's
	:meth:`~.Pattern.match_file`.

	*pattern* (:class:`.Pattern`) is the pattern.

	Returns the regex (:class:`re.Pattern`) if searching it gives the same result;
	otherwise, :data:`None`.
	"""
	if not isinstance(pattern, RegexPattern):
		return None

	match_file = pattern.match_file
	if (
		getattr(match_file, '__func__', None) is not RegexPattern.match_file
		or getattr(match_file, '__self__', None) is not pattern
	):
		# Searching the regex would bypass a custom matching implementation.
		return None

	regex = pattern.regex
	return regex if isinstance(regex, re.Pattern) else None
