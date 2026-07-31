import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "verify_cross_review_profile.py"


def load_verifier():
    spec = importlib.util.spec_from_file_location("verify_cross_review_profile", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class CrossReviewRuntimeVerifierTests(unittest.TestCase):
    def test_parse_enabled_toolsets(self):
        verifier = load_verifier()
        output = """
Built-in toolsets (cli):
  ✓ enabled  terminal  Terminal
  ✗ disabled  web  Web
  ✓ enabled  todo  Todo
"""
        self.assertEqual(verifier.parse_enabled_toolsets(output), {"terminal", "todo"})

    def test_validate_matrix_accepts_exact_effective_sets(self):
        verifier = load_verifier()
        matrix = {
            "cli": {"terminal", "file", "skills", "todo", "clarify"},
            "telegram": {"todo"},
            "wecom_callback": {"todo"},
        }
        self.assertEqual(verifier.validate_effective_matrix(matrix), [])

    def test_validate_matrix_rejects_extra_non_cli_capability(self):
        verifier = load_verifier()
        matrix = {
            "cli": {"terminal", "file", "skills", "todo", "clarify"},
            "telegram": {"todo", "x_search"},
        }
        errors = verifier.validate_effective_matrix(matrix)
        self.assertTrue(any("telegram" in error and "x_search" in error for error in errors))

    def test_validate_matrix_rejects_missing_cli_capability(self):
        verifier = load_verifier()
        matrix = {"cli": {"terminal", "file", "todo", "clarify"}}
        errors = verifier.validate_effective_matrix(matrix)
        self.assertTrue(any("cli" in error and "skills" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
