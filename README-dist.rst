
PathSpec
========

*pathspec* is a utility library for pattern matching of file paths. So far this
only includes Git's `gitignore`_ pattern matching.

.. _`gitignore`: http://git-scm.com/docs/gitignore


Tutorial
--------

Say you have a "Projects" directory and you want to back it up, but only
certain files, and ignore others depending on certain conditions::

	>>> from pathspec import PathSpec
	>>> # The gitignore-style patterns for files to select, but we're including
	>>> # instead of ignoring.
	>>> spec_text = """
	...
	... # This is a comment because the line begins with a hash: "#"
	...
	... # Include several project directories (and all descendants) relative to
	... # the current directory. To reference only a directory you must end with a
	... # slash: "/"
	... /project-a/
	... /project-b/
	... /project-c/
	...
	... # Patterns can be negated by prefixing with exclamation mark: "!"
	...
	... # Ignore temporary files beginning or ending with "~" and ending with
	... # ".swp".
	... !~*
	... !*~
	... !*.swp
	...
	... # These are python projects so ignore compiled python files from
	... # testing.
	... !*.pyc
	...
	... # Ignore the build directories but only directly under the project
	... # directories.
	... !/*/build/
	...
	... """

The ``PathSpec`` class provides an abstraction around pattern implementations,
and we want to compile our patterns as "gitignore" patterns. You could call it a
wrapper for a list of compiled patterns::

	>>> spec = PathSpec.from_lines('gitignore', spec_text.splitlines())

If we wanted to manually compile the patterns, we can use the ``GitIgnoreBasicPattern``
class directly. It is used in the background for "gitignore" which internally
converts patterns to regular expressions::

	>>> from pathspec.patterns.gitignore.basic import GitIgnoreBasicPattern
	>>> patterns = map(GitIgnoreBasicPattern, spec_text.splitlines())
	>>> spec = PathSpec(patterns)

``PathSpec.from_lines()`` is a class method which simplifies that.

If you want to load the patterns from file, you can pass the file object
directly as well::

	>>> with open('patterns.list', 'r') as fh:
	>>>     spec = PathSpec.from_lines('gitignore', fh)

You can perform matching on a whole directory tree with::

	>>> matches = set(spec.match_tree_files('path/to/directory'))

Or you can perform matching on a specific set of file paths with::

	>>> matches = set(spec.match_files(file_paths))

Or check to see if an individual file matches::

	>>> is_matched = spec.match_file(file_path)

There's actually two implementations of "gitignore". The basic implementation is
used by ``PathSpec`` and follows patterns as documented by `gitignore`_.
However, Git's behavior differs from the documented patterns. There's some
edge-cases, and in particular, Git allows including files from excluded
directories which appears to contradict the documentation. ``GitIgnoreSpec``
handles these cases to more closely replicate Git's behavior::

	>>> from pathspec import GitIgnoreSpec
	>>> spec = GitIgnoreSpec.from_lines(spec_text.splitlines())

You do not specify the style of pattern for ``GitIgnoreSpec`` because it should
always use ``GitIgnoreSpecPattern`` internally.


Performance
-----------

Running lots of regular expression matches against thousands of files in Python
is slow. Alternate regular expression backends can be used to improve
performance. ``PathSpec`` and ``GitIgnoreSpec`` both accept a ``backend``
parameter to control the backend. The default is "best" to automatically choose
the best available backend. There are currently 3 backends.

The "simple" backend is the default and it simply uses Python's ``re.Pattern``
objects that are normally created. This can be the fastest when there's only 1
or 2 patterns.

The "hyperscan" backend uses the `hyperscan`_ library. Hyperscan tends to be at
least 2 times faster than "simple", and generally slower than "re2". This can be
faster than "re2" under the right conditions with pattern counts of 1-25.

The "re2" backend uses the `google-re2`_ library (not to be confused with the
*re2* library on PyPI which is unrelated and abandoned). Google's re2 tends to
be significantly faster than "simple", and 3 times faster than "hyperscan" at
high pattern counts.

When a pattern is a precompiled ``re.Pattern``, the "re2" and "hyperscan"
backends translate its compile flags to the global inline flags ``(?ims)``. The
``re.LOCALE``, ``re.VERBOSE``, and ``re.ASCII`` combined with ``re.IGNORECASE``
flags are only supported by the "simple" backend. The ``re.UNICODE`` flag is
ignored.

