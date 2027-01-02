"""
This script tests :class:`.PathSpec`.
"""

import itertools
import os
import pickle
import re
import shutil
import tempfile
from collections.abc import (
	Iterable,
	Iterator,
	Sequence)
from contextlib import (
	AbstractContextManager,
	contextmanager)
from copy import (
	deepcopy)
from functools import (
	partial)
from pathlib import (
	Path)
from typing import (
	Any,
	Callable,  # Replaced by `collections.abc.Callable` in 3.9.2.
	Literal,
	Optional,  # Replaced by `X | None` in 3.10.
	Protocol,
	overload)
from unittest import (
	SkipTest,
	TestCase)
from unittest.mock import (
	patch)

from pathspec import (
	GitIgnoreSpec,
	PathSpec,
	RegexPattern)
from pathspec.backend import (
	Backend,
	BackendNamesHint)
from pathspec._backends.hyperscan.pathspec import (
	HyperscanPsBackend)
from pathspec._backends.re2.pathspec import (
	Re2PsBackend)
from pathspec._backends.simple.pathspec import (
	SimplePsBackend)
from pathspec.pattern import (
	Pattern)
from pathspec.patterns.gitignore.basic import (
	GitIgnoreBasicPattern)
from pathspec._typing import (
	AnyStr)  # Removed in 3.18.
from pathspec.util import (
	TPattern_co,
	iter_tree_entries)

from .test_03_gitignore_basic import (
	ESCAPED_SLASH_PATTERN_CASES)
from .util import (
	CheckResult,
	check_files_in_threads,
	debug_includes,
	debug_results,
	get_includes,
	get_paths_from_entries,
	make_dirs,
	make_files,
	ospath,
	require_backend,
	reverse_inplace,
	shuffle_inplace)

BACKENDS: list[BackendNamesHint] = [
	'hyperscan',
	're2',
]
"""
The backend parameters.
"""


class SubTestContext(Protocol[TPattern_co]):
	def __call__(self) -> AbstractContextManager[PathSpec[TPattern_co]]:
		...


class PathSpecMixin(object):
	"""
	Provides utility methods for tests.
	"""

	def clear_temp_dir(self) -> None:
		"""
		Clear the temp directory.
		"""
		for path in os.scandir(self.temp_dir):
			shutil.rmtree(path.path)

	def make_dirs(self, dirs: Iterable[str]) -> None:
		"""
		Create the specified directories.
		"""
		make_dirs(self.temp_dir, dirs)

	def make_files(self, files: Iterable[str]) -> None:
		"""
		Create the specified files.
		"""
		make_files(self.temp_dir, files)

	@overload
	def specs_from_lines(
		self,
		pattern_factory: Literal['gitignore'],
		lines: Iterable[AnyStr],
		sub_params: Optional[dict[str, Any]] = None,
	) -> Iterator[SubTestContext[GitIgnoreBasicPattern]]:
		...

	@overload
	def specs_from_lines(
		self,
		pattern_factory: str,
		lines: Iterable[AnyStr],
		sub_params: Optional[dict[str, Any]] = None,
	) -> Iterator[SubTestContext[Pattern]]:
		...

	def specs_from_lines(
		self,
		pattern_factory: str,
		lines: Iterable[AnyStr],
		sub_params: Optional[dict[str, Any]] = None,
	) -> Iterator[SubTestContext]:
		"""
		Parameterize `PathSpec.from_lines()` for each backend and configuration to
		begin a subtest. This is used to test the behavior of every backend. Every
		backend should be tested when testing anything related to patterns.

		*pattern_factory* (:class:`str`) is the pattern factory.

		*lines* (:class:`Iterable` of :class:`str`) yields the lines.

		*sub_params* (:class:`dict`) contains additional parameters for the
		subtest.

		Yields each subtest context (:class:`SubTestContext`) for the
		:class:`PathSpec`.
		"""
		use_lines = list(lines)

		if sub_params is None:
			sub_params = {}

		configs: list[tuple[
			str, BackendNamesHint, Optional[Callable[[Sequence[Pattern]], Backend]]
		]] = []

		# Simple backend, no optimizations.
		configs.append((
			"simple (unopt)",
			'simple',
			partial(SimplePsBackend, no_filter=True, no_reverse=True),
		))

		# Simple backend, minimal optimizations.
		configs.append((
			"simple (minopt)",
			'simple',
			None,
		))

		# Add additional backends.
		for backend in BACKENDS:
			if backend == 'hyperscan':
				configs.append((
					f"hyperscan (forward)",
					backend,
					partial(HyperscanPsBackend, _debug_exprs=True),
				))
				configs.append((
					f"hyperscan (reverse)",
					backend,
					partial(HyperscanPsBackend, _debug_exprs=True, _test_sort=reverse_inplace)
				))
				configs.append((
					f"hyperscan (shuffle)",
					backend,
					partial(HyperscanPsBackend, _debug_exprs=True, _test_sort=shuffle_inplace)
				))
			elif backend == 're2':
				configs.append((
					f"re2 (forward)",
					backend,
					partial(Re2PsBackend, _debug_regex=True),
				))
				configs.append((
					f"re2 (reverse)",
					backend,
					partial(Re2PsBackend, _debug_regex=True, _test_sort=reverse_inplace),
				))
				configs.append((
					f"re2 (shuffle)",
					backend,
					partial(Re2PsBackend, _debug_regex=True, _test_sort=shuffle_inplace),
				))
			else:
				configs.append((
					backend,
					backend,
					None,
				))

		for label, backend, backend_factory in configs:
			try:
				require_backend(backend)
			except SkipTest:
				with self.subTest(label, **sub_params):
					raise
				continue

			@contextmanager
			def _sub_test(
				_backend=backend,
				_backend_factory=backend_factory,
				_label=label,
			):
				self.clear_temp_dir()
				has_error = False
				with self.subTest(_label, **sub_params):
					try:
						spec = PathSpec.from_lines(
							pattern_factory,
							use_lines,
							backend=_backend,
							backend_factory=_backend_factory,
						)
					except Exception:
						has_error = True
						raise

					yield spec

				if has_error:
					raise Exception("Subtest failed.")

			yield _sub_test

	def specs_from_lines_simple(
		self,
		pattern_factory: str,
		lines: Iterable[AnyStr],
		sub_params: Optional[dict[str, Any]] = None,
	) -> Iterator[SubTestContext]:
		"""
		Parameterize `PathSpec.from_lines()` using only the simple backend to begin
		a subtest. This should be used to test behavior unrelated to backends and
		patterns.

		*pattern_factory* (:class:`str`) is the pattern factory.

		*lines* (:class:`Iterable` of :class:`str`) yields the lines.

		*sub_params* (:class:`dict`) contains additional parameters for the
		subtest.

		Yields each subtest context (:class:`SubTestContext`) for the
		:class:`PathSpec`.
		"""
		use_lines = list(lines)

		if sub_params is None:
			sub_params = {}

		@contextmanager
		def _sub_test():
			self.clear_temp_dir()
			has_error = False
			with self.subTest("simple", **sub_params):
				try:
					spec = PathSpec.from_lines(pattern_factory, use_lines, backend='simple')
				except Exception:
					has_error = True
					raise

				yield spec

			if has_error:
				raise Exception("Subtest failed.")

		yield _sub_test

	def setUp(self) -> None:
		"""
		Called before each test.
		"""
		self.temp_dir = Path(tempfile.mkdtemp())

	def tearDown(self) -> None:
		"""
		Called after each test.
		"""
		shutil.rmtree(self.temp_dir)


