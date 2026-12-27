"""
This script tests :class:`._GitIgnoreBasePattern`, as well as shared behavior of
:class:`.GitIgnoreBasicPattern` and :class:`.GitIgnoreSpecPattern`.
"""

import re
import unittest
from itertools import (
	product)

from pathspec import (
	GitIgnoreSpec,
	PathSpec)
from pathspec.patterns.gitignore.base import (
	GitIgnorePatternError,
	_BYTES_ENCODING,
	_GitIgnoreBasePattern,
	_strip_trailing_ws)
from pathspec.patterns.gitignore.basic import (
	GitIgnoreBasicPattern)
from pathspec.patterns.gitignore.spec import (
	GitIgnoreSpecPattern)

from .util import (
	require_backend)

BS = '\\'
"""
Backslash character.
"""

TRAILING_WS_CASES: list[tuple[str, str]] = [
	('probe \n', 'probe'),
	('probe \r', 'probe'),
	('probe \r\n', 'probe'),
	('probe\n', 'probe'),
	('probe\r', 'probe'),
	('probe\r\n', 'probe'),
	('probe\\ \n', 'probe\\ '),
	('probe\\ \r', 'probe\\ '),
	('probe\\ \r\n', 'probe\\ '),
	('probe\\\n', 'probe\\'),
	('probe\\\r\n', 'probe\\'),
]
"""
Trailing whitespace test cases: the line, and the pattern after stripping. The
cases from master that keep a carriage return as part of the filename (#181)
are not on 1.x.
"""

TRAILING_WS_ESCAPE_CASES: list[tuple[str, str]] = [
	('probe\\ \n', 'probe '),
	('probe\\ \r\n', 'probe '),
	('probe\\  ', 'probe '),
	('probe\\\\ ', 'probe\\'),
	('probe\\\\\\ \n', 'probe\\ '),
	('probe\\\t', 'probe\t'),
]
"""
Escaped trailing whitespace test cases: the line, and the filename it matches.
Confirmed with git check-ignore (v2.43.0).
"""

BRACKET_INVALID_CASES: list[str] = [
	'[[:al:pha:]]',
]
"""
Bracket invalid test cases.
"""

BRACKET_LITERAL_CASES: list[tuple[str, list[str], list[str]]] = [
	('[[]draft].md', ['[draft].md'], ['draft.md', 'adraft].md']),
	('[[:]draft].md', ['[draft].md', ':draft].md'], ['draft.md', 'xdraft].md']),
	('[[:x].md', ['[.md', ':.md', 'x.md'], ['a.md', '[[:x].md']),
	('[a&&b].pdf', ['a.pdf', '&.pdf', 'b.pdf'], ['c.pdf', 'ab.pdf']),
	('[a||b].pdf', ['a.pdf', '|.pdf', 'b.pdf'], ['c.pdf', 'ab.pdf']),
	('[a~~b].pdf', ['a.pdf', '~.pdf', 'b.pdf'], ['c.pdf', 'ab.pdf']),
	('[![]draft].md', ['adraft].md'], ['[draft].md', 'draft.md']),
	('[!a&&b].pdf', ['c.pdf'], ['a.pdf', '&.pdf', 'b.pdf']),
	('[^a||b].pdf', ['c.pdf'], ['a.pdf', '|.pdf', 'b.pdf']),
	('[!a~~b].pdf', ['c.pdf'], ['a.pdf', '~.pdf', 'b.pdf']),
	('[[:digit:]&&a-c].pdf', ['0.pdf', '&.pdf', 'b.pdf'], ['d.pdf', 'x.pdf']),
	(r'[\[\&\|\~].pdf', ['[.pdf', '&.pdf', '|.pdf', '~.pdf'], ['a.pdf']),
	('[--0].pdf', ['-.pdf', '..pdf', '0.pdf'], ['1.pdf', '/.pdf']),
	('[a-c--].pdf', ['a.pdf', 'c.pdf', '-.pdf'], ['d.pdf', '+.pdf']),
	('[!a-c--].pdf', ['d.pdf', '+.pdf'], ['a.pdf', 'c.pdf', '-.pdf']),
	('[a-c--e].pdf', ['a.pdf', '-.pdf', '..pdf', 'e.pdf'], ['f.pdf', '+.pdf']),
]
"""
Bracket literal test cases.
"""

