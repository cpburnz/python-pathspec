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


0.12.1 (2023-12-10)
-------------------

Bug fixes:

- `Issue #84`_: PathSpec.match_file() returns None since 0.12.0.


.. _`Issue #84`: https://github.com/cpburnz/python-pathspec/issues/84


0.12.0 (2023-12-09)
-------------------

Major changes:

- Dropped support of EoL Python 3.7. See `Pull #82`_.

API changes:

- Signature of protected method `pathspec.pathspec.PathSpec._match_file()` (with a leading underscore) has been changed from `def _match_file(patterns: Iterable[Pattern], file: str) -> bool` to `def _match_file(patterns: Iterable[Tuple[int, Pattern]], file: str) -> Tuple[Optional[bool], Optional[int]]`.

New features:

- Added `pathspec.pathspec.PathSpec.check_*()` methods. These methods behave similarly to `.match_*()` but return additional information in the `pathspec.util.CheckResult` objects (e.g., `CheckResult.index` indicates the index of the last pattern that matched the file).
- Added `pathspec.pattern.RegexPattern.pattern` attribute which stores the original, uncompiled pattern.

Bug fixes:

- `Issue #81`_: GitIgnoreSpec behaviors differ from git.
- `Pull #83`_: Fix ReadTheDocs builds.

Improvements:

- Mark Python 3.12 as supported. See `Pull #82`_.
- Improve test debugging.
- Improve type hint on *on_error* parameter on `pathspec.pathspec.PathSpec.match_tree_entries()`.
- Improve type hint on *on_error* parameter on `pathspec.util.iter_tree_entries()`.


.. _`Issue #81`: https://github.com/cpburnz/python-pathspec/issues/81
.. _`Pull #82`: https://github.com/cpburnz/python-pathspec/pull/82
.. _`Pull #83`: https://github.com/cpburnz/python-pathspec/pull/83


0.11.2 (2023-07-28)
-------------------

New features:

- `Issue #80`_: match_files with negated path spec. `pathspec.PathSpec.match_*()` now have a `negate` parameter to make using *.gitignore* logic easier and more efficient.

Bug fixes:

- `Pull #76`_: Add edge case: patterns that end with an escaped space
- `Issue #77`_/`Pull #78`_: Negate with caret symbol as with the exclamation mark.


.. _`Pull #76`: https://github.com/cpburnz/python-pathspec/pull/76
.. _`Issue #77`: https://github.com/cpburnz/python-pathspec/issues/77
.. _`Pull #78`: https://github.com/cpburnz/python-pathspec/pull/78/
.. _`Issue #80`: https://github.com/cpburnz/python-pathspec/issues/80


0.11.1 (2023-03-14)
-------------------

Bug fixes:

- `Issue #74`_: Include directory should override exclude file.

Improvements:

- `Pull #75`_: Fix partially unknown PathLike type.
- Convert `os.PathLike` to a string properly using `os.fspath`.


.. _`Issue #74`: https://github.com/cpburnz/python-pathspec/issues/74
.. _`Pull #75`: https://github.com/cpburnz/python-pathspec/pull/75


0.11.0 (2023-01-24)
-------------------

Major changes:

- Changed build backend to `flit_core.buildapi`_ from `setuptools.build_meta`_. Building with `setuptools` through `setup.py` is still supported for distributions that need it. See `Issue #72`_.

Improvements:

- `Issue #72`_/`Pull #73`_: Please consider switching the build-system to flit_core to ease setuptools bootstrap.


.. _`flit_core.buildapi`: https://flit.pypa.io/en/latest/index.html
.. _`Issue #72`: https://github.com/cpburnz/python-pathspec/issues/72
.. _`Pull #73`: https://github.com/cpburnz/python-pathspec/pull/73


0.10.3 (2022-12-09)
-------------------

New features:

- Added utility function `pathspec.util.append_dir_sep()` to aid in distinguishing between directories and files on the file-system. See `Issue #65`_.

Bug fixes:

- `Issue #66`_/`Pull #67`_: Package not marked as py.typed.
- `Issue #68`_: Exports are considered private.
- `Issue #70`_/`Pull #71`_: 'Self' string literal type is Unknown in pyright.

Improvements:

- `Issue #65`_: Checking directories via match_file() does not work on Path objects.


