"""
This module provides private utility functions for backends.

WARNING: The *pathspec._backends* package is not part of the public API. Its
contents and structure are likely to change.
"""

import operator
import re
from collections.abc import (
	Iterable)
from functools import (
	reduce)
from typing import (
	Optional,  # Replaced by `X | None` in 3.10.
	Union,  # Replaced by `X | Y` in 3.10.
	TypeVar,
	overload)

from pathspec.pattern import (
	Pattern,
	RegexPattern)

_ASCII_FLAGS = int(re.ASCII)
"""
The compile flags that both engines satisfy by default because their character
classes and word boundaries are ASCII-only.

`re.ASCII` cannot be relied upon this way when it is combined with
`re.IGNORECASE`: the engines fold the case of Unicode characters that Python
would leave alone.
"""

_ATOMIC_GROUP_BYTES = re.compile(
	rb'\\.'
	rb'|\[\^?\]?(?:\\.|[^\]\\])*\]'
	rb'|\(\?>(?=\[\^/\]\*\?|\(\?s:\.\+\?/\)\?\?|\(\?s:\.\+\?\)/)',
	re.DOTALL,
)
"""
Regular expression to match an escaped character, a bracket expression, or the
start of an atomic group from a gitignore pattern.
"""

_ATOMIC_GROUP_STR = re.compile(
	r'\\.'
	r'|\[\^?\]?(?:\\.|[^\]\\])*\]'
	r'|\(\?>(?=\[\^/\]\*\?|\(\?s:\.\+\?/\)\?\?|\(\?s:\.\+\?\)/)',
	re.DOTALL,
)
"""
Regular expression to match an escaped character, a bracket expression, or the
start of an atomic group from a gitignore pattern.
"""

_NOOP_FLAGS = int(re.UNICODE | re.DEBUG)
r"""
The compile flags that need no translation.

-	`re.UNICODE` is implied for str patterns, and both engines match `\w`, `\d`,
	`\s`, and `\b` as ASCII regardless.

-	`re.DEBUG` only affects how Python compiles the expression.
"""

_TRANSLATABLE_FLAGS = [
	(int(re.IGNORECASE), 'i'),
	(int(re.MULTILINE), 'm'),
	(int(re.DOTALL), 's'),
]
"""
The compile flags that both RE2 and Hyperscan understand as global inline flags
at the start of an expression (`(?ims)`).

RE2 rejects `(?x)` (it has no verbose mode), and both engines reject `(?a)`,
`(?u)`, `(?U)`, and `(?L)`. Note that RE2 reads `(?U)` as *non-greedy*, which
is not what Python's `re.UNICODE` means.
"""

_INCOMPATIBLE_FLAGS = ~(
	_ASCII_FLAGS
	| _NOOP_FLAGS
	| reduce(operator.or_, [flag for flag, _letter in _TRANSLATABLE_FLAGS])
)
"""
The compile flags that the Hyperscan and RE2 backends do not support.
"""

SURROGATES_TO_PRIVATE_USE = {
	cp: 0x10F000 + (cp - 0xD800)
	for cp in range(0xD800, 0xE000)
}
"""
Maps each surrogate code point to a private-use code point (U+10F000 to
U+10F7FF). See :func:`encode_utf8`.
"""

TPattern = TypeVar("TPattern", bound=Pattern)


def encode_utf8(text: str) -> bytes:
	"""
	Encode the text as UTF-8 for a native backend. Surrogates are replaced with
	private-use characters because they cannot be encoded as UTF-8.

	Python decodes a file name which is not valid UTF-8 using surrogates (e.g.,
	:func:`os.fsdecode`). RE2 and Hyperscan only match valid UTF-8, so the original
	bytes cannot be restored. Each surrogate must still be matched as a single
	character. This must be used on both regular expressions and file paths so
	that they match each other.

	*text* (:class:`str`) is the regular expression or file path.

	Returns the encoded text (:class:`bytes`).
	"""
	try:
		return text.encode('utf8')
	except UnicodeEncodeError:
		# Surrogates should be rare.
		return text.translate(SURROGATES_TO_PRIVATE_USE).encode('utf8')


def enumerate_patterns(
	patterns: Iterable[TPattern],
	filter: bool,
	reverse: bool,
) -> list[tuple[int, TPattern]]:
	"""
	Enumerate the patterns.

	*patterns* (:class:`Iterable` of :class:`.Pattern`) contains the patterns.

	*filter* (:class:`bool`) is whether to remove no-op patterns (:data:`True`),
	or keep them (:data:`False`).

	*reverse* (:class:`bool`) is whether to reverse the pattern order
	(:data:`True`), or keep the order (:data:`True`).

	Returns the enumerated patterns (:class:`list` of :class:`tuple`).
	"""
	out_patterns = [
		(__i, __pat)
		for __i, __pat in enumerate(patterns)
		if not filter or __pat.include is not None
	]
	if reverse:
		out_patterns.reverse()

	return out_patterns