BRACKET_SEP_CASES: list[tuple[str, list[str], list[str]]] = [
	('[a/b].txt', ['a.txt', 'b.txt'], ['c.txt', 'dir/a.txt', 'a/b.txt']),
	('[[:x/].txt', ['[.txt', ':.txt', 'x.txt'], ['dir/x.txt', 'a.txt']),
	('[a/b].txt/', ['a.txt/', 'a.txt/file'], ['a.txt', 'dir/a.txt/file']),
	('dir/[a/b].txt', ['dir/a.txt', 'dir/b.txt'], ['a.txt', 'deep/dir/a.txt']),
	('/[a/b].txt', ['a.txt', 'b.txt'], ['dir/a.txt', 'a/b.txt']),
	('x[/0]y', ['x0y'], ['x/y', 'dir/x0y']),
	('x[.-/]y', ['x.y'], ['x/y', 'x0y']),
	('x[/-0]y', ['x0y'], ['x/y', 'x.y']),
	('x[!/]y', ['xay', 'x0y'], ['x/y', 'dir/xay']),
	('x[^/]y', ['xay', 'x0y'], ['x/y', 'dir/xay']),
	('x[/]y', [], ['x/y', 'xay']),
	('x[/^a]y', ['x^y', 'xay'], ['xby', 'x/y', 'dir/xay']),
	(r'\[a/b].txt', ['[a/b].txt'], ['a.txt', 'b.txt']),
	(r'\\[a/b].txt', [r'\a.txt', r'\b.txt'], ['a.txt', r'dir/\a.txt']),
	(r'[a\/].txt', ['a.txt'], ['dir/a.txt', 'a/.txt']),
	('[[:alpha:]/].txt', ['a.txt', 'b.txt'], ['0.txt', 'dir/a.txt']),
	('[]a/].txt', ['].txt', 'a.txt'], ['b.txt', 'dir/a.txt']),
	('a[!x]b', ['a.b', 'a0b', 'dir/a.b', 'dir/a0b'], ['a/b', 'dir/a/b']),
	('a[^x]b', ['a.b', 'a0b', 'dir/a.b', 'dir/a0b'], ['a/b', 'dir/a/b']),
	('a[!]-]b', ['a.b', 'a0b', 'dir/a.b', 'dir/a0b'], ['a/b', 'dir/a/b']),
	('a[!-x]b', ['a.b', 'a0b', 'dir/a.b', 'dir/a0b'], ['a/b', 'dir/a/b']),
	('a[.-0]b', ['a.b', 'a0b', 'dir/a.b', 'dir/a0b'], ['a/b', 'dir/a/b']),
	(r'a[\.-\0]b', ['a.b', 'a0b', 'dir/a.b', 'dir/a0b'], ['a/b', 'dir/a/b']),
	('a[!0-9]b', ['a.b', 'axb', 'dir/a.b', 'dir/axb'], ['a/b', 'dir/a/b']),
	('a[[:punct:]]b', ['a.b', 'a!b', 'dir/a.b', 'dir/a!b'], ['a/b', 'dir/a/b']),
	('a[[:graph:]]b', ['a.b', 'a0b', 'dir/a.b', 'dir/a0b'], ['a/b', 'dir/a/b']),
	('a[[:print:]]b', ['a.b', 'a b', 'dir/a.b', 'dir/a b'], ['a/b', 'dir/a/b']),
	('a[[:digit:].]b', ['a.b', 'a0b', 'dir/a.b', 'dir/a0b'], ['a/b', 'dir/a/b']),
]
"""
Bracket separator test cases.
"""

STAR_RUN_CASES: list[tuple[str, list[str], list[str]]] = [
	('***/x', ['x', 'a/x', 'a/b/x'], ['xx', 'a/xx']),
	('****/x', ['x', 'a/x', 'a/b/x'], ['xx',]),
	('a/***', ['a/b', 'a/b/c'], ['a', 'b/a', 'b/a/c']),
	('a/***/b', ['a/b', 'a/x/b', 'a/x/y/b'], ['a/x', 'b/x/b']),
	('***', ['a', 'a/b', 'a/b/c'], []),
	# A run of asterisks inside a segment is a single asterisk, which does not
	# match a slash.
	('a**b', ['ab', 'axb', 'axxb'], ['a/b', 'a/x/b']),
	('a***b', ['ab', 'axb', 'axxb'], ['a/b', 'a/x/b']),
	('a***', ['a', 'ab', 'abc', 'q/a'], ['b', 'ba', 'xab']),
	('***b', ['b', 'ab', 'x/xb'], ['a', 'ba', 'abc']),
	('a***b***c', ['abc', 'abxc', 'axbxc'], ['ab', 'axc', 'a/b/c']),
	('***a***', ['a', 'ab', 'ba', 'xab'], ['b', 'x', 'b/x/b']),
	('x/***b', ['x/b', 'x/ab', 'x/xb'], ['b', 'q/x/b', 'x/y']),
	('***b/c', ['ab/c', 'xb/c'], ['q/xb/c', 'b/a/c']),
	# An escaped asterisk is literal and is not part of a run.
	(r'a\***b', ['a*b', 'a*xb'], ['ab', 'axb']),
	(r'a***\*b', ['a*b'], ['ab', 'axb']),
	(r'\***', ['*', '*x'], ['x', 'x*']),
	# A question mark between asterisks still requires one character.
	('a*?*b', ['axb', 'axxb', 'abb'], ['ab', 'a/b']),
]
"""
Each case is (pattern, paths that Git matches, paths that Git does not match).
Git's wildmatch treats a run of asterisks that spans a whole path segment as a
single globstar (``**``).
"""


