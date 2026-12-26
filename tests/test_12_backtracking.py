"""
This script tests that gitignore patterns with many wildcards do not cause
exponential backtracking, and that preventing it does not change what they
match.
"""

import itertools
import unittest
from unittest import (
	mock)

from pathspec import (
	GitIgnoreSpec,
	PathSpec)
from pathspec._backends._utils import (
	translate_atomic_groups)
from pathspec.patterns.gitignore import (
	base)
from pathspec.patterns.gitignore.basic import (
	GitIgnoreBasicPattern)
from pathspec.patterns.gitignore.spec import (
	GitIgnoreSpecPattern)

from .util import (
	require_backend)

PATTERN_CLASSES = (GitIgnoreBasicPattern, GitIgnoreSpecPattern)
"""
The gitignore pattern classes.
"""

# Each case is a pattern, a path that matches, and a path that must not match.
# The paths are long enough for the test to never finish with exponential
# backtracking.
SLOW_CASES = [
	('a/' + '**/b/' * 30 + 'c', 'a/' + 'b/' * 64 + 'c', 'a/' + 'b/' * 64 + 'd'),
	('**/a/' * 30 + 'b', 'a/' * 64 + 'b', 'a/' * 64 + 'c'),
	('*foo*bar' * 15, 'foobar' * 30, 'foobar' * 30 + 'x'),
	('/' + '*a*/' * 30 + 'b', 'aaaaaaaa/' * 30 + 'b', 'aaaaaaaa/' * 30 + 'c'),
	('**/*a*b*/' * 10 + 'c', 'aabb/' * 30 + 'c', 'aabb/' * 30 + 'd'),
	('a/' + '**\\/b/' * 30 + 'c', 'a/' + 'b/' * 64 + 'c', 'a/' + 'b/' * 64 + 'd'),
	('**\\/b/' + '**/b/' * 30 + 'c', 'b/' * 64 + 'c', 'b/' * 64 + 'd'),
]
"""
The cases which would take an exponential amount of time without atomic groups.
"""


def compile_both(factory, pattern):
	"""
	Compile the pattern with, and without, atomic groups.

	Returns the regular expressions (:class:`tuple` of :class:`re.Pattern`).
	"""
	atomic = factory(pattern).regex
	with mock.patch.object(base, '_HAS_ATOMIC_GROUPS', False):
		plain = factory(pattern).regex

	return (atomic, plain)


def get_result(regex, path):
	"""
	Get everything about the match that *pathspec* uses: whether the path matches,
	and whether it matches because of a parent directory.
	"""
	match = regex.search(path)
	return match and match.groupdict()


