"""
This script tests that every 1.x backend keeps the v1.1.1 directory behavior of
:class:`.GitIgnoreSpec`: a later negation re-includes a file under an excluded
directory.

Git's excluded-directory rule (a file under an excluded directory cannot be
re-included) is a 2.0 change (`Issue #129`_ / `Pull #132`_, `Pull #144`_,
`Pull #165`_), so 1.x must not apply it on any backend.

.. _`Issue #129`: https://github.com/cpburnz/python-pathspec/issues/129
.. _`Pull #132`: https://github.com/cpburnz/python-pathspec/pull/132
.. _`Pull #144`: https://github.com/cpburnz/python-pathspec/pull/144
.. _`Pull #165`: https://github.com/cpburnz/python-pathspec/pull/165
"""

import unittest

from pathspec import (
	GitIgnoreSpec)
from pathspec.backend import (
	BackendNamesHint)

from .util import (
	require_backend)

BACKENDS: list[BackendNamesHint] = ['simple', 're2', 'hyperscan']
"""
The backends to test.
"""

CASES: list[tuple[list[str], str, tuple[bool, int]]] = [
	(['logs/', '!logs/KEEP'], 'logs/KEEP', (False, 1)),
	(['logs/', '!logs/KEEP'], 'logs/other', (True, 0)),
	(['build/', '!build/keep/'], 'build/keep/x', (False, 1)),
	(['build/', '!build/keep/'], 'build/other', (True, 0)),
]
"""
Each spec's lines, a file path, and the expected include and pattern index.
"""


class GitIgnoreV1DirectoriesTest(unittest.TestCase):
	"""
	The :class:`GitIgnoreV1DirectoriesTest` class tests that a negation
	re-includes a file under an excluded directory on every backend.
	"""

	def test_01_reinclude_under_excluded_directory(self):
		"""
		Test a later negation re-includes a file under an excluded directory.
		"""
		for backend in BACKENDS:
			for lines, path, expected in CASES:
				with self.subTest(backend=backend, lines=lines, path=path):
					require_backend(backend)
					spec = GitIgnoreSpec.from_lines(lines, backend=backend)
					result = spec.check_file(path)
					self.assertEqual((result.include, result.index), expected)
