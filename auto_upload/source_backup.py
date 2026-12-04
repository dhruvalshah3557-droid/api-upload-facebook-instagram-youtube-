"""Durable local snapshots of Google Sheets data.

The model-media workbook behind Source Import is occasionally unreachable,
which makes IMPORTRANGE return empty cells even though the main workbook is
healthy. A snapshot lets the uploader keep publishing until the source
recovers. Snapshots live on the runner and are persisted with the GitHub
Actions cache; they are also uploaded as run artifacts for inspection.

Set SOURCE_BACKUP_DISABLED=true to turn the fallback off (for tests or
debugging). Paths can be overridden with SOURCE_BACKUP_PATH and
ACCOUNTS_BACKUP_PATH.
"""
import datetime
import json
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

_DATA_DIR = Path(__file__).resolve().parent / "data"
SOURCE_PATH = Path(
    os.getenv("SOURCE_BACKUP_PATH") or (_DATA_DIR / "source_import_backup.json")
)
ACCOUNTS_PATH = Path(
    os.getenv("ACCOUNTS_BACKUP_PATH") or (_DATA_DIR / "accounts_backup.json")
)

# Keep a good snapshot instead of overwriting it with a smaller partial read.
MIN_KEEP_RATIO = float(os.getenv("SOURCE_BACKUP_MIN_KEEP_RATIO", "0.9"))
# After this long, accept the new read even if it is smaller (products can be
# legitimately removed from the catalogue).
REFRESH_HOURS = float(os.getenv("SOURCE_BACKUP_REFRESH_HOURS", "24"))


def disabled():
    return str(os.getenv("SOURCE_BACKUP_DISABLED", "")).strip().lower() in (
        "1",
        "true",
        "yes",
    )


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


def age_hours(payload):
    try:
        then = datetime.datetime.fromisoformat(str(payload.get("saved_at", "")))
    except (TypeError, ValueError):
        return float("inf")
    if then.tzinfo is None:
        then = then.replace(tzinfo=datetime.timezone.utc)
    return max(0.0, (_now() - then).total_seconds() / 3600.0)


def load(path=SOURCE_PATH):
    """Return the saved payload, or None when there is no usable snapshot."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except Exception as exc:
        logger.warning(
            "Could not read backup %s: %s: %r", path, type(exc).__name__, exc
        )
        return None
    items = data.get("items")
    if not isinstance(items, (dict, list)) or not items:
        return None
    return data


def save(path, items, label):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "label": label,
        "saved_at": _now().isoformat(),
        "count": len(items),
        "items": items,
    }
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(
        json.dumps(
            payload,
            ensure_ascii=False,
            separators=(",", ":"),
            default=str,
        ),
        encoding="utf-8",
    )
    os.replace(temp, path)
    return payload


def maybe_save(path, items, label):
    """Save a snapshot unless it would replace a much better recent one."""
    if disabled() or not items:
        return None
    try:
        existing = load(path)
        if existing:
            old_count = int(existing.get("count") or 0)
            new_count = len(items)
            if (
                old_count
                and new_count < old_count * MIN_KEEP_RATIO
                and age_hours(existing) < REFRESH_HOURS
            ):
                logger.warning(
                    "Keeping existing %s backup (%s items, saved %s) instead of "
                    "a smaller read (%s items)",
                    label,
                    old_count,
                    existing.get("saved_at"),
                    new_count,
                )
                return existing
        payload = save(path, items, label)
        logger.info(
            "Saved %s backup: %s items at %s", label, payload["count"], path
        )
        return payload
    except Exception as exc:
        # A backup write must never stop an upload.
        logger.warning(
            "Could not save %s backup: %s: %r", label, type(exc).__name__, exc
        )
        return None


def describe(payload):
    if not payload:
        return "none"
    return "%s items, saved %s" % (payload.get("count", 0), payload.get("saved_at", "?"))
