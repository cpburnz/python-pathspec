"""
This module provides common classes for the gitignore patterns.
"""
from __future__ import annotations

import re
import sys
from typing import (
	Literal,
	Optional,  # Replaced by `X | None` in 3.10.
	Union)  # Replaced by `X | Y` in 3.10.

from pathspec.pattern import (
	RegexPattern)
from pathspec._typing import (
	AnyStr)  # Removed in 3.18.

_HAS_ATOMIC_GROUPS = sys.version_info >= (3, 11)
"""
Whether :mod:`re` supports atomic groups (``(?>...)``).
"""

_GLOBSTAR_LEADING = '^(?s:.+/)?'
"""
The regular expression for a leading double-asterisk segment.
"""

_GLOBSTAR_INNER = '(?s:/.+)?'
"""
The regular expression for an inner double-asterisk segment. The next part always
begins with a slash.
"""

_GLOBSTAR_ESCAPED = '(?s:.+)'
"""
The regular expression for a double-asterisk segment with an escaped slash.
"""

_STAR = '[^/]*'
"""
The regular expression for an asterisk within a segment.
"""

_BRACKET_TOKEN_REGEX = re.compile((
	# Range, including escaped endpoints.
	r'(\\.|[^\\])-(\\.|[^\\])'
	# Escaped character.
	r'|\\(.)'
	# POSIX class.
	r'|\[:(\^?)([^\]]*):\]'
	# Literal characters reserved for future regex set operations.
	r'|([-&\[|~])'
), re.DOTALL)
"""
Matches tokens inside a bracket expression:

- A character range (groups 1 and 2).

- A backslash escaped character (group 3).

-	Matches a POSIX bracket character class token such as ``[:alpha:]`` inside a
	bracket expression. Group 4 captures a leading caret (unsupported by git);
	group 5 captures the class name.

- A literal character requiring regex escaping (group 6).
"""

_BYTES_ENCODING = 'latin1'
"""
The encoding to use when parsing a byte string pattern.
"""

_POSIX_CLASS_TO_REGEX: dict[str, str] = {
	# Git handles POSIX bracket character classes as ASCII only. Python's `re` has
	# Unicode-aware meta-characters (e.g., ``\w``, ``\d``, ``\s``).
	'alnum': '0-9A-Za-z',
	'alpha': 'A-Za-z',
	'blank': '\\t ',
	'cntrl': '\\x00-\\x1f\\x7f',
	'digit': '0-9',
	'graph': '\\x21-\\x2e\\x30-\\x7e',
	'lower': 'a-z',
	'print': '\\x20-\\x2e\\x30-\\x7e',
	'punct': '!-.:-@\\[-`{-~',
	'space': '\\t\\n\\r ',
	'upper': 'A-Z',
	'xdigit': '0-9A-Fa-f',
}
"""
Maps each POSIX bracket character class name to ASCII regex ranges, excluding
the path separator.
"""

_STAR_3P = re.compile(r'\*\*\*+')
"""
Matches three or more asterisks.
"""


