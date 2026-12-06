#!/usr/bin/env python3
"""Regression tests for issue #35: Lean 4 token-stream scanner (incl. interp_stack
for interpolated strings, semicolon/multi-line/named-head commands, guillemets)
and pinning lean-toolchain / lakefile.toml / lake-manifest.json in spec_hash.
"""

import sys
import unittest
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
BAR_DIR = TESTS_DIR.parent
for path in (BAR_DIR, TESTS_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import check  # noqa: E402
from test_check import Project  # noqa: E402


class Issue35TokenScannerAndSpecHashTest(unittest.TestCase):
    def setUp(self):
        self.p = Project()

    def tearDown(self):
        self.p.close()

    def test_interpolated_string_expressions_are_scanned_via_interp_stack(self):
        plants = [
            ('sorry', 'def leak : String := s!"value={by sorry}"\n'),
            ('admit', 'def leak : String := m!"outer {s!"inner {by admit}"}"\n'),
            ('implemented_by', 'def leak : String := s!"ok {Lean.setImplementedBy}"\n'),
            ('unsafe', 'def leak : String := s!"nested {{ unsafeCast 1 }}"\n'),
        ]
        for feature, code in plants:
            with self.subTest(feature=feature):
                hits, _ = check.scan_lean_source(code)
                self.assertTrue(any(f == feature for _, f in hits), hits)

        # Literal text inside interpolated strings outside {...} stays ignored!
        safe = 'def ok (x : Nat) : String := s!"sorry admit unsafe {x + 1} axiom"\n'
        hits, _ = check.scan_lean_source(safe)
        self.assertEqual(hits, [])

    def test_inline_semicolon_multiline_and_named_head_commands_are_caught(self):
        plants = [
            ('axiom', 'def x := 1; axiom cheat : False\n'),
            ('axiom', 'open Nat in axiom cheat : False\n'),
            ('notation or macro', 'macro m:ident : command => `(def $m := 1)\n'),
            ('notation or macro', 'notation\n  "foo" => 1\n'),
            ('notation or macro', 'def x := 1; infixl:65 " +++ " => Nat.add\n'),
            ('import Lean', 'import /- comment -/ Lean\n'),
            ('import Lean', 'def x := 1; import Lake.DSL\n'),
            ('sorry', 'theorem t : False := «sorry»\n'),
            ('extern', '@[ extern "c_fn" ] def f (n : Nat) : Nat := n\n'),
        ]
        for feature, code in plants:
            with self.subTest(code=code):
                hits, _ = check.scan_lean_source(code)
                self.assertTrue(any(f == feature for _, f in hits), hits)

    def test_valid_identifiers_and_comments_produce_zero_false_positives(self):
        clean = (
            'import LeanTar\n'
            '/- /- nested axiom sorry macro -/ still comment -/\n'
            '-- line comment with axiom and native_decide\n'
            'def join (prefix suffix : String) : String :=\n'
            '  prefix ++ suffix ++ r#"sorry macro"# ++ "admit"\n'
            "def prime_ok (h' : Nat) : Char := 'a'\n"
        )
        hits, instances = check.scan_lean_source(clean)
        self.assertEqual(hits, [])
        self.assertEqual(instances, [])

    def test_toolchain_lakefile_and_manifest_changes_void_spec_hash(self):
        for rel, old, new in [
            ("lean-toolchain", "leanprover/lean4:", "leanprover/lean4:v4.99.0 # "),
            ("lakefile.toml", 'version = "0.1.0"', 'version = "0.1.1"'),
            ("lake-manifest.json", '"packages": []', '"packages": [ ]'),
        ]:
            with self.subTest(rel=rel):
                p = Project()
                try:
                    p.approve()
                    p.edit(rel, old, new)
                    self.assertEqual(p.run()[1][0], "OPEN")
                finally:
                    p.close()

    def test_end_to_end_semicolon_axiom_and_interp_sorry_fail_item4(self):
        self.p.edit("Clamp.lean", "end Clamp", 'def x := 1; axiom cheat : False\nend Clamp')
        status, detail = self.p.run()[4]
        self.assertEqual(status, "FAIL")
        self.assertIn("axiom", detail)


if __name__ == "__main__":
    unittest.main()
