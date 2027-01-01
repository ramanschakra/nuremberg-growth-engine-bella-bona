"""First version of the Google Sheet. Needs openpyxl: python3 scripts/make_xlsx.py rows.json out.xlsx"""
import json, sys
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
R = json.load(open(sys.argv[1])); wb = Workbook(); ws = wb.active; ws.title = "Companies"; H = list(R[0]); ws.append(H)
for r in R: ws.append([r[h] for h in H])
W = dict(company=32, website=26, street=24, headcount_basis=38, headcount_source=24, canteen=18, canteen_source=20, decision_maker=34, decision_maker_type=20, decision_maker_source=24, second_contact=30, second_contact_source=20, signals=60, signal_links=30, found_in=22, notes=34, status=22)
for i, h in enumerate(H, 1):
    c = ws.cell(1, i); c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F4E46"); ws.column_dimensions[c.column_letter].width = W.get(h, 13)
    for row in range(2, len(R) + 2): ws.cell(row, i).alignment = Alignment(vertical="top", wrap_text=h in ("signals", "notes", "headcount_basis"))
ws.freeze_panes = ws.cell(2, H.index("company") + 2); ws.auto_filter.ref = ws.dimensions
a = wb.create_sheet("How to read this"); a.column_dimensions["A"].width = 26; a.column_dimensions["B"].width = 100
for x in [("Column", "Meaning"), ("status", "lead: at least two different buying signals. waiting: fewer than two so far. has a canteen: listed, but lowest priority."),
    ("group", "A: local size of 50+ confirmed or safely estimated. B: likely 50+, size to confirm. C: possible, a branch of a larger company. D: has a canteen."),
    ("signal_count", "All different signals, including three supporting ones we added: pays for food or drinks, staff events, says it is growing."),
    ("signals_named_in_brief", "Only the kinds of signal the case brief names, plus takeovers, which we count with funding news."),
    ("decision_maker", "Named in a public source. Office, HR and workplace people come before the managing director. Whether they decide on lunch is unknown."),
    ("onsite_headcount", "unknown means no reliable local number was found. The basis column says how a number was reached."),
    ("canteen", "unknown means no source mentions one, not that there is none."),
    ("Made by", "Lead engine prototype for a case study. Nobody on this list has been contacted.")]: a.append(x)
for c in a[1]: c.font = Font(bold=True)
for row in a.iter_rows(min_row=2): row[0].font = Font(bold=True); row[1].alignment = Alignment(wrap_text=True, vertical="top")
wb.save(sys.argv[2])
