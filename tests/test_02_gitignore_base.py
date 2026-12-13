"""
This script tests :class:`._GitIgnoreBasePattern`, as well as shared behavior of
:class:`.GitIgnoreBasicPattern` and :class:`.GitIgnoreSpecPattern`.
"""

import unittest
from itertools import (
	product)

from pathspec import (
	GitIgnoreSpec,
	PathSpec)
from pathspec.patterns.gitignore.base import (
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

BRACKET_SEP_CASES: list[tuple[str, list[str], list[str]]] = [
	('a[!x]b', ['a.b', 'a0b', 'dir/a.b', 'dir/a0b'], ['a/b', 'dir/a/b']),
	('a[^x]b', ['a.b', 'a0b', 'dir/a.b', 'dir/a0b'], ['a/b', 'dir/a/b']),
	('a[!]-]b', ['a.b', 'a0b', 'dir/a.b', 'dir/a0b'], ['a/b', 'dir/a/b']),
	('a[!-x]b', ['a.b', 'a0b', 'dir/a.b', 'dir/a0b'], ['a/b', 'dir/a/b']),
	('a[.-0]b', ['a.b', 'a0b', 'dir/a.b', 'dir/a0b'], ['a/b', 'dir/a/b']),
	('a[!0-9]b', ['a.b', 'axb', 'dir/a.b', 'dir/axb'], ['a/b', 'dir/a/b']),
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
