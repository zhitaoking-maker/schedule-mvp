from __future__ import annotations

import argparse
import io
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


DAYS = ["周一", "周二", "周三", "周四", "周五"]
SLOTS = list(range(1, 13))

DAY_ALIASES = {
    "周一": ("周一", "星期一", "礼拜一", "Monday", "Mon"),
    "周二": ("周二", "星期二", "礼拜二", "Tuesday", "Tue"),
    "周三": ("周三", "星期三", "礼拜三", "Wednesday", "Wed"),
    "周四": ("周四", "星期四", "礼拜四", "Thursday", "Thu"),
    "周五": ("周五", "星期五", "礼拜五", "Friday", "Fri"),
}


@dataclass
class PersonSchedule:
    name: str
    free_slots: dict[str, set[int]]

    @property
    def busy(self) -> dict[str, list[int]]:
        return {day: [slot for slot in SLOTS if slot not in self.free_slots[day]] for day in DAYS}

    @property
    def free(self) -> dict[str, list[int]]:
        return {day: sorted(self.free_slots[day]) for day in DAYS}


def empty_free_slots() -> dict[str, set[int]]:
    return {day: set() for day in DAYS}


def normalize_cell(cell: object) -> str:
    if cell is None:
        return ""
    return str(cell).replace("\u3000", " ").strip()


def clean_person_name(value: str) -> str:
    name = value.strip()
    name = re.sub(r"\.(pdf|PDF)$", "", name)
    name = re.sub(r"[\(（][^\)）]*[\)）]", "", name)
    name = re.sub(r"(课表|课程表|个人课表|学生课表).*", "", name)
    name = name.strip(" _-—：:，,")
    return name or value.strip()


def extract_person_name_from_text(text: str) -> str | None:
    normalized = re.sub(r"\s+", " ", text).strip()
    if not normalized:
        return None

    name_match = re.search(r"(?:姓名|学生姓名|姓名：|姓名:)\s*[:：]?\s*([\u4e00-\u9fff]{2,4})", normalized)
    if name_match:
        return name_match.group(1)

    title_match = re.search(r"([\u4e00-\u9fff]{2,4})\s*(?:个人)?课表", normalized)
    if title_match:
        return title_match.group(1)

    return None


def extract_person_name_from_table(table: list[list[object]]) -> str | None:
    for row in table[:3]:
        row_text = " ".join(normalize_cell(cell) for cell in row if normalize_cell(cell))
        name = extract_person_name_from_text(row_text)
        if name:
            return name
    return None


def is_free_cell(cell: object) -> bool:
    # In this schedule PDF, pdfplumber returns "" for a real blank cell and
    # None for a merged course cell continuing from a previous row.
    return cell is not None and normalize_cell(cell) == ""


def parse_slot_number(cell: object) -> int | None:
    text = normalize_cell(cell)
    if not text:
        return None

    digits = "".join(char for char in text if char.isdigit())
    if not digits:
        return None

    slot = int(digits)
    return slot if slot in SLOTS else None


def cell_matches_day(cell: object, day: str) -> bool:
    text = normalize_cell(cell)
    return any(alias.lower() in text.lower() for alias in DAY_ALIASES[day])


def find_table_header(table: list[list[object]]) -> tuple[int, int, dict[str, int]] | None:
    for row_index, row in enumerate(table[:8]):
        day_columns: dict[str, int] = {}
        slot_column = -1

        for column_index, cell in enumerate(row):
            text = normalize_cell(cell)
            if "节次" in text or text.lower() in {"period", "slot"}:
                slot_column = column_index

            for day in DAYS:
                if day not in day_columns and cell_matches_day(cell, day):
                    day_columns[day] = column_index

        if len(day_columns) == len(DAYS):
            if slot_column < 0:
                slot_column = max(0, min(day_columns.values()) - 1)
            return row_index, slot_column, day_columns

    return None


def extract_free_slots_from_table(table: list[list[object]], free_slots: dict[str, set[int]]) -> int:
    header = find_table_header(table)
    if not header:
        return 0

    header_row_index, slot_column, day_columns = header
    parsed_cells = 0

    for row in table[header_row_index + 1 :]:
        if slot_column >= len(row):
            continue

        slot = parse_slot_number(row[slot_column])
        if slot is None:
            continue

        for day, column_index in day_columns.items():
            cell = row[column_index] if column_index < len(row) else None
            if is_free_cell(cell):
                free_slots[day].add(slot)
            parsed_cells += 1

    return parsed_cells


