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
	def parameterize_from_lines(
		self,
		lines: Iterable[AnyStr],
		sub_params: Optional[dict[str, Any]] = None,
	) -> Iterator[SubTestContext[GitIgnoreBasicPattern]]:
		"""
		Parameterize `PathSpec.from_lines()` and `GitIgnoreSpec.from_lines()` for
		each backend and configuration to begin a subtest.

		*lines* (:class:`Iterable` of :class:`str`) yields the lines.

		*sub_params* (:class:`dict`) contains additional parameters for the
		subtest.

		Yields each subtest context (:class:`SubTestContext`) for the
		:class:`PathSpec` or :class:`GitIgnoreSpec`.
		"""
		use_lines = list(lines)
		yield from PathSpecMixin.parameterize_from_lines(
			self, 'gitignore', use_lines, sub_params=sub_params,
		)
		# noinspection bad-return
		yield from GitIgnoreSpecMixin.parameterize_from_lines(
			self, use_lines, sub_params=sub_params,
		)


class SpecsTest(SpecsMixin, TestCase):
	"""
	Tests `PathSpec` and `GitIgnoreSpec`.
	"""

	def test_01_match_files_preserves_path_objects(self):
		"""
		Test that :meth:`PathSpec.match_files()` preserves original path objects.
		"""
		files = [
			Path('a.txt'),
			Path('b.log'),
			Path('c.txt'),
			Path('a.txt'),
		]
		for sub_test in self.parameterize_from_lines(['*.txt']):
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
