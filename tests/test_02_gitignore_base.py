"""
This script tests :class:`._GitIgnoreBasePattern`, as well as shared behavior of
:class:`.GitIgnoreBasicPattern` and :class:`.GitIgnoreSpecPattern`.
"""

import unittest

from pathspec import (
	GitIgnoreSpec)
from pathspec.patterns.gitignore.base import (
	_BYTES_ENCODING,
	_GitIgnoreBasePattern)
from pathspec.patterns.gitignore.basic import (
	GitIgnoreBasicPattern)
from pathspec.patterns.gitignore.spec import (
	GitIgnoreSpecPattern)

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