class BacktrackingTest(unittest.TestCase):
	"""
	The :class:`BacktrackingTest` class tests gitignore patterns with many
	wildcards.
	"""

	def assert_same_results(self, patterns, paths):
		"""
		Assert the patterns have the same results with and without atomic groups.
		"""
		changed = 0
		for factory in PATTERN_CLASSES:
			for pattern in patterns:
				atomic, plain = compile_both(factory, pattern)
				if atomic.pattern == plain.pattern:
					continue

				changed += 1
				for path in paths:
					if get_result(atomic, path) != get_result(plain, path):
						self.fail(f"{factory.__name__}: {pattern=} {path=}")

		if base._HAS_ATOMIC_GROUPS:
			self.assertGreater(changed, 0)

	def test_01_slow_patterns(self):
		"""
		Tests that patterns with many wildcards finish.
		"""
		if not base._HAS_ATOMIC_GROUPS:
			self.skipTest("requires atomic groups (Python 3.11+)")

		for factory in PATTERN_CLASSES:
			for pattern, match_path, other_path in SLOW_CASES:
				with self.subTest(factory=factory.__name__, pattern=pattern[:20]):
					regex = factory(pattern)
					self.assertIsNotNone(regex.match_file(match_path))
					self.assertIsNone(regex.match_file(other_path))

	def test_02_same_results_asterisks(self):
		"""
		Tests every short segment with multiple asterisks.
		"""
		patterns = [
			''.join(chars)
			for chars in itertools.product(['*', 'a', 'b', '?', '[!a]'], repeat=5)
			if chars.count('*') >= 2
		]
		names = [
			''.join(chars)
			for size in range(1, 6)
			for chars in itertools.product('ab', repeat=size)
		]
		self.assert_same_results(patterns, [*names, *(f"{x}/a" for x in names)])

	def test_02_same_results_double_asterisks(self):
		"""
		Tests every short pattern with multiple double-asterisks.
		"""
		patterns = [
			'/'.join(segs) + end
			for size in range(4, 7)
			for segs in itertools.product(['**', 'a', '*b*'], repeat=size)
			if segs.count('**') >= 2
			for end in ('', '/')
		]
		paths = [
			'/'.join(segs)
			for size in range(1, 7)
			for segs in itertools.product(['a', 'b'], repeat=size)
		]
		self.assert_same_results(patterns, paths)

	def test_02_same_results_escaped_slash(self):
		"""
		Tests double-asterisks with an escaped slash, which can match any number of
		segments, but not zero.
		"""
		pattern = 'a/**/b/**\\/c/**/d/**/e'
		for factory in PATTERN_CLASSES:
			with self.subTest(factory=factory.__name__):
				self.assertIsNotNone(factory(pattern).match_file('a/b/b/c/d/c/e'))

		patterns = [
			'/'.join(segs)
			for segs in itertools.product(['**', '**\\', 'a', 'b'], repeat=6)
			if segs[-1] != '**\\'
		]
		paths = [
			'/'.join(segs)
			for size in range(1, 7)
			for segs in itertools.product(['a', 'b'], repeat=size)
		]
		self.assert_same_results(patterns, [*paths, 'a//b', 'a/b//a', 'a///b/a'])

	def test_03_common_patterns(self):
		"""
		Tests that common patterns do not use atomic groups.
		"""
		for factory in PATTERN_CLASSES:
			for pattern in ('*.py', '*foo*', '*.egg-info*/', '**/foo/**/*.py', 'foo/**'):
				with self.subTest(factory=factory.__name__, pattern=pattern):
					self.assertNotIn('(?>', factory(pattern).regex.pattern)

	def test_04_backends(self):
		"""
		Tests that every backend supports the patterns.
		"""
		for backend in ('simple', 're2', 'hyperscan'):
			with self.subTest(backend=backend):
				require_backend(backend)
				if backend == 'simple' and not base._HAS_ATOMIC_GROUPS:
					self.skipTest("requires atomic groups (Python 3.11+)")

				for make_spec in (
					lambda x: PathSpec.from_lines('gitignore', [x], backend=backend),
					lambda x: GitIgnoreSpec.from_lines([x], backend=backend),
				):
					for pattern, match_path, other_path in [
						*SLOW_CASES,
						('a/**/b/**/b/**/c', 'a/x/b/x/b/x/c', 'a/x/b/x/c'),
						('*a*b*c', 'xaxbxc', 'xaxcxb'),
						(r'\(?>*a*b*c', '(?>xaxbxc', '(?:xaxbxc'),
						('[!(?>]*a*b*c', ':xaxbxc', '>xaxbxc'),
					]:
						spec = make_spec(pattern)
						self.assertTrue(spec.match_file(match_path), pattern)
						self.assertFalse(spec.match_file(other_path), pattern)

	def test_05_translate_atomic_groups(self):
		"""
		Tests that only the atomic groups from gitignore patterns are translated for
		RE2 and Hyperscan.
		"""
		for regex, expected in [
			(r'(?>[^/]*?a)[^/]*', r'(?:[^/]*?a)[^/]*'),
			(r'^(?>(?s:.+?/)??a/)', r'^(?:(?s:.+?/)??a/)'),
			(r'(?>a|ab)c', r'(?>a|ab)c'),
			(r'\(?>[^/]*?', r'\(?>[^/]*?'),
			(r'[^/(?>(?s:.+?/)??]', r'[^/(?>(?s:.+?/)??]'),
		]:
			with self.subTest(regex=regex):
				self.assertEqual(translate_atomic_groups(regex), expected)
				self.assertEqual(translate_atomic_groups(regex.encode()), expected.encode())