def _atomize_globstars(parts: list[str]) -> list[str]:
	"""
	Prevent exponential backtracking when a pattern has multiple double-asterisk
	segments (e.g., ``a/**/b/**/c/**/d``).

	This is the same as :func:`_atomize_stars`, but with whole path segments
	instead of characters. The segments between two double-asterisks match a fixed
	number of path segments, so only the first place where they match is needed.

	*parts* (:class:`list` of :class:`str`) contains the regular expression parts.

	Returns the regular expression parts (:class:`list` of :class:`str`).
	"""
	wildcards = (_GLOBSTAR_LEADING, _GLOBSTAR_INNER, _GLOBSTAR_ESCAPED)
	starts = [i for i, part in enumerate(parts) if part in wildcards]
	if len(starts) < 2:
		return parts

	blocks = []
	for start, next_start in zip(starts, [*starts[1:], None]):
		segs = ''.join(parts[start + 1:next_start])
		if parts[start] != _GLOBSTAR_LEADING:
			if not segs.startswith('/'):
				# EDGE CASE: Double-asterisks can be next to each other when one has an
				# escaped slash (`**\\/`).
				return parts
			segs = segs[1:]

		if next_start is not None and parts[next_start] == _GLOBSTAR_ESCAPED:
			# The slash before an escaped double-asterisk is its own part.
			if not segs.endswith('/'):
				return parts
			segs = segs[:-1]

		if next_start is not None and not segs:
			return parts

		blocks.append((parts[start], segs))

	# Move the slashes so that each double-asterisk, and the segments after it,
	# begin after a slash and end with one: `(?s:/.+)?/` is `/(?s:.+/)?`.
	first = parts[starts[0]]
	if first == _GLOBSTAR_LEADING:
		out_parts = ['^']
	elif first == _GLOBSTAR_INNER:
		out_parts = [*parts[:starts[0]], '/']
	else:
		out_parts = parts[:starts[0]]

	for i, (part, segs) in enumerate(blocks):
		if i < len(blocks) - 1:
			lead = '(?s:.+?)/' if part == _GLOBSTAR_ESCAPED else '(?s:.+?/)??'
			out_parts.append(f"(?>{lead}{segs}/)")
		else:
			# The last double-asterisk still needs to backtrack.
			lead = '(?s:.+)/' if part == _GLOBSTAR_ESCAPED else '(?s:.+/)?'
			out_parts.append(f"{lead}{segs}")

	return out_parts


def _atomize_stars(regex: str, star_starts: list[int]) -> str:
	"""
	Prevent exponential backtracking when a segment has multiple asterisks (e.g.,
	``*a*b*c``).

	The text between two asterisks matches a fixed number of characters. Only the
	first place where it matches is needed: if the rest of the pattern matches
	after a later place, it also matches after the first one because the second
	asterisk can match the characters in between. This means the regex never has
	to go back to it, which is what an atomic group does. There is no asterisk
	after the last one to do this, so it is not changed. The same technique is used
	by :func:`fnmatch.translate`.

	*regex* (:class:`str`) is the regular expression for the segment.

	*star_starts* (:class:`list` of :class:`int`) contains the index of each
	:data:`_STAR` in *regex*.

	Returns the regular expression (:class:`str`).
	"""
	if len(star_starts) < 2:
		return regex

	out_regex = regex[:star_starts[0]]
	for start, next_start in zip(star_starts, star_starts[1:]):
		out_regex += f"(?>[^/]*?{regex[start + len(_STAR):next_start]})"

	return out_regex + regex[star_starts[-1]:]


def _can_backtrack_excessively(segs: list[str]) -> bool:
	"""
	Check whether the pattern has enough wildcards for its regular expression to
	backtrack excessively, and :mod:`re` supports the atomic groups to prevent it.

	Atomic groups make common patterns (e.g., ``*foo*``) slower. They are only worth
	it when there are multiple wildcards which can be retried in combination.

	*segs* (:class:`list` of :class:`str`) contains the pattern segments.

	Returns the answer (:class:`bool`).
	"""
	if not _HAS_ATOMIC_GROUPS:
		return False

	# The last asterisk in a segment, and the last double-asterisk segment, do not
	# count. Neither does a double-asterisk at the end of the pattern. Escaped
	# asterisks do not need to be excluded because using atomic groups never changes
	# what is matched.
	count = max(segs[:-1].count('**') + segs[:-1].count('**\\') - 1, 0)
	count += sum(max(seg.count('*') - 1, 0) for seg in segs if seg not in ('**', '**\\'))
	return count >= 2


def _collapse_star_runs(segments: list[str]) -> list[str]:
	"""
	Replace each pattern segment that consists only of three or more asterisks
	(e.g., ``***``) with a double-asterisk (``**``). Git treats a run of multiple
	asterisks as a double-asterisk when it spans a whole path segment.

	*segments* (:class:`list` of :class:`str`) are the pattern segments.

	Returns the modified segments (:class:`list` of :class:`str`).
	"""
	return [_STAR_3P.sub('**', seg) for seg in segments]


