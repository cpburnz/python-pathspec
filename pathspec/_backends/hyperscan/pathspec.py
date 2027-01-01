"""
This module provides the :module:`hyperscan` backend for :class:`~pathspec.pathspec.PathSpec`.

WARNING: The *pathspec._backends.hyperscan* package is not part of the public
API. Its contents and structure are likely to change.
"""
from __future__ import annotations

import threading
from collections.abc import (
	Sequence)
from typing import (
	Any,
	Callable,  # Replaced by `collections.abc.Callable` in 3.9.2.
	Optional)  # Replaced by `X | None` in 3.10.

try:
	import hyperscan
except Exception:
	hyperscan = None  # type: ignore[assignment]

from pathspec.backend import (
	_Backend)
from pathspec.pattern import (
	RegexPattern)
from pathspec._typing import (
	override)  # Added in 3.12.

from .._utils import (
	encode_utf8,
	enumerate_patterns,
	is_native_compatible,
	translate_end_anchor,
	translate_regex_flags)

from .base import (
	hyperscan_error)
from ._base import (
	HS_FLAGS,
	HS_USE_VECTORED_MODE,
	HS_VERSION,
	HS_VERSION_0_9_1,
	HyperscanExprDat,
	HyperscanExprDebug,
	compat_convert_utf8)


