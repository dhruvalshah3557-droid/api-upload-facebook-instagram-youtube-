#!/usr/bin/env python3
"""Read-only diagnostic for the workbook's Source Import tab.

Connects with the service account and prints the raw formulas/values so a
broken IMPORTRANGE/IMPORTDATA reference can be identified. Never writes.
"""
import os
import re
import sys
from pathlib import Path

import gspread

sys.path.insert(0, str(Path(__file__).parent))

from config import Config

FORMULA_RE = re.compile(r"(IMPORT(?:RANGE|DATA|XML|FEED|HTML)|https?://[^\s\"')]+)", re.I)


def _norm_sku(value):
    text = str(value or "").strip()
    if re.match(r"^\d+\.0+$", text):
        return text.split(".")[0]
    return text


def _requested_skus():
    raw = os.getenv("DIAGNOSE_SKUS", "")
    return [sku for sku in (_norm_sku(part) for part in re.split(r"[,\s]+", raw)) if sku]


def _dump_sku_raw_rows(values):
    """Print raw Source Import cells for the SKUs in DIAGNOSE_SKUS."""
    wanted = _requested_skus()
    if not wanted or not values:
        return
    headers = values[0] if values else []
    stk_idx = next(
        (i for i, h in enumerate(headers) if str(h).strip().upper() == "STK"),
        None,
    )
    if stk_idx is None:
        print("\nDIAGNOSE_SKUS set but no STK header was found")
        return
    for sku in wanted:
        print(f"\n--- Source Import raw rows for STK {sku} ---")
        found = False
        for row_no, row in enumerate(values[1:], start=2):
            if stk_idx < len(row) and _norm_sku(row[stk_idx]) == sku:
                found = True
                shown = [
                    (headers[j] if j < len(headers) else j + 1, row[j])
                    for j in range(len(row))
                    if str(row[j]).strip()
                ]
                print(f"  sheet row {row_no}: {shown}")
        if not found:
            print("  (not found)")


def _dump_sku_parsed(sources):
    """Print parsed (post-repair) fields for the SKUs in DIAGNOSE_SKUS."""
    wanted = _requested_skus()
    if not wanted:
        return
    for sku in wanted:
        source = sources.get(sku)
        print(f"\n--- parsed source for STK {sku} ---")
        if not source:
            print("  (missing from parsed sources)")
            continue
        for key in (
            "sku", "product_name", "product_link", "details",
            "copy_repaired", "copy_repair_note", "integrity_error",
        ):
            value = str(source.get(key, "") or "").replace("\n", " / ")
            print(f"  {key}: {value[:300]}")
        for key in ("facebook_caption", "instagram_caption", "youtube_shorts_caption"):
            value = str(source.get(key, "") or "").replace("\n", " / ")
            print(f"  {key}: {value[:200]}")
        for code, value in (source.get("lang_captions") or {}).items():
            if str(value or "").strip():
                print(f"  lang[{code}]: {str(value)[:200]}")
        for code, value in (source.get("lang_hashtags") or {}).items():
            if str(value or "").strip():
                print(f"  lang_tags[{code}]: {str(value)[:120]}")


def _dump_ws(ws, max_rows=8):
    print(f"\n=== {ws.title} ===")
    print(f"rows={getattr(ws, 'row_count', '?')} cols={getattr(ws, 'col_count', '?')}")
    try:
        got = ws.spreadsheet.values_get(
            f"'{ws.title}'!A1:DN{max_rows}",
            params={"valueRenderOption": "FORMULA"},
        )
        grid = got.get("values") or []
    except Exception as exc:
        print(f"formula read failed: {type(exc).__name__}: {exc}")
        grid = []
    if not grid:
        print("(no rows returned)")
        return []
    for i, row in enumerate(grid, start=1):
        shown = [(j, v) for j, v in enumerate(row, start=1) if str(v).strip()]
        print(f"row {i}: {shown}")
    return grid


