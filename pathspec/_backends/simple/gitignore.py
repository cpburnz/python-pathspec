"""
This module provides the simple backend for :class:`~pathspec.gitignore.GitIgnoreSpec`.

WARNING: The *pathspec._backends.simple* package is not part of the public API.
Its contents and structure are likely to change.
"""

import re
from collections.abc import (
	Sequence)
from typing import (
	Optional)  # Replaced by `X | None` in 3.10.

from pathspec.pattern import (
	RegexPattern)
from pathspec.patterns.gitignore.spec import (
	_DIR_MARK)
from pathspec._typing import (
	override)  # Added in 3.12.

from .pathspec import (
	SimplePsBackend)


class SimpleGiBackend(SimplePsBackend):
	"""
	The :class:`SimpleGiBackend` class is the default (or simple) implementation
	used by :class:`~pathspec.gitignore.GitIgnoreSpec` for matching files.
	"""

	# Change type hint.
	_patterns: list[tuple[int, RegexPattern]]  # type: ignore[assignment]

	def __init__(
		self,
		patterns: Sequence[RegexPattern],
		*,
		no_filter: Optional[bool] = None,
		no_reverse: Optional[bool] = None,
	) -> None:
		"""
		Initialize the :class:`SimpleGiBackend` instance.

		*patterns* (:class:`Sequence` of :class:`.RegexPattern`) contains the
		compiled patterns.

		*no_filter* (:class:`bool`) is whether to keep no-op patterns (:data:`True`),
		or remove them (:data:`False`).

		*no_reverse* (:class:`bool`) is whether to keep the pattern order
		(:data:`True`), or reverse the order (:data:`True`).
		"""
		super().__init__(patterns, no_filter=no_filter, no_reverse=no_reverse)

	@override
	def match_file(self, file: str) -> tuple[Optional[bool], Optional[int]]:
		"""
		Check the file against the patterns.

		*file* (:class:`str`) is the normalized file path to check.

		Returns a :class:`tuple` containing whether to include *file* (:class:`bool`
		or :data:`None`), and the index of the last matched pattern (:class:`int` or
		:data:`None`).
		"""
		return self._match(file, check_ancestors=True)

	def _match(
		self, file: str, check_ancestors: bool,
	) -> tuple[Optional[bool], Optional[int]]:
		"""
		Implements :meth:`match_file`. *check_ancestors* (:class:`bool`) is
		whether to ask if an ancestor directory of *file* is excluded; see
		:meth:`_match_ancestor` for why it can be skipped.
		"""
		is_reversed = self._is_reversed

		# Resolve the ancestor directory and the file separately: a file negation
		# only applies while no ancestor directory is excluded.
		dir_include: Optional[bool] = None
		dir_index: Optional[int] = None
		file_include: Optional[bool] = None
		file_index: Optional[int] = None

		for index, include, regex, pattern in self._tests:
			if regex is not None:
				match = regex.search(file)
			elif (result := pattern.match_file(file)) is not None:
				match = result.match
			else:
				match = None

			if match is not None:
				# Pattern matched.
				if match.groupdict().get(_DIR_MARK):
					# A pattern can match both a strict ancestor of the file and the
					# file itself. For anchored patterns there is only one match, but
					# `**/` compiles to the unanchored `(?P<ps_d>/)`: on "a/b/" it
					# matches at "a/" and at "b/", and `match` only returns the first.
					is_ancestor = is_self = False
					assert pattern.regex is not None, pattern
					for dir_match in pattern.regex.finditer(file):
						if dir_match.end(_DIR_MARK) < len(file):
							is_ancestor = True
						else:
							is_self = True

					if is_ancestor and (dir_include is None or not is_reversed):
						dir_include = include
						dir_index = index

					if is_self:
						file_include = include
						file_index = index
				else:
					# Pattern matched by a file pattern.
					file_include = include
					file_index = index

				if is_reversed and file_include is not None:
					# Earlier rules cannot override this path's match. Excluded
					# ancestors are still checked separately below.
					break

		if check_ancestors and (dir_include is not None or file_include is not None):
			# Neither file nor directory negations override an excluded ancestor.
			# Some patterns (e.g. "a/**") match without a directory marker.
			ancestor_index = self._match_ancestor(file)
			if ancestor_index is not None:
				return (True, ancestor_index)

		if file_include is not None:
			return (file_include, file_index)
		elif dir_include:
			# An ancestor matched an exclude pattern, but the spec as a whole
			# re-includes that ancestor, so the rule does not apply.
			return (None, None)
		else:
			return (dir_include, dir_index)

	def _match_ancestor(self, file: str) -> Optional[int]:
		"""
		Return the excluding pattern index for a strict ancestor, or :data:`None`.
		Git stops descending at the first excluded directory, so the ancestors are
		asked outermost first, each as a directory query (trailing slash included).
		By the time an ancestor is asked, every ancestor above it is known not to
		be excluded, so it is matched without checking its own ancestors again;
		otherwise each level re-asks all the levels above it and the work grows
		exponentially with depth.
		"""
		index = file.find('/')
		while index != -1 and index + 1 < len(file):
			ancestor_include, ancestor_index = self._match(
				file[:index + 1], check_ancestors=False,
			)
			if ancestor_include:
				return ancestor_index
			index = file.find('/', index + 1)

		return None