class PathSpecTest(PathSpecMixin, TestCase):
	"""
	The :class:`PathSpecTest` class tests the :class:`.PathSpec` class.
	"""

	def test_01_absolute_dir_paths_1(self):
		"""
		Tests that absolute paths will be properly normalized and matched.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'foo',
		]):
			with sub_test() as spec:
				# Confirmed results with git check-ignore (v2.43.0).
				files = {
					'/a.py',        # -
					'/foo/a.py',    # 1:foo
					'/x/a.py',      # -
					'/x/foo/a.py',  # 1:foo
					'a.py',         # -
					'foo/a.py',     # 1:foo
					'x/a.py',       # -
					'x/foo/a.py',   # 1:foo
				}

				results = list(spec.check_files(files))
				includes = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(includes, {
					'/foo/a.py',
					'/x/foo/a.py',
					'foo/a.py',
					'x/foo/a.py',
				}, debug)

	def test_01_absolute_dir_paths_2(self):
		"""
		Tests that absolute paths will be properly normalized and matched.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'/foo',
		]):
			with sub_test() as spec:
				# Confirmed results with git check-ignore (v2.43.0).
				files = {
					'/a.py',        # -
					'/foo/a.py',    # 1:/foo
					'/x/a.py',      # -
					'/x/foo/a.py',  # -
					'a.py',         # -
					'foo/a.py',     # 1:/foo
					'x/a.py',       # -
					'x/foo/a.py',   # -
				}

				results = list(spec.check_files(files))
				includes = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(includes, {
					'/foo/a.py',
					'foo/a.py',
				}, debug)

	def test_01_check_file_1_include(self):
		"""
		Test checking a single file that is included.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			"*.txt",
			"!test/",
		]):
			with sub_test() as spec:
				result = spec.check_file("include.txt")
				debug = debug_results(spec, [result])

				self.assertEqual(result, CheckResult("include.txt", True, 0), debug)

	def test_01_check_file_2_exclude(self):
		"""
		Test checking a single file that is excluded.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			"*.txt",
			"!test/",
		]):
			with sub_test() as spec:
				result = spec.check_file("test/exclude.txt")
				debug = debug_results(spec, [result])

				self.assertEqual(result, CheckResult("test/exclude.txt", False, 1), debug)

	def test_01_check_file_3_unmatch(self):
		"""
		Test checking a single file that is unmatched.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			"*.txt",
			"!test/",
		]):
			with sub_test() as spec:
				result = spec.check_file("unmatch.bin")
				debug = debug_results(spec, [result])

				self.assertEqual(result, CheckResult("unmatch.bin", None, None), debug)

	def test_01_check_file_4_many(self):
		"""
		Test that checking files one at a time yields the same results as checking
		multiples files at once.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'*.txt',
			'!test1/',
		]):
			with sub_test() as spec:
				# Confirmed results with git check-ignore (v2.43.0).
				files = {
					'test1/a.txt',    # 1:*.txt - Discrepancy: Git matches.
					'test1/b.txt',    # 1:*.txt - Discrepancy: Git matches.
					'test1/c/c.txt',  # 1:*.txt - Discrepancy: Git matches.
					'test2/a.txt',    # 1:*.txt
					'test2/b.txt',    # 1:*.txt
					'test2/c/c.txt',  # 1:*.txt
				}

				single_results = set(map(spec.check_file, files))
				multi_results = set(spec.check_files(files))
				includes = get_includes(single_results)
				debug = debug_results(spec, single_results)

				self.assertEqual(includes, {
					#'test1/a.txt',  # Discrepancy with Git.
					#'test1/b.txt',  # Discrepancy with Git.
					#'test1/c/c.txt',  # Discrepancy with Git.
					'test2/a.txt',
					'test2/b.txt',
					'test2/c/c.txt',
				}, debug)

				self.assertEqual(single_results, multi_results, debug)

	def test_01_from_lines_blank_lines(self):
		"""
		Test that blank lines are kept as null patterns so that the index
		reported by :meth:`.PathSpec.check_file` matches the line the
		pattern came from, like comment and whitespace-only lines.
		"""
		lines = [
			"",
			"# comment",
			" ",
			"*.txt",
		]
		for spec in (
			PathSpec.from_lines('gitignore', lines),
			GitIgnoreSpec.from_lines(lines),
		):
			with self.subTest(spec=spec):
				self.assertEqual(len(spec.patterns), len(lines))
				result = spec.check_file("include.txt")
				self.assertEqual(result, CheckResult("include.txt", True, 3))

	def test_01_check_match_files(self):
		"""
		Test that checking files and matching files yield the same results.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'*.txt',
			'!test1/**',
		]):
			with sub_test() as spec:
				# Confirmed results with git check-ignore (v2.43.0).
				files = {
					'src/test1/a.txt',    # 1:*.txt
					'src/test1/b.txt',    # 1:*.txt
					'src/test1/c/c.txt',  # 1:*.txt
					'src/test2/a.txt',    # 1:*.txt
					'src/test2/b.txt',    # 1:*.txt
					'src/test2/c/c.txt',  # 1:*.txt
				}

				check_results = set(spec.check_files(files))
				check_includes = get_includes(check_results)
				match_files = set(spec.match_files(files))
				debug = debug_results(spec, check_results)

				self.assertEqual(check_includes, files, debug)
				self.assertEqual(check_includes, match_files, debug)

	def test_01_current_dir_paths(self):
		"""
		Tests that paths referencing the current directory will be properly
		normalized and matched.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'*.txt',
			'!test1/',
		]):
			with sub_test() as spec:
				# Confirmed results with git check-ignore (v2.43.0).
				files = {
					'./src/test1/a.txt',    # 1:*.txt - Discrepancy: Git matches.
					'./src/test1/b.txt',    # 1:*.txt - Discrepancy: Git matches.
					'./src/test1/c/c.txt',  # 1:*.txt - Discrepancy: Git matches.
					'./src/test2/a.txt',    # 1:*.txt
					'./src/test2/b.txt',    # 1:*.txt
					'./src/test2/c/c.txt',  # 1:*.txt
				}

				results = list(spec.check_files(files))
				includes = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(includes, {
					#'./src/test1/a.txt',  # Discrepancy with Git.
					#'./src/test1/b.txt',  # Discrepancy with Git.
					#'./src/test1/c/c.txt',  # Discrepancy with Git.
					'./src/test2/a.txt',
					'./src/test2/b.txt',
					'./src/test2/c/c.txt',
				}, debug)

	def test_01_escaped_path_1(self):
		"""
		Tests that patterns that end with an escaped space will be treated properly.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'\\ ',
			'abc\\ ',
		]):
			with sub_test() as spec:
				# Confirmed results with git check-ignore (v2.43.0).
				files = {
					' ',         # 1:\
					'  ',        # -
					'abc ',      # 2:abc\
					'somefile',  # -
				}

				results = list(spec.check_files(files))
				includes = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(includes, {
					' ',
					'abc ',
				}, debug)

	def test_01_escaped_path_2(self):
		"""
		Tests that patterns that end with an escaped space will be treated properly.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'even\\\\\\\\  ',
			'odd\\\\\\ ',
		]):
			with sub_test() as spec:
				# Confirmed results with git check-ignore (v2.43.0).
				files = {
					'even\\\\',  # 1:even\\\\
					'odd\\ ',    # 2:odd\\\
				}

				# Do not normalize Window's paths for this test.
				results = list(spec.check_files(files, separators=['/']))
				includes = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(includes, {
					'even\\\\',
					'odd\\ ',
				}, debug)

	def test_01_match_file_1_include(self):
		"""
		Test matching a single file that is included.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			"*.txt",
			"!test/",
		]):
			with sub_test() as spec:
				include = spec.match_file("include.txt")

				self.assertIs(include, True)

	def test_01_match_file_2_exclude(self):
		"""
		Test matching a single file that is excluded.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			"*.txt",
			"!test/",
		]):
			with sub_test() as spec:
				file = 'test/exclude.txt'

				include = spec.match_file(file)
				includes = {file} if include else set()
				debug = debug_includes(spec, {file}, includes)

				self.assertIs(include, False, debug)

	def test_01_match_file_3_unmatch(self):
		"""
		Test match a single file that is unmatched.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			"*.txt",
			"!test/",
		]):
			with sub_test() as spec:
				file = 'unmatch.bin'

				include = spec.match_file(file)
				includes = {file} if include else set()
				debug = debug_includes(spec, {file}, includes)

				self.assertIs(include, False, debug)

	def test_01_match_files(self):
		"""
		Test that matching files one at a time yields the same results as matching
		multiples files at once.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'*.txt',
			'!test1/',
		]):
			with sub_test() as spec:
				files = {
					'test1/a.txt',
					'test1/b.txt',
					'test1/c/c.txt',
					'test2/a.txt',
					'test2/b.txt',
					'test2/c/c.txt',
				}

				single_files = set(filter(spec.match_file, files))
				multi_files = set(spec.match_files(files))
				debug = debug_includes(spec, files, single_files)

				self.assertEqual(single_files, multi_files, debug)

	def test_01_windows_current_dir_paths(self):
		"""
		Tests that paths referencing the current directory will be properly
		normalized and matched.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'*.txt',
			'!test1/',
		]):
			with sub_test() as spec:
				files = {
					'.\\test1\\a.txt',
					'.\\test1\\b.txt',
					'.\\test1\\c\\c.txt',
					'.\\test2\\a.txt',
					'.\\test2\\b.txt',
					'.\\test2\\c\\c.txt',
				}

				results = list(spec.check_files(files, separators=['\\']))
				includes = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(includes, {
					'.\\test2\\a.txt',
					'.\\test2\\b.txt',
					'.\\test2\\c\\c.txt',
				}, debug)

	def test_01_windows_paths(self):
		"""
		Tests that Windows paths will be properly normalized and matched.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'*.txt',
			'!test1/',
		]):
			with sub_test() as spec:
				files = {
					'test1\\a.txt',
					'test1\\b.txt',
					'test1\\c\\c.txt',
					'test2\\a.txt',
					'test2\\b.txt',
					'test2\\c\\c.txt',
				}

				results = list(spec.check_files(files, separators=['\\']))
				includes = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(includes, {
					'test2\\a.txt',
					'test2\\b.txt',
					'test2\\c\\c.txt',
				}, debug)

	def test_02_eq(self):
		"""
		Tests equality.
		"""
		first_spec = PathSpec.from_lines('gitignore', [
			'*.txt',
			'!test1/**',
		], backend='simple')
		second_spec = PathSpec.from_lines('gitignore', [
			'*.txt',
			'!test1/**',
		], backend='simple')
		self.assertEqual(first_spec, second_spec)

	def test_02_ne(self):
		"""
		Tests inequality.
		"""
		first_spec = PathSpec.from_lines('gitignore', [
			'*.txt',
		], backend='simple')
		second_spec = PathSpec.from_lines('gitignore', [
			'!*.txt',
		], backend='simple')
		self.assertNotEqual(first_spec, second_spec)

	def test_03_add_1_simple(self):
		"""
		Test spec addition using :data:`+` operator.
		"""
		first_spec = PathSpec.from_lines('gitignore', [
			'test.png',
			'test.txt',
		], backend='simple')
		second_spec = PathSpec.from_lines('gitignore', [
			'test.html',
			'test.jpg',
		], backend='simple')
		combined_spec = first_spec + second_spec
		files = {
			'test.html',
			'test.jpg',
			'test.png',
			'test.txt',
		}

		results = list(combined_spec.check_files(files))
		includes = get_includes(results)
		debug = debug_results(combined_spec, results)

		self.assertEqual(includes, {
			'test.html',
			'test.jpg',
			'test.png',
			'test.txt',
		}, debug)

	def test_03_add_2_mixed(self):
		"""
		Test spec addition using :data:`+` operator with mixed sequence types.
		"""
		first_spec = PathSpec(tuple(map(GitIgnoreBasicPattern, [
			'test.png',
			'test.txt',
		])), backend='simple')
		second_spec = PathSpec(list(map(GitIgnoreBasicPattern, [
			'test.html',
			'test.jpg',
		])), backend='simple')
		combined_spec = first_spec + second_spec
		files = {
			'test.html',
			'test.jpg',
			'test.png',
			'test.txt',
		}

		results = list(combined_spec.check_files(files))
		includes = get_includes(results)
		debug = debug_results(combined_spec, results)

		self.assertEqual(includes, {
			'test.html',
			'test.jpg',
			'test.png',
			'test.txt',
		}, debug)

	def test_03_iadd_1_simple(self):
		"""
		Test spec addition using :data:`+=` operator.
		"""
		spec = PathSpec.from_lines('gitignore', [
			'test.png',
			'test.txt',
		], backend='simple')
		spec += PathSpec.from_lines('gitignore', [
			'test.html',
			'test.jpg',
		], backend='simple')
		files = {
			'test.html',
			'test.jpg',
			'test.png',
			'test.txt',
		}

		results = list(spec.check_files(files))
		includes = get_includes(results)
		debug = debug_results(spec, results)

		self.assertEqual(includes, {
			'test.html',
			'test.jpg',
			'test.png',
			'test.txt',
		}, debug)

	def test_03_iadd_2_mixed(self):
		"""
		Test spec addition using :data:`+=` operator with mixed sequence types.
		"""
		spec = PathSpec(tuple(map(GitIgnoreBasicPattern, [
			'test.png',
			'test.txt',
		])), backend='simple')
		spec += PathSpec(list(map(GitIgnoreBasicPattern, [
			'test.html',
			'test.jpg',
		])), backend='simple')
		files = {
			'test.html',
			'test.jpg',
			'test.png',
			'test.txt',
		}

		results = list(spec.check_files(files))
		includes = get_includes(results)
		debug = debug_results(spec, results)

		self.assertEqual(includes, {
			'test.html',
			'test.jpg',
			'test.png',
			'test.txt',
		}, debug)

	def test_03_iadd_backend_failure(self):
		"""
		A failed backend rebuild must leave the original spec usable and unchanged.
		"""
		for spec_class in (PathSpec, GitIgnoreSpec):
			with self.subTest(spec_class=spec_class):
				spec = spec_class.from_lines('gitignore', ['*.txt'], backend='simple')
				original_patterns = spec.patterns
				other = spec_class.from_lines('gitignore', ['!keep.txt'], backend='simple')
				with patch.object(spec_class, '_make_backend', side_effect=ValueError('Cannot compile patterns')):
					with self.assertRaisesRegex(ValueError, 'Cannot compile patterns'):
						spec += other

				self.assertIs(spec.patterns, original_patterns)
				self.assertEqual(len(spec), 1)
				self.assertTrue(spec.match_file('keep.txt'))
				spec += other
				self.assertEqual(len(spec), 2)
				self.assertFalse(spec.match_file('keep.txt'))
				self.assertTrue(spec.match_file('other.txt'))

	def test_03_iadd_incompatible_re2_pattern(self):
		"""An unsupported regex must not become part of the RE2 spec."""
		require_backend('re2')
		import re2
		spec = PathSpec([RegexPattern(re.compile(r'.*\.txt$'), include=True)], backend='re2')
		other = PathSpec([RegexPattern(re.compile(r'(?=keep).*'), include=False)], backend='simple')
		original_patterns = spec.patterns
		with self.assertRaises(re2.error):
			spec += other
		self.assertIs(spec.patterns, original_patterns)
		self.assertTrue(spec.match_file('keep.txt'))
		spec += PathSpec.from_lines('gitignore', ['!keep.txt'], backend='simple')
		self.assertEqual(len(spec), 2)
		self.assertFalse(spec.match_file('keep.txt'))
		self.assertTrue(spec.match_file('other.txt'))

	def test_04_len(self):
		"""
		Test spec length.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'foo',
			'bar',
		]):
			with sub_test() as spec:
				self.assertEqual(len(spec), 2)

	def test_05_match_entries(self):
		"""
		Test matching files collectively.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'*.txt',
			'!b.txt',
		]):
			with sub_test() as spec:
				self.make_dirs([
					'X',
					'X/Z',
					'Y',
					'Y/Z',
				])
				self.make_files([
					'X/a.txt',
					'X/b.txt',
					'X/Z/c.txt',
					'Y/a.txt',
					'Y/b.txt',
					'Y/Z/c.txt',
				])

				entries = iter_tree_entries(self.temp_dir)
				includes = get_paths_from_entries(spec.match_entries(entries))

				self.assertEqual(includes, set(map(ospath, [
					'X/a.txt',
					'X/Z/c.txt',
					'Y/a.txt',
					'Y/Z/c.txt',
				])))

	def test_05_match_entries_directories(self):
		"""
		Directory-only patterns match directory entries without changing paths.
		"""
		lines = ['build/', '!keep/build/']
		for sub_test in self.specs_from_lines('gitignore', lines):
			with sub_test() as spec:
				self.make_dirs([
					'build',
					'build/nested',
					'empty',
					'empty/build',
					'keep',
					'keep/build',
					'other',
				])
				self.make_files([
					'build/file.txt',
					'keep/build/file.txt',
					'other/build',
				])

				entries = list(iter_tree_entries(self.temp_dir))
				includes = get_paths_from_entries(spec.match_entries(entries))

				original_paths = get_paths_from_entries(entries)
				expected = set(map(ospath, [
					'build',
					'build/nested',
					'build/file.txt',
					'empty/build',
				]))

				self.assertEqual(includes, expected)

				excludes = get_paths_from_entries(spec.match_entries(entries, negate=True))
				self.assertEqual(excludes, original_paths - expected)

				files = set(spec.match_tree_files(self.temp_dir))
				self.assertEqual(files, {
					ospath('build/file.txt'),
				})

	def test_05_match_entries_directory_separators(self):
		"""
		Append exactly one normalized separator to directory matching paths.
		"""
		self.make_dirs(['build'])
		entry, = iter_tree_entries(self.temp_dir)
		spec = PathSpec([RegexPattern(re.compile(r'^build/$'), include=True)], backend='simple')
		for path, separators in (
			('build', None),
			('build/', None),
			('build:', (':',)),
		):
			with self.subTest(path=path):
				entry.path = path
				self.assertEqual(list(spec.match_entries([entry], separators)), [entry])
				self.assertEqual(entry.path, path)

	def test_05_match_file(self):
		"""
		Test matching files individually.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'*.txt',
			'!b.txt',
		]):
			with sub_test() as spec:
				files = {
					'X/a.txt',
					'X/b.txt',
					'X/Z/c.txt',
					'Y/a.txt',
					'Y/b.txt',
					'Y/Z/c.txt',
				}

				includes = set(filter(spec.match_file, files))
				debug = debug_includes(spec, files, includes)

				self.assertEqual(includes, {
					'X/a.txt',
					'X/Z/c.txt',
					'Y/a.txt',
					'Y/Z/c.txt',
				}, debug)

	def test_05_match_files(self):
		"""
		Test matching files collectively.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'*.txt',
			'!b.txt',
		]):
			with sub_test() as spec:
				files = {
					'X/a.txt',
					'X/b.txt',
					'X/Z/c.txt',
					'Y/a.txt',
					'Y/b.txt',
					'Y/Z/c.txt',
				}

				includes = set(spec.match_files(files))
				debug = debug_includes(spec, files, includes)

				self.assertEqual(includes, {
					'X/a.txt',
					'X/Z/c.txt',
					'Y/a.txt',
					'Y/Z/c.txt',
				}, debug)

	def test_05_match_tree_entries(self):
		"""
		Test matching a file tree.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'*.txt',
			'!b.txt',
		]):
			with sub_test() as spec:
				files = set(map(ospath, [
					'X/a.txt',
					'X/b.txt',
					'X/Z/c.txt',
					'Y/a.txt',
					'Y/b.txt',
					'Y/Z/c.txt',
				]))

				self.make_dirs([
					'X',
					'X/Z',
					'Y',
					'Y/Z',
				])
				self.make_files(files)

				entries = spec.match_tree_entries(self.temp_dir)
				includes = get_paths_from_entries(entries)
				debug = debug_includes(spec, files, includes)

				self.assertEqual(includes, set(map(ospath, [
					'X/a.txt',
					'X/Z/c.txt',
					'Y/a.txt',
					'Y/Z/c.txt',
				])), debug)

	def test_05_match_tree_files(self):
		"""
		Test matching a file tree.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'*.txt',
			'!b.txt',
		]):
			with sub_test() as spec:
				files = set(map(ospath, [
					'X/a.txt',
					'X/b.txt',
					'X/Z/c.txt',
					'Y/a.txt',
					'Y/b.txt',
					'Y/Z/c.txt',
				]))

				self.make_dirs([
					'X',
					'X/Z',
					'Y',
					'Y/Z',
				])
				self.make_files(files)

				includes = set(spec.match_tree_files(self.temp_dir))
				debug = debug_includes(spec, files, includes)

				self.assertEqual(includes, set(map(ospath, [
					'X/a.txt',
					'X/Z/c.txt',
					'Y/a.txt',
					'Y/Z/c.txt',
				])), debug)

	def test_05_match_tree_subdir(self):
		"""
		Test constraining tree traversal to a subdirectory of the root. The
		patterns remain relative to the root, not the subdirectory.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'/X/*.txt',
			'!b.txt',
		]):
			with sub_test() as spec:
				self.make_dirs([
					'X',
					'Y',
				])
				self.make_files(map(ospath, [
					'X/a.txt',
					'X/b.txt',
					'X/c.py',
					'Y/d.txt',
				]))

				includes = set(spec.match_tree_files(self.temp_dir, subdir='X'))
				self.assertEqual(includes, {ospath('X/a.txt')})

				entries = spec.match_tree_entries(self.temp_dir, subdir='X')
				self.assertEqual(
					get_paths_from_entries(entries), {ospath('X/a.txt')},
				)

				results = {
					result.file: result.include
					for result in spec.check_tree_files(self.temp_dir, subdir='X')
				}
				self.assertEqual(results, {
					ospath('X/a.txt'): True,
					ospath('X/b.txt'): False,
					ospath('X/c.py'): None,
				})

				with self.assertRaises(ValueError):
					list(spec.match_tree_files(self.temp_dir, subdir='..'))

	def test_06_repr(self):
		"""
		Test the path-spec debug representation.
		"""
		spec = PathSpec.from_lines('gitignore', ['*.py'], backend='simple')
		self.assertEqual(
			repr(spec),
			"PathSpec(patterns=[GitIgnoreBasicPattern(pattern='*.py', include=True)], backend='simple')",
		)

	def test_07_threads(self):
		"""
		Test checking files from multiple threads that share the path-spec.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'*.txt',
			'!b.txt',
			'build/',
			'docs/**/*.md',
		]):
			with sub_test() as spec:
				files = [
					'a.txt',
					'b.txt',
					'build/c.bin',
					'docs/d/e.md',
					'f.bin',
				]

				expected = [spec.check_file(__file) for __file in files]
				debug = debug_results(spec, expected)
				self.assertEqual(get_includes(expected), {
					'a.txt',
					'build/c.bin',
					'docs/d/e.md',
				}, debug)

				for results in check_files_in_threads(spec, files):
					self.assertEqual(results, expected, debug)


