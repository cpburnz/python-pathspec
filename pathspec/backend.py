"""
This module defines the necessary classes and type hints for exposing the bare
minimum of the internal implementations for the pattern (regular expression)
matching backends. The exact structure of the backends is not solidified and is
subject to change.
"""

from collections.abc import (
	Sequence)
from typing import (
	Callable,  # Replaced by `collections.abc.Callable` in 3.9.2.
	Literal,
	Optional)  # Replaced by `X | None` in 3.10.

from .pattern import (
	Pattern)

BackendNamesHint = Literal['best', 'hyperscan', 're2', 'simple']
"""
The supported backend values.
"""

BackendFactoryHint = Callable[[Sequence[Pattern]], 'Backend']
"""
Type hint for the *backend_factory* argument. It is called with the compiled
patterns, and returns the backend (:class:`.Backend`).
"""


class Backend(object):
	"""
	.. warning:: This class is public but experimental. Its methods and their
		signatures may change in a future release.

	The :class:`Backend` class is the abstract base class defining how to match
	files against patterns. Subclass it to use a custom backend with the
	*backend_factory* argument of :class:`~pathspec.pathspec.PathSpec` and
	:class:`~pathspec.gitignore.GitIgnoreSpec`.
	"""

	def match_file(self, file: str) -> tuple[Optional[bool], Optional[int]]:
		"""
		Check the file against the patterns.

		*file* (:class:`str`) is the normalized file path to check.

		Returns a :class:`tuple` containing whether to include *file* (:class:`bool`
		or :data:`None`), and the index of the last matched pattern (:class:`int` or
		:data:`None`).
		"""
		raise NotImplementedError((
			f"{self.__class__.__module__}.{self.__class__.__qualname__}.match_file() "
			f"must be implemented."
		))  # NotImplementedError