_LITERAL_TRAILING_GLOBSTAR = re.compile(r'([^*?\[\\]+)\*\*+$')
"""
Matches a segment consisting of literal characters followed by two or more
asterisks (e.g., ``foo**``).
"""


def _literal_trailing_globstar_prefix(segment: str) -> Optional[str]:
	"""
	Return the literal prefix of a segment ending in two or more asterisks.

	Git treats a trailing run of asterisks after a literal prefix as a
	globstar when a slash follows it, even though the asterisks do not span
	a whole segment: ``foo**/bar`` matches ``foobar``, ``foo/bar``, and
	``foo/x/bar``. A segment containing any other wildcard or escape (e.g.,
	``foo?**/bar`` or ``\\foo**/bar``) is not treated this way.

	*segment* (:class:`str`) is the pattern segment.

	Returns the literal prefix (:class:`str`), or :data:`None` if the segment
	does not have this form.
	"""
	match = _LITERAL_TRAILING_GLOBSTAR.match(segment)
	if match is None:
		return None
	return match.group(1)


def _find_bracket_end(pattern: str, start: int) -> tuple[int, bool]:
	"""
	Find the closing bracket of the expression at *start*.

	*pattern* (:class:`str`) is the pattern segment.

	*start* (:class:`int`) is the index to start searching.

	Returns a :class:`tuple` containing:

	-	The index of the closing bracket (:class:`int`), or the end of *pattern* if
		the expression is unclosed.

	-	Whether a POSIX class is next to a '-' which is not the first or last member
		of the expression (:class:`bool`), such as ``[[:digit:]-z]`` or
		``[a-[:digit:]]``. Git accepts these, but they read like a range with a
		POSIX class as an end point, which is invalid notation (like ``[\\d-z]`` in
		Python's :mod:`re`).
	"""
	end = len(pattern)
	index = start + 1
	if index < end and pattern[index] in '!^':
		index += 1

	# The index of the first member of the expression.
	first = index

	# Whether the previous member can start a range. Like Git, the end of a range
	# and a POSIX class cannot.
	can_range = False

	# Whether the next member is the end of a range. Like Git, it is always a
	# single character, even '[', so "a-[:digit:]" is not a POSIX class.
	in_range = False

	# The index of the last literal '-' that is not the first member.
	last_dash = -1

	# Whether a POSIX class is next to a '-'.
	class_dash = False

	if index < end and pattern[index] == ']':
		index += 1
		can_range = True

	# The index of the first ']' after the last "[:" seen. Cached so a run of "[:"
	# that are not POSIX classes does not rescan the pattern each time. Git treats
	# "[:" as a POSIX class only if the first ']' after it is preceded by ':'.
	class_close = -1

	while index < end and pattern[index] != ']':
		char = pattern[index]
		if char == '\\':
			# Escaped character.
			index += 2
			can_range = not in_range
			in_range = False
			continue

		if (
			char == '-' and can_range
			and index + 1 < end and pattern[index + 1] != ']'
		):
			# Range. The next member is the end of the range.
			index += 1
			can_range = False
			in_range = True
			continue

		if pattern.startswith('[:', index):
			if class_close < index + 2:
				class_close = pattern.find(']', index + 2)
				if class_close == -1:
					return end, class_dash

			if class_close > index + 2 and pattern[class_close - 1] == ':':
				# Looks like a POSIX class.
				if in_range or last_dash == index - 1:
					# A '-' before the POSIX class (e.g., "[a-[:digit:]]" or
					# "[a-c-[:digit:]]").
					class_dash = True

				if not in_range:
					# POSIX class.
					index = class_close + 1
					if (
						index + 1 < end and pattern[index] == '-'
						and pattern[index + 1] != ']'
					):
						# A '-' after the POSIX class that is not the last member (e.g.,
						# "[[:digit:]-z]").
						class_dash = True

					can_range = False
					continue

		if char == '-' and index != first:
			last_dash = index

		index += 1
		can_range = not in_range
		in_range = False

	return min(index, end), class_dash