class PathSpecIssue39Test(PathSpecMixin, TestCase):
	"""
	The :class:`PathSpecIssue39Test` class tests the :class:`.PathSpec`
	implementation for issue #39.
	"""

	def test_1(self):
		"""
		Test excluding files in a directory.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'*.log',
			'!important/*.log',
			'trace.*',
		]):
			with sub_test() as spec:
				# Confirmed results with git check-ignore (v2.43.0).
				files = {
					'a.log',            # 1:*.log
					'b.txt',            # -
					'important/d.log',  # 2:!important/*.log
					'important/e.txt',  # -
					'trace.c',          # 3:trace.*
				}

				results = list(spec.check_files(files))
				ignores = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(ignores, {
					'a.log',
					'trace.c',
				}, debug)
				self.assertEqual(files - ignores, {
					'b.txt',
					'important/d.log',
					'important/e.txt',
				}, debug)


class PathSpecIssue41Test(PathSpecMixin, TestCase):
	"""
	The :class:`PathSpecIssue41Test` class tests the :class:`.PathSpec`
	implementation for issue #41.
	"""

	def test_a(self):
		"""
		Test including a file and excluding a directory with the same name pattern,
		scenario A.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'*.yaml',
			'!*.yaml/',
		]):
			with sub_test() as spec:
				files = {
					'dir.yaml/file.sql',
					'dir.yaml/file.yaml',
					'dir.yaml/index.txt',
					'dir/file.sql',
					'dir/file.yaml',
					'dir/index.txt',
					'file.yaml',
				}

				results = list(spec.check_files(files))
				ignores = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(ignores, {
					#'dir.yaml/file.yaml',  # Discrepancy with Git.
					'dir/file.yaml',
					'file.yaml',
				}, debug)
				self.assertEqual(files - ignores, {
					'dir.yaml/file.sql',
					'dir.yaml/file.yaml',  # Discrepancy with Git.
					'dir.yaml/index.txt',
					'dir/file.sql',
					'dir/index.txt',
				}, debug)

	def test_b(self):
		"""
		Test including a file and excluding a directory with the same name pattern,
		scenario B.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'!*.yaml/',
			'*.yaml',
		]):
			with sub_test() as spec:
				files = {
					'dir.yaml/file.sql',
					'dir.yaml/file.yaml',
					'dir.yaml/index.txt',
					'dir/file.sql',
					'dir/file.yaml',
					'dir/index.txt',
					'file.yaml',
				}

				results = list(spec.check_files(files))
				ignores = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(ignores, {
					'dir.yaml/file.sql',
					'dir.yaml/file.yaml',
					'dir.yaml/index.txt',
					'dir/file.yaml',
					'file.yaml',
				}, debug)
				self.assertEqual(files - ignores, {
					'dir/file.sql',
					'dir/index.txt',
				}, debug)

	def test_c(self):
		"""
		Test including a file and excluding a directory with the same name pattern,
		scenario C.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'*.yaml',
			'!dir.yaml',
		]):
			with sub_test() as spec:
				files = {
					'dir.yaml/file.sql',
					'dir.yaml/file.yaml',
					'dir.yaml/index.txt',
					'dir/file.sql',
					'dir/file.yaml',
					'dir/index.txt',
					'file.yaml',
				}

				results = list(spec.check_files(files))
				ignores = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(ignores, {
					#'dir.yaml/file.yaml',  # Discrepancy with Git.
					'dir/file.yaml',
					'file.yaml',
				}, debug)
				self.assertEqual(files - ignores, {
					'dir.yaml/file.sql',
					'dir.yaml/file.yaml',  # Discrepancy with Git.
					'dir.yaml/index.txt',
					'dir/file.sql',
					'dir/index.txt',
				}, debug)


