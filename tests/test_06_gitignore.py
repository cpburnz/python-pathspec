"""
This script tests :class:`.GitIgnoreSpec`.
"""

import pickle
import unittest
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
from typing import (
	Any,
	Callable,  # Replaced by `collections.abc.Callable` in 3.9.2.
	Optional,  # Replaced by `X | None` in 3.10.
	Protocol)
from unittest import (
	SkipTest,
	TestCase)

from pathspec.backend import (
	BackendNamesHint,
	_Backend)
from pathspec._backends.hyperscan.gitignore import (
	HyperscanGiBackend)
from pathspec._backends.re2.gitignore import (
	Re2GiBackend)
from pathspec._backends.simple.gitignore import (
	SimpleGiBackend)
from pathspec.gitignore import (
	GitIgnoreSpec)
from pathspec.pattern import (
	Pattern)
from pathspec._typing import (
	AnyStr)  # Removed in 3.18.

from .util import (
	check_files_in_threads,
	debug_results,
	get_includes,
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


class SubTestContext(Protocol):
	def __call__(self) -> AbstractContextManager[GitIgnoreSpec]:
		...


class GitIgnoreSpecMixin(object):
	"""
	Provides utility methods for tests.
	"""

	def specs_from_lines(
		self,
		lines: Iterable[AnyStr],
		sub_params: Optional[dict[str, Any]] = None,
	) -> Iterator[SubTestContext]:
		"""
		Parameterize `GitIgnoreSpec.from_lines()` for each backend and configuration
		to begin a subtest. This is used to test the behavior of every backend.
		Every backend should be tested when testing anything related to patterns.

		*lines* (:class:`Iterable` of :class:`str`) yields the lines.

		*sub_params* (:class:`dict`) contains additional parameters for the
		subtest.

		Yields each subtest context (:class:`SubTestContext`) for the
		:class:`GitIgnoreSpec`.
		"""
		use_lines = list(lines)

		if sub_params is None:
			sub_params = {}

		configs: list[tuple[
			str, BackendNamesHint, Optional[Callable[[Sequence[Pattern]], _Backend]]
		]] = []

		# Simple backend, no optimizations.
		configs.append((
			"simple (unopt)",
			'simple',
			partial(SimpleGiBackend, no_filter=True, no_reverse=True),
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
					partial(HyperscanGiBackend, _debug_exprs=True),
				))
				configs.append((
					f"hyperscan (reverse)",
					backend,
					partial(HyperscanGiBackend, _debug_exprs=True, _test_sort=reverse_inplace)
				))
				configs.append((
					f"hyperscan (shuffle)",
					backend,
					partial(HyperscanGiBackend, _debug_exprs=True, _test_sort=shuffle_inplace)
				))
			elif backend == 're2':
				configs.append((
					f"re2 (forward)",
					backend,
					partial(Re2GiBackend, _debug_regex=True),
				))
				configs.append((
					f"re2 (reverse)",
					backend,
					partial(Re2GiBackend, _debug_regex=True, _test_sort=reverse_inplace)
				))
				configs.append((
					f"re2 (shuffle)",
					backend,
					partial(Re2GiBackend, _debug_regex=True, _test_sort=shuffle_inplace)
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
				has_error = False
				with self.subTest(_label, **sub_params):
					try:
						spec = GitIgnoreSpec.from_lines(
							use_lines,
							backend=_backend,
							_test_backend_factory=_backend_factory,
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
		lines: Iterable[AnyStr],
		sub_params: Optional[dict[str, Any]] = None,
	) -> Iterator[SubTestContext]:
		"""
		Parameterize `GitIgnoreSpec.from_lines()` for each backend and configuration
		to begin a subtest. This should be used to test behavior unrelated to
		backends and patterns.

		*lines* (:class:`Iterable` of :class:`str`) yields the lines.

		*sub_params* (:class:`dict`) contains additional parameters for the
		subtest.

		Yields each subtest context (:class:`SubTestContext`) for the
		:class:`GitIgnoreSpec`.
		"""
		use_lines = list(lines)

		if sub_params is None:
			sub_params = {}

		@contextmanager
		def _sub_test():
			has_error = False
			with self.subTest("simple", **sub_params):
				try:
					spec = GitIgnoreSpec.from_lines(use_lines, backend='simple')
				except Exception:
					has_error = True
					raise

				yield spec

			if has_error:
				raise Exception("Subtest failed.")

		yield _sub_test


class GitIgnoreSpecTest(GitIgnoreSpecMixin, TestCase):
	"""
	The :class:`GitIgnoreSpecTest` class tests the :class:`.GitIgnoreSpec` class.
	"""

	def test_01_reversed_args(self):
		"""
		Test reversed args for `.from_lines()`.
		"""
		files = {
			'a.txt',
			'b.bin',
		}
		for factory in ('gitignore', None):
			with self.subTest(factory=factory):
				spec = GitIgnoreSpec.from_lines(factory, ['*.txt'])

				results = list(spec.check_files(files))
				ignores = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(ignores, {
					'a.txt',
				}, debug)

	def test_02_dir_exclusions(self):
		"""
		Test directory exclusions.
		"""
		for sub_test in self.specs_from_lines([
			'*.txt',
			'!test1/',
		]):
			with sub_test() as spec:
				files = {
					'test1/a.txt',
					'test1/b.bin',
					'test1/c/c.txt',
					'test2/a.txt',
					'test2/b.bin',
					'test2/c/c.txt',
				}

				results = list(spec.check_files(files))
				ignores = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(ignores, {
					'test1/a.txt',
					'test1/c/c.txt',
					'test2/a.txt',
					'test2/c/c.txt',
				}, debug)
				self.assertEqual(files - ignores, {
					'test1/b.bin',
					'test2/b.bin',
				}, debug)

	def test_02_dir_reinclusion_whitelist(self):
		"""
		Test that a directory re-included by a directory-only pattern is not
		reported as ignored.

		The whitelist idiom ("*" ignores everything, "!*/" keeps descending into
		directories, "!*.py" keeps the files of interest) only works if asking
		about the directory answers what Git answers. A consumer asks about the
		directory precisely to decide whether to descend, so reporting "sub/" as
		ignored silently drops every file below it.
		"""
		for sub_test in self.specs_from_lines([
			'*',
			'!*/',
			'!*.py',
		]):
			with sub_test() as spec:
				# Confirmed results with git check-ignore (v2.55.0).
				dirs = {
					'sub/',    # 2:!*/
					'sub/d/',  # 2:!*/
				}
				self.assertEqual({_dir for _dir in dirs if spec.match_file(_dir)}, set())

				# Confirmed results with git check-ignore (v2.55.0).
				files = {
					'a.py',        # 3:!*.py
					'a.txt',       # 1:*
					'sub/b.py',    # 3:!*.py
					'sub/b.txt',   # 1:*
					'sub/d/c.py',  # 3:!*.py
				}

				results = list(spec.check_files(files))
				ignores = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(ignores, {
					'a.txt',
					'sub/b.txt',
				}, debug)

	def test_02_file_exclusions(self):
		"""
		Test file exclusions.
		"""
		for sub_test in self.specs_from_lines([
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

				results = list(spec.check_files(files))
				ignores = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(ignores, {
					'X/a.txt',
					'X/Z/c.txt',
					'Y/a.txt',
					'Y/Z/c.txt',
				}, debug)
				self.assertEqual(files - ignores, {
					'X/b.txt',
					'Y/b.txt',
				}, debug)

	def test_02_issue_41_a(self):
		"""
		Test including a file and excluding a directory with the same name pattern,
		scenario A.
		"""
		for sub_test in self.specs_from_lines([
			'*.yaml',
			'!*.yaml/',
		]):
			with sub_test() as spec:
				# Confirmed results with git (v2.42.0).
				files = {
					'dir.yaml/file.sql',   # -
					'dir.yaml/file.yaml',  # 1:*.yaml
					'dir.yaml/index.txt',  # -
					'dir/file.sql',        # -
					'dir/file.yaml',       # 1:*.yaml
					'dir/index.txt',       # -
					'file.yaml',           # 1:*.yaml
				}

				results = list(spec.check_files(files))
				ignores = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(ignores, {
					'dir.yaml/file.yaml',
					'dir/file.yaml',
					'file.yaml',
				}, debug)
				self.assertEqual(files - ignores, {
					'dir.yaml/file.sql',
					'dir.yaml/index.txt',
					'dir/file.sql',
					'dir/index.txt',
				}, debug)

	def test_02_issue_41_b(self):
		"""
		Test including a file and excluding a directory with the same name pattern,
		scenario B.
		"""
		for sub_test in self.specs_from_lines([
			'!*.yaml/',
			'*.yaml',
		]):
			with sub_test() as spec:
				# Confirmed results with git (v2.42.0).
				files = {
					'dir.yaml/file.sql',   # 2:*.yaml
					'dir.yaml/file.yaml',  # 2:*.yaml
					'dir.yaml/index.txt',  # 2:*.yaml
					'dir/file.sql',        # -
					'dir/file.yaml',       # 2:*.yaml
					'dir/index.txt',       # -
					'file.yaml',           # 2:*.yaml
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

	def test_02_issue_41_c(self):
		"""
		Test including a file and excluding a directory with the same name pattern,
		scenario C.
		"""
		for sub_test in self.specs_from_lines([
			'*.yaml',
			'!dir.yaml',
		]):
			with sub_test() as spec:
				# Confirmed results with git check-ignore (v2.42.0).
				files = {
					'dir.yaml/file.sql',   # -
					'dir.yaml/file.yaml',  # 1:*.yaml
					'dir.yaml/index.txt',  # -
					'dir/file.sql',        # -
					'dir/file.yaml',       # 1:*.yaml
					'dir/index.txt',       # -
					'file.yaml',           # 1:*.yaml
				}

				results = list(spec.check_files(files))
				ignores = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(ignores, {
					'dir.yaml/file.yaml',
					'dir/file.yaml',
					'file.yaml',
				}, debug)
				self.assertEqual(files - ignores, {
					'dir.yaml/file.sql',
					'dir.yaml/index.txt',
					'dir/file.sql',
					'dir/index.txt',
				}, debug)

	def test_03_subdir(self):
		"""
		Test matching files in a subdirectory of an included directory.
		"""
		for sub_test in self.specs_from_lines([
			"dirG/",
		]):
			with sub_test() as spec:
				files = {
					'fileA',
					'fileB',
					'dirD/fileE',
					'dirD/fileF',
					'dirG/dirH/fileI',
					'dirG/dirH/fileJ',
					'dirG/fileO',
				}

				results = list(spec.check_files(files))
				ignores = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(ignores, {
					'dirG/dirH/fileI',
					'dirG/dirH/fileJ',
					'dirG/fileO',
				}, debug)
				self.assertEqual(files - ignores, {
					'fileA',
					'fileB',
					'dirD/fileE',
					'dirD/fileF',
				}, debug)

	def test_03_issue_19_a(self):
		"""
		Test matching files in a subdirectory of an included directory, scenario A.
		"""
		for sub_test in self.specs_from_lines([
			"dirG/",
		]):
			with sub_test() as spec:
				files = {
					'fileA',
					'fileB',
					'dirD/fileE',
					'dirD/fileF',
					'dirG/dirH/fileI',
					'dirG/dirH/fileJ',
					'dirG/fileO',
				}

				results = list(spec.check_files(files))
				ignores = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(ignores, {
					'dirG/dirH/fileI',
					'dirG/dirH/fileJ',
					'dirG/fileO',
				}, debug)
				self.assertEqual(files - ignores, {
					'fileA',
					'fileB',
					'dirD/fileE',
					'dirD/fileF',
				}, debug)

	def test_03_issue_19_b(self):
		"""
		Test matching files in a subdirectory of an included directory, scenario B.
		"""
		for sub_test in self.specs_from_lines([
			"dirG/*",
		]):
			with sub_test() as spec:
				files = {
					'fileA',
					'fileB',
					'dirD/fileE',
					'dirD/fileF',
					'dirG/dirH/fileI',
					'dirG/dirH/fileJ',
					'dirG/fileO',
				}

				results = list(spec.check_files(files))
				ignores = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(ignores, {
					'dirG/dirH/fileI',
					'dirG/dirH/fileJ',
					'dirG/fileO',
				}, debug)
				self.assertEqual(files - ignores, {
					'fileA',
					'fileB',
					'dirD/fileE',
					'dirD/fileF',
				}, debug)

	def test_03_issue_19_c(self):
		"""
		Test matching files in a subdirectory of an included directory, scenario C.
		"""
		for sub_test in self.specs_from_lines([
			"dirG/**",
		]):
			with sub_test() as spec:
				files = {
					'fileA',
					'fileB',
					'dirD/fileE',
					'dirD/fileF',
					'dirG/dirH/fileI',
					'dirG/dirH/fileJ',
					'dirG/fileO',
				}

				results = list(spec.check_files(files))
				ignores = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(ignores, {
					'dirG/dirH/fileI',
					'dirG/dirH/fileJ',
					'dirG/fileO',
				}, debug)
				self.assertEqual(files - ignores, {
					'fileA',
					'fileB',
					'dirD/fileE',
					'dirD/fileF',
				}, debug)

	def test_04_issue_62(self):
		"""
		Test including all files and excluding a directory.
		"""
		for sub_test in self.specs_from_lines([
			'*',
			'!product_dir/',
		]):
			with sub_test() as spec:
				files = {
					'anydir/file.txt',
					'product_dir/file.txt',
				}

				results = list(spec.check_files(files))
				ignores = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(ignores, {
					'anydir/file.txt',
					'product_dir/file.txt',
				}, debug)

	def test_05_issue_39(self):
		"""
		Test excluding files in a directory.
		"""
		for sub_test in self.specs_from_lines([
			'*.log',
			'!important/*.log',
			'trace.*',
		]):
			with sub_test() as spec:
				files = {
					'a.log',
					'b.txt',
					'important/d.log',
					'important/e.txt',
					'trace.c',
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

	def test_06_issue_64(self):
		"""
		Test using a double asterisk pattern.
		"""
		for sub_test in self.specs_from_lines([
			"**",
		]):
			with sub_test() as spec:
				files = {
					'x',
					'y.py',
					'A/x',
					'A/y.py',
					'A/B/x',
					'A/B/y.py',
					'A/B/C/x',
					'A/B/C/y.py',
				}

				results = list(spec.check_files(files))
				ignores = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(ignores, files, debug)

	def test_07_issue_74(self):
		"""
		Test include directory should override exclude file.
		"""
		for sub_test in self.specs_from_lines([
			'*',  # Ignore all files by default
			'!*/',  # but scan all directories
			'!*.txt',  # Text files
			'/test1/**',  # ignore all in the directory
		]):
			with sub_test() as spec:
				files = {
					'test1/a.txt',    # 4:/test1/**
					'test1/b.bin',    # 4:/test1/**
					'test1/c/c.txt',  # 4:/test1/**
					'test2/a.txt',    # -
					'test2/b.bin',    # 1:*
					'test2/c/c.txt',  # -
				}

				results = list(spec.check_files(files))
				ignores = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(ignores, {
					'test1/a.txt',
					'test1/b.bin',
					'test1/c/c.txt',
					'test2/b.bin',
				}, debug)
				self.assertEqual(files - ignores, {
					'test2/a.txt',
					'test2/c/c.txt',
				}, debug)

	def test_08_issue_81_a(self):
		"""
		Test issue 81 whitelist, scenario A.
		"""
		for sub_test in self.specs_from_lines([
			"*",
			"!libfoo",
			"!libfoo/**",
		]):
			with sub_test() as spec:
				# Confirmed results with git (v2.42.0).
				files = {
					"ignore.txt",          # 1:*
					"libfoo/__init__.py",  # 3:!libfoo/**
				}

				results = list(spec.check_files(files))
				ignores = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(ignores, {
					"ignore.txt",
				}, debug)
				self.assertEqual(files - ignores, {
					"libfoo/__init__.py",
				}, debug)

	def test_08_issue_81_b(self):
		"""
		Test issue 81 whitelist, scenario B.
		"""
		for sub_test in self.specs_from_lines([
			"*",
			"!libfoo",
			"!libfoo/*",
		]):
			with sub_test() as spec:
				# Confirmed results with git (v2.42.0).
				files = {
					"ignore.txt",          # 1:*
					"libfoo/__init__.py",  # 3:!libfoo/*
				}

				results = list(spec.check_files(files))
				ignores = get_includes(results)
				debug = debug_results(spec, results)

				self.assertEqual(ignores, {
					"ignore.txt",
				}, debug)
				self.assertEqual(files - ignores, {
					"libfoo/__init__.py",
				}, debug)

	def test_08_issue_81_c(self):
		"""
		Test issue 81 whitelist, scenario C.
		"""
		for sub_test in self.specs_from_lines([
			"*",
			"!libfoo",
			"!libfoo/",
		]):
			with sub_test() as spec:
				# Confirmed results with git (v2.42.0).
				files = {
					"ignore.txt",          # 1:*
					"libfoo/__init__.py",  # 1:*
				}
				results = list(spec.check_files(files))
				ignores = get_includes(results)
				debug = debug_results(spec, results)
				self.assertEqual(ignores, {
					"ignore.txt",
					"libfoo/__init__.py",
				}, debug)
				self.assertEqual(files - ignores, set())

	def test_09_issue_100(self):
		"""
		Test an empty list of patterns.
		"""
		for sub_test in self.specs_from_lines([]):
			with sub_test() as spec:
				files = {'foo'}
				results = list(spec.check_files(files))
				includes = get_includes(results)
				debug = debug_results(spec, results)
				self.assertEqual(includes, set(), debug)

	def test_10_threads(self):
		"""
		Test checking files from multiple threads that share the spec.
		"""
		for sub_test in self.specs_from_lines([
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


class GitIgnoreSpecIssue139Test(GitIgnoreSpecMixin, TestCase):
	"""
	The :class:`GitIgnoreSpecIssue139Test` class tests the :class:`.GitIgnoreSpec`
	implementation for issue #139.
	"""

	def test_1(self):
		"""
		Test that glob-stars match newlines in names.
		"""
		for pattern, path in [
			("target", "line\nbreak/target"),
			("*/target", "line\nbreak/target"),
			("**/target", "line\nbreak/target"),
			("root/*/target", "root/line\nbreak/target"),
			("root/**/target", "root/line\nbreak/target"),
			("*/target", "\n/target"),
			("**/target", "\n/target"),
		]:
			for sub_test in self.specs_from_lines([pattern]):
				with sub_test() as spec:
					self.assertTrue(spec.match_file(path))


class GitIgnoreSpecIssue180Test(GitIgnoreSpecMixin, TestCase):
	"""
	The :class:`GitIgnoreSpecIssue180Test` class tests the :class:`.GitIgnoreSpec`
	implementation for pull request #180.
	"""

	def test_1_negated_root_noop(self):
		"""
		Test that a negated root-only pattern (``!/``) is a no-op, and does not
		cancel the directory patterns before it. Confirmed with Git 2.43.0.
		"""
		for lines, ignored, not_ignored in [
			(['a/', '!/'], ['a/', 'a/b/', 'a/b/c', 'a/f.txt'], ['top.txt']),
			(['/a/', '!/'], ['a/', 'a/b/', 'a/b/c', 'a/f.txt'], ['top.txt']),
			(['a/b/', '!/'], ['a/b/', 'a/b/c'], ['a/', 'a/f.txt']),
			(['a', '!/'], ['a/', 'a/b/', 'a/b/c', 'a/f.txt'], ['top.txt']),
			(['*.log', '!/'], ['x.log/', 'x.log/y'], ['top.txt']),
			(['a/*', '!/'], ['a/b/', 'a/b/c', 'a/f.txt'], ['top.txt']),
			(['a/', '!/', '*.txt'], ['a/b/c', 'a/f.txt', 'top.txt'], ['x.log/y']),
		]:
			for sub_test in self.specs_from_lines(lines):
				with sub_test() as spec:
					for path in ignored:
						self.assertTrue(spec.match_file(path), path)

					for path in not_ignored:
						self.assertFalse(spec.match_file(path), path)


class GitIgnoreSpecPull133Test(TestCase):
	"""
	The :class:`GitIgnoreSpecPull133Test` class tests the :class:`.GitIgnoreSpec`
	implementation for pull request #133.
	"""

	def test_1_backends_agree(self):
		"""
		Test that every backend gives the same results when "*", "**" or "!*" is
		combined with directory patterns. Before #133, the simple backend disagreed
		with the re2 and hyperscan backends for these.
		"""
		paths = ['a.txt', 'sub/', 'sub/b.py', 'sub/b.txt', 'sub/d/', 'sub/d/c.py']
		for lines in [
			['!*', '*/'],
			['!*', '**/'],
			['!*', '/*'],
			['*', '!*', '*/'],
			['*', 'sub/', '!*/'],
			['**', '!*/', 'sub/'],
		]:
			expected = GitIgnoreSpec.from_lines(lines, backend='simple')
			expected = [expected.check_file(path).include for path in paths]
			for backend in BACKENDS:
				with self.subTest(lines=lines, backend=backend):
					require_backend(backend)
					spec = GitIgnoreSpec.from_lines(lines, backend=backend)
					self.assertEqual(
						[spec.check_file(path).include for path in paths],
						expected,
					)


class GitIgnoreSpecMatchOrderTest(GitIgnoreSpecMixin, TestCase):
	"""
	The :class:`GitIgnoreSpecMatchOrderTest` class tests that every backend and
	configuration of :class:`.GitIgnoreSpec` resolves file and directory matches
	the same way, regardless of the order the patterns are checked or the matches
	are produced in.
	"""

	def test_1_include_dir_overrides_file(self):
		"""
		Test that the last file match takes precedence over directory matches,
		unless the last directory match comes after it and is an include. Before,
		the simple backend's reverse evaluation ignored the include directory
		match, and the re2 and hyperscan backends depended on the order of their
		matches.
		"""
		for lines, expected in [
			(['!*.py', '*/'], {
				'a.py': (False, 0),
				'sub/': (True, 1),
				'sub/b.py': (True, 1),
				'sub/b.txt': (True, 1),
				'sub/d/c.py': (True, 1),
			}),
			(['!*', '*/'], {
				'a.txt': (False, 0),
				'sub/': (True, 1),
				'sub/b.py': (True, 1),
				'sub/d/': (True, 1),
			}),
			(['!*', 'sub/**', '*/'], {
				'a.txt': (False, 0),
				'sub/b.py': (True, 2),
				'sub/d/c.py': (True, 2),
			}),
			(['*/', '!sub/'], {
				'sub/': (False, 1),
				'sub/b.py': (False, 1),
				'other/o.txt': (True, 0),
			}),
			(['*', '*/', '!*/'], {
				'a.txt': (True, 0),
				'sub/': (False, 2),
				'sub/b.py': (True, 0),
			}),
			(['*.txt', '!sub/', 'sub/d/'], {
				'a.txt': (True, 0),
				'sub/b.txt': (True, 0),
				'sub/d/c.txt': (True, 2),
			}),
			# A re-included directory does not override an earlier file match.
			(['TAGS', 'tags', '!tags/'], {
				'tags': (True, 1),
				'tags/': (False, 2),
				'tags/TAGS': (True, 0),
				'tags/a.c': (False, 2),
			}),
			(['*.log', '.yarn/*', '!.yarn/releases'], {
				'.yarn/cache/a.zip': (True, 1),
				'.yarn/releases/': (False, 2),
				'.yarn/releases/debug.log': (True, 0),
				'.yarn/releases/yarn.js': (False, 2),
			}),
		]:
			for sub_test in self.specs_from_lines(lines):
				with sub_test() as spec:
					results = {
						__path: (__res.include, __res.index)
						for __path, __res in zip(expected, map(spec.check_file, expected))
					}
					self.assertEqual(results, expected)


class GitIgnoreSpecCopyTest(TestCase):
	"""
	The :class:`GitIgnoreSpecCopyTest` class tests that a :class:`.GitIgnoreSpec` can be pickled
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
					spec = GitIgnoreSpec.from_lines(lines, backend=backend)
					results = list(spec.check_files(files))

					for copied in [
						pickle.loads(pickle.dumps(spec)),
						deepcopy(spec),
					]:
						self.assertEqual(copied, spec)
						self.assertEqual(list(copied.check_files(files)), results)
