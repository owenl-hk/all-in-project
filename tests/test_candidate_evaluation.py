from contextlib import redirect_stdout
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from io import StringIO
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from allin.bot import Action, Bot


SCRIPT = Path(__file__).resolve().parents[1] / "unseen-field" / "eval_candidate.py"
SPEC = spec_from_file_location("eval_candidate", SCRIPT)
evaluator = module_from_spec(SPEC)
SPEC.loader.exec_module(evaluator)


class CandidateEvaluationTests(TestCase):
    def test_reference_sha_mismatch_is_rejected_before_creating_evidence(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            candidate = root / "candidate.zip"
            reference = root / "reference.zip"
            output = root / "evidence"
            candidate.write_bytes(b"candidate")
            reference.write_bytes(b"reference")
            result = subprocess.run([
                sys.executable, "-B", str(SCRIPT), str(candidate), "--sha256", sha256(b"candidate").hexdigest(),
                "--reference", str(reference), "--reference-sha256", sha256(b"different").hexdigest(),
                "--only", "unseen", "--output", str(output),
            ], capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("reference SHA-256 does not match", result.stderr)
            self.assertFalse(output.exists())

    def test_pass_rule_requires_fresh_table_count_and_positive_ci_on_either_house_field(self):
        scores = {
            field: {"n": n, "mean": delta, "ci95": [lower, delta + 2],
                    "baseline": 20, "candidate": 20 + delta, "valid": True}
            for field, n, delta, lower in (
                ("TAG", 1000, 3.1, 0.1), ("caller", 1000, 1, -1),
                ("unseen", 200, 0.1, -1), ("strong", 200, -0.5, -2),
            )
        }
        timing = {"postflop": 100, "postflop_share": 0.04, "pooled_p99_us": 1010,
                  "postflop_p99_us": 1100, "startup_cpu_ms": [100] * 6}
        cpu = {"current": timing, "candidate": timing}
        hidden = {"calls": {"engine/decide": 1}, "exceptions": {}, "engine_tables": 1, "engine_issues": {}}
        with redirect_stdout(StringIO()):
            self.assertEqual(evaluator.report_summary(scores, cpu, hidden, True)["overall"], "DRY RUN")
            self.assertEqual(evaluator.report_summary(scores, cpu, hidden, False)["overall"], "PASS")
            timing["postflop_share"] = 0.05
            self.assertEqual(evaluator.report_summary(scores, cpu, hidden, False)["overall"], "FAIL")
            timing["postflop_share"] = 0.04
            scores["TAG"]["n"] = 999
            self.assertEqual(evaluator.report_summary(scores, cpu, hidden, False)["overall"], "INCONCLUSIVE")
            scores["TAG"].update(n=1000, ci95=[0, 5])
            self.assertEqual(evaluator.report_summary(scores, cpu, hidden, False)["overall"], "FAIL")

    def test_consumed_seed_is_not_reused(self):
        boundary = 1 << 61
        with TemporaryDirectory() as directory, patch.object(evaluator, "EVIDENCE", Path(directory)):
            with patch.object(evaluator.secrets, "randbits", side_effect=[1, 1, 2]):
                self.assertEqual(evaluator.fresh_seeds("first", ["TAG/0"]), {"TAG/0": boundary | 1})
                self.assertEqual(evaluator.fresh_seeds("second", ["TAG/0"]), {"TAG/0": boundary | 2})

    def test_external_probe_counts_decide_error_even_when_bot_handles_it(self):
        class Fallback(Bot):
            def decide(self, state):
                raise LookupError("hidden")

            def act(self, state):
                try:
                    return self.decide(state)
                except LookupError:
                    return Action.call() if state.to_call else Action.check()

        with TemporaryDirectory() as directory, patch.object(evaluator, "load_bot_class", return_value=Fallback):
            result = evaluator.hidden_probe(None, [1234], Path(directory) / "hidden.jsonl.gz")
        self.assertGreater(result["calls"]["engine/decide"], 0)
        self.assertEqual(result["calls"]["engine/decide"], result["exceptions"]["engine/decide/LookupError"])
        self.assertEqual(result["calls"]["warmup/decide"], result["exceptions"]["warmup/decide/LookupError"])
        self.assertFalse(result["engine_issues"])