class PathSpecIssue62Test(PathSpecMixin, TestCase):
	"""
	The :class:`PathSpecIssue62Test` class tests the :class:`.PathSpec`
	implementation for issue #62.
	"""

	def test_1(self):
		"""
		Test including all files and excluding a directory.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'*',
			'!product_dir/',
		]):
			with sub_test() as spec:
				files = {
					'anydir/file.txt',
					'product_dir/file.txt',
				}

				results = list(spec.check_files(files))
				includes = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(includes, {
					'anydir/file.txt',
				}, debug)


class PathSpecIssue80Test(PathSpecMixin, TestCase):
	"""
	The :class:`PathSpecIssue80Test` class tests the :class:`.PathSpec`
	implementation for issue #80.
	"""

	def test_a(self):
		"""
		Test negating patterns, scenario A.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'build',
			'*.log',
			'.*',
			'!.gitignore',
		]):
			with sub_test() as spec:
				files = {
					'.c-tmp',           # 3:.*
					'.gitignore',       # 4:!.gitignore
					'a.log',            # 2:*.log
					'b.txt',            # -
					'build/d.log',      # 1:build
					'build/trace.bin',  # 1:build
					'trace.c',          # -
				}

				keeps = set(spec.match_files(files, negate=True))
				includes = files - keeps
				debug = debug_includes(spec, files, includes)

				self.assertEqual(keeps, {
					'.gitignore',
					'b.txt',
					'trace.c',
				}, debug)

	def test_b(self):
		"""
		Test negating patterns, scenario B.
		"""
		for sub_test in self.specs_from_lines('gitignore', [
			'build',
			'*.log',
			'.*',
			'!.gitignore',
		]):
			with sub_test() as spec:
				files = {
					'.c-tmp',           # 3:.*
					'.gitignore',       # 4:!.gitignore
					'a.log',            # 2:*.log
					'b.txt',            # -
					'build/d.log',      # 1:build
					'build/trace.bin',  # 1:build
					'trace.c',          # -
				}

				keeps = set(spec.match_files(files, negate=True))
				ignores = set(spec.match_files(files))

				self.assertEqual(files - ignores, keeps)
				self.assertEqual(files - keeps, ignores)


