import csv
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

from adaptive_lighting.config import ControlConfig, SystemConfig
from adaptive_lighting.report import (
    _hours_chart,
    _scenarios_chart,
    collect,
    write_csv,
    write_html,
)
from adaptive_lighting.scenarios import Scenario, build_night, build_scenarios


class ReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = SystemConfig(control=ControlConfig(base_level=0.15))
        # Two hours with a tenth of the traffic stand in for the night to stay fast.
        full = build_night(cls.config.road)
        actors = tuple(a for a in full.actors if a.enter_at_s < 2 * 3600)[::10]
        cls.report = collect(cls.config, Scenario("gece", "Gece", "", 2 * 3600.0, actors))

    def test_hours_add_up_to_the_whole_night(self):
        self.assertEqual([hour.label for hour in self.report.hours], ["18.00", "19.00"])
        total = sum(hour.adaptive_w for hour in self.report.hours)
        self.assertAlmostEqual(total, self.report.night.adaptive_wh)
        self.assertAlmostEqual(self.report.night.fixed_wh, 2 * 720)

    def test_a_brighter_empty_road_saves_less(self):
        levels = [level for level, _ in self.report.base_levels]
        savings = [result.saving_percent for _, result in self.report.base_levels]
        self.assertEqual(levels, [0.0, 0.1, 0.15, 0.2, 0.3])
        self.assertEqual(savings, sorted(savings, reverse=True))

    def test_charts_are_valid_and_complete(self):
        for chart, marks in (
            (_hours_chart(self.report), 2),
            (_scenarios_chart(self.report.scenarios), len(self.report.scenarios)),
        ):
            root = ElementTree.fromstring(chart)
            found = [item for item in root.iter("g") if item.get("class") == "mark"]
            self.assertEqual(len(found), marks)

    def test_writes_both_files(self):
        with tempfile.TemporaryDirectory() as folder:
            page, table = Path(folder) / "r.html", Path(folder) / "r.csv"
            write_html(self.report, page)
            write_csv(self.report, table)
            html = page.read_text(encoding="utf-8")
            with table.open(encoding="utf-8-sig", newline="") as file:
                rows = list(csv.reader(file, delimiter=";"))
        self.assertNotIn("{{", html)
        self.assertIn("%15 (bu raporda kullanılan)", html)
        self.assertEqual(len(rows), 1 + len(build_scenarios(self.config.road)) + 1)


if __name__ == "__main__":
    unittest.main()