class HyperscanPsBackend(_Backend):
	"""
	The :class:`HyperscanPsBackend` class is the :module:`hyperscan`
	implementation used by :class:`~pathspec.pathspec.PathSpec` for matching
	files. The Hyperscan database uses block mode for matching files, or vectored
	mode for hyperscan versions affected by the Vectorscan 5.4.12 double-shufti
	bug (see :data:`HS_USE_VECTORED_MODE`).
	"""

	def __init__(
		self,
		patterns: Sequence[RegexPattern],
		*,
		_debug_exprs: Optional[bool] = None,
		_test_sort: Optional[Callable[[list], None]] = None,
	) -> None:
		"""
		Initialize the :class:`HyperscanPsBackend` instance.

		*patterns* (:class:`Sequence` of :class:`.RegexPattern`) contains the
		compiled patterns.
		"""
		if hyperscan is None:
			assert hyperscan_error is not None, (hyperscan, hyperscan_error)
			raise hyperscan_error

		use_patterns = enumerate_patterns(
			patterns, filter=True, reverse=False,
		)

		debug_exprs = bool(_debug_exprs)
		if use_patterns:
			db = self._make_db()
			expr_data = self._init_db(
				db=db,
				debug=debug_exprs,
				patterns=use_patterns,
				sort_ids=_test_sort,
			)
		else:
			# WARNING: The hyperscan database cannot be initialized with zero
			# patterns.
			db = None
			expr_data = []

		self._db: Optional[hyperscan.Database] = db  # type: ignore
		"""
		*_db* (:class:`hyperscan.Database`) is the Hyperscan database.
		"""

		self._debug_exprs = debug_exprs
		"""
		*_debug_exprs* (:class:`bool`) is whether to include additional debugging
		information for the expressions.
		"""

		self._expr_data: list[HyperscanExprDat] = expr_data
		"""
		*_expr_data* (:class:`list`) maps expression index (:class:`int`) to
		expression data (:class:`:class:`HyperscanExprDat`).
		"""

		self._local = threading.local()
		"""
		*_local* (:class:`threading.local`) stores the Hyperscan scratch space
		(:class:`hyperscan.Scratch`) of each thread. A scratch space can only be
		used by one scan at a time, so each thread needs its own.
		"""

		self._source_patterns: tuple[RegexPattern, ...] = tuple(patterns)
		"""
		*_source_patterns* (:class:`tuple` of :class:`.RegexPattern`) contains the
		patterns the backend was created from.
		"""

	def __reduce__(self) -> tuple[type[HyperscanPsBackend], tuple[tuple[RegexPattern, ...]]]:
		"""
		Support :mod:`pickle` and :func:`copy.deepcopy`. A
		:class:`hyperscan.Database` can be neither pickled nor copied, so recreate
		the backend from its patterns.
		"""
		return (self.__class__, (self._source_patterns,))

	@staticmethod
	def _init_db(
		db: hyperscan.Database,  # type: ignore
		debug: bool,
		patterns: list[tuple[int, RegexPattern]],
		sort_ids: Optional[Callable[[list[int]], None]],
	) -> list[HyperscanExprDat]:
		"""
		Initialize the Hyperscan database from the given patterns.

		*db* (:class:`hyperscan.Hyperscan`) is the Hyperscan database.

		*debug* (:class:`bool`) is whether to include additional debugging
		information for the expressions.

		*patterns* (:class:`~collections.abc.Sequence` of :class:`.RegexPattern`)
		contains the patterns.

		*sort_ids* (:class:`callable` or :data:`None`) is a function used to sort
		the compiled expression ids. This is used during testing to ensure the order
		of expressions is not accidentally relied on.

		Returns a :class:`list` indexed by expression id (:class:`int`) to its data
		(:class:`HyperscanExprDat`).
		"""
		# WARNING: Hyperscan raises a `hyperscan.error` exception when compiled with
		# zero elements.
		assert patterns, patterns

		# Prepare patterns.
		expr_data: list[HyperscanExprDat] = []
		exprs: list[bytes] = []
		for pattern_index, pattern in patterns:
			if not is_native_compatible(pattern):
				raise ValueError((
					f"patterns[{pattern_index}]={pattern!r} is not compatible with the "
					f"hyperscan backend. Use the simple backend instead."
				))

			pattern_include = pattern.include
			assert pattern_include is not None, (pattern_index, pattern)
			assert isinstance(pattern, RegexPattern), (pattern_index, pattern)
			re_pattern = pattern.regex
			assert re_pattern is not None, (pattern_index, pattern)
			if not isinstance(re_pattern.pattern, str):
				raise TypeError((
					f"patterns[{pattern_index}]={pattern!r} is a bytes pattern which is not "
					f"supported. Decode it to str first."
				))

			# Encode regex.
			regex = translate_end_anchor(re_pattern.pattern)
			regex = translate_regex_flags(regex, re_pattern.flags)

			if HS_VERSION >= HS_VERSION_0_9_1:
				regex_bytes = encode_utf8(regex)
			else:
				# Convert unicode for older version of hyperscan.
				regex_bytes = compat_convert_utf8(regex)

			if debug:
				expr_data.append(HyperscanExprDebug(
					include=pattern_include,
					index=pattern_index,
					is_dir_pattern=False,
					regex=regex,
				))
			else:
				expr_data.append(HyperscanExprDat(
					include=pattern_include,
					index=pattern_index,
					is_dir_pattern=False,
				))

			exprs.append(regex_bytes)

		# Sort expressions.
		ids = list(range(len(exprs)))
		if sort_ids is not None:
			sort_ids(ids)
			exprs = [exprs[__id] for __id in ids]

		# Compile patterns.
		db.compile(
			expressions=exprs,
			ids=ids,
			elements=len(exprs),
			flags=HS_FLAGS,
		)

		return expr_data

	@override
	def match_file(self, file: str) -> tuple[Optional[bool], Optional[int]]:
		"""
		Check the file against the patterns.

		*file* (:class:`str`) is the normalized file path to check.

		Returns a :class:`tuple` containing whether to include *file* (:class:`bool`
		or :data:`None`), and the index of the last matched pattern (:class:`int` or
		:data:`None`).
		"""
		# NOTICE: According to benchmarking, a method callback is 20% faster than
		# using a closure here.
		db = self._db
		if db is None:
			# Database was not initialized because there were no patterns. Return no
			# match.
			return (None, None)

		try:
			scratch = self._local.scratch
		except AttributeError:
			scratch = self._local.scratch = self._make_scratch(db)

		# The current match is stored per call so that the backend can be used by
		# multiple threads:
		# - *0* (:class:`bool` or :data:`None`) is the match include.
		# - *1* (:class:`int`) is the match index.
		out: list[Any] = [None, -1]

		# NOTICE: According to benchmarking, passing the arguments by position takes
		# about 20% less time than by keyword. The arguments are: data,
		# match_event_handler, flags, context, and scratch.
		if HS_USE_VECTORED_MODE:
			db.scan([encode_utf8(file)], self.__on_match, 0, out, scratch)
		else:
			db.scan(encode_utf8(file), self.__on_match, 0, out, scratch)

		out_include: Optional[bool]
		out_index: Optional[int]
		out_include, out_index = out
		if out_index == -1:
			out_index = None

		return (out_include, out_index)

	@staticmethod
	def _make_db() -> hyperscan.Database:  # type: ignore
		"""
		Create the Hyperscan database.

		Returns the database (:class:`hyperscan.Database`).
		"""
		assert hyperscan is not None, (hyperscan, hyperscan_error)
		if HS_USE_VECTORED_MODE:
			mode = hyperscan.HS_MODE_VECTORED
		else:
			mode = hyperscan.HS_MODE_BLOCK

		return hyperscan.Database(mode=mode)

	@staticmethod
	def _make_scratch(db: hyperscan.Database) -> hyperscan.Scratch:  # type: ignore
		"""
		Create a Hyperscan scratch space for the database.

		*db* (:class:`hyperscan.Database`) is the Hyperscan database.

		Returns the scratch space (:class:`hyperscan.Scratch`).
		"""
		assert hyperscan is not None, (hyperscan, hyperscan_error)
		return hyperscan.Scratch(db)

	def __on_match(
		self,
		expr_id: int,
		_from: int,
		_to: int,
		_flags: int,
		out: Any,
	) -> Optional[bool]:
		"""
		Called on each match.

		*expr_id* (:class:`int`) is the expression id (index) of the matched
		pattern.

		*out* (:class:`list`) stores the current match (see :meth:`match_file`).
		"""
		# Store match.
		# - WARNING: Hyperscan does not guarantee matches will be produced in order!
		#   Later expressions have higher priority.
		expr_dat = self._expr_data[expr_id]
		index = expr_dat.index
		if index > out[1]:
			out[0] = expr_dat.include
			out[1] = index

		return None
