#!/usr/bin/env python3
import os
import sys
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import watchdog


def _account(account_id, platform, enabled=True, platform_account_id="123"):
    return {
        "account_id": account_id,
        "platform": platform,
        "enabled": enabled,
        "platform_account_id": platform_account_id,
        "timezone": "UTC",
    }


class WatchdogDeliveryTests(unittest.TestCase):
    def test_manual_review_title_ignores_per_run_log_timestamp(self):
        first = (
            "2026-10-28T21:52:00.123Z ##[error]Meta token preflight failed: "
            "code=190 subcode=459"
        )
        second = (
            "2026-10-29T01:44:00Z ##[error]Meta token preflight failed: "
            "code=190 subcode=459"
        )
        self.assertEqual(
            watchdog.manual_review_title(first),
            watchdog.manual_review_title(second),
        )

    def test_find_manual_review_issue_reuses_legacy_timestamped_title(self):
        key = (
            "2026-10-29T01:44:00Z ##[error]Meta token preflight failed: "
            "code=190 subcode=459 message=checkpoint"
        )
        legacy_title = (
            "[manual-review] 2026-10-28T21:52:00Z ##[error]Meta token "
            "preflight failed: code=190"
        )
        issues = [
            {"number": 23, "title": legacy_title},
            {"number": 21, "title": legacy_title},
        ]
        with patch.object(watchdog, "list_open_issues", return_value=issues):
            issue = watchdog.find_manual_review_issue("token", key)
        self.assertEqual(issue["number"], 21)

    def test_escalate_manual_review_normalizes_legacy_issue(self):
        key = (
            "2026-10-29T01:44:00Z ##[error]Meta token preflight failed: "
            "code=190 subcode=459"
        )
        issue = {
            "number": 21,
            "title": "[manual-review] 2026-10-28T21:52:00Z ##[error]Meta token",
            "body": "Affected runs:\n40734808872",
        }
        failed_runs = [{"id": 40734808872}, {"id": 40788520625}]
        with patch.object(
            watchdog, "find_manual_review_issue", return_value=issue
        ), patch.object(watchdog, "gh_api", return_value=(200, {})) as api:
            result = watchdog.escalate_manual_review("token", key, failed_runs)
        self.assertIn("40788520625", result)
        payload = api.call_args.args[3]
        self.assertEqual(payload["title"], watchdog.manual_review_title(key))
        self.assertNotIn("2026-10-29", payload["body"])
        self.assertIn("40734808872", payload["body"])
        self.assertIn("40788520625", payload["body"])

    def test_records_from_matrix_map_headers(self):
        matrix = [
            ["account_id", "platform", "enabled", "platform_account_id"],
            ["FB-CD", "Facebook", "Yes", "1569"],
            ["LINE-CD", "LINE", "No", ""],
        ]
        records, error = watchdog.records_from_matrix(matrix, watchdog.ACCOUNT_HEADERS)
        self.assertIsNone(error)
        self.assertEqual(records[0]["account_id"], "FB-CD")
        self.assertEqual(records[1]["enabled"], "No")

    def test_delivery_deficits_mark_due_accounts_after_half_hour(self):
        now = datetime(2026, 8, 30, 12, 0, tzinfo=timezone.utc)
        accounts = [
            _account("IG-SPAIN", "instagram"),
            _account("IG-ITALY", "instagram"),
            _account("YT-CD", "youtube"),
            _account("IG-SWEDEN", "instagram", platform_account_id=""),
        ]
        queue_rows = [
            {
                "account_id": "IG-SPAIN",
                "status": "uploaded",
                "last_attempt_at": "2026-08-30 06:00:00",
            },
            {
                "account_id": "IG-ITALY",
                "status": "uploaded",
                "last_attempt_at": "2026-08-30 11:45:00",
            },
            {
                "account_id": "YT-CD",
                "status": "uploaded",
                "last_attempt_at": "2026-08-30 08:00:00",
            },
            {
                "account_id": "YT-CD",
                "status": "uploaded",
                "last_attempt_at": "2026-08-30 10:00:00",
            },
            {
                "account_id": "YT-CD",
                "status": "uploaded",
                "last_attempt_at": "2026-08-30 09:00:00",
            },
            {
                "account_id": "YT-CD",
                "status": "uploaded",
                "last_attempt_at": "2026-08-30 03:00:00",
            },
            {
                "account_id": "YT-CD",
                "status": "uploaded",
                "last_attempt_at": "2026-08-29 20:00:00",
            },
            {
                "account_id": "YT-CD",
                "status": "uploaded",
                "last_attempt_at": "2026-08-29 16:00:00",
            },
            {
                "account_id": "YT-CD",
                "status": "uploaded",
                "last_attempt_at": "2026-08-29 13:00:00",
            },
            {
                "account_id": "YT-CD",
                "status": "uploaded",
                "last_attempt_at": "2026-08-29 14:00:00",
            },
        ]
        activity, due = watchdog.delivery_deficits(accounts, queue_rows, now)
        self.assertEqual(activity["IG-SPAIN"]["count"], 1)
        self.assertEqual(activity["IG-ITALY"]["count"], 1)
        self.assertEqual(activity["YT-CD"]["count"], 8)
        self.assertNotIn("IG-SWEDEN", activity)
        self.assertEqual([item["account_id"] for item in due], ["IG-SPAIN"])
        self.assertEqual(due[0]["deficit"], 7)

    def test_should_dispatch_when_due_and_not_in_flight(self):
        due = [{"account_id": "IG-SPAIN", "deficit": 4}]
        self.assertTrue(watchdog.should_dispatch_production(due, []))
        self.assertFalse(watchdog.should_dispatch_production([], []))
        in_flight = [{"status": "in_progress", "conclusion": None}]
        self.assertTrue(watchdog.production_in_flight(in_flight))
        self.assertFalse(watchdog.should_dispatch_production(due, in_flight))

    def test_dispatch_production_posts_workflow_dispatch(self):
        with patch.object(watchdog, "gh_api", return_value=(204, None)) as api:
            result = watchdog.dispatch_production("token", ref="master")
        self.assertEqual(result, "dispatched Auto Upload Production")
        path = api.call_args.args[2]
        self.assertIn("/actions/workflows/", path)
        self.assertIn("dispatches", path)
        self.assertEqual(api.call_args.args[3], {"ref": "master"})

    def test_queue_status_counts_from_rows(self):
        rows = [
            {"status": "uploaded"},
            {"status": "uploaded"},
            {"status": "pending"},
        ]
        self.assertEqual(
            watchdog.queue_status_counts(rows),
            {"uploaded": 2, "pending": 1},
        )

    def test_zero_upload_log_is_actionable_for_dns_and_youtube_stalls(self):
        log_text = (
            "Optimized queue: 63126 pending -> 0 healthy job(s) selected\n"
            "Media host does not resolve in DNS; rejecting URL: https://images.colourdiam.com/a.mp4\n"
            "No healthy candidate for enabled account YT-CD (youtube) in bounded sample of 300/721 account jobs\n"
        )
        pending, selected = watchdog.parse_selected_jobs(log_text)
        self.assertEqual((pending, selected), (63126, 0))
        self.assertTrue(watchdog.is_actionable_stall(log_text))
        self.assertIn("DNS", watchdog.extract_stall_signature(log_text))

    def test_parse_selected_accounts_and_starved_due(self):
        log_text = (
            "Selected account FB-CD (facebook), rotation rank=0, account scan=4\n"
            "Selected account IG-SPAIN (instagram), rotation rank=0, account scan=2\n"
            "Leftover model-media slot: YT-CD (youtube) model_photo:0\n"
        )
        self.assertEqual(
            watchdog.parse_selected_accounts(log_text),
            ["FB-CD", "IG-SPAIN", "YT-CD"],
        )
        due = [
            {"account_id": "FB-CD", "deficit": 2},
            {"account_id": "IG-ITALY", "deficit": 7},
            {"account_id": "IG-SPAIN", "deficit": 3},
        ]
        starved = watchdog.starved_due_accounts(due, ["FB-CD", "IG-SPAIN", "YT-CD"])
        self.assertEqual([item["account_id"] for item in starved], ["IG-ITALY"])

    def test_instagram_cooldown_zero_upload_is_not_actionable(self):
        log_text = (
            "Instagram selection deferred for 1560s: Meta application cooldown active\n"
            "Optimized queue: 63126 pending -> 0 healthy job(s) selected\n"
            "No healthy upload candidates found in per-account preflight\n"
        )
        self.assertFalse(watchdog.is_actionable_stall(log_text))


if __name__ == "__main__":
    unittest.main()
