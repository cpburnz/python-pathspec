"""
This script tests :class:`.GitIgnoreSpecPattern`.
"""

import re
from unittest import (
	TestCase)

from pathspec.patterns.gitignore.base import (
	GitIgnorePatternError,
	_BYTES_ENCODING)
from pathspec.patterns.gitignore.spec import (
	GitIgnoreSpecPattern,
	_DIR_MARK,
	_DIR_MARK_CG,
	_DIR_MARK_OPT,
	_MATCH_ALL)
from pathspec.patterns.gitwildmatch import (
	GitWildMatchPattern)
from pathspec.util import (
	lookup_pattern)

from .util import (
	GitIgnoreErrorHint)

ESCAPED_SLASH_FAIL_CASES: list[tuple[
	str,
	list[GitIgnoreErrorHint],
	list[GitIgnoreErrorHint],
]] = [
	('\\', [None, 'git', 'null'], ['raise']),
	('a\\', [None, 'git', 'null'], ['raise']),
	('**\\', [None, 'git', 'null'], ['raise']),
	('a/**\\', [None, 'git', 'null'], ['raise']),
]
"""
Escaped slash failure test cases.
"""

ESCAPED_SLASH_PATTERN_CASES: list[tuple[str, list[str], list[str]]] = [
	(r'a\/b', ['a/b', 'a/b/child'], ['a', 'ab', 'x/a/b']),
	(r'/a\/b', ['a/b', 'a/b/child'], ['ab', 'x/a/b']),
	(r'a\/b\/c', ['a/b/c', 'a/b/c/child'], ['a/b', 'x/a/b/c']),
	(r'a\/b/', ['a/b/', 'a/b/child'], ['a/b', 'x/a/b/child']),
	(r'a\/b*.py', ['a/b.py', 'a/beta.py'], ['a/b.txt', 'x/a/b.py']),
	(r'a\/[bc].py', ['a/b.py', 'a/c.py'], ['a/d.py', 'x/a/b.py']),
	(r'a\/*/b', ['a/x/b'], ['a/b', 'a/x/y/b']),
	(r'a\/**/b', ['a/b', 'a/x/b', 'a/x/y/b'], ['x/a/b', 'a/c']),
	# An escaped slash after a globstar is required, unlike the slash in "**/".
	(r'**\/b', ['a/b', 'a/x/b', 'a/b/child'], ['b', 'a/c']),
	(r'***\/b', ['a/b', 'a/x/b'], ['b', 'a/c']),
	(r'a/**\/b', ['a/x/b', 'a/x/y/b'], ['a/b', 'x/a/x/b']),
]
"""
Escaped slash test cases.
"""

LITERAL_TRAILING_GLOBSTAR_CASES: list[tuple[str, list[str], list[str]]] = [
	# Git treats asterisks after a literal prefix as a globstar when a slash
	# follows, verified with `git check-ignore` (git 2.43.0).
	('foo**/bar', ['foobar', 'foo/bar', 'foo/x/bar', 'foox/bar', 'foobar/child'],
		['foo', 'fooxbar', 'x/foo/bar', 'foo/x/baz']),
	('foo***/bar', ['foobar', 'foo/x/bar'], ['fooxbar']),
	('x/foo**/bar', ['x/foobar', 'x/foo/x/bar'], ['foobar', 'x/foo/x/baz']),
	('foo**/**/bar', ['foobar', 'foo/bar', 'foo/x/bar'], ['fooxbar']),
	('foo**/**', ['foo', 'foobar', 'foo/bar'], ['x/foo', 'fo']),
	('foo**/*', ['foo', 'foobar', 'foo/x'], ['x/foo']),
	# Only the first globstar in a pattern behaves this way.
	('**/foo**/bar', ['foo/bar', 'x/foo/bar', 'foox/bar'],
		['foobar', 'x/foobar', 'x/foo/x/bar']),
	('foo**/bar**/baz', ['foobar/baz', 'foo/bar/baz', 'foox/bar/baz'],
		['foobarbaz', 'foo/barbaz']),
	# A segment with another wildcard or escape is not a literal prefix.
	('foo?**/bar', ['foox/bar'], ['foobar', 'foox/x/bar']),
	(r'\foo**/bar', ['foo/bar', 'foox/bar'], ['foobar', 'foo/x/bar']),
]
"""
Literal trailing globstar test cases.
"""