def _has_ending_escape(pattern: str) -> bool:
	"""
	Determine whether there is an unpaired backslash ending the segment.

	*pattern* (:class:`str`) is the pattern segment.

	Returns whether there is an ending escape (:class:`bool`).
	"""
	return (len(pattern) - len(pattern.rstrip('\\'))) % 2 == 1


def _split_pattern(pattern: str) -> list[str]:
	"""
	Split the pattern by path separator (i.e., ``/``). A slash appearing in a
	bracket expression will not be split on.

	*pattern* (:class:`str`) is the whole pattern.

	Returns the segments (:class:`list` of :class:`str`).
	"""
	# TODO: This may be a good location to consume backslash escapes, or at least
	# escaped slashes.

	if '[' not in pattern or '/' not in pattern:
		return pattern.split('/')

	segments: list[str] = []
	start = i = 0
	while i < len(pattern):
		if pattern[i] == '\\' and i + 1 < len(pattern) and pattern[i + 1] != '/':
			i += 2
			continue

		if pattern[i] == '[':
			j, _class_dash = _find_bracket_end(pattern, i)
			if j < len(pattern):
				i = j + 1
				continue

		if pattern[i] == '/':
			segments.append(pattern[start:i])
			start = i + 1

		i += 1

	segments.append(pattern[start:])

	# Git's raw slash check anchors even slashes inside bracket expressions.
	if '/' in segments[0] and (
		len(segments) == 1 or (len(segments) == 2 and not segments[-1])
	):
		segments.insert(0, '')

	return segments


def _strip_ending_escape(pattern: str) -> str:
	"""
	Strips the last unpaired backslash from a segment if there is one.

	*pattern* (:class:`str`) is the pattern segment.

	Returns the modified pattern (:class:`str`).
	"""
	if _has_ending_escape(pattern):
		return pattern[:-1]
	else:
		return pattern


def _strip_trailing_ws(pattern: str) -> str:
	"""
	Remove one line ending, then strip unescaped trailing spaces. Other
	whitespace is part of the filename.

	*pattern* (:class:`str`) is the pattern.

	Returns the modified pattern (:class:`str`).
	"""
	# Git removes the LF and one terminal CR before trimming spaces. A CR before
	# those spaces belongs to the filename, even when it is escaped.
	pattern = pattern.removesuffix('\n').removesuffix('\r')

	i = len(pattern) - 1
	if i == -1 or pattern[i] != ' ':
		# Fast path: pattern does not end with a space.
		return pattern

	# Scan past spaces.
	i -= 1
	while i >= 0 and pattern[i] == ' ':
		i -= 1

	last_ws = i + 1

	# Count backslashes.
	while i >= 0 and pattern[i] == '\\':
		i -= 1

	bs_count = last_ws - i - 1
	if bs_count % 2 == 1:
		# Odd count, first whitespace character is escaped, strip the rest.
		last_ws += 1

	# Strip trailing whitespace.
	return pattern[:last_ws]


