"""
This module provides aggregated private data and utilities functions about the
available backends.

WARNING: The *pathspec._backends* package is not part of the public API. Its
contents and structure are likely to change.
"""

from collections.abc import (
	Sequence)
from typing import (
	cast)

from pathspec.backend import (
	BackendNamesHint,
	_Backend)
from pathspec.pattern import (
	Pattern,
	RegexPattern)

from ._utils import (
	is_native_compatible)

from .hyperscan.base import (
	hyperscan,
	hyperscan_error)
from .hyperscan.gitignore import (
	HyperscanGiBackend)
from .hyperscan.pathspec import (
	HyperscanPsBackend)
from .re2._base import (
	re2)
from .re2.base import (
	re2_error)
from .re2.gitignore import (
	Re2GiBackend)
from .re2.pathspec import (
	Re2PsBackend)
from .simple.gitignore import (
	SimpleGiBackend)
from .simple.pathspec import (
	SimplePsBackend)

_BEST_BACKEND: BackendNamesHint
"""
The best available backend.
"""

if re2_error is None:
	_BEST_BACKEND = 're2'
elif hyperscan_error is None:
	_BEST_BACKEND = 'hyperscan'
else:
	_BEST_BACKEND = 'simple'


def _get_native_error(name: BackendNamesHint) -> type[Exception]:
	"""
	Get the error raised by the native library when it does not support a regular
	expression.

	*name* (:class:`str`) is the name of the native backend.

	Returns the error class (:class:`type`).
	"""
	return re2.error if name == 're2' else hyperscan.error  # type: ignore[union-attr]


def make_gitignore_backend(
	name: BackendNamesHint,
	patterns: Sequence[Pattern],
) -> _Backend:
	"""
	Create the specified backend with the supplied patterns for
	:class:`~pathspec.gitignore.GitIgnoreSpec`.

	*name* (:class:`str`) is the name of the backend.

	*patterns* (:class:`.Sequence` of :class:`.Pattern`) contains the compiled
	patterns.

	Returns the backend (:class:`._Backend`).
	"""
	if name == 'best':
		name = _BEST_BACKEND
		if name != 'simple':
			if all(map(is_native_compatible, patterns)):
				try:
					return make_gitignore_backend(name, patterns)
				except _get_native_error(name):
					pass

			# Only the simple backend supports custom patterns, compile flags that
			# cannot be translated, and all of the *re* syntax (e.g., lookaheads).
			name = 'simple'

	if name == 'hyperscan':
		return HyperscanGiBackend(cast(Sequence[RegexPattern], patterns))
	elif name == 're2':
		return Re2GiBackend(cast(Sequence[RegexPattern], patterns))
	elif name == 'simple':
		return SimpleGiBackend(cast(Sequence[RegexPattern], patterns))
	else:
		raise ValueError(f"Backend {name=!r} is invalid.")


def make_pathspec_backend(
	name: BackendNamesHint,
	patterns: Sequence[Pattern],
) -> _Backend:
	"""
	Create the specified backend with the supplied patterns for
	:class:`~pathspec.pathspec.PathSpec`.

	*name* (:class:`str`) is the name of the backend.

	*patterns* (:class:`.Sequence` of :class:`Pattern`) contains the compiled
	patterns.

	Returns the backend (:class:`._Backend`).
	"""
	if name == 'best':
		name = _BEST_BACKEND
		if name != 'simple':
			if all(map(is_native_compatible, patterns)):
				try:
					return make_pathspec_backend(name, patterns)
				except _get_native_error(name):
					pass

			# Only the simple backend supports custom patterns, compile flags that
			# cannot be translated, and all of the *re* syntax (e.g., lookaheads).
			name = 'simple'

	if name == 'hyperscan':
		return HyperscanPsBackend(cast(Sequence[RegexPattern], patterns))
	elif name == 're2':
		return Re2PsBackend(cast(Sequence[RegexPattern], patterns))
	elif name == 'simple':
		return SimplePsBackend(patterns)
	else:
		raise ValueError(f"Backend {name=!r} is invalid.")
