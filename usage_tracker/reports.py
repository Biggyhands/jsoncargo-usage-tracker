import csv
from datetime import date, time

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo

from .files import replace_after_write
from .jsoncargo import API_FIELDS, Snapshot

LEGACY_COLUMNS = ("date", "time", *API_FIELDS)
COLUMNS = (*LEGACY_COLUMNS, "usage_percent")
HEADINGS = ("Date", "Time (Bogotá)", "Plan", "Request limit", "Requests used",
            "Requests remaining", "Usage")
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n")


def read_history(path):
    if not path.exists():
        return [], False

    with path.open(encoding="utf-8-sig", newline="") as file:
        first_line = file.readline()
        file.seek(0)
        delimiter = ";" if ";" in first_line else ","
        reader = csv.DictReader(file, delimiter=delimiter)

        if reader.fieldnames not in (list(COLUMNS), list(LEGACY_COLUMNS)):
            raise RuntimeError("The history CSV has unexpected column headers.")

        snapshots = []
        current_format = delimiter == ";" and reader.fieldnames == list(COLUMNS)
        for row in reader:
            try:
                if None in row or None in row.values():
                    raise ValueError
                plan = row["plan"]
                if current_format and plan.startswith("'") and plan[1:].lstrip().startswith(
                    FORMULA_PREFIXES
                ):
                    plan = plan[1:]
                counts = [int(row[field]) for field in API_FIELDS[1:]]
                if not plan.strip() or any(count < 0 for count in counts):
                    raise ValueError
                snapshots.append(Snapshot(date.fromisoformat(row["date"]),
                                          time.fromisoformat(row["time"]), plan, *counts))
            except ValueError:
                raise RuntimeError(f"The history CSV has an invalid row at line {reader.line_num}.") from None

    return snapshots, current_format


def write_csv(path, snapshots):
    with replace_after_write(path) as temporary:
        with temporary.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file, delimiter=";")
            writer.writerow(COLUMNS)
            for snapshot in snapshots:
                plan = snapshot.plan
                if plan.lstrip().startswith(FORMULA_PREFIXES):
                    plan = "'" + plan
                ratio = snapshot.usage_ratio
                percentage = f"{ratio:.2%}".replace(".", ",") if ratio is not None else ""
                writer.writerow((
                    snapshot.date.isoformat(), snapshot.time.isoformat(), plan,
                    snapshot.requests_total, snapshot.requests_made, snapshot.requests_available,
                    percentage,
                ))


def write_workbook(path, snapshots):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Daily usage"
    sheet.freeze_panes = "A2"
    sheet.sheet_view.showGridLines = False
    sheet.append(HEADINGS)
    sheet.row_dimensions[1].height = 24

    for cell in sheet[1]:
        cell.fill = PatternFill("solid", fgColor="17365D")
        cell.font = Font(color="FFFFFF", bold=True)

    for index, snapshot in enumerate(sorted(snapshots, key=lambda item: item.date, reverse=True), 2):
        sheet.append((
            snapshot.date, snapshot.time, snapshot.plan, snapshot.requests_total,
            snapshot.requests_made, snapshot.requests_available, snapshot.usage_ratio,
        ))
        sheet[f"C{index}"].data_type = "s"
        for column, number_format in zip(
            "ABDEFG", ("yyyy-mm-dd", "hh:mm:ss", "#,##0", "#,##0", "#,##0", "0.00%")
        ):
            sheet[f"{column}{index}"].number_format = number_format

    for column, width in zip("ABCDEFG", (15, 19, 20, 17, 18, 24, 14)):
        sheet.column_dimensions[column].width = width

    table = Table(displayName="DailyUsage", ref=f"A1:G{sheet.max_row}")
    table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    sheet.add_table(table)
    sheet.conditional_formatting.add(
        f"A2:G{sheet.max_row}",
        FormulaRule(
            formula=["AND($D2>0,$E2>=$D2)"],
            fill=PatternFill("solid", fgColor="FCE1DC"),
            font=Font(color="9C241C", bold=True),
        ),
    )
    with replace_after_write(path) as temporary:
        workbook.save(temporary)