class EscapedSlashTest(TestCase):
	"""
	Tests escaped slashes against Git's behavior.
	"""

	def test_backslash_parity(self):
		for count in (1, 2, 3, 4):
			line = 'a' + '\\' * count + '/b'
			path = 'a' + '\\' * (count // 2) + '/b'
			other = 'a' + '\\' * (count // 2 + 1) + '/b'
			with self.subTest(count=count, line=line):
				pattern = GitIgnoreSpecPattern(line)
				self.assertIsNotNone(pattern.match_file(path), path)
				self.assertIsNone(pattern.match_file(other), other)

	def test_failures(self):
		for line, null_errors, raise_errors in ESCAPED_SLASH_FAIL_CASES:
			for errors in null_errors:
				with self.subTest(line=line, errors=errors):
					pattern = GitIgnoreSpecPattern(line, errors=errors)
					self.assertIsNone(pattern.regex)
					self.assertIsNone(pattern.include)

			for errors in raise_errors:
				with self.subTest(line=line, errors=errors):
					with self.assertRaises(GitIgnorePatternError):
						GitIgnoreSpecPattern(line, errors=errors)

	def test_leading_and_terminal_slashes(self):
		for line in [r'a\/', r'a/**\/', r'a\/b\/']:
			for errors in (None, 'git', 'null'):
				with self.subTest(line=line):
					pattern = GitIgnoreSpecPattern(line, errors=errors)
					self.assertIsNone(pattern.regex)

			with self.subTest(line=line, errors='raise'):
				with self.assertRaises(GitIgnorePatternError):
					GitIgnoreSpecPattern(line, errors='raise')

		# An escaped leading slash is literal, rather than a root anchor.
		pattern = GitIgnoreSpecPattern(r'\/b')
		self.assertIsNone(pattern.match_file('b'))
		self.assertIsNone(pattern.match_file('a/b'))

	def test_pattern_matching(self):
		for line, included, excluded in ESCAPED_SLASH_PATTERN_CASES:
			with self.subTest(line=line):
				pattern = GitIgnoreSpecPattern(line)
				for path in included + excluded:
					with self.subTest(path=path):
						self.assertEqual(
							bool(pattern.match_file(path)),
							path in included,
							path,
						)


	def test_literal_trailing_globstar(self):
		for line, matches, non_matches in LITERAL_TRAILING_GLOBSTAR_CASES:
			with self.subTest(line=line):
				pattern = GitIgnoreSpecPattern(line)
				for path in matches:
					self.assertIsNotNone(pattern.match_file(path), path)
				for path in non_matches:
					self.assertIsNone(pattern.match_file(path), path)

class GitIgnoreSpecPatternTest(TestCase):
	"""
	Tests the ``GitIgnoreSpecPattern`` implementation.
	"""

	def test_00_empty(self):
		"""
		Tests an empty pattern.
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('')
		self.assertIsNone(regex)
		self.assertIsNone(include)

	def test_01_absolute(self):
		"""
		Tests an absolute path pattern.

		This should match:

			an/absolute/file/path
			an/absolute/file/path/foo

		This should NOT match:

			foo/an/absolute/file/path
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('/an/absolute/file/path')
		self.assertTrue(include)
		self.assertEqual(regex, f'^an/absolute/file/path{_DIR_MARK_OPT}')

		pattern = GitIgnoreSpecPattern(re.compile(regex), include)
		results = set(filter(pattern.match_file, [
			'an/absolute/file/path',
			'an/absolute/file/path/foo',
			'foo/an/absolute/file/path',
		]))
		self.assertEqual(results, {
			'an/absolute/file/path',
			'an/absolute/file/path/foo',
		})

	def test_01_absolute_ignore(self):
		"""
		Tests an ignore absolute path pattern.
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('!/foo/build')
		self.assertIs(include, False)
		self.assertEqual(regex, f'^foo/build{_DIR_MARK_OPT}')

		# NOTE: The pattern match is backwards because the pattern itself
		# does not consider the include attribute.
		pattern = GitIgnoreSpecPattern(re.compile(regex), include)
		results = set(filter(pattern.match_file, [
			'build/file.py',
			'foo/build/file.py',
		]))
		self.assertEqual(results, {
			'foo/build/file.py',
		})

	def test_01_absolute_root_1(self):
		"""
		Tests a single root absolute path pattern.

		This should NOT match any file (according to git check-ignore v2.4.1).
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('/')
		self.assertIsNone(regex)
		self.assertIsNone(include)

	def test_01_absolute_root_2_negate(self):
		"""
		Tests a single root absolute path pattern that's negated

		This should NOT match any file (according to git check-ignore v2.43.0).
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('!/')
		self.assertIsNone(regex)
		self.assertIsNone(include)

	def test_01_absolute_root_2_double_asterisk(self):
		"""
		Tests the root path patterns:

			/**
			/**/**
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('/**')
		self.assertTrue(include)
		self.assertIsNotNone(regex)

		equiv_regex, include = GitIgnoreSpecPattern.pattern_to_regex('/**/**')
		self.assertTrue(include)
		self.assertEqual(equiv_regex, regex)

		reject_regex, include = GitIgnoreSpecPattern.pattern_to_regex('/')
		self.assertNotEqual(reject_regex, regex)
		self.assertIsNone(include)

		equiv_regex, include = GitIgnoreSpecPattern.pattern_to_regex('**')
		self.assertTrue(include)
		self.assertEqual(equiv_regex, regex)

	def test_01_relative(self):
		"""
		Tests a relative path pattern.

		This should match:

			spam
			spam/
			foo/spam
			spam/foo
			foo/spam/bar
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('spam')
		self.assertTrue(include)
		self.assertEqual(regex, f'^(?s:.+/)?spam{_DIR_MARK_OPT}')

		pattern = GitIgnoreSpecPattern(re.compile(regex), include)
		results = set(filter(pattern.match_file, [
			'spam',
			'spam/',
			'foo/spam',
			'spam/foo',
			'foo/spam/bar',
		]))
		self.assertEqual(results, {
			'spam',
			'spam/',
			'foo/spam',
			'spam/foo',
			'foo/spam/bar',
		})

	def test_01_relative_nested(self):
		"""
		Tests a relative nested path pattern.

		This should match:

			foo/spam
			foo/spam/bar

		This should **not** match (according to git check-ignore (v2.4.1)):

			bar/foo/spam
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('foo/spam')
		self.assertTrue(include)
		self.assertEqual(regex, f'^foo/spam{_DIR_MARK_OPT}')

		pattern = GitIgnoreSpecPattern(re.compile(regex), include)
		results = set(filter(pattern.match_file, [
			'foo/spam',
			'foo/spam/bar',
			'bar/foo/spam',
		]))
		self.assertEqual(results, {
			'foo/spam',
			'foo/spam/bar',
		})

	def test_02_comment(self):
		"""
		Tests a comment pattern.
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('# Cork soakers.')
		self.assertIsNone(regex)
		self.assertIsNone(include)

	def test_02_ignore(self):
		"""
		Tests an exclude pattern.

		This should NOT match (according to git check-ignore (v2.4.1)):

			temp/foo
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('!temp')
		self.assertIs(include, False)
		self.assertEqual(regex, f'^(?s:.+/)?temp{_DIR_MARK_OPT}')

		# NOTE: The pattern match is backwards because the pattern itself
		# does not consider the include attribute.
		pattern = GitIgnoreSpecPattern(re.compile(regex), include)
		results = set(filter(pattern.match_file, [
			'temp/foo',
		]))
		self.assertEqual(results, {
			'temp/foo',
		})

	def test_03_child_double_asterisk(self):
		"""
		Tests a directory name with a double-asterisk child
		directory.

		This should match:

			spam/bar

		This should **not** match (according to git check-ignore (v2.4.1)):

			foo/spam/bar
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('spam/**')
		self.assertTrue(include)
		self.assertEqual(regex, '^spam/[^/]')

		pattern = GitIgnoreSpecPattern(re.compile(regex), include)
		results = set(filter(pattern.match_file, [
			'spam/bar',
			'spam/',
			'foo/spam/bar',
		]))
		self.assertEqual(results, {'spam/bar'})

	def test_03_inner_double_asterisk(self):
		"""
		Tests a path with an inner double-asterisk directory.

		This should match:

			left/right
			left/bar/right
			left/foo/bar/right
			left/bar/right/foo

		This should **not** match (according to git check-ignore (v2.4.1)):

			foo/left/bar/right
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('left/**/right')
		self.assertTrue(include)
		self.assertEqual(regex, f'^left(?s:/.+)?/right{_DIR_MARK_OPT}')

		pattern = GitIgnoreSpecPattern(re.compile(regex), include)
		results = set(filter(pattern.match_file, [
			'left/right',
			'left/bar/right',
			'left/foo/bar/right',
			'left/bar/right/foo',
			'foo/left/bar/right',
		]))
		self.assertEqual(results, {
			'left/right',
			'left/bar/right',
			'left/foo/bar/right',
			'left/bar/right/foo',
		})

	def test_03_only_double_asterisk(self):
		"""
		Tests a double-asterisk pattern which matches everything.
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('**')
		self.assertTrue(include)
		self.assertEqual(regex, _MATCH_ALL)

		pattern = GitIgnoreSpecPattern(re.compile(regex), include)
		results = set(filter(pattern.match_file, [
			'x',
			'y.py',
			'A/x',
			'A/y.py',
			'A/B/x',
			'A/B/y.py',
			'A/B/C/x',
			'A/B/C/y.py',
		]))

		self.assertEqual(results, {
			'x',
			'y.py',
			'A/x',
			'A/y.py',
			'A/B/x',
			'A/B/y.py',
			'A/B/C/x',
			'A/B/C/y.py',
		})

	def test_03_parent_double_asterisk(self):
		"""
		Tests a file name with a double-asterisk parent directory.

		This should match:

			spam
			foo/spam
			foo/spam/bar
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('**/spam')
		self.assertTrue(include)
		self.assertEqual(regex, f'^(?s:.+/)?spam{_DIR_MARK_OPT}')

		pattern = GitIgnoreSpecPattern(re.compile(regex), include)
		results = set(filter(pattern.match_file, [
			'spam',
			'foo/spam',
			'foo/spam/bar',
		]))
		self.assertEqual(results, {
			'spam',
			'foo/spam',
			'foo/spam/bar',
		})

	def test_03_duplicate_leading_double_asterisk_edge_case(self):
		"""
		Regression test for duplicate leading **/ bug.
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('**')
		self.assertTrue(include)
		self.assertEqual(regex, _MATCH_ALL)

		equiv_regex, include = GitIgnoreSpecPattern.pattern_to_regex('**/**')
		self.assertTrue(include)
		self.assertEqual(equiv_regex, regex)

		equiv_regex, include = GitIgnoreSpecPattern.pattern_to_regex('**/**/**')
		self.assertTrue(include)
		self.assertEqual(equiv_regex, regex)

		regex, include = GitIgnoreSpecPattern.pattern_to_regex('**/api')
		self.assertTrue(include)
		self.assertEqual(regex, f'^(?s:.+/)?api{_DIR_MARK_OPT}')

		equiv_regex, include = GitIgnoreSpecPattern.pattern_to_regex('**/**/api')
		self.assertTrue(include)
		self.assertEqual(equiv_regex, regex)

		regex, include = GitIgnoreSpecPattern.pattern_to_regex('**/api/')
		self.assertTrue(include)
		self.assertEqual(regex, f'^(?s:.+/)?api{_DIR_MARK_CG}')

		equiv_regex, include = GitIgnoreSpecPattern.pattern_to_regex('**/**/api/')
		self.assertTrue(include)
		self.assertEqual(equiv_regex, regex)

		regex, include = GitIgnoreSpecPattern.pattern_to_regex('**/api/**')
		self.assertTrue(include)
		self.assertEqual(regex, '^(?s:.+/)?api/[^/]')

		equiv_regex, include = GitIgnoreSpecPattern.pattern_to_regex('**/**/api/**/**')
		self.assertTrue(include)
		self.assertEqual(equiv_regex, regex)

	def test_03_double_asterisk_trailing_slash_edge_case(self):
		"""
		Tests the edge-case **/ pattern.

		This should match everything except individual files in the root directory.
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('**/')
		self.assertTrue(include)
		self.assertEqual(regex, _DIR_MARK_CG)

		equiv_regex, include = GitIgnoreSpecPattern.pattern_to_regex('**/**/')
		self.assertTrue(include)
		self.assertEqual(equiv_regex, regex)

	def test_04_infix_wildcard(self):
		"""
		Tests a pattern with an infix wildcard.

		This should match:

			foo--bar
			foo-hello-bar
			a/foo-hello-bar
			foo-hello-bar/b
			a/foo-hello-bar/b
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('foo-*-bar')
		self.assertTrue(include)
		self.assertEqual(regex, f'^(?s:.+/)?foo\\-[^/]*\\-bar{_DIR_MARK_OPT}')

		pattern = GitIgnoreSpecPattern(re.compile(regex), include)
		results = set(filter(pattern.match_file, [
			'foo--bar',
			'foo-hello-bar',
			'a/foo-hello-bar',
			'foo-hello-bar/b',
			'a/foo-hello-bar/b',
		]))
		self.assertEqual(results, {
			'foo--bar',
			'foo-hello-bar',
			'a/foo-hello-bar',
			'foo-hello-bar/b',
			'a/foo-hello-bar/b',
		})

	def test_04_postfix_wildcard(self):
		"""
		Tests a pattern with a postfix wildcard.

		This should match:

			~temp-
			~temp-foo
			~temp-foo/bar
			foo/~temp-bar
			foo/~temp-bar/baz
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('~temp-*')
		self.assertTrue(include)
		self.assertEqual(regex, f'^(?s:.+/)?\\~temp\\-[^/]*{_DIR_MARK_OPT}')

		pattern = GitIgnoreSpecPattern(re.compile(regex), include)
		results = set(filter(pattern.match_file, [
			'~temp-',
			'~temp-foo',
			'~temp-foo/bar',
			'foo/~temp-bar',
			'foo/~temp-bar/baz',
		]))
		self.assertEqual(results, {
			'~temp-',
			'~temp-foo',
			'~temp-foo/bar',
			'foo/~temp-bar',
			'foo/~temp-bar/baz',
		})

	def test_04_prefix_wildcard(self):
		"""
		Tests a pattern with a prefix wildcard.

		This should match:

			bar.py
			bar.py/
			foo/bar.py
			foo/bar.py/baz
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('*.py')
		self.assertTrue(include)
		self.assertEqual(regex, f'^(?s:.+/)?[^/]*\\.py{_DIR_MARK_OPT}')

		pattern = GitIgnoreSpecPattern(re.compile(regex), include)
		results = set(filter(pattern.match_file, [
			'bar.py',
			'bar.py/',
			'foo/bar.py',
			'foo/bar.py/baz',
		]))
		self.assertEqual(results, {
			'bar.py',
			'bar.py/',
			'foo/bar.py',
			'foo/bar.py/baz',
		})

	def test_05_directory(self):
		"""
		Tests a directory pattern.

		This should match:

			dir/
			foo/dir/
			foo/dir/bar

		This should **not** match:

			dir
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('dir/')
		self.assertTrue(include)
		self.assertEqual(regex, f'^(?s:.+/)?dir{_DIR_MARK_CG}')

		pattern = GitIgnoreSpecPattern(re.compile(regex), include)
		results = set(filter(pattern.match_file, [
			'dir/',
			'foo/dir/',
			'foo/dir/bar',
			'dir',
		]))
		self.assertEqual(results, {
			'dir/',
			'foo/dir/',
			'foo/dir/bar',
		})

	def test_06_access_deprecated(self):
		"""
		Tests that the pattern is accessible from the root module using the
		deprecated alias.
		"""
		self.assertTrue(issubclass(GitWildMatchPattern, GitIgnoreSpecPattern))

	def test_06_registered_deprecated(self):
		"""
		Tests that the pattern is registered under the deprecated alias.
		"""
		self.assertIs(lookup_pattern('gitwildmatch'), GitWildMatchPattern)

	def test_07_encode_bytes(self):
		"""
		Test encoding bytes.
		"""
		encoded = "".join(map(chr, range(0, 256))).encode(_BYTES_ENCODING)
		expected = (
			b'\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\x0c\r\x0e\x0f\x10'
			b'\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f'
			b' !"#$%&\'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\'
			b']^_`abcdefghijklmnopqrstuvwxyz{|}~'
			b'\x7f\x80\x81\x82\x83\x84\x85\x86\x87\x88\x89\x8a\x8b\x8c\x8d'
			b'\x8e\x8f\x90\x91\x92\x93\x94\x95\x96\x97\x98\x99\x9a\x9b\x9c'
			b'\x9d\x9e\x9f\xa0\xa1\xa2\xa3\xa4\xa5\xa6\xa7\xa8\xa9\xaa\xab'
			b'\xac\xad\xae\xaf\xb0\xb1\xb2\xb3\xb4\xb5\xb6\xb7\xb8\xb9\xba'
			b'\xbb\xbc\xbd\xbe\xbf\xc0\xc1\xc2\xc3\xc4\xc5\xc6\xc7\xc8\xc9'
			b'\xca\xcb\xcc\xcd\xce\xcf\xd0\xd1\xd2\xd3\xd4\xd5\xd6\xd7\xd8'
			b'\xd9\xda\xdb\xdc\xdd\xde\xdf\xe0\xe1\xe2\xe3\xe4\xe5\xe6\xe7'
			b'\xe8\xe9\xea\xeb\xec\xed\xee\xef\xf0\xf1\xf2\xf3\xf4\xf5\xf6'
			b'\xf7\xf8\xf9\xfa\xfb\xfc\xfd\xfe\xff'
		)
		self.assertEqual(encoded, expected)

	def test_07_decode_bytes(self):
		"""
		Test decoding bytes.
		"""
		decoded = bytes(bytearray(range(0, 256))).decode(_BYTES_ENCODING)
		expected = (
			'\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\x0c\r\x0e\x0f\x10'
			'\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f'
			' !"#$%&\'()*+,-./0123456789:;<=>?@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\'
			']^_`abcdefghijklmnopqrstuvwxyz{|}~'
			'\x7f\x80\x81\x82\x83\x84\x85\x86\x87\x88\x89\x8a\x8b\x8c\x8d'
			'\x8e\x8f\x90\x91\x92\x93\x94\x95\x96\x97\x98\x99\x9a\x9b\x9c'
			'\x9d\x9e\x9f\xa0\xa1\xa2\xa3\xa4\xa5\xa6\xa7\xa8\xa9\xaa\xab'
			'\xac\xad\xae\xaf\xb0\xb1\xb2\xb3\xb4\xb5\xb6\xb7\xb8\xb9\xba'
			'\xbb\xbc\xbd\xbe\xbf\xc0\xc1\xc2\xc3\xc4\xc5\xc6\xc7\xc8\xc9'
			'\xca\xcb\xcc\xcd\xce\xcf\xd0\xd1\xd2\xd3\xd4\xd5\xd6\xd7\xd8'
			'\xd9\xda\xdb\xdc\xdd\xde\xdf\xe0\xe1\xe2\xe3\xe4\xe5\xe6\xe7'
			'\xe8\xe9\xea\xeb\xec\xed\xee\xef\xf0\xf1\xf2\xf3\xf4\xf5\xf6'
			'\xf7\xf8\xf9\xfa\xfb\xfc\xfd\xfe\xff'
		)
		self.assertEqual(decoded, expected)

	def test_07_match_bytes_and_bytes(self):
		"""
		Test byte string patterns matching byte string paths.
		"""
		pattern = GitIgnoreSpecPattern(b'*.py')
		results = set(filter(pattern.match_file, [b'a.py']))
		self.assertEqual(results, {b'a.py'})

	def test_07_match_bytes_and_bytes_complete(self):
		"""
		Test byte string patterns matching byte string paths.
		"""
		encoded = bytes(bytearray(range(0, 256)))

		# Forward slashes cannot be escaped with the current implementation.
		# Remove ASCII 47.
		fs_ord = ord('/')
		encoded = encoded[:fs_ord] + encoded[fs_ord+1:]

		escaped = b"".join(b'\\' + encoded[i:i+1] for i in range(len(encoded)))

		pattern = GitIgnoreSpecPattern(escaped)
		results = set(filter(pattern.match_file, [encoded]))
		self.assertEqual(results, {encoded})

	def test_07_match_bytes_and_unicode_fail(self):
		"""
		Test byte string patterns matching byte string paths.
		"""
		pattern = GitIgnoreSpecPattern(b'*.py')
		with self.assertRaises(TypeError):
			pattern.match_file('a.py')

	def test_07_match_unicode_and_bytes_fail(self):
		"""
		Test unicode patterns with byte paths.
		"""
		pattern = GitIgnoreSpecPattern('*.py')
		with self.assertRaises(TypeError):
			pattern.match_file(b'a.py')

	def test_07_match_unicode_and_unicode(self):
		"""
		Test unicode patterns with unicode paths.
		"""
		pattern = GitIgnoreSpecPattern('*.py')
		results = set(filter(pattern.match_file, ['a.py']))
		self.assertEqual(results, {'a.py'})

	def test_08_escape(self):
		"""
		Test escaping a string with meta-characters
		"""
		fname = 'file!with*weird#naming_[1].t?t'
		escaped = r'file\!with\*weird\#naming_\[1\].t\?t'
		result = GitIgnoreSpecPattern.escape(fname)
		self.assertEqual(result, escaped)

	def test_08_escape_trailing_cr(self):
		"""
		Test that escaping a filename with a trailing carriage return (e.g., the
		macOS folder icon "Icon\\r") keeps it, so the escaped pattern still matches
		the file. Git strips one trailing carriage return from a line, even when it
		is escaped with a backslash.
		"""
		for fname, escaped in [
			('Icon\r', 'Icon[\r]'),
			('dir/Icon\r', 'dir/Icon[\r]'),
			('a\r\r', 'a\r[\r]'),
			('a\\\r', 'a\\\\[\r]'),
			('a \r', 'a [\r]'),
			('a\r ', 'a\r\\ '),
			('a\rb', 'a\rb'),
			('\r', '[\r]'),
		]:
			for ending in ('', '\n', '\r\n'):
				with self.subTest(fname=fname, ending=ending):
					self.assertEqual(GitIgnoreSpecPattern.escape(fname), escaped)
					self.assertEqual(GitIgnoreSpecPattern.escape(fname.encode()), escaped.encode())

					pattern = GitIgnoreSpecPattern(escaped + ending)
					self.assertTrue(pattern.match_file(fname))
					self.assertIsNone(pattern.match_file(fname[:-1] or 'x'))
					self.assertIsNone(pattern.match_file(fname + '\r'))

	def test_08_escape_trailing_space(self):
		"""
		Test that escaping a filename with a trailing space keeps the space, so
		the escaped pattern still matches the file. Git strips unescaped trailing
		spaces from a pattern.
		"""
		for fname in ['foo ', 'trailing  ', ' ']:
			escaped = GitIgnoreSpecPattern.escape(fname)
			self.assertTrue(escaped.endswith('\\ '), (fname, escaped))
			pattern = GitIgnoreSpecPattern(escaped)
			self.assertEqual(set(filter(pattern.match_file, [fname])), {fname}, (fname, escaped))

	def test_09_single_backslash_fail(self):
		"""
		Test a backslash on a line by itself.
		"""
		for errors in ('git', 'null'):
			with self.subTest(f"{errors=}"):
				pattern = GitIgnoreSpecPattern('\\', errors=errors)
				self.assertIsNone(pattern.include)
				self.assertIsNone(pattern.regex)

		with self.subTest("errors=raise"):
			with self.assertRaises(GitIgnorePatternError):
				_pattern = GitIgnoreSpecPattern('\\', errors='raise')

	def test_09_single_exclamation_mark_fail(self):
		"""
		Test an exclamation mark on a line by itself.
		"""
		for errors in ('git', 'null', 'raise'):
			with self.subTest(f"{errors=}"):
				pattern = GitIgnoreSpecPattern('!', errors=errors)
				self.assertIsNone(pattern.include)
				self.assertIsNone(pattern.regex)

	def test_10_escape_asterisk_end(self):
		"""
		Test escaping an asterisk at the end of a line.
		"""
		pattern = GitIgnoreSpecPattern('asteris\\*')
		results = set(filter(pattern.match_file, [
			'asteris*',
			'asterisk',
		]))
		self.assertEqual(results, {'asteris*'})

	def test_10_escape_asterisk_mid(self):
		"""
		Test escaping an asterisk in the middle of a line.
		"""
		pattern = GitIgnoreSpecPattern('as\\*erisk')
		results = set(filter(pattern.match_file, [
			'as*erisk',
			'asterisk',
		]))
		self.assertEqual(results, {'as*erisk'})

	def test_10_escape_asterisk_start(self):
		"""
		Test escaping an asterisk at the start of a line.
		"""
		pattern = GitIgnoreSpecPattern('\\*sterisk')
		results = set(filter(pattern.match_file, [
			'*sterisk',
			'asterisk',
		]))
		self.assertEqual(results, {'*sterisk'})

	def test_10_escape_exclamation_mark_start(self):
		"""
		Test escaping an exclamation mark at the start of a line.
		"""
		pattern = GitIgnoreSpecPattern('\\!mark')
		results = set(filter(pattern.match_file, [
			'!mark',
		]))
		self.assertEqual(results, {'!mark'})

	def test_10_escape_pound_start(self):
		"""
		Test escaping a pound sign at the start of a line.
		"""
		pattern = GitIgnoreSpecPattern('\\#sign')
		results = set(filter(pattern.match_file, [
			'#sign',
		]))
		self.assertEqual(results, {'#sign'})

	def test_11_asterisk_1_regex(self):
		"""
		Test a relative asterisk path pattern's regular expression.
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('*')
		self.assertTrue(include)
		self.assertEqual(regex, _MATCH_ALL)

	def test_11_asterisk_1b_regex_marks_directories(self):
		"""
		Test that the relative asterisk path pattern captures the directory marker.

		Without the marker, "*" outranks a later directory-only pattern (e.g.
		"!*/") and :class:`.GitIgnoreSpec` reports a directory as ignored where Git
		does not.
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('*')
		self.assertTrue(include)

		compiled = re.compile(regex)
		self.assertIsNotNone(compiled.search('dirA/').group(_DIR_MARK))
		self.assertIsNone(compiled.search('fileA').group(_DIR_MARK))
		self.assertIsNone(compiled.search('dirA/fileB').group(_DIR_MARK))

	def test_11_asterisk_2_regex_equivalent(self):
		"""
		Test a path pattern equivalent to the relative asterisk using double
		asterisk.
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('*')
		self.assertTrue(include)

		equiv_regex, include = GitIgnoreSpecPattern.pattern_to_regex('**/*')
		self.assertTrue(include)

		self.assertEqual(regex, equiv_regex)

	def test_11_asterisk_3_child(self):
		"""
		Test a relative asterisk path pattern matching a direct child path.
		"""
		pattern = GitIgnoreSpecPattern('*')
		self.assertTrue(pattern.match_file('file.txt'))

	def test_11_asterisk_4_descendant(self):
		"""
		Test a relative asterisk path pattern matching a descendant path.
		"""
		pattern = GitIgnoreSpecPattern('*')
		self.assertTrue(pattern.match_file('anydir/file.txt'))

	def test_12_posix_class_a_regex(self):
		"""
		Test that each POSIX bracket character class is translated to the ASCII
		range that git's wildmatch uses. Git implements these classes with its
		own locale-independent ASCII functions, so they are NOT the Unicode-aware
		equivalents (``\\w``, ``\\d``, ``\\s``).
		"""
		for raw_pattern, expr in [
			('[[:alnum:]]', '[0-9A-Za-z]'),
			('[[:alpha:]]', '[A-Za-z]'),
			('[[:blank:]]', '[\\t ]'),
			('[[:cntrl:]]', '[\\x00-\\x1f\\x7f]'),
			('[[:digit:]]', '[0-9]'),
			('[[:graph:]]', '[\\x21-\\x2e\\x30-\\x7e]'),
			('[[:lower:]]', '[a-z]'),
			('[[:print:]]', '[\\x20-\\x2e\\x30-\\x7e]'),
			('[[:punct:]]', '[!-.:-@\\[-`{-~]'),
			('[[:space:]]', '[\\t\\n\\r ]'),
			('[[:upper:]]', '[A-Z]'),
			('[[:xdigit:]]', '[0-9A-Fa-f]'),
		]:
			with self.subTest(f"p={raw_pattern!r}"):
				pattern = GitIgnoreSpecPattern(raw_pattern)
				self.assertIs(pattern.include, True)
				self.assertEqual(
					pattern.regex.pattern, f'^(?s:.+/)?{expr}{_DIR_MARK_OPT}',
				)

	def test_12_posix_class_b_match(self):
		"""
		Test that each POSIX bracket character class matches the same characters
		as git (spot checks matching git's ``check-ignore``).
		"""
		matches = {
			'[[:alnum:]]': (['a', 'Z', '5'], ['_', '-', '.']),
			'[[:alpha:]]': (['a', 'Z'], ['5', '_']),
			'[[:blank:]]': ([' ', '\t'], ['\n', 'a']),
			'[[:digit:]]': (['0', '9'], ['a', '/']),
			'[[:graph:]]': (['a', '!', '~'], [' ']),
			'[[:lower:]]': (['a', 'z'], ['A', '5']),
			'[[:print:]]': (['a', ' ', '~'], ['\t']),
			'[[:punct:]]': (['!', '.', '~', '@'], ['a', '5', ' ']),
			'[[:space:]]': ([' ', '\t', '\n', '\r'], ['a', '\x0b', '\x0c']),
			'[[:upper:]]': (['A', 'Z'], ['a', '5']),
			'[[:xdigit:]]': (['0', '9', 'a', 'F'], ['g', 'G', '_']),
		}
		for raw_pattern, (positives, negatives) in matches.items():
			pattern = GitIgnoreSpecPattern(raw_pattern)
			for path in positives:
				with self.subTest(f"p={raw_pattern!r} match {path!r}"):
					self.assertTrue(pattern.match_file(path))
			for path in negatives:
				with self.subTest(f"p={raw_pattern!r} no-match {path!r}"):
					self.assertFalse(pattern.match_file(path))

	def test_12_posix_class_c_composed(self):
		"""
		Test that POSIX classes compose with other bracket members, ranges, and
		bracket negation, as git allows.
		"""
		for raw_pattern, positives, negatives in [
			('[[:digit:]a-f_]', ['5', 'c', '_'], ['g', 'z']),
			('[[:alpha:]0-9]', ['a', 'Z', '5'], ['_', '.']),
			('[[:upper:][:digit:]]', ['A', '5'], ['a', '_']),
			('[![:digit:]]', ['a', '_'], ['5']),
			('*.[[:alpha:]]', ['f.c'], ['f.5']),
			('[[:alnum:]_].py', ['_.py', 'a.py'], ['-.py']),
		]:
			pattern = GitIgnoreSpecPattern(raw_pattern)
			for path in positives:
				with self.subTest(f"p={raw_pattern!r} match {path!r}"):
					self.assertTrue(pattern.match_file(path))
			for path in negatives:
				with self.subTest(f"p={raw_pattern!r} no-match {path!r}"):
					self.assertFalse(pattern.match_file(path))

	def test_12_posix_class_d_ascii_only(self):
		"""
		Test that the classes stay ASCII-only, matching git rather than Python's
		Unicode-aware regex. Non-ASCII digits/letters/spaces must NOT match.
		"""
		for raw_pattern, path in [
			('[[:digit:]]', '٠'),  # Arabic-Indic digit zero.
			('[[:digit:]]', '²'),  # Superscript two.
			('[[:alpha:]]', 'é'),  # Latin small e with acute.
			('[[:alpha:]]', 'Ω'),  # Greek capital omega.
			('[[:upper:]]', 'À'),  # Latin capital A with grave.
			('[[:alnum:]]', 'é'),  # Latin small e with acute.
			('[[:space:]]', '\xa0'),  # No-break space.
		]:
			with self.subTest(f"p={raw_pattern!r} no-match U+{ord(path):04X}"):
				pattern = GitIgnoreSpecPattern(raw_pattern)
				self.assertFalse(pattern.match_file(path))

	def test_12_posix_class_e_invalid(self):
		"""
		Test that an unknown or negated POSIX class name is discarded, matching
		git's treatment of it as a malformed pattern.
		"""
		for raw_pattern in [
			'[[::]]',
			'[[:Alpha:]]',
			'[[:^alpha:]]',
			'[[:al:pha:]]',
			'[[:alpha:x:]]',
			'[[:bogus:]]',
			'a[[:nope:]]',
		]:
			with self.subTest(f"p={raw_pattern!r}"):
				pattern = GitIgnoreSpecPattern(raw_pattern)
				self.assertIsNone(pattern.regex)
				self.assertIsNone(pattern.include)

	def test_13_bracket_escape(self):
		"""
		Test that a backslash inside a bracket expression escapes the next
		character, matching git's ``check-ignore``.
		"""
		for raw_pattern, positives, negatives in [
			('[!\\]]', ['a', '\\'], [']']),
			('[[:a\\][:alpha:]]', ['[', ':', 'a', ']', 'z'], ['1', '\\', '[:a]']),
			('[[:alpha:]\\]]', ['a', ']'], ['5', '\\']),
			('[\\!a]', ['!', 'a'], ['\\']),
			('[\\[:alpha:]]', ['[]', ':]', 'a]'], ['a', 'b', '\\']),
			('[\\\\]', ['\\'], ['a']),
			('[\\]]', [']'], ['\\', '\\]']),
			('[\\]a]', [']', 'a'], ['\\', '\\]a']),
			('[\\^a]', ['^', 'a'], ['\\', 'b']),
			('[\\n]', ['n'], ['\\', '\n']),
			('[a\\-c]', ['a', '-', 'c'], ['b', '\\']),
			('[a\\]]', ['a', ']'], ['\\', '\\]']),
		]:
			pattern = GitIgnoreSpecPattern(raw_pattern)
			for path in positives:
				with self.subTest(f"p={raw_pattern!r} match {path!r}"):
					self.assertTrue(pattern.match_file(path))
			for path in negatives:
				with self.subTest(f"p={raw_pattern!r} no-match {path!r}"):
					self.assertFalse(pattern.match_file(path))


class GitIgnoreSpecPatternIssue19Test(TestCase):
	"""
	The :class:`GitIgnoreSpecPatternIssue19Test` class tests the
	:class:`.GitIgnoreSpecPattern` implementation for issue #19.
	"""

	def test_a_directory(self):
		"""
		Test a directory discrepancy, scenario A.
		"""
		# NOTE: The result from GitIgnoreSpecPattern will differ from GitIgnoreSpec.
		pattern = GitIgnoreSpecPattern('dirG/')
		results = set(filter(pattern.match_file, [
			'fileA',
			'fileB',
			'dirD/fileE',
			'dirD/fileF',
			'dirG/dirH/fileI',
			'dirG/dirH/fileJ',
			'dirG/fileO',
		]))
		self.assertEqual(results, {
			'dirG/dirH/fileI',
			'dirG/dirH/fileJ',
			'dirG/fileO',
		})

	def test_b_directory(self):
		"""
		Test a directory discrepancy, scenario B.
		"""
		# NOTE: The result from GitIgnoreSpecPattern will differ from GitIgnoreSpec.
		pattern = GitIgnoreSpecPattern('dirG/*')
		results = set(filter(pattern.match_file, [
			'fileA',
			'fileB',
			'dirD/fileE',
			'dirD/fileF',
			'dirG/dirH/fileI',
			'dirG/dirH/fileJ',
			'dirG/fileO',
		]))
		self.assertEqual(results, {
			'dirG/dirH/fileI',
			'dirG/dirH/fileJ',
			'dirG/fileO',
		})

	def test_c_directory(self):
		"""
		Test a directory discrepancy, scenario C.
		"""
		# NOTE: The result from GitIgnoreSpecPattern will differ from GitIgnoreSpec.
		pattern = GitIgnoreSpecPattern('dirG/**')
		results = set(filter(pattern.match_file, [
			'fileA',
			'fileB',
			'dirD/fileE',
			'dirD/fileF',
			'dirG/dirH/fileI',
			'dirG/dirH/fileJ',
			'dirG/fileO',
		]))
		self.assertEqual(results, {
			'dirG/dirH/fileI',
			'dirG/dirH/fileJ',
			'dirG/fileO',
		})


class GitIgnoreSpecPatternIssue62Test(TestCase):
	"""
	The :class:`GitIgnoreSpecPatternIssue62Test` class tests the
	:class:`.GitIgnoreSpecPattern` implementation for issue #62.
	"""

	def test_a_files(self):
		"""
		Test including all files, scenario A.
		"""
		pattern = GitIgnoreSpecPattern('*')
		results = set(filter(pattern.match_file, [
			'file.txt',
			'anydir/file.txt',
		]))
		self.assertEqual(results, {
			'file.txt',
			'anydir/file.txt',
		})


class GitIgnoreSpecPatternIssue77Test(TestCase):
	"""
	The :class:`GitIgnoreSpecPatternIssue77Test` class tests the
	:class:`.GitIgnoreSpecPattern` implementation for issue #77.
	"""

	def test_1_negate_with_caret(self):
		"""
		Test negation using the caret symbol ("^").
		"""
		pattern = GitIgnoreSpecPattern('a[^gy]c')
		results = set(filter(pattern.match_file, [
			'agc',
			'ayc',
			'abc',
			'adc',
		]))
		self.assertEqual(results, {
			'abc',
			'adc',
		})

	def test_2_negate_with_exclamation_mark(self):
		"""
		Test negation using the exclamation mark ("!").
		"""
		pattern = GitIgnoreSpecPattern('a[!gy]c')
		results = set(filter(pattern.match_file, [
			'agc',
			'ayc',
			'abc',
			'adc',
		]))
		self.assertEqual(results, {
			'abc',
			'adc',
		})

	def test_3_regex(self):
		"""
		Test the resulting regex for regex bracket expression negation.
		"""
		regex, include = GitIgnoreSpecPattern.pattern_to_regex('a[^b]c')
		self.assertTrue(include)

		equiv_regex, include = GitIgnoreSpecPattern.pattern_to_regex('a[!b]c')
		self.assertTrue(include)

		self.assertEqual(regex, equiv_regex)


class GitIgnoreSpecPatternIssue81Test(TestCase):
	"""
	The :class:`GitIgnoreSpecPatternIssue81Test` class tests the
	:class:`.GitIgnoreSpecPattern` implementation for issue #81.
	"""

	def test_a(self):
		"""
		Test ignoring files in a directory, scenario A.
		"""
		pattern = GitIgnoreSpecPattern('!libfoo/**')

		self.assertEqual(pattern.regex.pattern, '^libfoo/[^/]')
		self.assertIs(pattern.include, False)
		self.assertTrue(pattern.match_file('libfoo/__init__.py'))

	def test_b(self):
		"""
		Test ignoring files in a directory, scenario B.
		"""
		pattern = GitIgnoreSpecPattern('!libfoo/*')

		self.assertEqual(pattern.regex.pattern, f'^libfoo/[^/]+{_DIR_MARK_OPT}')
		self.assertIs(pattern.include, False)
		self.assertTrue(pattern.match_file('libfoo/__init__.py'))

	def test_c(self):
		"""
		Test ignoring files in a directory, scenario C.
		"""
		# GitIgnoreSpecPattern will match the file, but GitIgnoreSpec should not.
		pattern = GitIgnoreSpecPattern('!libfoo/')

		self.assertEqual(pattern.regex.pattern, f'^(?s:.+/)?libfoo{_DIR_MARK_CG}')
		self.assertIs(pattern.include, False)
		self.assertTrue(pattern.match_file('libfoo/__init__.py'))


class GitIgnoreSpecPatternIssue93Test(TestCase):
	"""
	The :class:`GitIgnoreSpecPatternIssue93Test` class tests the
	:class:`.GitIgnoreSpecPattern` implementation for issue #93.
	"""

	def test_a_1(self):
		"""
		Test patterns with trailing double asterisks in a segment.
		"""
		pattern = GitIgnoreSpecPattern('foo**')
		self.assertIs(pattern.include, True)
		self.assertEqual(pattern.regex.pattern, f'^(?s:.+/)?foo[^/]*{_DIR_MARK_OPT}')
		self.assertTrue(pattern.match_file('foosrodah'))

	def test_a_2(self):
		"""
		Test patterns with trailing double asterisks in a segment.
		"""
		pattern = GitIgnoreSpecPattern('foo**/bar')
		self.assertIs(pattern.include, True)
		# Git treats the trailing asterisks as a globstar here, so this also
		# matches "foobar" and "foo/x/bar" (verified with `git check-ignore`).
		self.assertEqual(pattern.regex.pattern, f'^foo(?s:.*?/)?bar{_DIR_MARK_OPT}')
		self.assertTrue(pattern.match_file('foobar'))
		self.assertTrue(pattern.match_file('foo/x/bar'))
		self.assertTrue(pattern.match_file('foosrodah/bar'))

	def test_b_1_single(self):
		"""
		Test patterns with leading spaces.
		"""
		pattern = GitIgnoreSpecPattern(' foo')
		self.assertIs(pattern.include, True)
		self.assertEqual(pattern.regex.pattern, f'^(?s:.+/)?\\ foo{_DIR_MARK_OPT}')
		self.assertFalse(pattern.match_file('foo'))
		self.assertTrue(pattern.match_file(' foo'))

	def test_b_2_double(self):
		"""
		Test patterns with leading spaces.
		"""
		pattern = GitIgnoreSpecPattern('  foo')
		self.assertIs(pattern.include, True)
		self.assertEqual(pattern.regex.pattern, f'^(?s:.+/)?\\ \\ foo{_DIR_MARK_OPT}')
		self.assertFalse(pattern.match_file('foo'))
		self.assertFalse(pattern.match_file(' foo'))
		self.assertTrue(pattern.match_file('  foo'))

	def test_c_1_valid(self):
		"""
		Test patterns with valid range notation.
		"""
		for raw_pattern, regex in [
			('[!a-z]', f'^(?s:.+/)?[^/a-z]{_DIR_MARK_OPT}'),
			('[^a-z]', f'^(?s:.+/)?[^/a-z]{_DIR_MARK_OPT}'),
			('[a-z]', f'^(?s:.+/)?[a-z]{_DIR_MARK_OPT}'),
			('a[!a-z]', f'^(?s:.+/)?a[^/a-z]{_DIR_MARK_OPT}'),
			('a[^a-z]', f'^(?s:.+/)?a[^/a-z]{_DIR_MARK_OPT}'),
			('a[a-z]', f'^(?s:.+/)?a[a-z]{_DIR_MARK_OPT}'),
		]:
			with self.subTest(f"p={raw_pattern!r}"):
				pattern = GitIgnoreSpecPattern(raw_pattern)
				self.assertIs(pattern.include, True)
				self.assertEqual(pattern.regex.pattern, regex)

	def test_c_2_invalid(self):
		"""
		Test patterns with invalid range notation.
		"""
		# The spec pattern discards patterns with invalid range notation.
		for raw_pattern in [
			'[!]',
			'[^]',
			'a[!]',
			'a[^]',
		]:
			with self.subTest(f"p={raw_pattern!r}"):
				pattern = GitIgnoreSpecPattern(raw_pattern)
				self.assertIsNone(pattern.regex)
				self.assertIsNone(pattern.include)

	def test_c_3_unclosed(self):
		"""
		Test patterns with unclosed range notation.
		"""
		for raw_pattern in [
			'[!',
			'[',
			'[-',
			'[^',
			'[a',
			'[a-',
			'[a-z',
			'a[!',
			'a[',
			'a[-',
			'a[^',
			'a[a-',
			'a[a-z',
		]:
			with self.subTest(f"p={raw_pattern!r}"):
				pattern = GitIgnoreSpecPattern(raw_pattern)
				self.assertIsNone(pattern.regex)
				self.assertIsNone(pattern.include)


class GitIgnoreSpecPatternIssue150Test(TestCase):
	"""
	The :class:`GitIgnoreSpecPatternIssue150Test` class tests the
	:class:`.GitIgnoreSpecPattern` implementation for issue #150.
	"""

	def test_1_literal_whitespace(self):
		"""
		Test that other whitespace characters (not space or newlines) are matched.
		"""
		for suffix in ('\t', '\v', '\f', '\x85', '\xa0', '\u2003'):
			name = 'foo' + suffix
			for ending in ('', ' ', '\n', '\r\n'):
				with self.subTest(suffix=suffix, ending=ending):
					pattern = GitIgnoreSpecPattern(name + ending)
					self.assertTrue(pattern.match_file(name))
					self.assertIsNone(pattern.match_file('foo'))
					escaped = GitIgnoreSpecPattern(GitIgnoreSpecPattern.escape(name))
					self.assertTrue(escaped.match_file(name))

	def test_2_bytes(self):
		"""
		Test that other whitespace characters (not space or newlines) are matched,
		using bytes.
		"""
		for suffix in (b'\t', b'\v', b'\f', b'\x85', b'\xa0', b'\xc2\xa0', b'\xe2\x80\x83'):
			name = b'foo' + suffix
			for ending in (b'', b' ', b'\n', b'\r\n'):
				with self.subTest(suffix=suffix, ending=ending):
					pattern = GitIgnoreSpecPattern(name + ending)
					self.assertTrue(pattern.match_file(name))
					self.assertIsNone(pattern.match_file(b'foo'))
					escaped = GitIgnoreSpecPattern(GitIgnoreSpecPattern.escape(name))
					self.assertTrue(escaped.match_file(name))

	def test_3_spaces_and_backslashes(self):
		for raw, name in (
			('foo  ', 'foo'),
			('foo\\  ', 'foo '),
			('foo\\\\ ', 'foo\\'),
			('foo\\\\\\ ', 'foo\\ '),
			('foo\\\t ', 'foo\t'),
		):
			for ending in ('', '\n', '\r\n'):
				with self.subTest(raw=raw, ending=ending):
					self.assertTrue(GitIgnoreSpecPattern(raw + ending).match_file(name))
