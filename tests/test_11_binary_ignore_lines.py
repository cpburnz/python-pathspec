"""Test binary ignore lines against normal text filesystem paths."""

import os
from pathlib import Path
from unittest import TestCase

from pathspec import GitIgnoreSpec, PathSpec


class BinaryIgnoreLinesTest(TestCase):
	def test_binary_ignore_pattern_matches_normal_paths(self):
		for spec in (
			PathSpec.from_lines('gitignore', [b'*.log'], backend='simple'),
			GitIgnoreSpec.from_lines([b'*.log'], backend='simple'),
		):
			with self.subTest(spec=type(spec).__name__):
				self.assertTrue(spec.match_file(Path('error.log')))
				self.assertFalse(spec.match_file('error.txt'))

	def test_byte_offsets_do_not_turn_negated_directory_into_direct_match(self):
		spec = GitIgnoreSpec.from_lines([os.fsencode('!café/')], backend='simple')
		self.assertIs(spec.check_file('café/').include, False)
		self.assertIsNone(spec.check_file('café/a').include)
