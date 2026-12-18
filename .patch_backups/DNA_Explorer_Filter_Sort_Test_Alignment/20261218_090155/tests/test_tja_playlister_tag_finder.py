from __future__ import annotations

import json
import unittest
from pathlib import Path

from tja_playlister_pattern_finder import build_pattern_finder_index


def tag(group: str, label: str, reason: str = "Evidence-backed fixture tag") -> dict:
    return {
        "group": group,
        "label": label,
        "reason": reason,
        "evidence": {"fixture_count": 3},
        "rules_version": 2,
    }


def simple_metrics() -> dict:
    return {
        "notes": {"total_hits": 20},
        "density": {"average_nps": 3.0},
        "streams": {"triple_patterns": {}, "quad_patterns": {}},
    }


def result(path: str, *, tags=None, branches=None, title=None) -> dict:
    course = {
        "course": "Oni",
        "course_index": 0,
        "level": 10,
        "common": simple_metrics(),
        "tags": list(tags or []),
        "branch_sections": list(branches or []),
    }
    return {
        "source_path": path,
        "cached": False,
        "error": "",
        "analysis": {
            "metadata": {"title": title or Path(path).stem, "artist_candidate": "Fixture Artist"},
            "courses": [course],
        },
    }


class TagFinderIndexTests(unittest.TestCase):
    def test_common_tags_are_indexed_with_reason_and_evidence(self):
        index = build_pattern_finder_index([result("Pack/Chart.tja", tags=[tag("Rhythm", "Alternating")])])
        self.assertEqual(len(index["tag_catalog"]), 1)
        self.assertEqual(index["tag_catalog"][0]["label"], "Alternating")
        self.assertEqual(index["tag_catalog"][0]["chart_count"], 1)
        match = index["tag_matches"][0]
        self.assertEqual(match["scope"], "FULL COURSE")
        self.assertEqual(match["tags"][0]["reason"], "Evidence-backed fixture tag")
        self.assertEqual(match["tags"][0]["evidence"], {"fixture_count": 3})

    def test_common_and_branch_tags_remain_separate_match_scopes(self):
        branches = [{
            "index": 1,
            "continuation_clock_branch": "M",
            "branches": {
                "N": {"metrics": simple_metrics(), "tags": [tag("Streams", "Long Streams")]},
                "E": {"metrics": simple_metrics(), "tags": [tag("Notes", "Roll-heavy")]},
                "M": {"metrics": simple_metrics(), "tags": [tag("Rhythm", "Alternating")]},
            },
        }]
        index = build_pattern_finder_index([result(
            "Branch.tja", tags=[tag("Mechanics", "Branching")], branches=branches,
        )])
        self.assertEqual(len(index["tag_matches"]), 4)
        scopes = {row["scope"]: row["tags"][0]["label"] for row in index["tag_matches"]}
        self.assertEqual(scopes["SHARED + M CONTINUATION"], "Branching")
        self.assertEqual(scopes["SECTION 1 · NORMAL"], "Long Streams")
        self.assertEqual(scopes["SECTION 1 · EXPERT"], "Roll-heavy")
        self.assertEqual(scopes["SECTION 1 · MASTER"], "Alternating")
        self.assertEqual(len({row["match_id"] for row in index["tag_matches"]}), 4)

    def test_tag_catalog_counts_unique_physical_charts_not_branch_rows(self):
        branch_sections = [{
            "index": 1,
            "continuation_clock_branch": "M",
            "branches": {
                "N": {"metrics": simple_metrics(), "tags": [tag("Streams", "Long Streams")]},
                "M": {"metrics": simple_metrics(), "tags": [tag("Streams", "Long Streams")]},
            },
        }]
        first = result("Pack/A.tja", branches=branch_sections)
        second = result("Pack/B.tja", tags=[tag("Streams", "Long Streams")])
        index = build_pattern_finder_index([first, second])
        entry = next(row for row in index["tag_catalog"] if row["label"] == "Long Streams")
        self.assertEqual(entry["chart_count"], 2)
        self.assertEqual(entry["match_count"], 3)

    def test_tags_for_one_course_scope_are_grouped_without_duplicates(self):
        index = build_pattern_finder_index([result(
            "One.tja",
            tags=[tag("Rhythm", "Alternating"), tag("Rhythm", "Alternating", "second duplicate")],
        )])
        self.assertEqual(len(index["tag_matches"]), 1)
        self.assertEqual(len(index["tag_matches"][0]["tags"]), 1)

    def test_error_files_do_not_create_tag_matches(self):
        bad = {"source_path": "Bad.tja", "cached": False, "analysis": None, "error": "Unreadable"}
        index = build_pattern_finder_index([bad])
        self.assertEqual(index["tag_catalog"], [])
        self.assertEqual(index["tag_matches"], [])
        self.assertEqual(index["summary"]["tag_count"], 0)

    def test_tag_index_is_json_serializable_and_summary_matches_payload(self):
        index = build_pattern_finder_index([result("Chart.tja", tags=[tag("Density", "High Density")])])
        encoded = json.dumps(index, ensure_ascii=False, allow_nan=False)
        self.assertIn("High Density", encoded)
        self.assertEqual(index["schema_version"], 2)
        self.assertEqual(index["summary"]["tag_count"], len(index["tag_catalog"]))
        self.assertEqual(index["summary"]["tag_match_count"], len(index["tag_matches"]))


if __name__ == "__main__":
    unittest.main()