class PathSpecIssue100Test(PathSpecMixin, TestCase):
	"""
	The :class:`PathSpecIssue100Test` class tests the :class:`.PathSpec`
	implementation for issue #100.
	"""

	def test_1(self):
		"""
		Test an empty list of patterns.
		"""
		for sub_test in self.specs_from_lines('gitignore', []):
			with sub_test() as spec:
				files = {'foo'}
				results = list(spec.check_files(files))
				includes = get_includes(results)
				debug = debug_results(spec, results)
				self.assertEqual(includes, set(), debug)


class PathSpecIssue150Test(PathSpecMixin, TestCase):
	"""
	The :class:`PathSpecIssue150Test` class tests the :class:`.PathSpec`
	implementation for issue #150.
	"""

	def test_1_stream_lines(self):
		"""
		Test handling of trailing tabs, non-breaking spaces, and em-spaces.
		"""
		for suffix, ending in itertools.product(
			('\t', '\xa0', '\u2003'),
			('\n', '\r\n'),
		):
			name = f"foo{suffix}"
			for sub_test in self.specs_from_lines(
				'gitignore',
				[name + ending],
				sub_params=dict(suffix=suffix, ending=ending),
			):
				with sub_test() as spec:
					self.assertTrue(spec.match_file(name))
					self.assertFalse(spec.match_file('foo'))

	def test_2_negation_and_directories_1(self):
		"""
		Test handling of negation and directories.
		"""
		for suffix in ('\t', '\xa0', '\u2003'):
			name = f"foo{suffix}"
			for sub_test in self.specs_from_lines(
				'gitignore',
				["*", f"!{name}"],
				sub_params=dict(suffix=suffix),
			):
				with sub_test() as spec:
					self.assertFalse(spec.match_file(name))
					self.assertTrue(spec.match_file('foo'))

	def test_2_negation_and_directories_2(self):
		"""
		Test handling of negation and directories.
		"""
		for suffix in ('\t', '\xa0', '\u2003'):
			name = f"foo{suffix}"
			for sub_test in self.specs_from_lines(
				'gitignore',
				[f"{name}/"],
				sub_params=dict(suffix=suffix),
			):
				with sub_test() as spec:
					self.assertTrue(spec.match_file(f"{name}/"))
					self.assertTrue(spec.match_file(f"{name}/child"))
					self.assertFalse(spec.match_file(name))
					self.assertFalse(spec.match_file("foo/child"))

	def test_3_character_after_slash(self):
		"""
		Test handling of characters after a slash.
		"""
		for suffix in ('\t', '\xa0', '\u2003'):
			name = f"foo/{suffix}"
			for sub_test in self.specs_from_lines(
				'gitignore',
				[name],
				sub_params=dict(suffix=suffix),
			):
				with sub_test() as spec:
					self.assertTrue(spec.match_file(name))
					self.assertFalse(spec.match_file('foo/'))
					self.assertFalse(spec.match_file('foo/other'))


