from pathlib import Path
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]


class RepositoryStructureTests(unittest.TestCase):
    def test_required_files_and_directories_exist(self):
        required = [
            "README.md",
            "AGENTS.md",
            "RULES.md",
            "RESEARCH.md",
            "ARCHITECTURE.md",
            "DECISIONS.md",
            "bot.py",
            ".gitignore",
            "tests",
            "experiments",
            "results",
            "submissions",
        ]
        for relative_path in required:
            with self.subTest(path=relative_path):
                self.assertTrue((ROOT / relative_path).exists(), relative_path)

    def test_official_kit_is_a_separate_submodule(self):
        gitmodules = (ROOT / ".gitmodules").read_text(encoding="utf-8")
        self.assertIn("vendor/all-in-kit", gitmodules)
        self.assertIn("https://github.com/KernlDigital/all-in-kit.git", gitmodules)
        self.assertTrue((ROOT / "vendor/all-in-kit/README.md").is_file())

    def test_project_uses_unmodified_upstream_kit_as_dependency(self):
        pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertIn("allin", pyproject["project"]["dependencies"])
        self.assertEqual(
            pyproject["tool"]["uv"]["sources"]["allin"]["path"],
            "vendor/all-in-kit",
        )

    def test_bot_is_only_a_placeholder(self):
        import bot

        with self.assertRaises(NotImplementedError):
            bot.CompetitionBot().act(object())


if __name__ == "__main__":
    unittest.main()