class GitIgnoreBasePatternTest(unittest.TestCase):
	"""
	The :class:`GitIgnoreBasePatternTest` class tests the :class:`_GitIgnoreBasePattern`
	implementation.
	"""

	def test_01_escape_bytes(self):
		"""
		Test escaping binary strings.
		"""
		byte_to_escaped = {__b: b'\\' + __b for __b in (
			__c.encode(_BYTES_ENCODING) for __c in '\\[]!*#? '
		)}
		byte_to_escaped.update((__b, b'\\' + __b) for __b in (
			__c.encode(_BYTES_ENCODING) for __c in '\t\v\f\x1c\x1d\x1e\x1f\x85\xa0'
		))
		byte_to_escaped[b'\r'] = b'[\r]'
		for char_ord in range(256):
			char_byte = chr(char_ord).encode(_BYTES_ENCODING)
			escape_val = _GitIgnoreBasePattern.escape(char_byte)
			expect_val = byte_to_escaped.get(char_byte, char_byte)
			self.assertEqual(escape_val, expect_val)

	def test_01_escape_str(self):
		"""
		Test escaping unicode strings.
		"""
		char_to_escaped = {__c: f"\\{__c}" for __c in '\\[]!*#? '}
		char_to_escaped.update((__c, f"\\{__c}") for __c in '\t\v\f\x1c\x1d\x1e\x1f')
		char_to_escaped['\r'] = '[\r]'
		for char_ord in range(128):
			char = chr(char_ord)
			escape_val = _GitIgnoreBasePattern.escape(char)
			expect_val = char_to_escaped.get(char, char)
			self.assertEqual(escape_val, expect_val)

	def test_02_strip_trailing_ws_1_even_bs(self):
		"""
		Tests that trailing spaces preceded by an even number of backslashes is
		unescaped and stripped.
		"""
		for n in (0, 2, 4):
			with self.subTest(n=n):
				bs = BS*n
				ws = ' '*n
				val = _strip_trailing_ws(f' foo{bs}{ws}')
				self.assertEqual(val, f' foo{bs}')

	def test_02_strip_trailing_ws_2_odd_bs(self):
		"""
		Tests that trailing spaces preceded by an odd number of backslashes is
		escaped and stripped.
		"""
		for n in (0, 1, 3):
			with self.subTest(n=n):
				bs = BS*n
				ws = ' '*n
				val = _strip_trailing_ws(f' foo{bs}{ws}')
				self.assertEqual(val, f' foo{bs}{ws[:1]}')

	def test_02_strip_trailing_ws_3_v1_whitespace(self):
		"""
		Unescaped trailing whitespace other than spaces is still stripped on 1.x,
		as in v1.1.1 (Git keeps it as part of the filename; see #150 and #181).
		An escaped whitespace character is kept.
		"""
		for wc, ending in product(
			['\t', '\v', '\f', '\xa0', '\r'],
			['', ' ', '\n', '\r\n', ' \n'],
		):
			with self.subTest(wc=wc, ending=ending):
				self.assertEqual(_strip_trailing_ws(f'foo{wc}{ending}'), 'foo')
				# A final CR is the line ending, which cannot be escaped.
				is_line_end = wc == '\r' and ending in ('', '\n')
				self.assertEqual(
					_strip_trailing_ws(f'foo{BS}{wc}{ending}'),
					f'foo{BS}' if is_line_end else f'foo{BS}{wc}',
				)


