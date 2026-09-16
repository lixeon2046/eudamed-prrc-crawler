import io
import sys
from collections import Counter

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
from openpyxl import load_workbook

path = sys.argv[1] if len(sys.argv) > 1 else "EUDAMED_PRRC_CN_by_Region.xlsx"
wb = load_workbook(path, read_only=True)
ws = wb[wb.sheetnames[0]]
print("sheets:", wb.sheetnames)
print("rows:", ws.max_row, "cols:", ws.max_column)

regions = Counter()
provinces = Counter()
srns = set()
unknown = []
for row in ws.iter_rows(min_row=2, values_only=True):
    if row[3] is None:
        continue
    regions[row[0]] += 1
    provinces[row[1]] += 1
    srns.add(row[3])
    if "Unknown" in str(row[0]):
        unknown.append((row[3], row[4], row[2]))

print("unique actors:", len(srns))
print("\n== rows per region ==")
for k, v in regions.most_common():
    print(" ", k, v)
print("\n== unknown rows ==", len(unknown))
for u in unknown[:10]:
    print("  ", u)
print("\n== summary sheet ==")
ws2 = wb["Summary 统计"]
for row in ws2.iter_rows(values_only=True):
    print("  ", row)
