"""
This script tests `PathSpec` and `GitIgnoreSpec`.
"""

import re
from collections.abc import (
	Iterable,
	Iterator)
from pathlib import (
	Path)
from typing import (
	Any,
	Optional)  # Replaced by `X | None` in 3.10.
from unittest import (
	TestCase,
	mock)

from pathspec import (
	GitIgnoreSpec,
	PathSpec)
from pathspec.pattern import (
	RegexPattern)
from pathspec.patterns.gitignore.basic import (
	GitIgnoreBasicPattern)
from pathspec._backends.hyperscan._base import (
	compat_convert_utf8)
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
from .util import (
	require_backend)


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


class BytesPatternTest(TestCase):
	"""
	The :class:`BytesPatternTest` class tests that specs do not support bytes
	patterns. File paths are always str, and there is no reliable way to determine
	the encoding of the patterns.
	"""

	def test_1_fail(self):
		"""
		Test that every backend rejects bytes patterns.
		"""
		for backend in ('hyperscan', 're2', 'simple'):
			for spec_class in (GitIgnoreSpec, PathSpec):
				for lines in ([b'*.txt'], [b'# comment', b'', b'!/a/b/'], ['caf\xE9.txt'.encode('utf8')]):
					with self.subTest(backend=backend, lines=lines, spec_class=spec_class):
						require_backend(backend)
						with self.assertRaisesRegex(TypeError, "is a bytes pattern"):
							spec_class.from_lines('gitignore', lines, backend=backend)

	def test_2_null_patterns(self):
		"""
		Test that bytes lines without a pattern are allowed.
		"""
		for backend in ('hyperscan', 're2', 'simple'):
			for spec_class in (GitIgnoreSpec, PathSpec):
				with self.subTest(backend=backend, spec_class=spec_class):
					require_backend(backend)
					spec = spec_class.from_lines('gitignore', [b'# comment', b''], backend=backend)
					self.assertFalse(spec.match_file('a.txt'))

	def test_3_decoded_lines(self):
		"""
		Test that bytes lines can be used when the pattern factory decodes them.
		"""
		def factory(line: bytes) -> GitIgnoreBasicPattern:
			return GitIgnoreBasicPattern(line.decode('utf8'))

		for backend in ('hyperscan', 're2', 'simple'):
			with self.subTest(backend=backend):
				require_backend(backend)
				spec = PathSpec.from_lines(factory, ['caf\xE9.txt'.encode('utf8')], backend=backend)
				self.assertTrue(spec.match_file('caf\xE9.txt'))

	def test_4_custom_match(self):
		"""
		Test that a pattern with its own matching can use a bytes regex.
		"""
		class EncodedPattern(RegexPattern):
			def match_file(self, file):
				return super().match_file(file.encode('utf8'))

		pattern = EncodedPattern(re.compile(b'caf\xC3\xA9'), include=True)
		for spec_class in (GitIgnoreSpec, PathSpec):
			for backend in ('best', 'simple'):
				with self.subTest(backend=backend, spec_class=spec_class):
					spec = spec_class([pattern], backend=backend)
					self.assertTrue(spec.match_file('caf\xE9.txt'))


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


class HyperscanUtf8Test(SpecsMixin, TestCase):
	"""
	Tests for non-ASCII (multibyte UTF-8) characters in patterns.

	Hyperscan before 0.9.1 on Linux rejects a regex containing a multibyte UTF-8
	character ("Expression is not valid UTF-8"). For those versions, the
	hyperscan backends convert non-ASCII characters to ``\\x{...}`` escapes with
	:func:`compat_convert_utf8` (see
	<https://github.com/darvid/python-hyperscan/issues/274>). Every backend is
	tested so the hyperscan backend is compared against the others.
	"""

	CASES: list[tuple[list[str], list[str], list[str]]] = [
		# (lines, paths that match, paths that do not match)
		# 2-byte character.
		(['café.txt'], ['café.txt', 'docs/café.txt'], ['cafe.txt', 'café.txt.bak']),
		# 3-byte characters in a directory pattern.
		(['文档/'], ['文档/a.txt', 'x/文档/b.txt'], ['文本/a.txt', 'a.txt']),
		# 4-byte character after a wildcard.
		(['*😀'], ['a😀', 'dir/😀'], ['a😁', '😀a']),
		# A single-character wildcard matches one character, not one byte.
		(['f?.txt'], ['fé.txt', 'f中.txt', 'f😀.txt'], ['f.txt', 'fé中.txt']),
		# Bracket set.
		(['[éè]x'], ['éx', 'èx'], ['ex', 'ëx']),
		# Bracket range.
		(['[à-ä].md'], ['à.md', 'ã.md', 'ä.md'], ['a.md', 'å.md']),
		# Negated bracket set.
		(['[!é]z'], ['ez', '中z'], ['éz']),
		# Escaped character.
		(['\\é'], ['é', 'a/é'], ['e']),
		# Negation.
		(['*.txt', '!naïve.txt'], ['a.txt', 'naive.txt'], ['naïve.txt']),
		# Inner globstar.
		(
			['données/**/résumé.pdf'],
			['données/résumé.pdf', 'données/a/b/résumé.pdf'],
			['donnees/résumé.pdf', 'données/resume.pdf'],
		),
	]

	def _check_cases(self) -> None:
		"""
		Check :attr:`CASES` against every backend.
		"""
		for lines, matches, non_matches in self.CASES:
			for sub_test in self.specs_from_lines(lines, sub_params={'lines': lines}):
				with sub_test() as spec:
					for path in matches:
						self.assertTrue(spec.match_file(path), path)
					for path in non_matches:
						self.assertFalse(spec.match_file(path), path)

	def test_01_patterns(self):
		"""
		Test non-ASCII characters in patterns with the installed hyperscan.
		"""
		self._check_cases()

	def test_02_compat_patterns(self):
		"""
		Test non-ASCII characters in patterns with the conversion used for
		hyperscan before 0.9.1. The hyperscan version is patched so the conversion
		is tested with any installed hyperscan.
		"""
		# NOTE: Parenthesized context managers require Python 3.10.
		with mock.patch('pathspec._backends.hyperscan.pathspec.HS_VERSION', (0, 9, 0)):
			with mock.patch('pathspec._backends.hyperscan.gitignore.HS_VERSION', (0, 9, 0)):
				self._check_cases()

	def test_03_compat_convert_utf8(self):
		"""
		Test :func:`compat_convert_utf8` converts non-ASCII characters to escapes,
		and leaves ASCII alone.
		"""
		for regex, expected in [
			('abc', b'abc'),
			('é', b'\\x{E9}'),
			('中', b'\\x{4E2D}'),
			('😀', b'\\x{1F600}'),
			('[à-ä]', b'[\\x{E0}-\\x{E4}]'),
			('\\.', b'\\.'),
			('\\é', b'\\x{E9}'),
		]:
			with self.subTest(regex=regex):
				self.assertEqual(compat_convert_utf8(regex), expected)