class SuffixBackend(Backend):
	"""
	The :class:`SuffixBackend` class is a custom backend as another package could
	define it. It only supports patterns such as "*.txt".
	"""

	def __init__(self, patterns: Sequence[Pattern]) -> None:
		self.rules = [
			(index, pattern.include, str(pattern.pattern).lstrip('!*'))
			for index, pattern in enumerate(patterns)
			if isinstance(pattern, RegexPattern)
		]

	def match_file(self, file: str) -> tuple[Optional[bool], Optional[int]]:
		for index, include, suffix in reversed(self.rules):
			if file.endswith(suffix):
				return include, index

		return None, None


class BackendFactoryTest(TestCase):
	"""
	The :class:`BackendFactoryTest` class tests using a custom backend.
	"""

	def test_1_from_lines(self):
		"""
		Test that the custom backend does the matching.
		"""
		for spec_class in (PathSpec, GitIgnoreSpec):
			with self.subTest(spec_class=spec_class):
				spec = spec_class.from_lines(
					'gitignore', ['*.txt', '!keep.txt'], backend_factory=SuffixBackend,
				)
				self.assertIsInstance(spec._backend, SuffixBackend)
				self.assertEqual(spec._backend_name, 'factory')
				self.assertEqual(list(spec.match_files(['a.txt', 'keep.txt', 'b.py'])), ['a.txt'])
				self.assertEqual(spec.check_file('keep.txt').index, 1)

	def test_2_init(self):
		"""
		Test that the factory receives the patterns of the path-spec.
		"""
		patterns = [GitIgnoreBasicPattern('*.txt')]
		received = []

		def factory(use_patterns: Sequence[Pattern]) -> Backend:
			received.append(use_patterns)
			return SuffixBackend(use_patterns)

		spec = PathSpec(patterns, backend_factory=factory)
		self.assertEqual(received, [patterns])
		self.assertTrue(spec.match_file('a.txt'))

	def test_3_add(self):
		"""
		Test that adding path-specs keeps the custom backend.
		"""
		for spec_class in (PathSpec, GitIgnoreSpec):
			with self.subTest(spec_class=spec_class):
				spec = spec_class.from_lines('gitignore', ['*.txt'], backend_factory=SuffixBackend)
				other = spec_class.from_lines('gitignore', ['!keep.txt'])
				combined = spec + other
				spec += other
				for result in (combined, combined + other, spec):
					self.assertIsInstance(result._backend, SuffixBackend)
					self.assertEqual(result._backend_name, 'factory')
					self.assertEqual(list(result.match_files(['a.txt', 'keep.txt'])), ['a.txt'])

	def test_4_iadd_failure(self):
		"""
		Test that a failed factory leaves the original path-spec unchanged.
		"""
		def factory(patterns: Sequence[Pattern]) -> Backend:
			if len(patterns) > 1:
				raise ValueError("Too many patterns.")
			return SuffixBackend(patterns)

		spec = PathSpec.from_lines('gitignore', ['*.txt'], backend_factory=factory)
		with self.assertRaisesRegex(ValueError, "Too many patterns."):
			spec += PathSpec.from_lines('gitignore', ['!keep.txt'])

		self.assertEqual(len(spec), 1)
		self.assertTrue(spec.match_file('keep.txt'))


