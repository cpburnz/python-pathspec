# Agent Instructions

## Do not use Git's source code or other GPL code

*pathspec* is licensed under MPL-2.0, with new code dual-licensed under MIT and MPL-2.0 (see LICENSING.md). Git is licensed under GPL-2.0. To keep GPL code out of *pathspec*, compatibility with Git is worked out from Git's observable behavior, never from its source code.

- **Do not** download, open, search, read, quote, or summarize Git's source code (e.g., `wildmatch.c`, `dir.c`), including its tests, mirrors, and forks.
- **Do not** do so for other GPL implementations of the same logic either (e.g., rsync's `wildmatch.c`), or for ports and translations of them.
- General knowledge of how Git behaves is fine. Write code from Git's observed behavior, as shown by `git check-ignore`.
- The gitignore documentation may be read to learn the intended behavior. Do not copy its text into code, comments, or docstrings.

## Check Git's behavior by running Git

Use `git check-ignore` as the reference for how a pattern should match. Verify results with Git 2.52.0 or later:

```sh
repo=$(mktemp -d) && git -C "$repo" init -q
printf '%s\n' 'q[z-a]' > "$repo/.gitignore"
printf '%s\0' qa qz qb | git -C "$repo" check-ignore --no-index --stdin -z -v -n | tr '\0' '\n'
```

- Each path outputs 4 fields: source, line number, pattern, and path. The first 3 are empty when no pattern matches. A matching pattern that starts with `!` means the path is not ignored.
- Paths starting with `:` have a special meaning to Git. Add a prefix (e.g., `q`) to both the pattern and the paths to avoid it.
- `--no-index` allows checking paths that do not exist. When directories matter, create the real files and directories, and check those instead.

Any change made to match Git's behavior needs a test with expected results confirmed this way. Mention the Git version used in the commit message or pull request.