def extract_schedule_from_pdf(pdf_bytes: bytes, fallback_name: str) -> PersonSchedule:
    import pdfplumber

    free_slots = empty_free_slots()
    person_name = clean_person_name(fallback_name)
    parsed_cells = 0

    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            for table in page.extract_tables():
                table_name = extract_person_name_from_table(table)
                if table_name:
                    person_name = table_name
                parsed_cells += extract_free_slots_from_table(table, free_slots)

    if parsed_cells == 0:
        raise ValueError("没有在 PDF 中识别到包含节次和周一至周五的课表网格")

    return PersonSchedule(name=person_name, free_slots=free_slots)


def extract_free_slots_from_pdf(pdf_bytes: bytes) -> dict[str, set[int]]:
    return extract_schedule_from_pdf(pdf_bytes, "unknown").free_slots


def parse_pdf_schedule(pdf_bytes: bytes, person_name: str) -> PersonSchedule:
    return extract_schedule_from_pdf(pdf_bytes, person_name)


def aggregate_schedules(schedules: Iterable[PersonSchedule]) -> dict:
    people = list(schedules)
    free_matrix = [[[] for _day in DAYS] for _slot in SLOTS]

    for person in people:
        for slot_index, slot in enumerate(SLOTS):
            for day_index, day in enumerate(DAYS):
                if slot in person.free_slots[day]:
                    free_matrix[slot_index][day_index].append(person.name)

    matrix = []
    for slot_index, slot in enumerate(SLOTS):
        row = {"slot": slot, "days": {}}
        for day_index, day in enumerate(DAYS):
            free_people = free_matrix[slot_index][day_index]
            busy_people = [person.name for person in people if person.name not in free_people]
            row["days"][day] = {
                "free_count": len(free_people),
                "free_people": free_people,
                "busy_people": busy_people,
            }
        matrix.append(row)

    return {
        "days": DAYS,
        "slots": SLOTS,
        "people_count": len(people),
        "free_matrix": free_matrix,
        "people": [
            {
                "name": person.name,
                "free": person.free,
                "busy": person.busy,
            }
            for person in people
        ],
        "matrix": matrix,
    }


def aggregate_to_excel_bytes(result: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    fills = {
        "none": PatternFill("solid", fgColor="EEF1F5"),
        "low": PatternFill("solid", fgColor="DFF4E8"),
        "mid": PatternFill("solid", fgColor="A9DFBF"),
        "high": PatternFill("solid", fgColor="35A66F"),
        "full": PatternFill("solid", fgColor="087443"),
        "header": PatternFill("solid", fgColor="E9EFF5"),
    }
    white_font = Font(color="FFFFFF", bold=True)
    dark_font = Font(color="101828", bold=True)
    muted_font = Font(color="475467")

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "空闲时间汇总"
    sheet.append(["节次", *result["days"]])

    for cell in sheet[1]:
        cell.fill = fills["header"]
        cell.font = dark_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for item in result["matrix"]:
        row = [f"第 {item['slot']} 节"]
        for day in result["days"]:
            cell = item["days"][day]
            names = "、".join(cell["free_people"])
            row.append(f"{cell['free_count']}/{result['people_count']} 人空闲" + (f"\n{names}" if names else "\n无"))
        sheet.append(row)

    total = result["people_count"]
    for row_index in range(2, sheet.max_row + 1):
        sheet.cell(row=row_index, column=1).font = dark_font
        sheet.cell(row=row_index, column=1).alignment = Alignment(horizontal="center", vertical="center")
        for column_index in range(2, sheet.max_column + 1):
            cell = sheet.cell(row=row_index, column=column_index)
            free_count = len(result["matrix"][row_index - 2]["days"][result["days"][column_index - 2]]["free_people"])
            ratio = free_count / total if total else 0
            if free_count == 0:
                fill_key = "none"
            elif ratio >= 0.999:
                fill_key = "full"
            elif ratio >= 0.67:
                fill_key = "high"
            elif ratio >= 0.34:
                fill_key = "mid"
            else:
                fill_key = "low"
            cell.fill = fills[fill_key]
            cell.font = white_font if fill_key in {"high", "full"} else muted_font
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    sheet.freeze_panes = "B2"
    sheet.column_dimensions["A"].width = 12
    for column_index in range(2, sheet.max_column + 1):
        sheet.column_dimensions[get_column_letter(column_index)].width = 28
    for row_index in range(2, sheet.max_row + 1):
        sheet.row_dimensions[row_index].height = 48

    output = io.BytesIO()
    workbook.save(output)
    output.seek(0)
    return output.getvalue()


def main() -> None:
    parser = argparse.ArgumentParser(description="Parse schedule PDF and print free slots.")
    parser.add_argument("pdf_file", type=Path)
    parser.add_argument("--name")
    args = parser.parse_args()

    name = args.name or args.pdf_file.stem
    schedule = parse_pdf_schedule(args.pdf_file.read_bytes(), name)
    result = aggregate_schedules([schedule])
    print(result["people"][0])


if __name__ == "__main__":
    main()