class SuffixPattern(Pattern):
	def match_file(self, file: str) -> Optional[str]:
		return file if file.endswith('.secret') else None


class CustomPatternBackendTest(TestCase):
	"""
	Automatic backend selection must preserve custom matching implementations.
	"""

	def test_custom_pattern(self):
		for preferred in ('simple', 're2', 'hyperscan'):
			for backend in (None, 'best'):
				with self.subTest(preferred=preferred, backend=backend):
					with patch('pathspec._backends.agg._BEST_BACKEND', preferred):
						spec = PathSpec([SuffixPattern(True)], backend=backend)
					self.assertEqual(list(spec.match_files(['public.txt', 'key.secret'])), ['key.secret'])
					self.assertEqual(list(spec.match_files(['public.txt', 'key.secret'], negate=True)), ['public.txt'])
					self.assertEqual(spec.check_file('key.secret').index, 0)

	def test_custom_pattern_factory(self):
		for preferred in ('simple', 're2', 'hyperscan'):
			with self.subTest(preferred=preferred):
				with patch('pathspec._backends.agg._BEST_BACKEND', preferred):
					spec = PathSpec.from_lines(lambda line: SuffixPattern(True), ['secrets'])
				self.assertTrue(spec.match_file('key.secret'))
				self.assertFalse(spec.match_file('public.txt'))

	def test_mixed_patterns(self):
		for preferred in ('simple', 're2', 'hyperscan'):
			for include in (False, True):
				patterns = [
					RegexPattern(re.compile('.*'), include=not include),
					Pattern(None),
					SuffixPattern(include),
				]
				with self.subTest(preferred=preferred, include=include):
					with patch('pathspec._backends.agg._BEST_BACKEND', preferred):
						spec = PathSpec(patterns)
					result = spec.check_file('key.secret')
					self.assertEqual((result.include, result.index), (include, 2))
					self.assertEqual(spec.match_file('public.txt'), not include)

	def test_add_custom_pattern(self):
		spec = PathSpec.from_lines('gitignore', ['*'])
		other = PathSpec([SuffixPattern(False)], backend='simple')
		combined = spec + other
		self.assertTrue(spec.match_file('key.secret'))
		self.assertFalse(combined.match_file('key.secret'))
		original = spec
		spec += other
		self.assertIs(spec, original)
		self.assertFalse(spec.match_file('key.secret'))
		self.assertTrue(spec.match_file('public.txt'))


