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
	Union,  # Replaced by `X | Y` in 3.10.
	TypeVar,
	overload)

from pathspec.pattern import (
	Pattern,
	RegexPattern)

_END_ANCHOR_BYTES = re.compile(
	rb'\\.'
	rb'|\[\^?\]?(?:\\.|[^\]\\])*\]'
	rb'|\(\?>(?=\[\^/\]\*\?|\(\?s:\.\+\?/\)\?\?|\(\?s:\.\+\?\)/)',
	re.DOTALL,
)
"""
Regular expression to match an escaped character, a bracket expression, or the
start of an atomic group from a gitignore pattern.
"""

_END_ANCHOR_STR = re.compile(
	r'\\.'
	r'|\[\^?\]?(?:\\.|[^\]\\])*\]'
	r'|\(\?>(?=\[\^/\]\*\?|\(\?s:\.\+\?/\)\?\?|\(\?s:\.\+\?\)/)',
	re.DOTALL,
)
"""
Regular expression to match an escaped character, a bracket expression, or the
start of an atomic group from a gitignore pattern.
"""

_ASCII_FLAGS = int(re.ASCII)
"""
The compile flags that both engines satisfy by default because their character
classes and word boundaries are ASCII-only.

`re.ASCII` cannot be relied upon this way when it is combined with
`re.IGNORECASE`: the engines fold the case of Unicode characters that Python
would leave alone.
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


@overload
def translate_end_anchor(regex: str) -> str:
	...


@overload
def translate_end_anchor(regex: bytes) -> bytes:
	...


@overload
def translate_end_anchor(regex: Union[str, bytes]) -> Union[str, bytes]:
	...


def translate_end_anchor(regex: Union[str, bytes]) -> Union[str, bytes]:
	r"""
	Translate the regular expression syntax which RE2 and Hyperscan do not support.

	-	Python's strict end anchor (`\Z`) is spelled `\z`.

	-	The atomic groups from gitignore patterns become regular groups. They do not
		change what is matched, and neither engine backtracks. Any other atomic group
		is kept, and rejected by the engine, because it could change what is matched.

	*regex* (:class:`bytes` or :class:`str`) is the regular expression.

	Returns the translated regular expression (:class:`bytes` or :class:`str`).
	"""
	# Escaped backslashes are consumed as pairs, keeping literal `\Z` names
	# intact.
	if isinstance(regex, bytes):
		return _END_ANCHOR_BYTES.sub(_sub_end_anchor_bytes, regex)
	else:
		return _END_ANCHOR_STR.sub(_sub_end_anchor_str, regex)


def _sub_end_anchor_bytes(match: re.Match) -> bytes:
	"""
	Replaces a token matched by :data:`_END_ANCHOR_BYTES`.

	*match* (:class:`re.Match`) is the match object.

	Returns the string replacement (:class:`bytes`).
	"""
	val = match[0]
	if val == rb'\Z':
		return rb'\z'
	elif val == rb'(?>':
		return rb'(?:'
	else:
		return val


def _sub_end_anchor_str(match: re.Match) -> str:
	"""
	Replaces a token matched by :data:`_END_ANCHOR_STR`.

	*match* (:class:`re.Match`) is the match object.

	Returns the string replacement (:class:`str`).
	"""
	val = match[0]
	if val == r'\Z':
		return r'\z'
	elif val == r'(?>':
		return r'(?:'
	else:
		return val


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
