import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from azure.ai.agentserver.optimization import OptimizationConfig, Skill

from optimizer_config import model_settings


ROOT = Path(__file__).resolve().parents[1]


class OptimizerConfigTests(unittest.TestCase):
    def test_baseline_includes_external_instructions_and_skill_body(self):
        with patch.dict(os.environ, {"OPTIMIZATION_LOCAL_DIR": str(ROOT / ".agent_configs")}, clear=True):
            settings = model_settings()
        self.assertIn("friendly Algebra 2 tutor", settings["instructions"])
        self.assertIn("Explain solutions in a few clear steps", settings["instructions"])
        self.assertNotIn("temperature", settings)

    def test_inline_candidate_overrides_model_instructions_skills_and_temperature(self):
        candidate = {
            "model": "candidate-model",
            "instructions": "Candidate teaching instructions.",
            "temperature": 0.3,
            "skills": [{
                "name": "candidate-skill", "description": "Candidate guidance.",
                "body": "Check the roots by substitution.",
            }],
        }
        with patch.dict(os.environ, {"OPTIMIZATION_CONFIG": json.dumps(candidate)}, clear=True):
            settings = model_settings()
        self.assertEqual(settings["model"], "candidate-model")
        self.assertEqual(settings["temperature"], 0.3)
        self.assertIn("Candidate teaching instructions.", settings["instructions"])
        self.assertIn("Check the roots by substitution.", settings["instructions"])
        self.assertNotIn("friendly Algebra 2 tutor", settings["instructions"])

    def test_local_candidate_uses_its_own_skill_files(self):
        with tempfile.TemporaryDirectory() as directory:
            candidate = Path(directory) / "candidate-1"
            skill = candidate / "skills" / "checking"
            skill.mkdir(parents=True)
            (candidate / "metadata.yaml").write_text(
                "model: candidate-model\ninstruction_file: instructions.md\nskill_dir: skills\n",
                encoding="utf-8",
            )
            (candidate / "instructions.md").write_text("Candidate instructions.", encoding="utf-8")
            (skill / "SKILL.md").write_text(
                "---\nname: checking\ndescription: Check solutions.\n---\nSubstitute each root.",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {
                "OPTIMIZATION_LOCAL_DIR": directory, "OPTIMIZATION_CANDIDATE_ID": "candidate-1",
            }, clear=True):
                settings = model_settings()
        self.assertEqual(settings["model"], "candidate-model")
        self.assertIn("Substitute each root.", settings["instructions"])

    def test_missing_or_incomplete_config_fails_instead_of_using_hidden_defaults(self):
        with tempfile.TemporaryDirectory() as directory:
            for candidate in (None, {}, {"model": "model-only"}):
                environment = {"OPTIMIZATION_LOCAL_DIR": directory}
                if candidate is not None:
                    environment["OPTIMIZATION_CONFIG"] = json.dumps(candidate)
                with self.subTest(candidate=candidate), patch.dict(os.environ, environment, clear=True):
                    with self.assertRaisesRegex(ValueError, "must define a model and instructions"):
                        model_settings()

    def test_downloaded_skill_body_is_used_when_resolver_returns_only_a_catalog(self):
        with tempfile.TemporaryDirectory() as directory:
            skill = Path(directory) / "checking"
            skill.mkdir()
            (skill / "SKILL.md").write_text(
                "---\nname: checking\ndescription: Check solutions.\n---\nDownloaded skill body.",
                encoding="utf-8",
            )
            config = OptimizationConfig(
                model="candidate-model", instructions="Candidate instructions.",
                skills=[Skill(name="checking", description="Check solutions.")],
                skills_dir=directory,
            )
            with patch("optimizer_config.load_config", return_value=config):
                settings = model_settings()
        self.assertIn("Downloaded skill body.", settings["instructions"])
        self.assertEqual(settings["instructions"].count("## Skill: checking"), 1)


if __name__ == "__main__":
    unittest.main()