class EscapedSlashTest(PathSpecMixin, TestCase):
	"""
	Tests escaped slashes against Git's behavior.
	"""

	def test_spec_matching(self):
		for line, included, excluded in ESCAPED_SLASH_PATTERN_CASES:
			for sub_test in self.specs_from_lines(
				'gitignore',
				[line],
				sub_params=dict(line=line),
			):
				with sub_test() as spec:
					self.assertEqual(set(spec.match_files(included + excluded)), set(included))

	def test_negated_rule(self):
		for sub_test in self.specs_from_lines('gitignore', [
			'a/*.txt',
			r'!a\/keep.txt',
		]):
			with sub_test() as spec:
				self.assertTrue(spec.match_file('a/drop.txt'))
				result = spec.check_file('a/keep.txt')
				self.assertIs(result.include, False)
				self.assertEqual(result.index, 1)


class PathSpecCopyTest(TestCase):
	"""
	The :class:`PathSpecCopyTest` class tests that a :class:`.PathSpec` can be pickled
	and deep copied with every backend.
	"""

	def test_1_pickle_and_deepcopy(self):
		"""
		Test that the copies give the same results as the original.
		"""
		files = ['a.log', 'keep.log', 'build/x', 'src/a.py']
		for backend in ['simple', 're2', 'hyperscan']:
			# Cover a spec whose backend has nothing to compile too.
			for lines in [['*.log', '# comment', '!keep.log', 'build/'], []]:
				with self.subTest(backend, lines=lines):
					require_backend(backend)
					spec = PathSpec.from_lines('gitignore', lines, backend=backend)
					results = list(spec.check_files(files))

					for copied in [
						pickle.loads(pickle.dumps(spec)),
						deepcopy(spec),
					]:
						self.assertEqual(copied, spec)
						self.assertEqual(list(copied.check_files(files)), results)