class BracketLiteralTest(unittest.TestCase):
	"""
	Tests literal characters in gitignore bracket expressions.
	"""

	def test_1_literals(self):
		for factory, (line, matches, misses) in product(
			(GitIgnoreBasicPattern, GitIgnoreSpecPattern), BRACKET_LITERAL_CASES,
		):
			with self.subTest(f=factory.__name__, p=line):
				pattern = factory(line)

				for paths, expected in [(matches, True), (misses, False)]:
					for path in paths:
						self.assertEqual(
							bool(pattern.match_file(path)),
							expected, path,
						)

	def test_2_invalid(self):
		"""
		Test an invalid POSIX class. The spec pattern discards it like Git. The basic
		pattern raises an error (like ``errors='legacy'`` on 2.x).
		"""
		for line in BRACKET_INVALID_CASES:
			with self.subTest(p=line):
				pattern = GitIgnoreSpecPattern(line)
				self.assertIsNone(pattern.regex)

				with self.assertRaises(GitIgnorePatternError):
					GitIgnoreBasicPattern(line)


class BracketRangeTest(unittest.TestCase):
	"""
	Tests ranges in gitignore bracket expressions.
	"""

	def test_1_reverse_1_match(self):
		"""
		Test reversed ranges. The spec pattern matches only the start character,
		the same as Git.
		"""
		cases: list[tuple[str, list[str], list[str]]] = [
			('[z-a]', ['z'], ['a', 'b', 'y']),
			('a[z-a]', ['az'], ['aa', 'ab', 'z']),
			('[az-a]', ['a', 'z'], ['b', 'y']),
			('[!z-a]', ['a', 'b'], ['z']),
			('[z-\\a]', ['z'], ['a', '\\']),
			('[z-/]', ['z'], ['a', '.']),
			('[a-[:alpha:]]', ['a]', ':]', 'l]'], ['a', 'b]', '[]']),
		]

		for raw_pattern, positives, negatives in cases:
			with self.subTest(p=raw_pattern):
				pattern = GitIgnoreSpecPattern(raw_pattern)
				for path in positives:
					self.assertTrue(pattern.match_file(path), path)

				for path in negatives:
					self.assertFalse(pattern.match_file(path), path)

	def test_1_reverse_2_no_match(self):
		"""
		Test reversed ranges that never match. The spec pattern discards them, the
		same as Git.
		"""
		for raw_pattern in [
			'[/-.]',
		]:
			with self.subTest(p=raw_pattern):
				pattern = GitIgnoreSpecPattern(raw_pattern)
				self.assertIsNone(pattern.regex)

	def test_1_reverse_3_re_error(self):
		"""
		Test that the basic pattern keeps raising :exc:`re.error` for a reversed
		range on 1.x, even next to a POSIX class.
		"""
		for raw_pattern in [
			'[z-a]',
			'a[z-a]',
			'[az-a]',
			'[!z-a]',
			'[z-\\a]',
			'[z-/]',
			'[a-[:alpha:]]',
			'[/-.]',
			'[z-5[:foo:]]',
			'[[:foo:]z-a]',
			'[x-[:alpha:]]',
			'[]-[:digit:]]',
			'[z-[:^alpha:]]',
			'[z-[:bogus:]]',
		]:
			with self.subTest(p=raw_pattern):
				with self.assertRaises(re.error):
					GitIgnoreBasicPattern(raw_pattern)

	def test_2_parse_1_valid(self):
		"""
		Test how valid ranges are parsed, including where they end and whether a
		'-' is literal.
		"""
		cases: list[tuple[str, list[str], list[str]]] = [
			# A '-' at the start or end of the expression is literal.
			('[-a]', ['a', '-'], ['b']),
			('[a-]', ['a', '-'], ['b']),
			# A '-' after a range is literal.
			('[a-c-e]', ['b', '-', 'e'], ['d']),
			# A '-' at the start or end is literal next to a POSIX class.
			('[[:digit:]-]', ['5', '-'], ['a']),
			('[-[:digit:]]', ['5', '-'], ['a']),
			# POSIX classes can be next to each other.
			('[[:alpha:][:digit:]]', ['a', 'Z', '5'], ['-', '[']),
			# A leading ']' can start a range.
			('[]-a]', [']', '^', 'a'], ['b']),
			# A range can end with an escaped character.
			('[#-\\]]', ['#', 'A', ']'], ['^']),
			# An escaped character can start a range.
			('[\\#-%]', ['#', '$', '%'], ['&']),
			# A range can end with '[' if it does not look like a POSIX class.
			('[#-[:x]', ['#', 'A', ':', 'x'], ['b', '[:x]']),
			# An escaped '-' next to a POSIX class is literal.
			('[a\\-[:digit:]]', ['a', '-', '5'], ['b', '\\']),
		]

		for factory, (raw_pattern, positives, negatives) in product(
			(GitIgnoreBasicPattern, GitIgnoreSpecPattern), cases,
		):
			with self.subTest(f=factory.__name__, p=raw_pattern):
				pattern = factory(raw_pattern)
				for path in positives:
					self.assertTrue(pattern.match_file(path), path)

				for path in negatives:
					self.assertFalse(pattern.match_file(path), path)

	def test_2_parse_2_invalid(self):
		"""
		Test a POSIX class on either side of a range '-', which is invalid notation
		(like ``[\\d-z]`` in Python's :mod:`re`). The spec pattern matches the way
		Git does. The basic pattern raises an error (like ``errors='legacy'`` on
		2.x).
		"""
		cases: list[tuple[str, list[str], list[str]]] = [
			# A POSIX class after a '-'. Git treats the '[' as the end of the range,
			# followed by literal characters.
			('[#-[:alpha:]', ['#', ':', 'A', 'l'], ['b', '[:alpha:]']),
			('[#-[:alpha:]-z]', ['A-z]', 'l-z]'], ['A', 'b', ']']),
			('[.-[:bogus:]]', ['A]', 'b]', '.]'], ['[.-[:bogus:]]', 'z]', 'A']),
			# A POSIX class before a '-'. Git treats the '-' as a literal.
			('[[:digit:]-z]', ['5', '-', 'z'], ['b']),
			('[[:digit:]--]', ['0', '-'], ['a', '+']),
			('[[:alpha:]-#]', ['a', '-', '#'], ['5', '$']),
			# A POSIX class on both sides of a '-'.
			('[[:alpha:]-[:digit:]]', ['a', '5', '-'], ['[', '+']),
			# A POSIX class after a literal '-'.
			('[a-c-[:digit:]]', ['a', 'c', '-', '5'], ['d', ':']),
			# A range ending with '-' before a POSIX class.
			('[#--[:digit:]]', ['#', '$', '-', '5'], ['.', 'a']),
		]

		for raw_pattern, positives, negatives in cases:
			with self.subTest(p=raw_pattern):
				pattern = GitIgnoreSpecPattern(raw_pattern)
				for path in positives:
					self.assertTrue(pattern.match_file(path), path)

				for path in negatives:
					self.assertFalse(pattern.match_file(path), path)

				with self.assertRaises(GitIgnorePatternError):
					GitIgnoreBasicPattern(raw_pattern)