def _sub_bracket_token(match: re.Match[str], git: bool = False) -> str:
	"""
	Translate a single token matched by :data:`_BRACKET_TOKEN_REGEX`. A token can
	be a range (groups 1 and 2), a backslash escaped character (group 3), or a
	POSIX bracket character class (groups 4 and 5), or a literal regex set
	operator character (group 6).

	*match* (:class:`re.Match`) is the match object.

	*git* (:class:`bool`) is whether to translate a reversed range (e.g., ``z-a``)
	the way Git does. If :data:`False`, treat it as an invalid regex range.

	Returns the replacement string (:class:`str`).
	"""
	range_start, range_end, escape_char, class_negated, class_name, literal_char = match.groups()

	# Character range. A bracket expression cannot match a path separator (slash).
	if range_start is not None:
		assert range_end is not None, match
		range_start, range_end = range_start[-1], range_end[-1]
		if git and range_start > range_end:
			# EDGE CASE: Git treats a reversed range (e.g., "z-a") as only matching
			# the start character (e.g., "z").
			if range_start == '/':
				# EDGE CASE: Git never matches a reversed range starting with a slash.
				return ''
			else:
				return re.escape(range_start)

		if range_start == '/' and range_end == '/':
			return ''
		elif range_start == '/':
			range_start = '0'
		elif range_end == '/':
			range_end = '.'

		if range_start < '/' < range_end:
			# Split range around slash.
			return re.escape(range_start) + '-.0-' + re.escape(range_end)
		else:
			return re.escape(range_start) + '-' + re.escape(range_end)

	if escape_char:
		# Backslash escaped character.
		return re.escape(escape_char)
	elif literal_char:
		# Reserved character.
		return re.escape(literal_char)

	# POSIX bracket character class.
	class_regex = _POSIX_CLASS_TO_REGEX.get(class_name)
	if class_regex is not None and not class_negated:
		return class_regex

	raise _PosixClassError((
		f"Invalid character class={match.group(0)!r} found in pattern="
		f"{match.string!r}."
	))  # _PosixClassError


