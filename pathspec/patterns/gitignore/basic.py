"""
This module provides :class:`GitIgnoreBasicPattern` which implements Git's
`gitignore`_ patterns as documented. This differs from how Git actually behaves
when including files in excluded directories.

.. _`gitignore`: https://git-scm.com/docs/gitignore
"""

from typing import (
	Literal,
	Optional)  # Replaced by `X | None` in 3.10.

from pathspec import util
from pathspec._typing import (
	AnyStr,  # Removed in 3.18.
	assert_unreachable,
	override)  # Added in 3.12.

from .base import (
	GitIgnorePatternError,
	_BYTES_ENCODING,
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
	_split_pattern,
	_strip_ending_escape,
	_strip_trailing_ws)


class GitIgnoreBasicPattern(_GitIgnoreBasePattern):
	"""
	The :class:`GitIgnoreBasicPattern` class represents a compiled gitignore
	pattern as documented. This is registered as "gitignore".
	"""

	# Keep the dict-less class hierarchy.
	__slots__ = ()

	@staticmethod
	def __normalize_segments(
		is_dir_pattern: bool,
		pattern_segs: list[str],
	) -> tuple[Optional[list[str]], Optional[str]]:
		"""
		Normalize the pattern segments to make processing easier.

		*is_dir_pattern* (:class:`bool`) is whether the pattern is a directory
		pattern (i.e., ends with a slash '/').

		*pattern_segs* (:class:`list` of :class:`str`) contains the pattern
		segments. This may be modified in place.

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
			is_anchored = True
		else:
			is_anchored = False

		# Remove any backslash escape that was paired with a slash (`\/`). This must
		# run after the leading-slash check so `\/a` is not treated as `/a`, and
		# before globstar normalization so `**\/` collapses with adjacent `**`
		# segments.
		for i in range(len(pattern_segs) - 1):
			pattern_segs[i] = _strip_ending_escape(pattern_segs[i])

		if not is_anchored and (
			len(pattern_segs) == 1 or (len(pattern_segs) == 2 and not pattern_segs[1])
		):
			# A single segment pattern with or without a trailing slash ('/') will
			# match any descendant path. This is equivalent to "**/{pattern}". Prepend
			# double-asterisk segment to make pattern relative to root.
			if pattern_segs[0] != '**':
				pattern_segs.insert(0, '**')

		if not pattern_segs:
			# After normalization, we end up with no pattern at all. This must be
			# because the pattern is invalid.
			raise ValueError("Pattern normalized to nothing.")

		if not pattern_segs[-1]:
			if len(pattern_segs) >= 3 and pattern_segs[-2] == '**':
				# A directory pattern ending in a double-asterisk segment
				# (e.g., "foo/**/") matches directories below the prefix and
				# their descendants, but not files directly below the prefix.
				# Rewriting the double-asterisk to a single asterisk (making
				# it equivalent to "foo/*/") preserves that distinction,
				# which collapsing it with the trailing segment added below
				# would lose.
				pattern_segs[-2] = '*'

			# A pattern ending with a slash ('/') will match all descendant paths if
			# it is a directory but not if it is a regular file. This is equivalent to
			# "{pattern}/**". Set empty last segment to a double-asterisk to include
			# all descendants.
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
				return (None, '/')
			else:
				# The pattern "**" will match every path. Special case this pattern.
				return (None, '(?s:.)')

		elif (
			seg_count == 2
			and pattern_segs[0] == '**'
			and pattern_segs[1] == '*'
		):
			# The pattern "*" will be normalized to "**/*" and will match every
			# path. Special case this pattern for efficiency.
			return (None, '(?s:.)')

		elif (
			seg_count == 3
			and pattern_segs[0] == '**'
			and pattern_segs[1] == '*'
			and pattern_segs[2] == '**'
		):
			# The pattern "*/" will be normalized to "**/*/**" which will match every
			# file not in the root directory. Special case this pattern for
			# efficiency.
			return (None, '/')

		# No regular expression override, return modified pattern segments.
		return (pattern_segs, None)

	@override
	@classmethod
	def pattern_to_regex(
		cls,
		pattern: AnyStr,
		*,
		errors: Optional[Literal['legacy', 'null', 'raise']] = None,
	) -> tuple[Optional[AnyStr], Optional[bool]]:
		"""
		Convert the pattern into a regular expression.

		*pattern* (:class:`str` or :class:`bytes`) is the pattern to convert into a
		regular expression.

		*errors* (:class:`str` :data:`None`) is how to handle invalid notation in
		the pattern. Default is :data:`None` for ``'legacy'``.

		-	``'legacy'``: Invalid notation will be handled the same way as previous
			versions of this library. An unclosed bracket expression (e.g., ``[`` or
			``[!]``) will be treated as a literal string. A bracket expression that
			can only match a slash (e.g., ``[/]``) will result in a null-operation.
			Other invalid notation will raise a :exc:`.GitIgnorePatternError`.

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
			errors = 'legacy'
		elif errors not in ('legacy', 'null', 'raise'):
			raise ValueError(f"{errors=!r} is not a valid value.")

		seg_errors: Literal['legacy', 'raise']
		if errors == 'null':
			seg_errors = 'raise'
		elif errors in ('legacy', 'raise'):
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
			# (exclude instead of include). Escape the exclamation mark with a back
			# slash to match a literal exclamation mark (i.e., '\!').
			include = False
			# Remove leading exclamation mark.
			pattern_str = pattern_str[1:]
		else:
			include = True

		if not pattern_str:
			# A blank pattern is a null-operation (neither includes nor excludes
			# files).
			return (None, None)

		# Split pattern into segments.
		orig_segs = _split_pattern(pattern_str)

		# Collapse multi-asterisk segments down to two here for consistency with the
		# spec pattern.
		orig_segs = _collapse_star_runs(orig_segs)

		# Check whether the pattern is specifically a directory pattern before
		# normalization.
		is_dir_pattern = not orig_segs[-1]

		if pattern_str == '/':
			# EDGE CASE: A single slash ('/') is not addressed by the gitignore
			# documentation. Git treats it as a no-op (does not match any files). The
			# straight forward interpretation is to treat it as a directory and match
			# every descendant path (equivalent to '**'). Remove the directory pattern
			# flag so that it is treated as '**' instead of '**/'.
			is_dir_pattern = False

		# Normalize pattern to make processing easier.
		try:
			pattern_segs, override_regex = cls.__normalize_segments(
				is_dir_pattern, orig_segs,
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
					seg_errors, is_dir_pattern, pattern_segs,
				)
			except _NeverMatchError as e:
				# EDGE CASE: A bracket containing only slashes cannot match a path
				# component.
				if errors == 'raise':
					raise GitIgnorePatternError((
						f"Invalid git pattern: {original_pattern!r}"
					)) from e  # GitIgnorePatternError
				else:
					return (None, None)

			except (
				# EDGE CASE: Git discards patterns with an invalid range notation or an
				# invalid POSIX class.
				_PosixClassError,
				_RangeNotationError,
				# EDGE CASE: The gitignore docs say a trailing backlash is invalid and
				# never matches.
				_TrailingBackslashError,
			) as e:
				if errors in ('legacy', 'raise'):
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
		errors: Literal['legacy', 'raise'],
		is_dir_pattern: bool,
		pattern_segs: list[str],
	) -> list[str]:
		"""
		Translate the pattern segments to regular expressions.

		*errors* (:class:`str`) is how to handle invalid pattern notation in the
		pattern:

		-	``'legacy'``: An unclosed bracket expression will be treated as a
			literal. Other invalid notation will raise an exception.

		-	``'raise'``: Invalid notation will raise an exception.

		*is_dir_pattern* (:class:`bool`) is whether the original pattern ends
		with a slash.

		*pattern_segs* (:class:`list` of :class:`str`) contains the pattern
		segments.

		Raises :exc:`_PosixClassError` when an invalid POSIX class is found.

		Raises :exc:`_RangeNotationError` when an invalid range notation is found,
		except for an unclosed bracket expression when *errors* is ``'legacy'``.

		Raises :exc:`_TrailingBackslashError` when a trailing backslash is found at
		the end of the pattern, regardless of the value of *errors*.

		Returns the regular expression parts (:class:`list` of :class:`str`).
		"""
		# Build regular expression from pattern.
		atomic = _can_backtrack_excessively(pattern_segs)
		out_parts = []
		need_slash = False
		end = len(pattern_segs) - 1
		for i, seg in enumerate(pattern_segs):
			if seg == '**':
				if i == 0:
					# A normalized pattern beginning with double-asterisks ('**') will
					# match any leading path segments.
					# - NOTICE: '(?:^|/)' benchmarks slower using p15 (sm=0.9382,
					#   hs=0.9966, re2=0.9337).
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
						out_parts.append('/')
					else:
						out_parts.append('/[^/]')

			else:
				# Match path segment.
				if i == 0:
					# Anchor to root directory.
					out_parts.append('^')

				if need_slash:
					out_parts.append('/')

				if seg == '*':
					# Match whole path segment.
					out_parts.append('[^/]+')

				else:
					# Match segment glob pattern.
					out_parts.append(cls._translate_segment_glob(seg, errors, atomic))

				if i == end:
					if seg == '*':
						# A pattern ending with an asterisk ('*') will match a file or
						# directory (without matching descendant paths). E.g., "foo/*"
						# matches "foo/test.json", "foo/bar/", but not "foo/bar/hello.c".
						out_parts.append(r'/?\Z')

					else:
						# A pattern ending without a slash ('/') will match a file or a
						# directory (with paths underneath it). E.g., "foo" matches "foo",
						# "foo/bar", "foo/bar/baz", etc.
						out_parts.append(r'(?:/|\Z)')

				need_slash = True

		if atomic:
			out_parts = _atomize_globstars(out_parts)

		return out_parts


# Register GitIgnoreBasicPattern as "gitignore".
util.register_pattern('gitignore', GitIgnoreBasicPattern)
