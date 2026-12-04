import datetime
import json
import tempfile
import types
import unittest
from pathlib import Path

import source_backup


class SourceBackupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.source_path = Path(self.tmp.name) / "source.json"
        self.accounts_path = Path(self.tmp.name) / "accounts.json"
        self._old_source = source_backup.SOURCE_PATH
        self._old_accounts = source_backup.ACCOUNTS_PATH
        source_backup.SOURCE_PATH = self.source_path
        source_backup.ACCOUNTS_PATH = self.accounts_path
        self.addCleanup(self._restore_paths)

    def _restore_paths(self):
        source_backup.SOURCE_PATH = self._old_source
        source_backup.ACCOUNTS_PATH = self._old_accounts

    def test_save_and_load_round_trip(self):
        payload = source_backup.save(
            self.source_path, {"100": {"sku": "100"}}, "Source Import"
        )
        self.assertEqual(payload["count"], 1)
        loaded = source_backup.load(self.source_path)
        self.assertEqual(loaded["items"], {"100": {"sku": "100"}})

    def test_missing_and_corrupt_backups_are_ignored(self):
        self.assertIsNone(source_backup.load(self.source_path))
        self.source_path.write_text("{not-json", encoding="utf-8")
        self.assertIsNone(source_backup.load(self.source_path))

    def test_smaller_recent_read_does_not_replace_a_good_backup(self):
        source_backup.save(
            self.source_path,
            {str(i): {"sku": str(i)} for i in range(100)},
            "Source Import",
        )
        source_backup.maybe_save(
            self.source_path,
            {str(i): {"sku": str(i)} for i in range(10)},
            "Source Import",
        )
        self.assertEqual(source_backup.load(self.source_path)["count"], 100)

    def test_smaller_read_replaces_a_stale_backup(self):
        source_backup.save(
            self.source_path,
            {str(i): {"sku": str(i)} for i in range(100)},
            "Source Import",
        )
        payload = json.loads(self.source_path.read_text(encoding="utf-8"))
        payload["saved_at"] = (
            source_backup._now() - datetime.timedelta(hours=48)
        ).isoformat()
        self.source_path.write_text(json.dumps(payload), encoding="utf-8")
        source_backup.maybe_save(
            self.source_path,
            {str(i): {"sku": str(i)} for i in range(10)},
            "Source Import",
        )
        self.assertEqual(source_backup.load(self.source_path)["count"], 10)

    def test_source_rows_falls_back_when_the_read_raises(self):
        from sheets_reader import SheetsReader

        source_backup.save(
            self.source_path, {"100": {"sku": "100"}}, "Source Import"
        )
        reader = SheetsReader.__new__(SheetsReader)
        reader.backup_enabled = True
        reader.source_ws = types.SimpleNamespace(
            get_all_values=lambda: (_ for _ in ()).throw(RuntimeError("boom"))
        )

        rows = reader.get_source_rows()

        self.assertEqual(rows, {"100": {"sku": "100"}})
        self.assertTrue(reader.source_backup_used)

    def test_source_rows_falls_back_when_the_read_is_empty(self):
        from sheets_reader import SheetsReader

        source_backup.save(
            self.source_path, {"100": {"sku": "100"}}, "Source Import"
        )
        reader = SheetsReader.__new__(SheetsReader)
        reader.backup_enabled = True
        reader.source_ws = types.SimpleNamespace(
            get_all_values=lambda: [["STK", "image1 link"]]
        )

        rows = reader.get_source_rows()

        self.assertEqual(rows, {"100": {"sku": "100"}})
        self.assertTrue(reader.source_backup_used)

    def test_source_rows_saves_a_healthy_snapshot(self):
        from sheets_reader import SheetsReader

        reader = SheetsReader.__new__(SheetsReader)
        reader.backup_enabled = True
        reader.source_ws = types.SimpleNamespace(
            get_all_values=lambda: [
                ["STK", "image1 link"],
                ["100", "https://media.example/100/center.jpg"],
            ]
        )

        rows = reader.get_source_rows()

        self.assertIn("100", rows)
        self.assertFalse(reader.source_backup_used)
        self.assertEqual(source_backup.load(self.source_path)["count"], 1)

    def test_accounts_falls_back_when_the_read_is_empty(self):
        from sheets_reader import SheetsReader

        source_backup.save(
            self.accounts_path,
            [{"account_id": "FB-X", "platform": "facebook"}],
            "Accounts",
        )
        reader = SheetsReader.__new__(SheetsReader)
        reader.backup_enabled = True
        reader.accounts_header_row = 1
        reader.accounts_ws = types.SimpleNamespace(get_all_records=lambda head: [])

        accounts = reader.get_accounts()

        self.assertEqual(accounts[0]["account_id"], "FB-X")
        self.assertTrue(reader.accounts_backup_used)

    def test_accounts_fallback_is_read_only_for_meta_sync(self):
        from meta_account_sync import sync_accounts
        from sheets_reader import SheetsReader

        source_backup.save(
            self.accounts_path,
            [{"account_id": "FB-X", "platform": "facebook"}],
            "Accounts",
        )
        reader = SheetsReader.__new__(SheetsReader)
        reader.backup_enabled = True
        reader.accounts_header_row = 1
        reader.accounts_ws = types.SimpleNamespace(
            get_all_records=lambda head: (_ for _ in ()).throw(RuntimeError("boom"))
        )

        accounts = reader.get_accounts()

        self.assertEqual(accounts[0]["account_id"], "FB-X")
        self.assertTrue(reader.accounts_backup_used)
        with self.assertRaises(RuntimeError):
            sync_accounts([], reader)

    def test_backups_can_be_disabled(self):
        import os

        source_backup.save(
            self.source_path, {"100": {"sku": "100"}}, "Source Import"
        )
        os.environ["SOURCE_BACKUP_DISABLED"] = "true"
        self.addCleanup(os.environ.pop, "SOURCE_BACKUP_DISABLED", None)

        from sheets_reader import SheetsReader

        reader = SheetsReader.__new__(SheetsReader)
        reader.backup_enabled = True
        reader.source_ws = types.SimpleNamespace(
            get_all_values=lambda: [["STK", "image1 link"]]
        )

        self.assertEqual(reader.get_source_rows(), {})


if __name__ == "__main__":
    unittest.main()