class SurrogateTest(SpecsMixin, TestCase):
	"""
	Tests for surrogates in patterns and file paths. Python decodes a file name
	which is not valid UTF-8 using surrogates (e.g., :func:`os.fsdecode`).
	"""

	# Expected results were verified with Git 2.56.1, using the original bytes.
	CASES: list[tuple[list[str], list[str], list[str]]] = [
		# (lines, paths that match, paths that do not match)
		(['*.txt'], ['r-\uDCFF.txt'], ['r-\uDCFF.log']),
		# A surrogate only matches itself, not the replacement character.
		(['r-\uDCFF.txt'], ['r-\uDCFF.txt'], ['r-\uDCFE.txt', 'r-\uFFFD.txt']),
		(['r-\uFFFD.txt'], ['r-\uFFFD.txt'], ['r-\uDCFF.txt']),
		# A single-character wildcard matches one surrogate.
		(['build?/'], ['build\uDCFF/a.txt'], ['build/a.txt', 'build\uDCFF\uDCFE/a.txt']),
		(['d/'], ['d/\uDCFF'], ['\uDCFF/a']),
		(['[!a]x'], ['\uDCFFx'], ['ax']),
		(['[\uDCFE\uDCFF]x'], ['\uDCFEx', '\uDCFFx'], ['\uDCFDx']),
		(['\\\uDCFF'], ['\uDCFF'], ['a']),
		(['*.txt', '!r-\uDCFF.txt'], ['a.txt'], ['r-\uDCFF.txt']),
		(['a/**/\uDCFF'], ['a/\uDCFF', 'a/b/c/\uDCFF'], ['a/b/\uDCFE']),
	]

	def _check_cases(self) -> None:
		"""
		Check :attr:`CASES` against every backend.
		"""
		for lines, matches, non_matches in self.CASES:
			for sub_test in self.specs_from_lines(lines, sub_params={'lines': lines}):
				with sub_test() as spec:
					for path in matches:
						self.assertTrue(spec.match_file(path), ascii(path))
					for path in non_matches:
						self.assertFalse(spec.match_file(path), ascii(path))

	def test_1_patterns(self):
		"""
		Test surrogates with the installed hyperscan.
		"""
		self._check_cases()

	def test_2_compat_patterns(self):
		"""
		Test surrogates with the conversion used for hyperscan before 0.9.1.
		"""
		# NOTE: Parenthesized context managers require Python 3.10.
		with mock.patch('pathspec._backends.hyperscan.pathspec.HS_VERSION', (0, 9, 0)):
			with mock.patch('pathspec._backends.hyperscan.gitignore.HS_VERSION', (0, 9, 0)):
				self._check_cases()

	def test_3_match_files(self):
		"""
		Test that a path with a surrogate does not interrupt matching multiple
		files, and is returned unchanged.
		"""
		path = b'report-\xFF.txt'.decode('utf8', 'surrogateescape')
		files = ['before.txt', path, 'report-\uFFFD.txt', 'after.txt']
		for sub_test in self.specs_from_lines(['*.txt', '!report-\uFFFD.txt']):
			with sub_test() as spec:
				self.assertEqual(list(spec.match_files(files)), ['before.txt', path, 'after.txt'])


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