class BracketSeparatorTest(unittest.TestCase):
	"""
	Tests path separators (slash) in gitignore bracket expressions.
	"""

	def test_1_patterns(self):
		for factory, (line, included, excluded) in product(
			(GitIgnoreBasicPattern, GitIgnoreSpecPattern), BRACKET_SEP_CASES,
		):
			with self.subTest(f=factory.__name__, p=line):
				pattern = factory(line)
				for path in included + excluded:
					self.assertEqual(
						bool(pattern.match_file(path)),
						path in included,
						path,
					)

	def test_2_negated_rule(self):
		for backend in ('simple', 're2', 'hyperscan'):
			with self.subTest(backend=backend):
				require_backend(backend)
				spec = GitIgnoreSpec.from_lines(['*.txt', '![a/b].txt'], backend=backend)
				self.assertFalse(spec.match_file('a.txt'))
				self.assertFalse(spec.match_file('b.txt'))
				self.assertTrue(spec.match_file('c.txt'))
				self.assertTrue(spec.match_file('dir/a.txt'))

	def test_2_noop(self):
		"""
		Test that a bracket expression containing only slashes is a null pattern,
		matching Git.
		"""
		for factory, line in product((GitIgnoreBasicPattern, GitIgnoreSpecPattern), [
			'[/]',
			'x[/-/]y',
			'![/]',
			'dir[/]/',
		]):
			with self.subTest(f=factory.__name__, p=line):
				pattern = factory(line)
				self.assertIsNone(pattern.regex)

	def test_3_backends(self):
		for backend in ('simple', 're2', 'hyperscan'):
			with self.subTest(backend=backend):
				require_backend(backend)
				for line, included, excluded in BRACKET_SEP_CASES:
					for spec in [
						GitIgnoreSpec.from_lines([line], backend=backend),
						PathSpec.from_lines('gitignore', [line], backend=backend),
					]:
						with self.subTest(p=line, spec=type(spec)):
							self.assertEqual(set(spec.match_files(included + excluded, separators=())), set(included))