Precompiled expressions from other regex libraries keep their original engine
when using "best" or "simple". Explicit native backends reject these expressions
because their compile options cannot be preserved when rebuilding the pattern.
Patterns overriding ``match_file()`` also use "simple" during automatic backend
selection and are rejected by explicit native backends.

A backend from another package can be used with the ``backend_factory`` parameter.
It is called with the compiled patterns, and must return a
``pathspec.backend.Backend``. This is experimental, and may change in a future
release.

See `benchmarks_backends.md`_ for comparisons between native Python regular
expressions and the optional backends.


.. _`benchmarks_backends.md`: https://github.com/cpburnz/python-pathspec/blob/master/benchmarks_backends.md
.. _`google-re2`: https://pypi.org/project/google-re2/
.. _`hyperscan`: https://pypi.org/project/hyperscan/


FAQ
---


1. How do I ignore files like *.gitignore*?
+++++++++++++++++++++++++++++++++++++++++++

``GitIgnoreSpec`` (and ``PathSpec``) positively match files by default. To find
the files to keep, and exclude files like *.gitignore*, you need to set
``negate=True`` to flip the results::

	>>> from pathspec import GitIgnoreSpec
	>>> spec = GitIgnoreSpec.from_lines([...])
	>>> keep_files = set(spec.match_tree_files('path/to/directory', negate=True))
	>>> ignore_files = set(spec.match_tree_files('path/to/directory'))


2. Why does a directory-only pattern not match my directory path?
+++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

``match_file()`` and ``match_files()`` match the supplied paths without checking
the filesystem. A trailing slash identifies a directory, so a pattern such as
``build/`` matches ``build/`` and its descendants, but not the bare path
``build``::

	>>> from pathspec import GitIgnoreSpec
	>>> spec = GitIgnoreSpec.from_lines(['build/'])
	>>> spec.match_file('build')
	False
	>>> spec.match_file('build/')
	True
	>>> spec.match_file('build/output.txt')
	True

Append ``/`` to paths that you know are directories before passing them to these
methods. A ``pathlib.Path`` does not preserve a trailing slash, so append it to
the string representation instead. For paths that exist on disk,
``pathspec.util.append_dir_sep()`` does this for you by checking whether the
path is a directory::

	>>> from pathlib import Path
	>>> from pathspec.util import append_dir_sep
	>>> spec.match_file(append_dir_sep(Path('build')))
	True

The entry-based methods, such as ``match_tree_entries()``, add directory markers
automatically.


License
-------

*pathspec* is currently licensed under the `Mozilla Public License Version 2.0`_. See `LICENSING.md`_, `LICENSE-MPL-2.0`_ or the `FAQ`_ for more information.

In summary, you may use *pathspec* with any closed or open source project
without affecting the license of the larger work so long as you:

- give credit where credit is due,

- and release any custom changes made to *pathspec*.

.. _`Mozilla Public License Version 2.0`: http://www.mozilla.org/MPL/2.0
.. _`LICENSE-MPL-2.0`: LICENSE-MPL-2.0
.. _`LICENSING.md`: LICENSING.md
.. _`FAQ`: http://www.mozilla.org/MPL/2.0/FAQ.html


Source
------

The source code for *pathspec* is available from the GitHub repo
`cpburnz/python-pathspec`_.

.. _`cpburnz/python-pathspec`: https://github.com/cpburnz/python-pathspec


Installation
------------

*pathspec* is available for install through `PyPI`_::

	pip install pathspec

*pathspec* can also be built from source. The following packages will be
required:

- `build`_ (>=0.6.0)

*pathspec* can then be built and installed with::

	python -m build
	pip install dist/pathspec-*-py3-none-any.whl

The following optional dependencies can be installed:

- `google-re2`_: Enables optional "re2" backend.
- `hyperscan`_: Enables optional "hyperscan" backend.
- `typing-extensions`_: Improves some type hints.

.. _`PyPI`: http://pypi.python.org/pypi/pathspec
.. _`build`: https://pypi.org/project/build/
.. _`typing-extensions`: https://pypi.org/project/typing-extensions/


Documentation
-------------

Documentation for *pathspec* is available on `Read the Docs`_.

The full change history can be found in `CHANGES.rst`_ and `Change History`_.

