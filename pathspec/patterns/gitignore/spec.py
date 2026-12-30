"""
This module provides :class:`GitIgnoreSpecPattern` which implements Git's
`gitignore`_ patterns, and handles edge-cases where Git's behavior differs from
what's documented. Git allows including files from excluded directories which
appears to contradict the documentation. Git discards patterns with invalid
range notation. This is used by :class:`~pathspec.gitignore.GitIgnoreSpec` to
fully replicate Git's handling.

.. _`gitignore`: https://git-scm.com/docs/gitignore
"""

import re
from typing import (
	Literal,
	Optional)  # Replaced by `X | None` in 3.10.

from pathspec._typing import (
	AnyStr,  # Removed in 3.18.
	assert_unreachable,
	override)  # Added in 3.12.

from .base import (
	GitIgnorePatternError,
	_BYTES_ENCODING,
	_GLOBSTAR_ESCAPED,
	_GLOBSTAR_INNER,
	_GLOBSTAR_LEADING,
	_GitIgnoreBasePattern,
	_NeverMatchError,
	_PosixClassError,
	_RangeNotationError,
	_TrailingBackslashError,
	_atomize_globstars,
	_can_backtrack_excessively,
	_collapse_star_runs,
	_has_ending_escape,
	_literal_trailing_globstar_prefix,
	_split_pattern,
	_strip_ending_escape,
	_strip_trailing_ws)

_DIR_MARK = 'ps_d'
"""
The regex group name for the directory marker. This is only used by
:class:`~pathspec.GitIgnoreSpec`.
"""

_DIR_MARK_CG = f'(?P<{_DIR_MARK}>/)'
"""
This regular expression matches the directory marker.
"""

_DIR_MARK_OPT = rf'(?:{_DIR_MARK_CG}|\Z)'
"""
This regular expression matches the optional directory marker and sub-path.
"""

_MATCH_ALL = f'^(?s:.+/)?[^/]+{_DIR_MARK_OPT}'
"""
This regular expression matches every path. It is the expansion of the patterns
"*" and "**" (i.e., "**/{any name}"), and it has to capture the directory marker
like any other pattern so that :class:`.GitIgnoreSpec` can tell a directory
match from a file match.
"""


