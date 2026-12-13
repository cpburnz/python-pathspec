"""
This module provides common classes for the gitignore patterns.
"""

import re

from typing import (
	Literal)

from pathspec.pattern import (
	RegexPattern)
from pathspec._typing import (
	AnyStr,  # Removed in 3.18.
	assert_unreachable)

_BYTES_ENCODING = 'latin1'
"""
The encoding to use when parsing a byte string pattern.
"""


_BRACKET_RANGE_REGEX = re.compile(r'(\\\\|[^\\])-(\\\\|[^\\])', re.DOTALL)
"""
Matches a character range inside the body of a regex bracket expression
(groups 1 and 2). A literal backslash is already escaped (``\\\\``).
"""


def _has_ending_escape(pattern: str) -> bool:
	"""
	Determine whether there is an unpaired backslash ending the segment.

	*pattern* (:class:`str`) is the pattern segment.

	Returns whether there is an ending escape (:class:`bool`).
	"""
	return (len(pattern) - len(pattern.rstrip('\\'))) % 2 == 1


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
	Remove one line ending, then strip trailing whitespace from the pattern while
	considering that whitespace can be escaped.

	*pattern* (:class:`str`) is the pattern.

	Returns the modified pattern (:class:`str`).
	"""
	# Git removes the LF and one terminal CR before trimming spaces. The line
	# ending cannot be escaped.
	pattern = pattern.removesuffix('\n').removesuffix('\r')

	i = len(pattern) - 1
	if i == -1 or not pattern[i].isspace():
		# Fast path: pattern does not end with whitespace. Nothing to strip.
		return pattern

	# Scan past whitespace.
	i -= 1
	while i >= 0 and pattern[i].isspace():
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


def _sub_bracket_range(match: re.Match[str]) -> str:
	"""
	Translate a character range matched by :data:`_BRACKET_RANGE_REGEX`. A
	bracket expression cannot match a directory separator, so a range that spans
	it is split around it.

	*match* (:class:`re.Match`) is the match object.

	Returns the replacement string (:class:`str`).
	"""
	range_start, range_end = match.groups()
	if range_start[-1] < '/' < range_end[-1]:
		return f'{range_start}-.0-{range_end}'
	return match.group(0)


_STAR_3P = re.compile(r'\*\*\*+')
"""
Matches three or more asterisks.
"""


def _collapse_star_runs(segments: list[str]) -> list[str]:
	"""
	Replace each pattern segment that consists only of three or more asterisks
	(e.g., ``***``) with a double-asterisk (``**``). Git treats a run of multiple
	asterisks as a double-asterisk when it spans a whole path segment.

	*segments* (:class:`list` of :class:`str`) are the pattern segments.

	Returns the modified segments (:class:`list` of :class:`str`).
	"""
	return [_STAR_3P.sub('**', seg) for seg in segments]


class _GitIgnoreBasePattern(RegexPattern):
	"""
	.. warning:: This class is not part of the public API. It is subject to
		change.

	The :class:`_GitIgnoreBasePattern` class is the base implementation for a
	compiled gitignore pattern.
	"""

	# Keep the dict-less class hierarchy.
	__slots__ = ()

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

		if return_type is bytes:
			out_bytes = out_string.encode(_BYTES_ENCODING)
			return out_bytes  # type: ignore[return-value]
		else:
			return out_string  # type: ignore[return-value]

	@staticmethod
	def _translate_segment_glob(
		pattern: str,
		range_error: Literal['literal', 'raise'],
	) -> str:
		"""
		Translates the glob pattern to a regular expression. This is used in the
		constructor to translate a path segment glob pattern to its corresponding
		regular expression.

		*pattern* (:class:`str`) is the glob pattern.

		*range_error* (:class:`int`) is how to handle invalid range notation in the
		pattern:

		-	:data:`"literal"`: Invalid notation will be treated as a literal string.

		-	:data:`"raise"`: Invalid notation will cause a :class:`_RangeError` to be
			raised.

		Returns the regular expression (:class:`str`).
		"""
		# NOTE: This is derived from `fnmatch.translate()` and is similar to the
		# POSIX function `fnmatch()` with the `FNM_PATHNAME` flag set.

		escape = False
		regex = ''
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

				regex += '[^/]*'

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
				j = i

				# Pass bracket expression negation.
				if j < end and (pattern[j] == '!' or pattern[j] == '^'):
					j += 1

				# Pass first closing bracket if it is at the beginning of the
				# expression.
				if j < end and pattern[j] == ']':
					j += 1

				# Find closing bracket. Stop once we reach the end or find it.
				while j < end and pattern[j] != ']':
					j += 1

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

					if pattern[i] == '!':
						# Bracket expression needs to be negated.
						expr += '^'
						i += 1
					elif pattern[i] == '^':
						# POSIX declares that the regex bracket expression negation "[^...]"
						# is undefined in a glob pattern. Python's `fnmatch.translate()`
						# escapes the caret ('^') as a literal. Git supports the using a
						# caret for negation. Maintain consistency with Git because that is
						# the expected behavior.
						expr += '^'
						i += 1

					# Build regex bracket expression. Escape slashes so they are treated
					# as literal slashes by regex as defined by POSIX. A bracket expression
					# cannot match a directory separator, so remove it from any range that
					# spans it.
					body = _BRACKET_RANGE_REGEX.sub(
						_sub_bracket_range, pattern[i:j - 1].replace('\\', '\\\\'),
					)

					if expr == '[^':
						# Negated expressions must also exclude the directory separator.
						# Preserve literal ']' and '-' when inserting '/' ahead of them.
						if body.startswith((']', '-')):
							body = '\\' + body
						expr += '/'

					expr += body + ']'

					# Add regex bracket expression to regex result.
					regex += expr

					# Set i to one past the closing bracket.
					i = j

				else:
					# Failed to find closing bracket.
					if range_error == 'literal':
						# Treat opening bracket as a bracket literal instead of as an
						# expression.
						regex += '\\['
					elif range_error == 'raise':
						# Treat invalid range notation as an error.
						raise _RangeError((
							f"Invalid range notation={pattern[i:j]!r} found in pattern="
							f"{pattern!r}."
						))
					else:
						assert_unreachable(f"{range_error=!r} is invalid.")

			else:
				# Regular character, escape it for regex.
				regex += re.escape(char)

		if escape:
			raise ValueError((
				f"Escape character found with no next character to escape: {pattern!r}"
			))  # ValueError

		return regex


class GitIgnorePatternError(ValueError):
	"""
	The :class:`GitIgnorePatternError` class indicates an invalid gitignore
	pattern.
	"""
	pass


class _RangeError(GitIgnorePatternError):
	"""
	The :class:`_RangeError` class indicates an invalid range notation was found
	in a gitignore pattern.
	"""
	pass
