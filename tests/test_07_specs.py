"""
This script tests `PathSpec` and `GitIgnoreSpec`.
"""

from collections.abc import (
	Iterable,
	Iterator)
from pathlib import (
	Path)
from typing import (
	Any,
	Optional)  # Replaced by `X | None` in 3.10.
from unittest import (
	TestCase)

from pathspec.patterns.gitignore.basic import (
	GitIgnoreBasicPattern)
from pathspec._typing import (
	AnyStr,
	override)

from .test_02_gitignore_base import (
	BRACKET_LITERAL_CASES)
from .test_05_pathspec import (
	PathSpecMixin,
	SubTestContext)
from .test_06_gitignore import (
	GitIgnoreSpecMixin)


class SpecsMixin(PathSpecMixin, GitIgnoreSpecMixin):
	"""
	Provides utility methods for tests.
	"""

	# noinspection method-overriding
	@override
	def specs_from_lines(
		self,
		lines: Iterable[AnyStr],
		sub_params: Optional[dict[str, Any]] = None,
	) -> Iterator[SubTestContext[GitIgnoreBasicPattern]]:
		"""
		Parameterize `PathSpec.from_lines()` and `GitIgnoreSpec.from_lines()` for
		each backend and configuration to begin a subtest. This is used to test the
		behavior of every backend. Every backend should be tested when testing
		anything related to patterns.

		*lines* (:class:`Iterable` of :class:`str`) yields the lines.

		*sub_params* (:class:`dict`) contains additional parameters for the
		subtest.

		Yields each subtest context (:class:`SubTestContext`) for the
		:class:`PathSpec` or :class:`GitIgnoreSpec`.
		"""
		use_lines = list(lines)
		yield from PathSpecMixin.specs_from_lines(
			self, 'gitignore', use_lines, sub_params=sub_params,
		)
		# noinspection bad-return
		yield from GitIgnoreSpecMixin.specs_from_lines(
			self, use_lines, sub_params=sub_params,
		)

	# noinspection method-overriding
	@override
	def specs_from_lines_simple(
		self,
		lines: Iterable[AnyStr],
		sub_params: Optional[dict[str, Any]] = None,
	) -> Iterator[SubTestContext[GitIgnoreBasicPattern]]:
		"""
		Parameterize `PathSpec.from_lines()` and `GitIgnoreSpec.from_lines()` using
		only the simple backend to begin a subtest. This should be used to test
		behavior unrelated to backends and patterns.

		*lines* (:class:`Iterable` of :class:`str`) yields the lines.

		*sub_params* (:class:`dict`) contains additional parameters for the
		subtest.

		Yields each subtest context (:class:`SubTestContext`) for the
		:class:`PathSpec` or :class:`GitIgnoreSpec`.
		"""
		use_lines = list(lines)
		yield from PathSpecMixin.specs_from_lines_simple(
			self, 'gitignore', use_lines, sub_params=sub_params,
		)
		# noinspection bad-return
		yield from GitIgnoreSpecMixin.specs_from_lines_simple(
			self, use_lines, sub_params=sub_params,
		)


class BracketExprTest(SpecsMixin, TestCase):
	"""
	Tests bracket expressions.
	"""

	def test_01_sep(self):
		"""
		Test a bracket expression do not match directory separators.
		"""
		for line in [
			'a[!x]b',
			'a[.-0]b',
			'a[[:punct:]]b',
		]:
			for sub_test in self.specs_from_lines([
				line,
			], sub_params=dict(line=line)):
				with sub_test() as spec:
					for prefix in ['', 'dir/']:
						with self.subTest(line=line, spec=spec, prefix=prefix):
							self.assertTrue(spec.match_file(prefix + 'a.b'))
							self.assertFalse(spec.match_file(prefix + 'a/b'))

	def test_01_sep_negated(self):
		"""
		Test a negated bracket expression does match directory separators.
		"""
		for line in [
			'!a[!x]b',
			'!a[.-0]b',
			'!a[[:punct:]]b',
		]:
			for sub_test in self.specs_from_lines([
				'*',
				line,
			], sub_params=dict(line=line)):
				with sub_test() as spec:
					self.assertFalse(spec.match_file('a.b'))
					self.assertTrue(spec.match_file('a/b'))

	def test_02_prce(self):
		"""
		Test PCRE character classes are treated as normal characters.
		"""
		for line, char in [
			('[:alpha:]', 'p'),
			('[.a.]', '.'),
			('[=a=]', '='),
		]:
			for sub_test in self.specs_from_lines([
				line,
				f"x{line}",
			], sub_params=dict(char=char, line=line)):
				with sub_test() as spec:
					for path in [
						'a',
						char,
						'xa',
						f'x{char}',
						'dir/a',
					]:
						self.assertTrue(spec.match_file(path), path)

					for path in [
						'b',
						'xb',
						line,
					]:
						self.assertFalse(spec.match_file(path), path)