An upgrade guide is available in `UPGRADING.rst`_ and `Upgrade Guide`_.

.. _`CHANGES.rst`: https://github.com/cpburnz/python-pathspec/blob/master/CHANGES.rst
.. _`Change History`: https://python-path-specification.readthedocs.io/en/stable/changes.html
.. _`Read the Docs`: https://python-path-specification.readthedocs.io
.. _`UPGRADING.rst`: https://github.com/cpburnz/python-pathspec/blob/master/UPGRADING.rst
.. _`Upgrade Guide`: https://python-path-specification.readthedocs.io/en/stable/upgrading.html


Other Languages
---------------

The related project `pathspec-ruby`_ (by *highb*) provides a similar library as
a `Ruby gem`_.

.. _`pathspec-ruby`: https://github.com/highb/pathspec-ruby
.. _`Ruby gem`: https://rubygems.org/gems/pathspec


Change History
==============


2.0.0 (TBD)
-----------

Major changes:

- TODO `Issue #116`_: Change license from MPL-2.0 to dual MIT and MPL-2.0.
- There have been many bug fixes to handle edge-cases to more closely match git's behavior. Out of an abundance of caution, the major version has been increased to 2.

API changes:

- Deprecated: `pathspec.util.RecursionError` is now an alias for `pathspec.util.RecursivePathError`. Python has had a built-in named `RecursionError` since 3.4. A `from pathspec import *` or `from pathspec.util import *` will no longer shadow Python's built-in `RecursionError`.
- Removed: `Pattern.__copy__()` because it did not do anything useful over Python's default shallow copy behavior.
- `TreeEntry.stat` will no longer be the `os.stat_result` of the linked node when using `iter_tree_entries(follow_links=False)`.
- Patterns no longer match file names with a trailing newline unless the pattern explicitly matches it.
- `GitIgnoreBasicPattern` raises `GitIgnorePatternError` instead of `re.error` for invalid range notation (e.g., `[z-a]`).
- A POSIX class next to a '-' in a gitignore bracket expression (e.g., `[[:digit:]-z]` or `[a-[:digit:]]`) is now invalid notation, like `[\d-z]` in Python's `re`. With `errors='git'`, it is still handled the same way as Git.
- Fixed many obscure edge cases to more closely match Git's behavior. Most were in `GitIgnoreSpec` / `GitIgnoreSpecPattern`, and some in `GitIgnoreBasicPattern`. Results may change subtly.
- `PathSpec` and `GitIgnoreSpec` now raise `TypeError` when created with a `bytes` pattern. File paths are always `str`, so the simple backend always failed to match them with `bytes` patterns. They only worked with the re2 and hyperscan backends, and not reliably. Decode the patterns to `str` instead.

New features:

- `Issue #126`_: `.iter_tree_files()` / `.iter_tree_entries()` methods now have a *subdir* parameter to allow traversing only part of the tree.
- `Issue #214`_: Added *backend_factory* parameter to `PathSpec` and `GitIgnoreSpec` to use a custom backend, and `pathspec.backend.Backend` as its base class. Both are experimental.
- `GitIgnoreBasicPattern` and `GitIgnoreSpecPattern` now accept an `errors` argument to `__init__()` and `pattern_to_regex()` to control how invalid patterns are handled: `'git'` (default for `GitIgnoreSpecPattern`) handles them the same way as Git, `'legacy'` (default for `GitIgnoreBasicPattern`) handles them the same way as previous versions, `'null'` discards the pattern, and `'raise'` raises `GitIgnorePatternError`.

Bug fixes:

