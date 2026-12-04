#!/usr/bin/env python3
"""Write a compact production health report to the GitHub run summary."""
import json
import os
import re
import sys
from pathlib import Path


def count(pattern, text):
    return len(re.findall(pattern, text, flags=re.MULTILINE | re.IGNORECASE))


def main():
    log_path = Path("/tmp/auto_upload.log")
    meta_path = Path(os.getenv("META_SYNC_REPORT", "/tmp/meta_sync_report.json"))
    log = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    uploaded = count(r"uploaded ->", log)
    failed = count(r": failed \(", log)
    skipped = count(r": skipped -", log)
    review = count(r"needs_review|Auto-cleaned|Auto-blocked", log)
    selected = sum(int(x) for x in re.findall(r"-> (\d+) healthy job\(s\) selected", log))
    # Detect the silent outage where the model-media workbook (the IMPORTRANGE
    # source behind Source Import) is unreachable: the queue has pending work,
    # generation sees no source rows, and zero healthy jobs are selected. The
    # upload step reports success in this case, so fail here to surface it.
    pending_pairs = re.findall(
        r"Optimized queue: (\d+) pending -> (\d+) healthy job", log
    )
    source_empty = (
        "Source Import returned no usable rows" in log
        or "Source Import read failed" in log
        or "SKU missing from Source Import" in log
    )
    generated_nothing = "Generated 0 job(s)" in log and "0 already queued" in log
    backup_used = bool(re.search(r"using backup saved", log, re.I))
    backup_saved_at = ""
    backup_match = re.search(r"using backup saved (\S+) with (\d+) SKU", log)
    if backup_match:
        backup_saved_at = backup_match.group(1)
    # Fail only when nothing could be generated and no backup was available.
    # When a backup is in use, an empty model-media workbook is expected and
    # publishing from the snapshot is the intended recovery path.
    empty_source_outage = bool(
        pending_pairs
        and all(int(selected_count) == 0 for _p, selected_count in pending_pairs)
        and any(int(pending) > 0 for pending, _s in pending_pairs)
        and not backup_used
        and (
            source_empty
            or generated_nothing
            or "Model-media workbook unavailable" in log
        )
    )
    selected_accounts = []
    seen_accounts = set()
    for account_id in re.findall(r"Selected account (\S+) \(", log):
        if account_id not in seen_accounts:
            seen_accounts.add(account_id)
            selected_accounts.append(account_id)
    for account_id in re.findall(r"Leftover model-media slot: (\S+) \(", log):
        if account_id not in seen_accounts:
            seen_accounts.add(account_id)
            selected_accounts.append(account_id)
    new_accounts = meta.get("new_accounts") or []

    lines = [
        "## Auto Upload Health",
        "",
        "| Check | Result |",
        "|---|---:|",
        f"| Meta token | {'Valid' if meta.get('token_valid') else 'Invalid / not checked'} |",
        f"| Connected Meta pages | {meta.get('page_count', 0)} |",
        f"| New accounts added disabled | {len(new_accounts)} |",
        f"| Healthy jobs selected | {selected} |",
        f"| Unique accounts selected | {len(selected_accounts)} |",
        "| Source Import | "
        + (
            f"Backup used (saved {backup_saved_at or '?'})"
            if backup_used
            else "Live"
        )
        + " |",
        f"| Uploaded | {uploaded} |",
        f"| Failed | {failed} |",
        f"| Skipped | {skipped} |",
        f"| Needs review | {review} |",
    ]
    if selected_accounts:
        lines.extend(["", "### Accounts selected this run"])
        lines.extend(f"- {account_id}" for account_id in selected_accounts)
    if meta.get("error"):
        lines.extend(["", f"**Meta error:** {meta['error']}"])
    if new_accounts:
        lines.extend(["", "### Newly discovered accounts"])
        lines.extend(
            f"- {item['account_id']}: {item['name']} ({item['platform']}) — disabled pending review"
            for item in new_accounts
        )
    summary = "\n".join(lines) + "\n"
    summary_path = os.getenv("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as handle:
            handle.write(summary)
    print(summary)

    if backup_used:
        print(
            "::warning::Source Import was unavailable; publishing from the last "
            f"saved backup ({backup_saved_at or 'unknown time'})."
        )
    if empty_source_outage:
        print(
            "::error::Pending jobs exist but Source Import returned no usable "
            "products/media. The model-media workbook (IMPORTRANGE source) was "
            "unavailable. Run the Diagnose Sheet workflow, then re-run production."
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