class _GitIgnoreBasePattern(RegexPattern):
	"""
	.. warning:: This class is not part of the public API. It is subject to
		change.

	The :class:`_GitIgnoreBasePattern` class is the base implementation for a
	compiled gitignore pattern.
	"""

	# Keep the dict-less class hierarchy.
	__slots__ = ()

	def __init__(
		self,
		pattern: Union[AnyStr, re.Pattern, None],
		include: Optional[bool] = None,
		*,
		errors: Optional[Literal['git', 'legacy', 'null', 'raise']] = None,
	) -> None:
		"""
		Initializes the :class:`_GitIgnoreBasePattern` instance.

		*pattern* (:class:`str`, :class:`bytes`, :class:`re.Pattern`, or
		:data:`None`) is the pattern to compile into a regular expression.

		*include* (:class:`bool` or :data:`None`) must be :data:`None` unless
		*pattern* is a precompiled regular expression (:class:`re.Pattern`) in which
		case it is whether matched files should be included (:data:`True`), excluded
		(:data:`False`), or is a null operation (:data:`None`).

		*errors* (:class:`str` :data:`None`) is how to handle invalid notation in
		the pattern. Default is :data:`None` for the subclass's default.

		-	``'git'``: Handle invalid notation the same way as Git. Only supported by
			:class:`.GitIgnoreSpecPattern`.

		-	``'legacy'``: Handle invalid notation the same way as previous versions
			of this library. Only supported by :class:`.GitIgnoreBasicPattern`.

		-	``'null'``: Invalid notation will result in a null-operation.

		-	``'raise'``: Invalid notation will raise a :exc:`GitIgnorePatternError`.
		"""
		super().__init__(pattern, include, errors=errors)

	@staticmethod
	def escape(s: AnyStr) -> AnyStr:
		"""
		Escape special characters in the given string.

		*s* (:class:`str` or :class:`bytes`) a filename or a string that you want to
		escape, usually before adding it to a ".gitignore".

		Returns the escaped string (:class:`str` or :class:`bytes`).
		"""
		if isinstance(s, str):
			return_type = str
			string = s
		elif isinstance(s, bytes):
			return_type = bytes
			string = s.decode(_BYTES_ENCODING)
		else:
			raise TypeError(f"s:{s!r} is not a unicode or byte string.")

		# Reference: https://git-scm.com/docs/gitignore#_pattern_format
		out_string = ''.join((f"\\{x}" if x in '\\[]!*#?' else x) for x in string)

		# EDGE CASE: Git strips trailing spaces from a pattern unless they are
		# escaped with a backslash. Escape them so an escaped filename that ends
		# with a space still matches that file.
		stripped = out_string.rstrip(' ')
		trailing = len(out_string) - len(stripped)
		if trailing:
			out_string = stripped + '\\ ' * trailing

		# EDGE CASE: Git strips a trailing carriage return as part of the line
		# ending, even if it is escaped with a backslash. Put it in a bracket
		# expression so an escaped filename that ends with one (e.g., the macOS
		# folder icon "Icon\r") still matches that file.
		if out_string.endswith('\r'):
			out_string = out_string[:-1] + '[\r]'

		if return_type is bytes:
			out_bytes = out_string.encode(_BYTES_ENCODING)
			return out_bytes  # type: ignore[return-value]
		else:
			return out_string  # type: ignore[return-value]

	@staticmethod
	def _translate_segment_glob(
		pattern: str,
		errors: Literal['git', 'legacy', 'raise'],
		atomic: bool = False,
	) -> str:
		"""
		Translates the glob pattern to a regular expression. This is used in the
		constructor to translate a path segment glob pattern to its corresponding
		regular expression.

		*pattern* (:class:`str`) is the glob pattern.

		*errors* (:class:`str`) is how to handle invalid pattern notation in the
		pattern:

		-	``'git'``: Notation that Git accepts despite being invalid (e.g., a
			reversed range) will be translated the way Git interprets it. Other
			invalid notation will raise an exception.

		-	``'legacy'``: An unclosed bracket expression will be treated as a
			literal. Other invalid notation will raise an exception.

		-	``'raise'``: Invalid notation will raise an exception.

		*atomic* (:class:`bool`) is whether to use atomic groups to prevent excessive
		backtracking (see :func:`_atomize_stars`).

		Raises :exc:`._PosixClassError` when an invalid POSIX class is found.

		Raises :exc:`._RangeNotationError` when an invalid range notation is found,
		except for an unclosed bracket expression when *errors* is ``'legacy'``.

		Raises :exc:`._TrailingBackslashError` when a trailing backslash is found at
		the end of the pattern, regardless of the value of *errors*.

		Returns the regular expression (:class:`str`).
		"""
		# NOTE: This is derived from `fnmatch.translate()` and is similar to the
		# POSIX function `fnmatch()` with the `FNM_PATHNAME` flag set.

		escape = False
		regex = ''
		star_starts: list[int] = []
		i, end = 0, len(pattern)
		while i < end:
			# Get next character.
			char = pattern[i]
			i += 1

			if escape:
				# Escape the character.
				escape = False
				regex += re.escape(char)

			elif char == '\\':
				# Escape character, escape next character.
				escape = True

			elif char == '*':
				# Multi-character wildcard. Match any string (except slashes), including
				# an empty string. Consecutive asterisks within a segment are equivalent
				# to one. Collapse them.
				while i < end and pattern[i] == '*':
					i += 1

				star_starts.append(len(regex))
				regex += _STAR

			elif char == '?':
				# Single-character wildcard. Match any single character (except a
				# slash).
				regex += '[^/]'

			elif char == '[':
				# Bracket expression (range notation) wildcard. Except for the beginning
				# exclamation mark, the whole bracket expression can be used directly as
				# regex, but we have to find where the expression ends.
				# - "[][!]" matches ']', '[' and '!'.
				# - "[]-]" matches ']' and '-'.
				# - "[!]a-]" matches any character except ']', 'a' and '-'.
				bracket_start = i - 1
				j, class_dash = _find_bracket_end(pattern, bracket_start)

				if j < end and class_dash and errors != 'git':
					# EDGE CASE: Git accepts a POSIX class next to a '-' (e.g.,
					# "[[:digit:]-z]"), but it reads like a range with a POSIX class as an
					# end point, which is invalid.
					raise _RangeNotationError((
						f"Invalid range notation={pattern[bracket_start:j + 1]!r} found in "
						f"pattern={pattern!r}."
					))

				if j < end:
					# Found end of bracket expression. Increment j to be one past the
					# closing bracket:
					#
					#  [...]
					#   ^   ^
					#   i   j
					#
					j += 1
					expr = '['
					is_expr_negated = False

					if pattern[i] == '!':
						# Bracket expression needs to be negated.
						expr += '^'
						is_expr_negated = True
						i += 1
					elif pattern[i] == '^':
						# POSIX declares that the regex bracket expression negation "[^...]"
						# is undefined in a glob pattern. Python's `fnmatch.translate()`
						# escapes the caret ('^') as a literal. Git supports the using a
						# caret for negation. Maintain consistency with Git because that is
						# the expected behavior.
						expr += '^'
						is_expr_negated = True
						i += 1

					# Build regex bracket expression.
					#
					# A backslash escapes the next character (e.g. "[\]]" matches "]"),
					# the same as the outside of a bracket expression.
					#
					# Translate POSIX character classes (e.g. "[:alpha:]") into their
					# ASCII regex equivalents. Git supports these, but Python's `re` does
					# not, so passing them through verbatim builds a broken regex that
					# silently mismatches (and warns about a nested set).
					try:
						body = _BRACKET_TOKEN_REGEX.sub(
							lambda match: _sub_bracket_token(match, git=errors == 'git'),
							pattern[i:j - 1],
						)
					except _PosixClassError:
						# EDGE CASE: Git discards patterns with an invalid POSIX class.
						raise

					if is_expr_negated:
						# Negated expressions must also exclude the path separator. Preserve
						# literal ']' and '-' when inserting '/' ahead of them.
						if body.startswith((']', '-')):
							body = '\\' + body
						expr += '/'

					if not is_expr_negated:
						body = body.replace('/', '')
						if body.startswith(('^', ':', '.', '=')):
							# Hyperscan reads a leading ':', '.' or '=' as the start of a
							# POSIX class ("[:a:]") or collating element ("[.a.]", "[=a=]")
							# and rejects the regex. Escape it.
							# - TODO: Consider moving the escaping of the leading ':', ',',
							#   and '=' to a function in "_backends/_utils.py" because it's
							#   backend specific.
							body = '\\' + body

						if not body:
							raise _NeverMatchError()

					expr += body + ']'

					try:
						re.compile(expr)
					except re.error as e:  # Renamed to `re.PatternError` in 3.13.
						raise _RangeNotationError((
							f"Invalid range notation={pattern[i:j]!r} found in "
							f"pattern={pattern!r}."
						)) from e

					# Add regex bracket expression to regex result.
					regex += expr

					# Set i to one past the closing bracket.
					i = j

				else:
					# Failed to find closing bracket.
					if errors != 'legacy':
						# Treat invalid range notation as an error.
						raise _RangeNotationError((
							f"Invalid range notation={pattern[i:j]!r} found in {pattern=!r}."
						))
					else:
						# EDGE CASE: Previous versions of this library treated the opening
						# bracket as a literal instead of as an expression.
						regex += '\\['

			else:
				# Regular character, escape it for regex.
				regex += re.escape(char)

		if escape:
			# Trailing backslash found. According to the gitignore docs, this "is an
			# invalid pattern that never matches".
			raise _TrailingBackslashError()

		if atomic:
			regex = _atomize_stars(regex, star_starts)

		return regex


class GitIgnorePatternError(ValueError):
	"""
	The :class:`GitIgnorePatternError` class indicates an invalid gitignore
	pattern.
	"""
	pass


class _NeverMatchError(GitIgnorePatternError):
	"""
	Raised internally when a bracket expression contains only the path separator
	(slash).
	"""


class _PosixClassError(GitIgnorePatternError):
	"""
	Raised internally when a bracket expression contains an unknown or negated
	POSIX character class name. Git treats such a pattern as malformed.
	"""
	pass


class _RangeNotationError(GitIgnorePatternError):
	"""
	Raised internally when an invalid range notation was found in a gitignore
	pattern.
	"""
	pass


class _TrailingBackslashError(GitIgnorePatternError):
	"""
	Raised internally when a trailing backslash is found at the end of a gitignore
	pattern.
	"""
	pass
