"""Export crawl records to Excel / CSV, with optional region classification
and optional row-count splitting across multiple files."""
import csv
import os

from .classify import PROVINCE_ORDER, REGION_CN, REGION_ORDER, classify

BILINGUAL_HEADERS = [
    ("Region 区域", "region"),
    ("Province 省份", "province"),
    ("City 城市", "city"),
    ("Actor ID / SRN", "srn"),
    ("Name 厂商名称", "name"),
    ("Person #", "person_no"),
    ("Person Responsible for Regulatory Compliance 合规负责人", "prrc_name"),
    ("Telephone 电话", "prrc_phone"),
    ("Email 邮箱", "prrc_email"),
]

PLAIN_HEADERS = [
    ("Actor ID / SRN", "srn"),
    ("Name", "name"),
    ("Person #", "person_no"),
    ("Person Responsible for Regulatory Compliance", "prrc_name"),
    ("Telephone", "prrc_phone"),
    ("Email", "prrc_email"),
]

NO_PRRC = "(no PRRC listed)"


def _region_key(region, province, srn):
    return (REGION_ORDER.index(region) if region in REGION_ORDER else 99,
            PROVINCE_ORDER.index(province) if province in PROVINCE_ORDER else 99,
            srn or "")


def build_rows(records, actors, with_region=False, with_company=False):
    """Flatten per-actor records into export rows (one row per PRRC person).

    Each row carries internal bare keys ``_region`` / ``_province`` (English
    only) used for sorting and the summary sheet; they are not exported.
    """
    items = []
    for actor in actors:
        rec = records.get(actor["uuid"])
        base = {"srn": actor.get("srn"), "name": actor.get("name"),
                "region": "", "province": "", "city": "",
                "_region": "Unknown", "_province": "Unknown"}
        if with_region:
            c = classify(actor, country=actor.get("country"))
            base.update({
                "region": "{} {}".format(c["regionCn"], c["region"]).strip(),
                "province": "{} {}".format(c["provinceCn"], c["province"]).strip(),
                "city": c.get("city") or "",
                "_region": c["region"],
                "_province": c["province"],
            })
        persons = (rec or {}).get("prrc") or []
        if rec is None:
            rows = [dict(base, person_no="", prrc_name="(not fetched)",
                         prrc_phone="", prrc_email="")]
        elif not persons:
            rows = [dict(base, person_no=0, prrc_name=NO_PRRC,
                         prrc_phone="", prrc_email="")]
        else:
            rows = []
            for i, p in enumerate(persons, start=1):
                rows.append(dict(base, person_no=i, prrc_name=p.get("name") or "",
                                 prrc_phone=p.get("telephone") or "",
                                 prrc_email=p.get("email") or ""))
        if with_company and rec and rec.get("company"):
            comp = rec["company"]
            for r in rows:
                r["company_email"] = comp.get("email") or ""
                r["company_phone"] = comp.get("telephone") or ""
                r["company_website"] = comp.get("website") or ""
                r["company_address"] = comp.get("address") or ""
        for r in rows:
            r["_sort"] = _region_key(r["_region"], r["_province"], actor.get("srn")) \
                if with_region else (0, 0, actor.get("srn") or "")
            items.append(r)

    if with_region:
        items.sort(key=lambda r: r["_sort"])
    for r in items:
        r.pop("_sort", None)
    return items


def _headers(with_region, with_company):
    headers = list(BILINGUAL_HEADERS if with_region else PLAIN_HEADERS)
    if with_company:
        headers += [("Company Email 公司邮箱", "company_email"),
                    ("Company Phone 公司电话", "company_phone"),
                    ("Company Website 公司网站", "company_website"),
                    ("Company Address 公司地址", "company_address")]
    return headers