.. _`Issue #65`: https://github.com/cpburnz/python-pathspec/issues/65
.. _`Issue #66`: https://github.com/cpburnz/python-pathspec/issues/66
.. _`Pull #67`: https://github.com/cpburnz/python-pathspec/pull/67
.. _`Issue #68`: https://github.com/cpburnz/python-pathspec/issues/68
.. _`Issue #70`: https://github.com/cpburnz/python-pathspec/issues/70
.. _`Pull #71`: https://github.com/cpburnz/python-pathspec/pull/71


0.10.2 (2022-11-12)
-------------------

Bug fixes:

- Fix failing tests on Windows.
- Type hint on *root* parameter on `pathspec.pathspec.PathSpec.match_tree_entries()`.
- Type hint on *root* parameter on `pathspec.pathspec.PathSpec.match_tree_files()`.
- Type hint on *root* parameter on `pathspec.util.iter_tree_entries()`.
- Type hint on *root* parameter on `pathspec.util.iter_tree_files()`.
- `Issue #64`_: IndexError with my .gitignore file when trying to build a Python package.

Improvements:

- `Pull #58`_: CI: add GitHub Actions test workflow.


.. _`Pull #58`: https://github.com/cpburnz/python-pathspec/pull/58
.. _`Issue #64`: https://github.com/cpburnz/python-pathspec/issues/64


0.10.1 (2022-09-02)
-------------------

Bug fixes:

- Fix documentation on `pathspec.pattern.RegexPattern.match_file()`.
- `Pull #60`_: Remove redundant wheel dep from pyproject.toml.
- `Issue #61`_: Dist failure for Fedora, CentOS, EPEL.
- `Issue #62`_: Since version 0.10.0 pure wildcard does not work in some cases.

Improvements:

- Restore support for legacy installations using `setup.py`. See `Issue #61`_.


.. _`Pull #60`: https://github.com/cpburnz/python-pathspec/pull/60
.. _`Issue #61`: https://github.com/cpburnz/python-pathspec/issues/61
.. _`Issue #62`: https://github.com/cpburnz/python-pathspec/issues/62


0.10.0 (2022-08-30)
-------------------

Major changes:

- Dropped support of EoL Python 2.7, 3.5, 3.6. See `Issue #47`_.
- The *gitwildmatch* pattern `dir/*` is now handled the same as `dir/`. This means `dir/*` will now match all descendants rather than only direct children. See `Issue #19`_.
- Added `pathspec.GitIgnoreSpec` class (see new features).
- Changed build system to `pyproject.toml`_ and build backend to `setuptools.build_meta`_ which may have unforeseen consequences.
- Renamed GitHub project from `python-path-specification`_ to `python-pathspec`_. See `Issue #35`_.

API changes:

- Deprecated: `pathspec.util.match_files()` is an old function no longer used.
- Deprecated: `pathspec.match_files()` is an old function no longer used.
- Deprecated: `pathspec.util.normalize_files()` is no longer used.
- Deprecated: `pathspec.util.iter_tree()` is an alias for `pathspec.util.iter_tree_files()`.
- Deprecated: `pathspec.iter_tree()` is an alias for `pathspec.util.iter_tree_files()`.
-	Deprecated: `pathspec.pattern.Pattern.match()` is no longer used. Use or implement
	`pathspec.pattern.Pattern.match_file()`.

New features:

- Added class `pathspec.gitignore.GitIgnoreSpec` (with alias `pathspec.GitIgnoreSpec`) to implement *gitignore* behavior not possible with standard `PathSpec` class. The particular *gitignore* behavior implemented is prioritizing patterns matching the file directly over matching an ancestor directory.

Bug fixes:

- `Issue #19`_: Files inside an ignored sub-directory are not matched.
- `Issue #41`_: Incorrectly (?) matches files inside directories that do match.
- `Pull #51`_: Refactor deprecated unittest aliases for Python 3.11 compatibility.
- `Issue #53`_: Symlink pathspec_meta.py breaks Windows.
- `Issue #54`_: test_util.py uses os.symlink which can fail on Windows.
- `Issue #55`_: Backslashes at start of pattern not handled correctly.
- `Pull #56`_: pyproject.toml: include subpackages in setuptools config
- `Issue #57`_: `!` doesn't exclude files in directories if the pattern doesn't have a trailing slash.

Improvements:

- Support Python 3.10, 3.11.
- Modernize code to Python 3.7.
- `Issue #52`_: match_files() is not a pure generator function, and it impacts tree_*() gravely.


.. _`python-path-specification`: https://github.com/cpburnz/python-path-specification
.. _`python-pathspec`: https://github.com/cpburnz/python-pathspec
.. _`pyproject.toml`: https://pip.pypa.io/en/stable/reference/build-system/pyproject-toml/
.. _`setuptools.build_meta`: https://setuptools.pypa.io/en/latest/build_meta.html
.. _`Issue #19`: https://github.com/cpburnz/python-pathspec/issues/19
.. _`Issue #35`: https://github.com/cpburnz/python-pathspec/issues/35
.. _`Issue #41`: https://github.com/cpburnz/python-pathspec/issues/41
.. _`Issue #47`: https://github.com/cpburnz/python-pathspec/issues/47
.. _`Pull #51`: https://github.com/cpburnz/python-pathspec/pull/51
.. _`Issue #52`: https://github.com/cpburnz/python-pathspec/issues/52
.. _`Issue #53`: https://github.com/cpburnz/python-pathspec/issues/53
.. _`Issue #54`: https://github.com/cpburnz/python-pathspec/issues/54
.. _`Issue #55`: https://github.com/cpburnz/python-pathspec/issues/55
.. _`Pull #56`: https://github.com/cpburnz/python-pathspec/pull/56
.. _`Issue #57`: https://github.com/cpburnz/python-pathspec/issues/57


0.9.0 (2021-07-17)
------------------

- `Issue #44`_/`Pull #50`_: Raise `GitWildMatchPatternError` for invalid git patterns.
- `Pull #45`_: Fix for duplicate leading double-asterisk, and edge cases.
- `Issue #46`_: Fix matching absolute paths.
- API change: `util.normalize_files()` now returns a `Dict[str, List[pathlike]]` instead of a `Dict[str, pathlike]`.
- Added type hinting.

.. _`Issue #44`: https://github.com/cpburnz/python-pathspec/issues/44
.. _`Pull #45`: https://github.com/cpburnz/python-pathspec/pull/45
.. _`Issue #46`: https://github.com/cpburnz/python-pathspec/issues/46
.. _`Pull #50`: https://github.com/cpburnz/python-pathspec/pull/50


0.8.1 (2020-11-07)
------------------

- `Pull #43`_: Add support for addition operator.

.. _`Pull #43`: https://github.com/cpburnz/python-pathspec/pull/43


0.8.0 (2020-04-09)
------------------

- `Issue #30`_: Expose what patterns matched paths. Added `util.detailed_match_files()`.
- `Issue #31`_: `match_tree()` doesn't return symlinks.
- `Issue #34`_: Support `pathlib.Path`\ s.
- Add `PathSpec.match_tree_entries` and `util.iter_tree_entries()` to support directories and symlinks.
- API change: `match_tree()` has been renamed to `match_tree_files()`. The old name `match_tree()` is still available as an alias.
- API change: `match_tree_files()` now returns symlinks. This is a bug fix but it will change the returned results.

.. _`Issue #30`: https://github.com/cpburnz/python-pathspec/issues/30
.. _`Issue #31`: https://github.com/cpburnz/python-pathspec/issues/31
.. _`Issue #34`: https://github.com/cpburnz/python-pathspec/issues/34


0.7.0 (2019-12-27)
------------------

- `Pull #28`_: Add support for Python 3.8, and drop Python 3.4.
- `Pull #29`_: Publish bdist wheel.

.. _`Pull #28`: https://github.com/cpburnz/python-pathspec/pull/28
.. _`Pull #29`: https://github.com/cpburnz/python-pathspec/pull/29


0.6.0 (2019-10-03)
------------------

- `Pull #24`_: Drop support for Python 2.6, 3.2, and 3.3.
- `Pull #25`_: Update README.rst.
- `Pull #26`_: Method to escape gitwildmatch.

.. _`Pull #24`: https://github.com/cpburnz/python-pathspec/pull/24
.. _`Pull #25`: https://github.com/cpburnz/python-pathspec/pull/25
.. _`Pull #26`: https://github.com/cpburnz/python-pathspec/pull/26


0.5.9 (2018-09-15)
------------------

- Fixed file system error handling.


0.5.8 (2018-09-15)
------------------