- Hyperscan backend no longer fails on multibyte UTF-8 characters.
- Importing `pathspec` no longer fails when the re2 or hyperscan library is installed but fails to import. The default "best" backend uses another backend instead.
- A range in a gitignore bracket expression can end with '[', like in Git (e.g., `[#-[:x]` is the range `#-[` followed by `:` and `x`).
- `Pull #123`_: Ignore invalid gitignore bracket ranges for `GitIgnoreSpec`.
- `Pull #128`_: Support POSIX character classes (e.g. `[[:alpha:]]`) in gitignore bracket expressions.
- `Issue #129`_ / `Pull #132`_: Fix GitIgnoreSpec re-including files under an excluded directory
- `Pull #133`_: Capture the directory marker in the `*/**` regex shortcut so `!*/` can re-include directories.
- `Issue #134`_: GitIgnoreSpec: reverse and forward evaluation disagree.
- `Pull #135`_: Escape trailing spaces in `GitIgnoreSpecPattern.escape()`.
- `Issue #137`_ / `Pull #138`_: Patterns ending in `/**` no longer match their bare parent directory, preserving traversal to re-included children.
- `Issue #137`_ / `Pull #144`_: The excluded directory rule no longer applies to an ancestor directory which the spec itself re-includes.
- `Pull #139`_: Match newline characters in paths with `*` and `**`.
- `Pull #142`_ / `Pull #150`_ / `Pull #181`_: Fix trailing-space trimming after escaped backslashes.
- `Issue #146`_: pattern_to_regex raises on three lines git accepts (bare '!', '! ', lone '\').
- `Pull #147`_: Match directory entries with directory-only patterns. `PathSpec.match_entries()` and `.match_tree_entries()` will now match directory entries as directory paths (i.e., with a trailing `/`), instead of as file paths (no trailing `/`).
- `Pull #149`_: Handle directory-open errors through on_error during tree walks.
- `Pull #151`_: Preserve externally compiled regex flags during backend selection.
- `Pull #152`_: Anchor gitignore filename matches at the actual end of the path.
- `Pull #156`_: Avoid following symbolic link targets when checking file types in `iter_tree_files(follow_links=False)` / `iter_tree_entries(follow_links=False)`.
- `Pull #157`_: Handle backslash escapes in gitignore bracket expressions.
- `Pull #158`_: Ignore unmatched exclusions in `detailed_match_files()`.
- `Pull #159`_: Preserve PathSpec state when backend reconstruction fails.
- `Pull #160`_: Handle entry inspection errors when walking files.
- `Issue #161`_ / `Pull #162`_: Preserve custom patterns during automatic backend selection.
- `Pull #163`_: Keep gitignore bracket expressions within path segments.
- `Pull #164`_: Keep direct files included for directory-only terminal globstar patterns such as ``d/**/``.
- `Pull #165`_: Directory negations no longer re-include descendants of an excluded ancestor.
- `Pull #166`_: Escape literal regex set operators in gitignore bracket expressions so valid patterns compile when FutureWarning is treated as an error.
- `Pull #167`_: A gitignore pattern segment made of three or more asterisks (e.g., `***/x`) is now treated as a double-asterisk, matching Git.
- `Pull #170`_: Match escaped internal path separators in gitignore patterns without treating them as trailing backslashes.
- `Pull #171`_: An explicit `**/*/**` pattern no longer matches top-level directories, so a negation can re-include files below them.
- `Pull #173`_: Strip repeated './' prefixes before matching paths.
- `Pull #174`_: Tree walks now honor `on_error` for errors reading an open directory scan, preserving yielded entries and continuing with sibling directories.
- `Pull #175`_: Preserve foreign compiled regex options when selecting a backend.
- `Issue #176`_: Normalize redundant interior separators and current-directory components in matching paths, preserving original paths in matching results.
- `Issue #177`_: Preserve slashes inside gitignore bracket expressions while excluding path separators from their matches.
- `Pull #180`_: Treat a negated root-only gitignore pattern (`!/`) as a no-op instead of re-including directories.
- `Pull #182`_: Preserve subclass state when shallow-copying regular expression patterns, including subclasses without an include parameter.
- `Pull #184`_: Preserve overridden `RegexPattern.match_file()` implementations when selecting a backend.
- `Pull #188`_: Treat a trailing ``**\`` as an invalid gitignore pattern.
- `Issue #192`_ / `Pull #193`_: Pattern `[z-a]` raises re.error, Git accepts the pattern.
- `Pull #194`_: Escape a leading ':', '.' or '=' in gitignore bracket expressions.
- `Issue #196`_: Hyperscan backend misses matches with hyperscan 0.7.23–0.9.1 (Vectorscan 5.4.12 bug).
- `Pull #197`_: Skip inactive compiled expressions in `RegexPattern.match_file()`.
- `Pull #206`_: The re2 and hyperscan backends now support surrogates in file paths and patterns (e.g., from `os.fsdecode()` on a file name which is not valid UTF-8) instead of raising `UnicodeEncodeError`.
- `Pull #210`_: Escape a trailing carriage return in `GitIgnoreBasicPattern.escape()` and `GitIgnoreSpecPattern.escape()`.
- `Pull #211`_: Support `None` for *pattern_factory* in `GitIgnoreSpec.from_lines()` when the arguments are in the reversed order (e.g., `GitIgnoreSpec.from_lines(None, lines)`).
- `Pull #215`_: `GitIgnoreSpec.check_file()` and `.check_files()` no longer report a negated directory pattern as matching the files in that directory (e.g., `!a/` on `a/top.txt`).
- `Pull #218`_: `PathSpec` and `GitIgnoreSpec` can be pickled and deep copied when they use the re2 or hyperscan backend.
- `Pull #219`_: Make the hyperscan backends safe to use from multiple threads.
- `Pull #220`_: Allow ``CheckResult`` to be copied and pickled.
- `Issue #226`_ / `Pull #227`_: `PathSpec.from_lines()` and `GitIgnoreSpec.from_lines()` keep empty lines as null patterns, so `CheckResult.index` matches the position of the line. A custom *pattern_factory* now receives empty lines too.

Improvements:

- Mark Python 3.15 as supported.
- `Pull #207`_: Prevent exponential backtracking with many asterisks or double-asterisks in a gitignore pattern when using the simple backend on Python 3.11+.


.. _`Issue #116`: https://github.com/cpburnz/python-pathspec/issues/116
.. _`Pull #123`: https://github.com/cpburnz/python-pathspec/pull/123
.. _`Issue #126`: https://github.com/cpburnz/python-pathspec/issues/126
.. _`Pull #128`: https://github.com/cpburnz/python-pathspec/pull/128
.. _`Issue #129`: https://github.com/cpburnz/python-pathspec/issues/129
.. _`Pull #132`: https://github.com/cpburnz/python-pathspec/pull/132
.. _`Pull #133`: https://github.com/cpburnz/python-pathspec/pull/133
.. _`Issue #134`: https://github.com/cpburnz/python-pathspec/issues/134
.. _`Pull #135`: https://github.com/cpburnz/python-pathspec/pull/135
.. _`Issue #137`: https://github.com/cpburnz/python-pathspec/issues/137
.. _`Pull #138`: https://github.com/cpburnz/python-pathspec/pull/138
.. _`Pull #139`: https://github.com/cpburnz/python-pathspec/pull/139
.. _`Pull #142`: https://github.com/cpburnz/python-pathspec/pull/142
.. _`Pull #144`: https://github.com/cpburnz/python-pathspec/pull/144
.. _`Issue #146`: https://github.com/cpburnz/python-pathspec/issues/146
.. _`Pull #147`: https://github.com/cpburnz/python-pathspec/pull/147
.. _`Pull #149`: https://github.com/cpburnz/python-pathspec/pull/149
.. _`Pull #150`: https://github.com/cpburnz/python-pathspec/pull/150
.. _`Pull #151`: https://github.com/cpburnz/python-pathspec/pull/151
.. _`Pull #152`: https://github.com/cpburnz/python-pathspec/pull/152
.. _`Pull #156`: https://github.com/cpburnz/python-pathspec/pull/156
.. _`Pull #157`: https://github.com/cpburnz/python-pathspec/pull/157
.. _`Pull #158`: https://github.com/cpburnz/python-pathspec/pull/158
.. _`Pull #159`: https://github.com/cpburnz/python-pathspec/pull/159
.. _`Pull #160`: https://github.com/cpburnz/python-pathspec/pull/160
.. _`Issue #161`: https://github.com/cpburnz/python-pathspec/issues/161
.. _`Pull #162`: https://github.com/cpburnz/python-pathspec/pull/162
.. _`Pull #163`: https://github.com/cpburnz/python-pathspec/pull/163
.. _`Pull #164`: https://github.com/cpburnz/python-pathspec/pull/164
.. _`Pull #165`: https://github.com/cpburnz/python-pathspec/pull/165
.. _`Pull #166`: https://github.com/cpburnz/python-pathspec/pull/166
.. _`Pull #167`: https://github.com/cpburnz/python-pathspec/pull/167
.. _`Pull #170`: https://github.com/cpburnz/python-pathspec/pull/170
.. _`Pull #171`: https://github.com/cpburnz/python-pathspec/pull/171
.. _`Pull #173`: https://github.com/cpburnz/python-pathspec/pull/173
.. _`Pull #174`: https://github.com/cpburnz/python-pathspec/pull/174
.. _`Pull #175`: https://github.com/cpburnz/python-pathspec/pull/175
.. _`Issue #176`: https://github.com/cpburnz/python-pathspec/issues/176
.. _`Issue #177`: https://github.com/cpburnz/python-pathspec/issues/177
.. _`Pull #180`: https://github.com/cpburnz/python-pathspec/pull/180
.. _`Pull #181`: https://github.com/cpburnz/python-pathspec/pull/181
.. _`Pull #182`: https://github.com/cpburnz/python-pathspec/pull/182
.. _`Pull #184`: https://github.com/cpburnz/python-pathspec/pull/184
.. _`Pull #188`: https://github.com/cpburnz/python-pathspec/pull/188
.. _`Issue #192`: https://github.com/cpburnz/python-pathspec/issues/192
.. _`Pull #193`: https://github.com/cpburnz/python-pathspec/pull/193
.. _`Pull #194`: https://github.com/cpburnz/python-pathspec/pull/194
.. _`Issue #196`: https://github.com/cpburnz/python-pathspec/issues/196
.. _`Pull #197`: https://github.com/cpburnz/python-pathspec/pull/197
.. _`Pull #206`: https://github.com/cpburnz/python-pathspec/pull/206
.. _`Pull #207`: https://github.com/cpburnz/python-pathspec/pull/207
.. _`Pull #210`: https://github.com/cpburnz/python-pathspec/pull/210
.. _`Pull #211`: https://github.com/cpburnz/python-pathspec/pull/211
.. _`Issue #214`: https://github.com/cpburnz/python-pathspec/issues/214
.. _`Pull #215`: https://github.com/cpburnz/python-pathspec/pull/215
.. _`Pull #218`: https://github.com/cpburnz/python-pathspec/pull/218
.. _`Pull #219`: https://github.com/cpburnz/python-pathspec/pull/219
.. _`Pull #220`: https://github.com/cpburnz/python-pathspec/pull/220
.. _`Issue #226`: https://github.com/cpburnz/python-pathspec/issues/226
.. _`Pull #227`: https://github.com/cpburnz/python-pathspec/pull/227


1.1.1 (2026-04-26)
------------------

Improvements:

- Improved type checking with mypy and pyright.

Bug fixes:

- Fixed typing on `PathSpec[TPattern]` to `PathSpec[TPattern_co]`.
- Added missing variant type-hint `type[Pattern]` to `PathSpec.from_lines()` parameter `pattern_factory`.
- Fixed possible type error when using `+` and `+=` operators on `PathSpec`.


1.1.0 (2026-04-22)
------------------

New features:

- `Issue #108`_: Specialize pattern type for `PathSpec` as `PathSpec[TPattern]` for better debugging of `PathSpec().patterns`.

Bug fixes:

- `Issue #93`_: Git discards invalid range notation. `GitIgnoreSpecPattern` now discards patterns with invalid range notation like Git.
- `Pull #106`_: Fix escape() not escaping backslash characters.

Improvements:

- `Pull #110`_: Nicer debug print outs (and str for regex pattern).


.. _`Pull #106`: https://github.com/cpburnz/python-pathspec/pull/106
.. _`Issue #108`: https://github.com/cpburnz/python-pathspec/issues/108
.. _`Pull #110`: https://github.com/cpburnz/python-pathspec/pull/110


1.0.4 (2026-01-26)
------------------

Bug fixes:

- `Issue #103`_: Using re2 fails if pyre2 is also installed.

.. _`Issue #103`: https://github.com/cpburnz/python-pathspec/issues/103


1.0.3 (2026-01-09)
------------------

Bug fixes:

- `Issue #101`_: pyright strict errors with pathspec >= 1.0.0.
- `Issue #102`_: No module named 'tomllib'.


.. _`Issue #101`: https://github.com/cpburnz/python-pathspec/issues/101
.. _`Issue #102`: https://github.com/cpburnz/python-pathspec/issues/102


1.0.2 (2026-01-07)
------------------

Bug fixes:

- Type hint `collections.abc.Callable` does not properly replace `typing.Callable` until Python 3.9.2.


1.0.1 (2026-01-06)
------------------

Bug fixes:

- `Issue #100`_: ValueError(f"{patterns=!r} cannot be empty.") when using black.


.. _`Issue #100`: https://github.com/cpburnz/python-pathspec/issues/100


1.0.0 (2026-01-05)
------------------

Major changes:

- `Issue #91`_: Dropped support of EoL Python 3.8.
- Added concept of backends to allow for faster regular expression matching. The backend can be controlled using the `backend` argument to `PathSpec()`, `PathSpec.from_lines()`, `GitIgnoreSpec()`, and `GitIgnoreSpec.from_lines()`.
- Renamed "gitwildmatch" pattern back to "gitignore". The "gitignore" pattern behaves slightly differently when used with `PathSpec` (*gitignore* as documented) than with `GitIgnoreSpec` (replicates *Git*'s edge cases).

API changes:

- Breaking: protected method `pathspec.pathspec.PathSpec._match_file()` (with a leading underscore) has been removed and replaced by backends. This does not affect normal usage of `PathSpec` or `GitIgnoreSpec`. Only custom subclasses will be affected. If this breaks your usage, let me know by `opening an issue <https://github.com/cpburnz/python-pathspec/issues>`_.
- Deprecated: "gitwildmatch" is now an alias for "gitignore".
- Deprecated: `pathspec.patterns.GitWildMatchPattern` is now an alias for `pathspec.patterns.gitignore.spec.GitIgnoreSpecPattern`.
- Deprecated: `pathspec.patterns.gitwildmatch` module has been replaced by the `pathspec.patterns.gitignore` package.
- Deprecated: `pathspec.patterns.gitwildmatch.GitWildMatchPattern` is now an alias for `pathspec.patterns.gitignore.spec.GitIgnoreSpecPattern`.
- Deprecated: `pathspec.patterns.gitwildmatch.GitWildMatchPatternError` is now an alias for `pathspec.patterns.gitignore.GitIgnorePatternError`.
- Removed: `pathspec.patterns.gitwildmatch.GitIgnorePattern` has been deprecated since v0.4 (2016-07-15).
- Signature of method `pathspec.pattern.RegexPattern.match_file()` has been changed from `def match_file(self, file: str) -> RegexMatchResult | None` to `def match_file(self, file: AnyStr) -> RegexMatchResult | None` to reflect usage.
- Signature of class method `pathspec.pattern.RegexPattern.pattern_to_regex()` has been changed from `def pattern_to_regex(cls, pattern: str) -> tuple[str, bool]` to `def pattern_to_regex(cls, pattern: AnyStr) -> tuple[AnyStr | None, bool | None]` to reflect usage and documentation.

New features:

- Added optional "hyperscan" backend using `hyperscan`_ library. It will automatically be used when installed. This dependency can be installed with ``pip install 'pathspec[hyperscan]'``.
- Added optional "re2" backend using the `google-re2`_ library. It will automatically be used when installed. This dependency can be installed with ``pip install 'pathspec[re2]'``.
- Added optional dependency on `typing-extensions`_ library to improve some type hints.

Bug fixes:

- `Issue #93`_: Do not remove leading spaces.
- `Issue #95`_: Matching for files inside folder does not seem to behave like .gitignore's.
- `Issue #98`_: UnboundLocalError in RegexPattern when initialized with `pattern=None`.
- Type hint on return value of `pathspec.pattern.RegexPattern.match_file()` to match documentation.

Improvements:

- Mark Python 3.13 and 3.14 as supported.
- No-op patterns are now filtered out when matching files, slightly improving performance.
- Fix performance regression in `iter_tree_files()` from v0.10.


.. _`Issue #38`: https://github.com/cpburnz/python-pathspec/issues/38
.. _`Issue #91`: https://github.com/cpburnz/python-pathspec/issues/91
.. _`Issue #93`: https://github.com/cpburnz/python-pathspec/issues/93
.. _`Issue #95`: https://github.com/cpburnz/python-pathspec/issues/95
.. _`Issue #98`: https://github.com/cpburnz/python-pathspec/issues/98
.. _`google-re2`: https://pypi.org/project/google-re2/
.. _`hyperscan`: https://pypi.org/project/hyperscan/
.. _`typing-extensions`: https://pypi.org/project/typing-extensions/