def is_native_compatible(pattern: Pattern) -> bool:
	"""
	Check whether a native backend can match the pattern faithfully. The pattern
	must be a :class:`.RegexPattern` and have compatible flags.

	*pattern* (:class:`.Pattern`) is the pattern.

	Returns the answer (:class:`bool`).
	"""
	if pattern.include is None:
		# Null patterns are never compiled by a backend.
		return True

	if not isinstance(pattern, RegexPattern):
		# Custom patterns can only be matched by calling them.
		return False

	match_file = pattern.match_file
	if (
		getattr(match_file, '__func__', None) is not RegexPattern.match_file
		or getattr(match_file, '__self__', None) is not pattern
	):
		# Recompiling the regex would bypass a custom matching implementation.
		return False

	regex = pattern.regex
	if not isinstance(regex, re.Pattern):
		# The pattern was not compiled by Python's *re* module. Its flags and
		# options are unknown, and only the simple backend can use it faithfully.
		return False

	return supports_regex_flags(regex.flags)


def resolve_gitignore_match(
	file_include: Optional[bool],
	file_index: int,
	dir_include: Optional[bool],
	dir_index: int,
) -> tuple[Optional[bool], Optional[int]]:
	"""
	Resolve the result of a :class:`~pathspec.gitignore.GitIgnoreSpec` match from
	the matched patterns, independent of the order the matches were produced in.

	*file_include* (:class:`bool` or :data:`None`) is the include of the last
	pattern matching by a file pattern.

	*file_index* (:class:`int`) is the index of the last pattern matching by a
	file pattern, or -1 for none.

	*dir_include* (:class:`bool` or :data:`None`) is the include of the last
	pattern matching by a directory pattern.

	*dir_index* (:class:`int`) is the index of the last pattern matching by a
	directory pattern, or -1 for none.

	Returns a :class:`tuple` containing whether to include the file
	(:class:`bool` or :data:`None`), and the index of the matched pattern
	(:class:`int` or :data:`None`).
	"""
	# The last pattern matching by a file pattern takes precedence over patterns
	# matching by a directory pattern, unless the last pattern matching by a
	# directory pattern comes after it and is an include. A directory that is
	# re-included (e.g., "!sub/") does not override an earlier file match.

	# A pattern can match by both its directory and file variants. Its file match
	# takes precedence over its own directory match.
	if dir_index > file_index and dir_include:
		return (dir_include, dir_index)
	elif file_index != -1:
		return (file_include, file_index)
	elif dir_index != -1:
		return (dir_include, dir_index)
	else:
		return (None, None)


def supports_regex_flags(flags: int) -> bool:
	"""
	Check whether a native backend can preserve the compile *flags*.

	*flags* (:class:`int`) is the flags of a compiled :class:`re.Pattern`.

	Returns the answer (:class:`bool`).
	"""
	if flags & _INCOMPATIBLE_FLAGS:
		return False

	if flags & re.ASCII and flags & re.IGNORECASE:
		return False

	return True


@overload
def translate_atomic_groups(regex: str) -> str:
	...


@overload
def translate_atomic_groups(regex: bytes) -> bytes:
	...


@overload
def translate_atomic_groups(regex: Union[str, bytes]) -> Union[str, bytes]:
	...


def translate_atomic_groups(regex: Union[str, bytes]) -> Union[str, bytes]:
	"""
	Translate the atomic groups from gitignore patterns to regular groups because
	RE2 and Hyperscan do not support them.

	This does not change what is matched, and neither engine backtracks. Any other
	atomic group is kept, and rejected by the engine, because it could change what
	is matched.

	*regex* (:class:`bytes` or :class:`str`) is the regular expression.

	Returns the regular expression (:class:`bytes` or :class:`str`).
	"""
	if isinstance(regex, bytes):
		return _ATOMIC_GROUP_BYTES.sub(
			lambda match: b'(?:' if match[0] == b'(?>' else match[0], regex,
		)
	else:
		return _ATOMIC_GROUP_STR.sub(
			lambda match: '(?:' if match[0] == '(?>' else match[0], regex,
		)


@overload
def translate_regex_flags(regex: str, flags: int) -> str:
	...


@overload
def translate_regex_flags(regex: bytes, flags: int) -> bytes:
	...


@overload
def translate_regex_flags(regex: Union[str, bytes], flags: int) -> Union[str, bytes]:
	...


def translate_regex_flags(
	regex: Union[str, bytes],
	flags: int,
) -> Union[str, bytes]:
	"""
	Prepend the global inline flags that a native backend understands.

	*regex* (:class:`bytes` or :class:`str`) is the regular expression.

	*flags* (:class:`int`) is the flags of the compiled :class:`re.Pattern`
	that *regex* came from. Only flags accepted by
	:func:`supports_regex_flags` may be translated.

	Returns the regular expression (:class:`bytes` or :class:`str`).
	"""
	letters = ''.join(
		letter
		for flag, letter in _TRANSLATABLE_FLAGS
		if flags & flag
	)
	if not letters:
		return regex

	prefix = f'(?{letters})'
	if isinstance(regex, bytes):
		return prefix.encode('ascii') + regex

	return prefix + regex