class BracketLiteralTest(SpecsMixin, TestCase):
	"""
	Tests literal regex set operators in gitignore bracket expressions.
	"""

	def test_1_literals(self):
		for line, matches, misses in BRACKET_LITERAL_CASES:
			for sub_test in self.specs_from_lines([
				line,
			], sub_params=dict(line=line)):
				with sub_test() as spec:
					for prefix in ['', 'docs/']:
						for paths, expected in [(matches, True), (misses, False)]:
							for path in paths:
								self.assertEqual(spec.match_file(prefix + path), expected, path)


class HyperscanDoubleShuftiBugTest(SpecsMixin, TestCase):
	"""
	Tests for the hyperscan double-shufti bug (issue #196).

	Vectorscan 5.4.12 (bundled by hyperscan 0.7.23 through 0.9.1) misses matches
	for short end-anchored literals when the database has more than one pattern
	and the path is long enough to use the double-shufti acceleration (about 14
	to 67 characters). A single pattern, or a short path, does not trigger it.
	Every backend is tested so the hyperscan backend is compared against the
	others.
	"""

	# Lengths of the leading part of the path. This covers the range that
	# triggers the bug, with a margin on both sides.
	LENGTHS = range(0, 100)

	def test_01_dir_file(self):
		"""
		Test an extension pattern matches a file in a long directory, with another
		pattern present.
		"""
		for sub_test in self.specs_from_lines([
			'*.o',
			'Makefile',
		]):
			with sub_test() as spec:
				missed = [
					n for n in self.LENGTHS if not spec.match_file('x' * n + '/a.o')
				]
				self.assertEqual(missed, [])

	def test_02_long_file(self):
		"""
		Test an extension pattern matches a long file name, with another pattern
		present.
		"""
		for sub_test in self.specs_from_lines([
			'*.o',
			'Makefile',
		]):
			with sub_test() as spec:
				missed = [n for n in self.LENGTHS if not spec.match_file('x' * n + '.o')]
				self.assertEqual(missed, [])

	def test_03_two_extensions(self):
		"""
		Test two extension patterns each match a file in a long directory.
		"""
		for sub_test in self.specs_from_lines([
			'*.a',
			'*.o',
		]):
			with sub_test() as spec:
				for ext in ['a', 'o']:
					missed = [
						n for n in self.LENGTHS
						if not spec.match_file('x' * n + '/f.' + ext)
					]
					self.assertEqual(missed, [], ext)

	def test_04_issue_example(self):
		"""
		Test the example from issue #196.
		"""
		for sub_test in self.specs_from_lines([
			'*.o',
			'Makefile',
		]):
			with sub_test() as spec:
				self.assertTrue(spec.match_file('src/components/widgets/a.o'))
				self.assertTrue(spec.match_file('src/components/widgets/Makefile'))
				self.assertFalse(spec.match_file('src/components/widgets/a.c'))


class MatchFilesTest(SpecsMixin, TestCase):
	"""
	Tests `PathSpec.match_files()`.
	"""

	def test_01_preserves_path_objects(self):
		"""
		Test that original path objects are preserved.
		"""
		files = [
			Path('a.txt'),
			Path('b.log'),
			Path('c.txt'),
			Path('a.txt'),
		]
		for sub_test in self.specs_from_lines_simple(['*.txt']):
			with sub_test() as spec:
				for negate, expected_files in [
					(False, [files[0], files[2], files[3]]),
					(True, [files[1]]),
				]:
					with self.subTest(negate=negate):
						matched_files = list(spec.match_files(files, negate=negate))
						self.assertEqual(matched_files, expected_files)
						for result_file, orig_file in zip(matched_files, expected_files):
							self.assertIs(result_file, orig_file)
