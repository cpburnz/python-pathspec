"""
This script tests that the 1.x backends match paths with a trailing newline (e.g.
lines read with ``list(open(...))``) the way the "simple" backend does in
v1.1.1: Python's ``$`` also matches before a newline at the end of the string.

The strict end anchor (``$`` -> ``\\Z``) is a 2.0 change (`Pull #152`_), so 1.x
keeps matching these paths. The "hyperscan" backend's ``$`` behaves like
Python's. The "re2" backend's ``$`` does not, so it also matches such a path
without the newline.

.. _`Pull #152`: https://github.com/cpburnz/python-pathspec/pull/152
"""

import re
import unittest

from pathspec import (
	GitIgnoreSpec,
	PathSpec,
	RegexPattern)
from pathspec.backend import (
	BackendNamesHint)

from .util import (
	require_backend)

BACKENDS: list[BackendNamesHint] = ['simple', 're2', 'hyperscan']
"""
The backends to test.
"""

CASES: list[tuple[str, str]] = [
	('*.txt', 'a.txt'),
	('foo', 'foo'),
	('foo', 'x/foo'),
	('/foo', 'foo'),
	('**/foo', 'x/foo'),
	('a/**/b', 'a/c/b'),
	('src/*.py', 'src/m.py'),
	('docs/**/*.md', 'docs/a/g.md'),
]
"""
Each pattern and a path it matches when the path has no trailing newline.
"""


class TrailingNewlineTest(unittest.TestCase):
	"""
	The :class:`TrailingNewlineTest` class tests paths with a trailing newline
	against end-anchored patterns.
	"""

	def test_01_gitignore_spec(self):
		"""
		Test :class:`.GitIgnoreSpec` matches paths with a trailing newline.
		"""
		for backend in BACKENDS:
			for pattern, path in CASES:
				with self.subTest(backend=backend, pattern=pattern, path=path):
					require_backend(backend)
					spec = GitIgnoreSpec.from_lines([pattern], backend=backend)
					self.assertTrue(spec.match_file(path))
					self.assertTrue(spec.match_file(f'{path}\n'))
					self.assertFalse(spec.match_file(f'{path}\n\n'))

	def test_02_pathspec(self):
		"""
		Test :class:`.PathSpec` matches paths with a trailing newline.
		"""
		for backend in BACKENDS:
			for pattern, path in CASES:
				with self.subTest(backend=backend, pattern=pattern, path=path):
					require_backend(backend)
					spec = PathSpec.from_lines('gitignore', [pattern], backend=backend)
					self.assertTrue(spec.match_file(path))
					self.assertTrue(spec.match_file(f'{path}\n'))
					self.assertFalse(spec.match_file(f'{path}\n\n'))

	def test_03_custom_dollar(self):
		"""
		Test a custom ``$`` matches before a final newline on every backend.
		"""
		for backend in BACKENDS:
			with self.subTest(backend=backend):
				require_backend(backend)
				spec = PathSpec([RegexPattern(re.compile(r'^foo$'), include=True)], backend=backend)
				self.assertTrue(spec.match_file('foo'))
				self.assertTrue(spec.match_file('foo\n'))
				self.assertFalse(spec.match_file('foo\n\n'))
				self.assertFalse(spec.match_file('foo\nbar'))

	def test_04_hyperscan_custom_end_anchor(self):
		"""
		Test the "hyperscan" backend passes a custom ``\\Z`` through unchanged.
		Hyperscan's ``\\Z`` also matches before a final newline, unlike Python's.
		"""
		require_backend('hyperscan')
		spec = PathSpec([RegexPattern(re.compile(r'^foo\Z'), include=True)], backend='hyperscan')
		self.assertTrue(spec.match_file('foo'))
		self.assertTrue(spec.match_file('foo\n'))
		self.assertFalse(spec.match_file('foo\nbar'))