class StarRunTest(unittest.TestCase):
	"""
	Tests asterisk runs against Git's behavior.
	"""

	def test_pattern_classes(self):
		"""
		Tests that both gitignore pattern classes treat a segment of asterisks
		like a double-asterisk.
		"""
		for factory in (GitIgnoreBasicPattern, GitIgnoreSpecPattern):
			for line, matches, misses in STAR_RUN_CASES:
				with self.subTest(factory=factory.__name__, line=line):
					pattern = factory(line)
					for path in matches:
						self.assertTrue(pattern.match_file(path), path)
					for path in misses:
						self.assertFalse(pattern.match_file(path), path)

	def test_gitignore_spec(self):
		"""
		Tests that :class:`.GitIgnoreSpec` matches the same paths as Git.
		"""
		for line, matches, misses in STAR_RUN_CASES:
			with self.subTest(line=line):
				spec = GitIgnoreSpec.from_lines([line])
				for path in matches:
					self.assertTrue(spec.match_file(path), path)
				for path in misses:
					self.assertFalse(spec.match_file(path), path)


class TrailingWsTest(unittest.TestCase):
	"""
	Tests trailing whitespace stripping against Git's behavior.
	"""

	def test_1_line_ending_before_spaces(self):
		for line, expected in TRAILING_WS_CASES:
			with self.subTest(line=line):
				self.assertEqual(_strip_trailing_ws(line), expected)

	def test_2_pattern_matching(self):
		for factory, (line, filename) in product(
			(GitIgnoreBasicPattern, GitIgnoreSpecPattern), TRAILING_WS_ESCAPE_CASES,
		):
			with self.subTest(f=factory.__name__, p=line):
				pattern = factory(line)
				self.assertIsNotNone(pattern.match_file(filename), filename)
				self.assertIsNone(pattern.match_file('probe'))

	def test_3_escape(self):
		"""
		Test that escaping a filename with trailing whitespace other than spaces and
		carriage returns keeps it, so the escaped pattern still matches the file.
		This is only needed on 1.x, which strips it from patterns. The escaped
		patterns are confirmed with git check-ignore (v2.56.1).
		"""
		for factory, (name, escaped), ending in product(
			(GitIgnoreBasicPattern, GitIgnoreSpecPattern),
			[
				('foo\t', 'foo\\\t'),
				('foo\v', 'foo\\\v'),
				('foo\f', 'foo\\\f'),
				('foo\x1c', 'foo\\\x1c'),
				('foo\x85', 'foo\\\x85'),
				('foo\xa0', 'foo\\\xa0'),
				('foo\u3000', 'foo\\\u3000'),
				('foo\t\t', 'foo\t\\\t'),
				('foo \t', 'foo \\\t'),
				('foo\t ', 'foo\t\\ '),
				('foo\r\t', 'foo\r\\\t'),
				('foo\\\t', 'foo\\\\\\\t'),
				('\t', '\\\t'),
			],
			['', '\n', '\r\n'],
		):
			with self.subTest(f=factory.__name__, name=name, ending=ending):
				self.assertEqual(factory.escape(name), escaped)
				pattern = factory(escaped + ending)
				self.assertTrue(pattern.match_file(name))
				self.assertIsNone(pattern.match_file(name[:-1] or 'x'))

	def test_4_escape_bytes(self):
		"""
		Test that escaping a binary filename which ends with a byte that is Latin-1
		whitespace keeps it. The bytes are not interpreted as UTF-8. The escaped
		patterns are confirmed with git check-ignore (v2.56.1).
		"""
		for factory, (name, escaped), ending in product(
			(GitIgnoreBasicPattern, GitIgnoreSpecPattern),
			[
				(b'foo\t', b'foo\\\t'),
				(b'foo\x85', b'foo\\\x85'),
				(b'foo\xa0', b'foo\\\xa0'),
				(b'foo\xc3\x85', b'foo\xc3\\\x85'),
				(b'foo\xc3\xa0', b'foo\xc3\\\xa0'),
			],
			[b'', b'\n', b'\r\n'],
		):
			with self.subTest(f=factory.__name__, name=name, ending=ending):
				self.assertEqual(factory.escape(name), escaped)
				pattern = factory(escaped + ending)
				self.assertTrue(pattern.match_file(name))
				self.assertIsNone(pattern.match_file(name[:-1]))