class GitIgnoreSpecPattern(_GitIgnoreBasePattern):
	"""
	The :class:`GitIgnoreSpecPattern` class represents a compiled gitignore
	pattern with special handling for edge-cases to replicate Git's behavior.

	This is registered under the deprecated name "gitwildmatch" for backward
	compatibility with v0.12. The registered name will be removed in a future
	version.
	"""

	# Keep the dict-less class hierarchy.
	__slots__ = ()

	@staticmethod
	def __normalize_segments(
		is_dir_pattern: bool,
		pattern_segs: list[str],
		requires_dir_descendant: bool,
	) -> tuple[Optional[list[str]], Optional[str]]:
		"""
		Normalize the pattern segments to make processing easier.

		*is_dir_pattern* (:class:`bool`) is whether the pattern is a directory
		pattern (i.e., ends with a slash '/').

		*pattern_segs* (:class:`list` of :class:`str`) contains the pattern
		segments. This may be modified in place.

		*requires_dir_descendant* (:class:`bool`) indicates whether a terminal
		directory globstar must consume a descendant segment before the directory
		marker.

		Raises :exc:`ValueError` if the pattern normalizes to nothing.

		Returns a :class:`tuple` containing either:

		- The normalized segments (:class:`list` of :class:`str`; or :data:`None`).

		- The regular expression override (:class:`str` or :data:`None`).
		"""
		if not pattern_segs[0]:
			# A pattern beginning with a slash ('/') should match relative to the root
			# directory. Remove the empty first segment to make the pattern relative
			# to root.
			del pattern_segs[0]

		elif len(pattern_segs) == 1 or (len(pattern_segs) == 2 and not pattern_segs[1]):
			# A single segment pattern with or without a trailing slash ('/') will
			# match any descendant path. This is equivalent to "**/{pattern}". Prepend
			# a double-asterisk segment to make the pattern relative to root.
			if pattern_segs[0] != '**':
				pattern_segs.insert(0, '**')

		else:
			# A pattern without a beginning slash ('/') but contains at least one
			# prepended directory (e.g., "dir/{pattern}") should match relative to the
			# root directory. No segment modification is needed.
			pass

		if not pattern_segs:
			# After normalization, we end up with no pattern at all. This must be
			# because the pattern is invalid.
			raise ValueError("Pattern normalized to nothing.")

		if not pattern_segs[-1]:
			# A pattern ending with a slash ('/') will match all descendant paths if
			# it is a directory but not if it is a regular file. This is equivalent to
			# "{pattern}/**". Set the empty last segment to a double-asterisk to
			# include all descendants.
			pattern_segs[-1] = '**'

		# EDGE CASE: Collapse duplicate double-asterisk sequences (i.e., '**/**').
		# Iterate over the segments in reverse order and remove the duplicate double
		# asterisks as we go.
		for i in range(len(pattern_segs) - 1, 0, -1):
			prev = pattern_segs[i-1]
			seg = pattern_segs[i]
			if prev == '**' and seg == '**':
				del pattern_segs[i]

		seg_count = len(pattern_segs)
		if seg_count == 1 and pattern_segs[0] == '**':
			if is_dir_pattern:
				# The pattern "**/" will be normalized to "**", but it should match
				# everything except for files in the root. Special case this pattern.
				return (None, _DIR_MARK_CG)
			else:
				# The pattern "**" will match every path. Special case this pattern.
				return (None, _MATCH_ALL)

		elif (
			seg_count == 2
			and pattern_segs[0] == '**'
			and pattern_segs[1] == '*'
		):
			# The pattern "*" will be normalized to "**/*" and will match every
			# path. Special case this pattern for efficiency.
			return (None, _MATCH_ALL)

		elif (
			seg_count == 3
			and pattern_segs[0] == '**'
			and pattern_segs[1] == '*'
			and pattern_segs[2] == '**'
			and is_dir_pattern
			and not requires_dir_descendant
		):
			# The pattern "*/" will be normalized to "**/*/**" which will match every
			# directory. Special case this pattern for efficiency. An explicit
			# "**/*/**" (without a trailing slash) is not equivalent: it requires a
			# descendant segment after the "*", so it must go through translation to
			# keep directories such as "a/" from matching.
			return (None, _DIR_MARK_CG)

		# No regular expression override, return modified pattern segments.
		return (pattern_segs, None)

	@override
	@classmethod
	def pattern_to_regex(
		cls,
		pattern: AnyStr,
		*,
		errors: Optional[Literal['git', 'null', 'raise']] = None,
	) -> tuple[Optional[AnyStr], Optional[bool]]:
		"""
		Convert the pattern into a regular expression.

		*pattern* (:class:`str` or :class:`bytes`) is the pattern to convert into a
		regular expression.

		*errors* (:class:`str` :data:`None`) is how to handle invalid notation in
		the pattern. Default is :data:`None` for ``'git'``.

		-	``'git'``: Invalid notation will be handled the same way as Git. This is
			nearly identical to ``'null'``, except reversed range (e.g., ``[z-a]``)
			only matches its start character (e.g., ``z``).

		-	``'null'``: Invalid notation will result in a null-operation.

		-	``'raise'``: Invalid notation will raise a :exc:`.GitIgnorePatternError`.

		Raises :exc:`.GitIgnorePatternError` if the pattern fails to process,
		regardless of the value of *errors*.

		Returns a :class:`tuple` containing:

		-	*pattern* (:class:`str`, :class:`bytes` or :data:`None`) is the uncompiled
			regular expression.

		-	*include* (:class:`bool` or :data:`None`) is whether matched files should
			be included (:data:`True`), excluded (:data:`False`), or is a
			null-operation (:data:`None`).
		"""
		if isinstance(pattern, str):
			pattern_str = pattern
			return_type = str
		elif isinstance(pattern, bytes):
			pattern_str = pattern.decode(_BYTES_ENCODING)
			return_type = bytes
		else:
			raise TypeError(f"{pattern=!r} is not a unicode or byte string.")

		original_pattern = pattern_str
		del pattern

		if errors is None:
			errors = 'git'
		elif errors not in ('git', 'null', 'raise'):
			raise ValueError(f"{errors=!r} is not a valid value.")

		seg_errors: Literal['git', 'raise']
		if errors == 'null':
			seg_errors = 'raise'
		elif errors in ('git', 'raise'):
			seg_errors = errors
		else:
			assert_unreachable(f"Failed to map {errors=!r} to seg_errors.")

		# Strip trailing whitespace.
		pattern_str = _strip_trailing_ws(pattern_str)

		regex: Optional[str]
		include: Optional[bool]

		if pattern_str.startswith('#'):
			# A pattern starting with a hash ('#') serves as a comment (neither
			# includes nor excludes files). Escape the hash with a backslash to match
			# a literal hash (i.e., '\#').
			return (None, None)

		if pattern_str.startswith('!'):
			# A pattern starting with an exclamation mark ('!') negates the pattern
			# (exclude instead of include). Escape the exclamation mark with a
			# backslash to match a literal exclamation mark (i.e., '\!').
			include = False
			# Remove leading exclamation mark.
			pattern_str = pattern_str[1:]
		else:
			include = True

		if not pattern_str:
			# Git treats a blank pattern as a no match.
			return (None, None)

		if pattern_str == '/':
			# Git treats a single `/` (including `!/`) as a no match.
			return (None, None)

		# Split pattern into segments.
		orig_segs = _split_pattern(pattern_str)

		# Collapse multi-asterisk segments down to two here because it is required
		# to check for the terminal directory globstar before normalization.
		orig_segs = _collapse_star_runs(orig_segs)

		# Check whether the pattern is specifically a directory pattern before
		# normalization.
		is_dir_pattern = not orig_segs[-1]

		if orig_segs[0] == '\\':
			# Git treats a starting escaped slash as a no match (i.e., `\/...`).
			if errors == 'raise':
				raise GitIgnorePatternError(f"Invalid git pattern: {original_pattern!r}")
			else:
				return (None, None)

		if is_dir_pattern and _has_ending_escape(orig_segs[-2]):
			# Git treats an ending escaped slash as a no match (i.e., `...\/`).
			if errors == 'raise':
				raise GitIgnorePatternError(f"Invalid git pattern: {original_pattern!r}")
			else:
				return (None, None)

		# A terminal directory globstar with a concrete prefix must consume a
		# descendant segment before the directory marker. Keep this semantic bit
		# separate from normalized segments, which collapse adjacent ``**``.
		requires_dir_descendant = (
			is_dir_pattern
			and len(orig_segs) > 2
			and orig_segs[-2] == '**'
			and any(seg not in ('', '**') for seg in orig_segs[:-2])
		)

		# Normalize pattern to make processing easier.
		try:
			pattern_segs, override_regex = cls.__normalize_segments(
				is_dir_pattern, orig_segs, requires_dir_descendant,
			)
		except ValueError as e:
			raise GitIgnorePatternError((
				f"Invalid git pattern: {original_pattern!r}"
			)) from e  # GitIgnorePatternError

		if override_regex is not None:
			# Use regex override.
			regex = override_regex

		elif pattern_segs is not None:
			# Build regular expression from pattern.
			try:
				regex_parts = cls.__translate_segments(
					seg_errors, is_dir_pattern, pattern_segs, requires_dir_descendant,
				)
			except (
				# EDGE CASE: A bracket containing only slashes cannot match a path
				# component.
				_NeverMatchError,
				# EDGE CASE: Git discards patterns with an invalid range notation or an
				# invalid POSIX class.
				_PosixClassError,
				_RangeNotationError,
				# EDGE CASE: The gitignore docs say a trailing backlash is invalid and
				# never matches.
				_TrailingBackslashError,
			) as e:
				if errors == 'raise':
					raise GitIgnorePatternError((
						f"Invalid git pattern: {original_pattern!r}"
					)) from e  # GitIgnorePatternError
				else:
					return (None, None)

			regex = ''.join(regex_parts)

		else:
			assert_unreachable((
				f"{override_regex=} and {pattern_segs=} cannot both be null."
			))  # assert_unreachable

		# Encode regex if needed.
		out_regex: AnyStr
		if regex is not None and return_type is bytes:
			regex_bytes = regex.encode(_BYTES_ENCODING)
			out_regex = regex_bytes  # type: ignore[assignment]
		else:
			out_regex = regex  # type: ignore[assignment]

		return (out_regex, include)

	@classmethod
	def __translate_segments(
		cls,
		errors: Literal['git', 'raise'],
		is_dir_pattern: bool,
		pattern_segs: list[str],
		requires_dir_descendant: bool,
	) -> list[str]:
		"""
		Translate the pattern segments to regular expressions.

		*errors* (:class:`str`) is how to handle invalid pattern notation in the
		pattern:

		-	``'git'``: Notation that Git accepts despite being invalid (e.g., a
			reversed range) will be translated the way Git interprets it. Other
			invalid notation will raise an exception.

		-	``'raise'``: Invalid notation will raise an exception.

		*is_dir_pattern* (:class:`bool`) is whether the pattern is a directory
		pattern (i.e., ends with a slash '/').

		*pattern_segs* (:class:`list` of :class:`str`) contains the pattern
		segments.

		*requires_dir_descendant* (:class:`bool`) indicates whether a terminal
		directory globstar must consume a descendant segment before the directory
		marker.

		Raises :exc:`._PosixClassError` when an invalid POSIX class is found.

		Raises :exc:`._RangeNotationError` when an invalid range notation is found.

		Raises :exc:`._TrailingBackslashError` when a trailing backslash is found at
		the end of the pattern, regardless of the value of *errors*.

		Returns the regular expression parts (:class:`list` of :class:`str`).
		"""
		# Build regular expression from pattern.
		atomic = _can_backtrack_excessively(pattern_segs)
		out_parts = []
		need_slash = False
		end = len(pattern_segs) - 1
		seen_globstar = False
		prev_literal_globstar = False
		skip_globstar_seg = False
		for i, seg in enumerate(pattern_segs):
			literal_prefix = None
			if i < end and seg != '**\\':
				# Remove a backslash escape that was paired with a slash (`\/`). Except
				# `**\` which needs to be special-cased.
				seg = _strip_ending_escape(seg)

			if skip_globstar_seg:
				# The globstar segment was consumed by the preceding literal
				# trailing globstar (e.g., ``foo**/**/bar`` is ``foo**/bar`` and
				# ``foo**/**`` matches ``foo`` itself).
				assert seg == '**', (seg, i, end)
				skip_globstar_seg = False

			elif seg == '**':
				if i == 0:
					# A normalized pattern beginning with double-asterisks ('**') will
					# match any leading path segments.
					out_parts.append(_GLOBSTAR_LEADING)

				elif i < end:
					# A pattern with inner double-asterisks ('**') will match multiple (or
					# zero) inner path segments.
					out_parts.append(_GLOBSTAR_INNER)
					need_slash = True

				else:
					assert i == end, (i, end)
					# A normalized pattern ending with double-asterisks ('**') will match
					# nonempty trailing path segments, not the parent directory itself.
					if is_dir_pattern:
						if requires_dir_descendant:
							out_parts.append('(?s:/.+)')
						out_parts.append(_DIR_MARK_CG)
					else:
						out_parts.append('/[^/]')

			else:
				# Match path segment.
				if i == 0:
					# Anchor to root directory.
					out_parts.append('^')

				if need_slash:
					out_parts.append('/')

				literal_prefix = (
					_literal_trailing_globstar_prefix(seg)
					if i < end and not seen_globstar
					and not (is_dir_pattern and i + 1 == end)
					else None
				)
				if literal_prefix is not None:
					# EDGE CASE: Git treats asterisks after a literal prefix as a
					# globstar when a slash follows (e.g., ``foo**/bar`` matches
					# ``foobar``, ``foo/bar``, and ``foo/x/bar``), unless the
					# segment follows another globstar. The globstar and
					# its slash match nothing, or any characters ending in a
					# slash, so the next segment needs no slash of its own.
					out_parts.append(re.escape(literal_prefix))
					if pattern_segs[i + 1] == '**' and i + 1 == end:
						# ``foo**/**`` matches ``foo`` and everything under a
						# name beginning with ``foo``.
						out_parts.append(f'(?s:.*){_DIR_MARK_OPT}')
						skip_globstar_seg = True
					else:
						out_parts.append('(?s:.*?/)?')
						if pattern_segs[i + 1] == '**':
							skip_globstar_seg = True
					seen_globstar = True
					need_slash = False

				elif seg == '*':
					# Match whole path segment. After a literal trailing
					# globstar the segment may be empty (e.g., ``foo**/*``
					# matches ``foo``).
					out_parts.append('[^/]*' if prev_literal_globstar else '[^/]+')

				elif seg == '**\\' and i < end:
					# EDGE CASE: Git does not match a root path with `**\` like it does
					# `**`. A final `**\` is a trailing backslash, which is handled below
					# as an invalid pattern.
					out_parts.append(_GLOBSTAR_ESCAPED)

				else:
					# Match segment glob pattern.
					# - EDGE CASE: Git discards patterns with invalid range notation.
					out_parts.append(cls._translate_segment_glob(seg, errors, atomic))

				if i == end:
					# A pattern ending without a slash ('/') will match a file or a
					# directory (with paths underneath it). E.g., "foo" matches "foo",
					# "foo/bar", "foo/bar/baz", etc.
					out_parts.append(_DIR_MARK_OPT)

				if literal_prefix is None:
					need_slash = True

			if seg == '**':
				seen_globstar = True
			prev_literal_globstar = literal_prefix is not None

		if atomic:
			out_parts = _atomize_globstars(out_parts)

		return out_parts
