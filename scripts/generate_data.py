#!/usr/bin/env python3
"""Generate dashboard data.json from the verified TKT audit and KI master workbooks.

Usage:
  python generate_data.py Audit_TKT_KI_BRIN_revisi.xlsx "KI BRIN_07102026 (4).xlsx" -o data.json

Requires: python -m pip install openpyxl
"""
import argparse, json, re
from collections import defaultdict
from pathlib import Path
from openpyxl import load_workbook


def norm(value):
    return re.sub(r"\W+", " ", str(value or "").casefold()).strip()


def clean(value):
    if value is None:
        return ""
    return str(value).strip()


def rows_by_header(path, sheet_name, header_row=1):
    wb = load_workbook(path, read_only=True, data_only=True)
    if sheet_name not in wb.sheetnames:
        raise ValueError(f"Sheet {sheet_name!r} tidak ditemukan di {path}")
    ws = wb[sheet_name]
    headers = [clean(c) for c in next(ws.iter_rows(min_row=header_row, max_row=header_row, values_only=True))]
    for vals in ws.iter_rows(min_row=header_row + 1, values_only=True):
        yield {headers[i]: vals[i] for i in range(min(len(headers), len(vals))) if headers[i]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("audit_xlsx", help="Workbook audit, sheet Semua Data")
    ap.add_argument("ki_master_xlsx", help="Workbook master KI, sheet Data KI All")
    ap.add_argument("-o", "--output", default="data.json")
    args = ap.parse_args()

    audit_rows = list(rows_by_header(args.audit_xlsx, "Semua Data", 5))
    master_rows = list(rows_by_header(args.ki_master_xlsx, "Data KI All", 1))
    by_title = defaultdict(list)
    for row in master_rows:
        title = clean(row.get("judul_hki"))
        if title:
            by_title[norm(title)].append(row)

    records = []
    mapped = ambiguous = 0
    for row in audit_rows:
        raw_tkt = row.get("TKT Terverifikasi")
        try:
            tkt = int(float(raw_tkt))
        except (TypeError, ValueError):
            continue
        title = clean(row.get("Judul atau nama KI"))
        if not title:
            continue
        candidates = by_title.get(norm(title), [])
        kbli_full = "-"
        if candidates:
            # Bila judul muncul lebih dari sekali, pilih kecocokan pertama di Data KI All.
            kbli_full = clean(candidates[0].get("KBLI 1 digit full")) or "-"
            if len(candidates) > 1:
                ambiguous += 1
        if kbli_full in {"#N/A", "N/A"}:
            kbli_full = "-"
        if kbli_full != "-":
            mapped += 1
            code, label = kbli_full.split(" - ", 1) if " - " in kbli_full else ("-", kbli_full)
            kblis = [{"rank": 1, "kode": code, "judul": label}]
        else:
            kblis = []
        records.append({
            "or": clean(row.get("OR")),
            "nomor_ki": clean(row.get("Nomor kekayaan intelektual (KI)")),
            "judul_ki": title,
            "jenis_ki": clean(row.get("Jenis kekayaan intelektual (KI)")),
            "trl": tkt,
            "sektor_utama": kbli_full,
            "kbli": kblis,
            "justifikasi": "",
            "trl_6_plus": tkt >= 6,
        })

    records.sort(key=lambda x: (x["or"], x["nomor_ki"], x["judul_ki"]))
    payload = {
        "meta": {
            "dashboard": "KBLI 2025 – KI BRIN",
            "source_workbook": f"{Path(args.audit_xlsx).name} + {Path(args.ki_master_xlsx).name}",
            "source_sheet": "Semua Data + Data KI All",
            "trl_source": "TKT Terverifikasi",
            "kbli_source_column": "KBLI 1 digit full",
            "total_records": len(records),
            "matched_kbli_records": mapped,
            "unmatched_kbli_records": len(records) - mapped,
            "ambiguous_title_matches": ambiguous,
            "trl_6_plus_total": sum(r["trl_6_plus"] for r in records),
        },
        "records": records,
    }
    Path(args.output).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Tersimpan: {args.output} | {len(records)} TKT | {mapped} KBLI | {len(records)-mapped} belum ditemukan")

if __name__ == "__main__":
    main()