def export_excel(records, actors, out_path, with_region=False, with_company=False,
                 split_rows=0):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    headers = _headers(with_region, with_company)
    rows = build_rows(records, actors, with_region, with_company)
    chunks = [rows] if not split_rows or split_rows <= 0 else \
        [rows[i:i + split_rows] for i in range(0, len(rows), split_rows)]

    base, ext = os.path.splitext(out_path)
    written = []
    for idx, chunk in enumerate(chunks, start=1):
        path = out_path if len(chunks) == 1 else "{}_part{:02d}{}".format(base, idx, ext)
        wb = Workbook()
        ws = wb.active
        ws.title = "PRRC by Region" if with_region else "PRRC"

        head_fill = PatternFill("solid", fgColor="1F4E78")
        head_font = Font(bold=True, color="FFFFFF", size=11)
        thin = Side(style="thin", color="BFBFBF")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)

        ws.append([h for h, _ in headers])
        for c in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=c)
            cell.fill = head_fill
            cell.font = head_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = border

        for r in chunk:
            ws.append([r.get(key, "") for _, key in headers])

        widths = {
            "region": 16, "province": 16, "city": 14, "srn": 20, "name": 46,
            "person_no": 8, "prrc_name": 30, "prrc_phone": 22, "prrc_email": 32,
            "company_email": 28, "company_phone": 20, "company_website": 26,
            "company_address": 50,
        }
        for i, (_, key) in enumerate(headers, start=1):
            ws.column_dimensions[get_column_letter(i)].width = widths.get(key, 18)
        for row in ws.iter_rows(min_row=2, max_row=ws.max_row, min_col=1, max_col=len(headers)):
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                cell.border = border
        ws.freeze_panes = "A2"
        if ws.max_row > 1:
            ws.auto_filter.ref = "A1:{}{}".format(get_column_letter(len(headers)), ws.max_row)

        if with_region:
            ws2 = wb.create_sheet("Summary 统计")
            ws2.append(["Region 区域", "Actors 厂商数", "PRRC Persons 联系人数"])
            stats = {}
            scope_rows = chunk if len(chunks) > 1 else rows
            for r in scope_rows:
                entry = stats.setdefault(r["_region"], {"actors": set(), "persons": 0})
                if r.get("srn"):
                    entry["actors"].add(r["srn"])
                if isinstance(r["person_no"], int) and r["person_no"] >= 1:
                    entry["persons"] += 1
            total_a = total_p = 0
            for region in REGION_ORDER:
                if region in stats:
                    label = "{} {}".format(REGION_CN.get(region, ""), region).strip()
                    ws2.append([label, len(stats[region]["actors"]), stats[region]["persons"]])
                    total_a += len(stats[region]["actors"])
                    total_p += stats[region]["persons"]
            ws2.append(["Total 合计", total_a, total_p])
            for c in range(1, 4):
                ws2.cell(row=1, column=c).font = Font(bold=True)
                ws2.cell(row=ws2.max_row, column=c).font = Font(bold=True)
            ws2.column_dimensions["A"].width = 24
            ws2.column_dimensions["B"].width = 14
            ws2.column_dimensions["C"].width = 20

        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        wb.save(path)
        written.append(path)
    return written


def export_csv(records, actors, out_path, with_region=False, with_company=False,
               split_rows=0):
    headers = _headers(with_region, with_company)
    rows = build_rows(records, actors, with_region, with_company)
    chunks = [rows] if not split_rows or split_rows <= 0 else \
        [rows[i:i + split_rows] for i in range(0, len(rows), split_rows)]
    base, ext = os.path.splitext(out_path)
    written = []
    for idx, chunk in enumerate(chunks, start=1):
        path = out_path if len(chunks) == 1 else "{}_part{:02d}{}".format(base, idx, ext)
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow([h for h, _ in headers])
            for r in chunk:
                w.writerow([r.get(key, "") for _, key in headers])
        written.append(path)
    return written


def export(records, actors, out_path, fmt="xlsx", **kwargs):
    if fmt == "csv":
        return export_csv(records, actors, out_path, **kwargs)
    return export_excel(records, actors, out_path, **kwargs)