- Improved type checking.
- Created scripts to test Python 2.6 because Tox removed support for it.
- Improved byte string handling in Python 3.
- `Issue #22`_: Handle dangling symlinks.

.. _`Issue #22`: https://github.com/cpburnz/python-pathspec/issues/22


0.5.7 (2018-08-14)
------------------

- `Issue #21`_: Fix collections deprecation warning.

.. _`Issue #21`: https://github.com/cpburnz/python-pathspec/issues/21


0.5.6 (2018-04-06)
------------------

- Improved unit tests.
- Improved type checking.
- `Issue #20`_: Support current directory prefix.

.. _`Issue #20`: https://github.com/cpburnz/python-pathspec/issues/20


0.5.5 (2017-09-09)
------------------

- Add documentation link to README.


0.5.4 (2017-09-09)
------------------

- `Pull #17`_: Add link to Ruby implementation of *pathspec*.
- Add sphinx documentation.

.. _`Pull #17`: https://github.com/cpburnz/python-pathspec/pull/17


0.5.3 (2017-07-01)
------------------

- `Issue #14`_: Fix byte strings for Python 3.
- `Pull #15`_: Include "LICENSE" in source package.
- `Issue #16`_: Support Python 2.6.

.. _`Issue #14`: https://github.com/cpburnz/python-pathspec/issues/14
.. _`Pull #15`: https://github.com/cpburnz/python-pathspec/pull/15
.. _`Issue #16`: https://github.com/cpburnz/python-pathspec/issues/16


0.5.2 (2017-04-04)
------------------

- Fixed change log.


0.5.1 (2017-04-04)
------------------

- `Pull #13`_: Add equality methods to `PathSpec` and `RegexPattern`.

.. _`Pull #13`: https://github.com/cpburnz/python-pathspec/pull/13


0.5.0 (2016-08-22)
------------------

- `Issue #12`_: Add `PathSpec.match_file()`.
- Renamed `gitignore.GitIgnorePattern` to `patterns.gitwildmatch.GitWildMatchPattern`.
- Deprecated `gitignore.GitIgnorePattern`.

.. _`Issue #12`: https://github.com/cpburnz/python-pathspec/issues/12


0.4.0 (2016-07-15)
------------------

- `Issue #11`_: Support converting patterns into regular expressions without compiling them.
- API change: Subclasses of `RegexPattern` should implement `pattern_to_regex()`.

.. _`Issue #11`: https://github.com/cpburnz/python-pathspec/issues/11


0.3.4 (2015-08-24)
------------------

- `Pull #7`_: Fixed non-recursive links.
- `Pull #8`_: Fixed edge cases in gitignore patterns.
- `Pull #9`_: Fixed minor usage documentation.
- Fixed recursion detection.
- Fixed trivial incompatibility with Python 3.2.

.. _`Pull #7`: https://github.com/cpburnz/python-pathspec/pull/7
.. _`Pull #8`: https://github.com/cpburnz/python-pathspec/pull/8
.. _`Pull #9`: https://github.com/cpburnz/python-pathspec/pull/9


0.3.3 (2014-11-21)
------------------

- Improved documentation.


0.3.2 (2014-11-08)
------------------

- `Pull #5`_: Use tox for testing.
- `Issue #6`_: Fixed matching Windows paths.
- Improved documentation.
- API change: `spec.match_tree()` and `spec.match_files()` now return iterators instead of sets.

.. _`Pull #5`: https://github.com/cpburnz/python-pathspec/pull/5
.. _`Issue #6`: https://github.com/cpburnz/python-pathspec/issues/6


0.3.1 (2014-09-17)
------------------

- Updated README.


0.3.0 (2014-09-17)
------------------

- `Pull #3`_: Fixed trailing slash in gitignore patterns.
- `Pull #4`_: Fixed test for trailing slash in gitignore patterns.
- Added registered patterns.

.. _`Pull #3`: https://github.com/cpburnz/python-pathspec/pull/3
.. _`Pull #4`: https://github.com/cpburnz/python-pathspec/pull/4


0.2.2 (2013-12-17)
------------------

- Fixed setup.py.


0.2.1 (2013-12-17)
------------------

- Added tests.
- Fixed comment gitignore patterns.
- Fixed relative path gitignore patterns.


0.2.0 (2013-12-07)
------------------

- Initial release.