def main():
    client = gspread.service_account(filename=Config.GOOGLE_SHEET_CREDENTIALS)
    book = client.open_by_url(Config.GOOGLE_SHEET_URL)
    print("workbook tabs:", [ws.title for ws in book.worksheets()])

    try:
        source = book.worksheet(Config.SOURCE_IMPORT_SHEET)
    except Exception as exc:
        print(f"cannot open {Config.SOURCE_IMPORT_SHEET}: {exc}")
        return 1

    grid = _dump_ws(source)
    try:
        values = source.get_all_values()
        print(f"\nSource Import get_all_values rows={len(values)} "
              f"nonblank_rows={sum(1 for r in values if any(str(c).strip() for c in r))}")
    except Exception as exc:
        print(f"get_all_values failed: {type(exc).__name__}: {exc}")
        values = []

    _dump_sku_raw_rows(values)

    refs = set()
    for row in grid:
        for cell in row:
            for m in FORMULA_RE.finditer(str(cell)):
                refs.add(m.group(0))

    ids = set(re.findall(r"spreadsheets/d/([A-Za-z0-9_-]{20,})", " ".join(refs)))
    for sid in ids:
        print(f"\nReferenced spreadsheet id: {sid}")
        try:
            ref_book = client.open_by_key(sid)
            print(f"  service account CAN open it: {ref_book.title}")
            print(f"  tabs: {[ws.title for ws in ref_book.worksheets()]}")
        except Exception as exc:
            print(f"  service account CANNOT open it: {type(exc).__name__}: {exc}")

    if Config.MODEL_MEDIA_SHEET_URL:
        print("\n=== model media workbook ===")
        try:
            model_book = client.open_by_url(Config.MODEL_MEDIA_SHEET_URL)
            print("  OPEN OK:", model_book.title)
            print("  tabs:", [ws.title for ws in model_book.worksheets()])
            try:
                full = model_book.worksheet("full stock ")
                full_vals = full.get("A1:EJ3")
                print("  'full stock ' rows 1-3:")
                for i, row in enumerate(full_vals, start=1):
                    shown = [(j, v) for j, v in enumerate(row, start=1) if str(v).strip()]
                    print(f"    row {i}: {shown[:20]}")
            except Exception as exc:
                print(f"  'full stock ' read failed: {type(exc).__name__}: {exc}")
        except Exception as exc:
            print(f"  OPEN FAILED: {type(exc).__name__}: {exc}")

    print("\n=== Source Import values (rows 1-4) ===")
    for i, row in enumerate(values[:4], start=1):
        shown = [(j, v) for j, v in enumerate(row, start=1) if str(v).strip()]
        print(f"value row {i}: {shown[:20]}")

    headers = values[0] if values else []
    stk_idx = None
    for j, h in enumerate(headers):
        if str(h).strip().upper() == "STK":
            stk_idx = j
            break
    print(f"\nheader STK column index (0-based) = {stk_idx}")
    if stk_idx is not None:
        data = values[1:]
        nonblank_sku = [r for r in data if stk_idx < len(r) and str(r[stk_idx]).strip()]
        print(f"data rows={len(data)} rows_with_STK={len(nonblank_sku)}")
        print("sample STKs:", [r[stk_idx] for r in nonblank_sku[:10]])

    print("\n=== SheetsReader.get_source_rows() ===")
    try:
        from sheets_reader import SheetsReader
        reader = SheetsReader()
        sources = reader.get_source_rows()
        print("parsed sources:", len(sources))
        print("sample keys:", list(sources)[:10])
        from collections import Counter
        status = Counter(
            str((s or {}).get("source_status", "")).strip().lower()
            for s in sources.values()
        )
        labs = Counter(str((s or {}).get("lab", "")).strip().upper() for s in sources.values())
        integrity = sum(1 for s in sources.values() if str(s.get("integrity_error", "")).strip())
        print("source_status counts:", status.most_common(10))
        print("lab counts:", labs.most_common(10))
        print("integrity_error rows:", integrity)
        _dump_sku_parsed(sources)
        accounts = reader.get_accounts()
        print("parsed accounts:", len(accounts))
        print("backup files:", sorted(p.name for p in (Path("data")).glob("*.json")))
    except Exception as exc:
        import traceback
        print(f"get_source_rows failed: {type(exc).__name__}: {exc}")
        traceback.print_exc()

    return 0


if __name__ == "__main__":
    sys.exit(main())
