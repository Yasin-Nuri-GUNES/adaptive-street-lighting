import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from adaptive_lighting.cli import main


def call(*arguments):
    output, errors = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
        code = main([str(argument) for argument in arguments])
    return code, output.getvalue(), errors.getvalue()


def saving(output):
    return next(line for line in output.splitlines() if line.startswith("Tasarruf"))


class CliTest(unittest.TestCase):
    def test_runs_a_scenario_and_prints_the_comparison(self):
        code, output, _ = call("run", "hizli-arac")
        self.assertEqual(code, 0)
        self.assertIn("araç", output)
        self.assertIn("12 geçişin 12 tanesinde", output)

    def test_a_recording_leads_to_the_same_result(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sensor.jsonl"
            recorded = call("run", "hizli-arac", "--noise", "--record", path)[1]
            replayed = call("run", "--replay", path)[1]
        self.assertEqual(saving(replayed), saving(recorded))

    def test_explains_wrong_input(self):
        for arguments in (
            ("run", "yok-boyle"),
            ("run", "--replay", "olmayan.jsonl"),
        ):
            with self.subTest(arguments=arguments):
                code, _, errors = call(*arguments)
                self.assertEqual(code, 1)
                self.assertTrue(errors.startswith("Hata:"))

    def test_rejects_impossible_settings(self):
        for arguments in (
            ("--base-level", "150"),
            ("--lamp-power", "0"),
            ("--spacing", "abc"),
            ("--length", "10", "--spacing", "25"),
        ):
            with self.subTest(arguments=arguments), self.assertRaises(SystemExit):
                call("run", *arguments)

    def test_works_for_a_small_model_road(self):
        code, output, _ = call("run", "tek-yaya", "--length", "16", "--spacing", "2")
        self.assertEqual(code, 0)
        self.assertIn("8 geçişin 8 tanesinde", output)


if __name__ == "__main__":
    unittest.main()
