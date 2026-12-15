from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
RUNNER = (ROOT / "scripts" / "run_pipeline.py").read_text(encoding="utf-8")

class YouthRunnerPublicationContract(unittest.TestCase):
    def test_production_runner_calls_youth_feed_directly(self):
        self.assertIn("load_national_youth_context(DATA / \"national_youth_womens_games_2026_research.json\")", RUNNER)
        self.assertIn("settle_national_youth_predictions(history, youth_context)", RUNNER)
        self.assertIn("youth_predictions = build_national_youth_predictions(youth_context)", RUNNER)
        self.assertIn("predictions.extend(youth_predictions)", RUNNER)
        self.assertLess(RUNNER.index("predictions, errors, qc = fetch_current_predictions(history=history)"),
                        RUNNER.index("predictions.extend(youth_predictions)"))
        self.assertIn('"national_youth_womens_games": youth_context.get("source_status", {})', RUNNER)

    def test_youth_rows_skip_generic_calibration(self):
        self.assertIn('elif not prediction.get("research_only"):', RUNNER)

if __name__ == "__main__":
    unittest.main()
