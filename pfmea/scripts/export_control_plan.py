#!/usr/bin/env python3
import argparse
import json
import re
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile
from xml.etree import ElementTree as ET


NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_MAIN = f"{{{NS}}}"
DATA_START_ROW = 11
FOOTER_MARKERS = ("Yearly validation",)
SHEET_END_COL = "O"
COLUMN_LETTERS = list("ABCDEFGHIJKLMNO")


def col_to_index(ref: str) -> int:
    letters = "".join(ch for ch in str(ref or "") if ch.isalpha()) or "A"
    n = 0
    for ch in letters.upper():
        n = n * 26 + ord(ch) - 64
    return n - 1


def normalize(text: str) -> str:
    return re.sub(r"[，。；：、,.。;:()（）\[\]【】/\\_\-\s]+", "", str(text or "").lower())


def op_base(text: str) -> str:
    match = re.search(r"OP\s*\d+", str(text or ""), re.I)
    return re.sub(r"\s+", "", match.group(0)).upper() if match else ""


def display_op_code(op: dict) -> str:
    return str(op.get("code") or op.get("id") or "").strip()


def read_shared_strings(zip_file: ZipFile) -> list[str]:
    try:
        root = ET.fromstring(zip_file.read("xl/sharedStrings.xml"))
    except KeyError:
        return []
    return [
        "".join(t.text or "" for t in si.iter(f"{NS_MAIN}t"))
        for si in root.findall(f"{NS_MAIN}si")
    ]


def parse_workbook(zip_file: ZipFile) -> list[dict]:
    wb_root = ET.fromstring(zip_file.read("xl/workbook.xml"))
    rel_root = ET.fromstring(zip_file.read("xl/_rels/workbook.xml.rels"))
    rel_map = {
        rel.attrib["Id"]: "xl/" + rel.attrib["Target"].lstrip("/").removeprefix("xl/")
        for rel in rel_root
    }
    sheets = []
    for sheet in wb_root.findall(f"{NS_MAIN}sheets/{NS_MAIN}sheet"):
        rid = sheet.attrib.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
        path = rel_map.get(rid)
        if not path:
            continue
        sheets.append({"name": sheet.attrib.get("name", ""), "path": path})
    return sheets


def extract_row_values(row: ET.Element, shared_strings: list[str]) -> list[str]:
    values = []
    for cell in row.findall(f"{NS_MAIN}c"):
        idx = col_to_index(cell.attrib.get("r", "A1"))
        while len(values) <= idx:
            values.append("")
        cell_type = cell.attrib.get("t")
        if cell_type == "inlineStr":
            value = "".join(t.text or "" for t in cell.iter(f"{NS_MAIN}t"))
        else:
            value = cell.findtext(f"{NS_MAIN}v") or ""
            if cell_type == "s" and value.isdigit():
                value = shared_strings[int(value)]
        values[idx] = value
    return values


def row_number(row: ET.Element) -> int:
    return int(row.attrib.get("r", "0"))


def cell_column(ref: str) -> str:
    return re.sub(r"\d+", "", ref or "")


def shift_ref(ref: str, offset: int) -> str:
    match = re.match(r"^([A-Z]+)(\d+)$", ref)
    if not match:
        return ref
    return f"{match.group(1)}{int(match.group(2)) + offset}"


def shift_range(ref: str, offset: int) -> str:
    if ":" not in ref:
        return shift_ref(ref, offset)
    left, right = ref.split(":", 1)
    return f"{shift_ref(left, offset)}:{shift_ref(right, offset)}"


def copy_attrs(node: ET.Element, names: list[str]) -> dict:
    result = {}
    for name in names:
        value = node.attrib.get(name)
        if value is not None:
            result[name] = value
    return result


def collect_styles_by_column(row: ET.Element) -> dict:
    styles = {}
    for cell in row.findall(f"{NS_MAIN}c"):
        styles[cell_column(cell.attrib.get("r", ""))] = copy_attrs(cell, ["s"])
    return styles


def make_inline_string_cell(ref: str, value: str, style: dict) -> ET.Element:
    cell = ET.Element(f"{NS_MAIN}c")
    cell.set("r", ref)
    if style.get("s"):
        cell.set("s", style["s"])
    if value:
        cell.set("t", "inlineStr")
        inline = ET.SubElement(cell, f"{NS_MAIN}is")
        text = ET.SubElement(inline, f"{NS_MAIN}t")
        if value[:1].isspace() or value[-1:].isspace() or "\n" in value:
            text.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        text.text = value
    return cell


def set_cell_inline_value(row: ET.Element, col: str, value: str, styles: dict) -> None:
    ref = f"{col}{row_number(row)}"
    target = None
    for cell in row.findall(f"{NS_MAIN}c"):
        if cell_column(cell.attrib.get("r", "")) == col:
            target = cell
            break
    new_cell = make_inline_string_cell(ref, value, styles.get(col, {}))
    if target is None:
        row.append(new_cell)
    else:
        children = list(row)
        idx = children.index(target)
        row.remove(target)
        row.insert(idx, new_cell)


def clone_row_with_offset(row: ET.Element, offset: int) -> ET.Element:
    cloned = deepcopy(row)
    cloned.set("r", str(row_number(row) + offset))
    for cell in cloned.findall(f"{NS_MAIN}c"):
        ref = cell.attrib.get("r")
        if ref:
            cell.set("r", shift_ref(ref, offset))
    return cloned


def row_text(values: list[str], idx: int) -> str:
    return str(values[idx] if idx < len(values) else "").strip()


def is_footer_row(values: list[str]) -> bool:
    first = row_text(values, 0)
    return any(first.startswith(marker) for marker in FOOTER_MARKERS)


def first_nonempty(values: list[str], indexes: list[int]) -> str:
    for idx in indexes:
        value = row_text(values, idx)
        if value:
            return value
    return ""


def looks_like_product_characteristic(text: str) -> bool:
    value = str(text or "")
    keywords = [
        "尺寸", "外观", "轮廓", "粗糙", "螺纹", "材质", "性能", "扭矩", "包装",
        "dimension", "appearance", "roughness", "thread", "material", "function",
        "torque", "barcode", "marking", "leakage", "weld", "位置", "重量", "height",
        "diameter", "scan", "label", "标识", "序列号", "二维码"
    ]
    return any(k.lower() in value.lower() for k in keywords)


def synthesize_records(op: dict, fmea_rows: list[dict]) -> list[dict]:
    records = []
    if not fmea_rows:
        return records
    for row in fmea_rows:
        requirement = str(row.get("requirement") or "").strip()
        process_char = requirement
        product_char = ""
        if looks_like_product_characteristic(requirement):
            product_char = requirement
            process_char = ""
        elif not process_char:
            process_char = str(row.get("cause") or "").strip()
        control_method = str(row.get("detectionControl") or row.get("prevention") or "").strip()
        eval_tech = str(row.get("detectionControl") or row.get("detection") or "").strip()
        spec = str(row.get("prevention") or requirement or row.get("failureMode") or "").strip()
        reaction = str(row.get("recommendedAction") or "通知质量工程师").strip()
        owner = str(row.get("responsibility") or "").strip()
        records.append(
            {
                "A": "",
                "B": "",
                "C": "",
                "D": "",
                "E": product_char,
                "F": process_char,
                "G": str(row.get("classify") or "").strip(),
                "H": spec,
                "I": eval_tech,
                "J": "1",
                "K": "per lot",
                "L": "",
                "M": control_method,
                "N": reaction,
                "O": owner,
            }
        )
    if records:
        records[0]["A"] = display_op_code(op)
        records[0]["B"] = str(op.get("description") or "").strip()
    return records


def build_row_from_record(row_number_value: int, template_row_attrs: dict, style_map: dict, record: dict) -> ET.Element:
    row = ET.Element(f"{NS_MAIN}row")
    row.set("r", str(row_number_value))
    for key, value in template_row_attrs.items():
        if key != "r":
            row.set(key, value)
    for col in COLUMN_LETTERS:
        value = str(record.get(col, "") or "")
        if not value and col not in style_map:
            continue
        row.append(make_inline_string_cell(f"{col}{row_number_value}", value, style_map.get(col, {})))
    return row


def update_op_block(block: dict, flow_op: dict) -> None:
    first = block["rows"][0]
    set_cell_inline_value(first, "A", display_op_code(flow_op), block["style_map_first"])
    set_cell_inline_value(first, "B", str(flow_op.get("description") or "").strip(), block["style_map_first"])


def build_sheet_blocks(doc: ET.Element, shared_strings: list[str]) -> dict:
    sheet_data = doc.find(f"{NS_MAIN}sheetData")
    rows = sorted(sheet_data.findall(f"{NS_MAIN}row"), key=row_number)
    row_values = {row_number(row): extract_row_values(row, shared_strings) for row in rows}
    footer_start = None
    for n in sorted(row_values):
        if n >= DATA_START_ROW and is_footer_row(row_values[n]):
            footer_start = n
            break
    if footer_start is None:
        footer_start = max(row_values) + 1

    header_rows = [deepcopy(row) for row in rows if row_number(row) < DATA_START_ROW]
    footer_rows = [row for row in rows if row_number(row) >= footer_start]
    data_rows = [row for row in rows if DATA_START_ROW <= row_number(row) < footer_start]

    blocks = []
    current = None
    for row in data_rows:
        values = row_values[row_number(row)]
        starts_new = bool(first_nonempty(values, [0, 1]))
        if current is None or starts_new:
            current = {"start": row_number(row), "rows": [], "values": []}
            blocks.append(current)
        current["rows"].append(deepcopy(row))
        current["values"].append(values)

    for block in blocks:
        start_values = block["values"][0]
        start_a = row_text(start_values, 0)
        block["end"] = row_number(block["rows"][-1])
        block["kind"] = "op" if op_base(start_a) else "free"
        block["opKey"] = op_base(start_a)
        block["startA"] = start_a
        block["style_map_first"] = collect_styles_by_column(block["rows"][0])
        block["style_map_cont"] = collect_styles_by_column(block["rows"][1] if len(block["rows"]) > 1 else block["rows"][0])
        block["row_attrs_first"] = copy_attrs(block["rows"][0], ["ht", "customHeight", "s", "customFormat", "spans", "hidden"])
        block["row_attrs_cont"] = copy_attrs(block["rows"][1] if len(block["rows"]) > 1 else block["rows"][0], ["ht", "customHeight", "s", "customFormat", "spans", "hidden"])

    merge_cells = doc.find(f"{NS_MAIN}mergeCells")
    merge_refs = [merge.attrib.get("ref", "") for merge in list(merge_cells or [])]
    header_merges = []
    footer_merges = []
    block_merges = defaultdict(list)
    for ref in merge_refs:
        parts = ref.split(":")
        rows_in_ref = [int(re.sub(r"^[A-Z]+", "", part)) for part in parts]
        start_row = min(rows_in_ref)
        end_row = max(rows_in_ref)
        if end_row < DATA_START_ROW:
            header_merges.append(ref)
        elif start_row >= footer_start:
            footer_merges.append(ref)
        else:
            for idx, block in enumerate(blocks):
                if start_row >= block["start"] and end_row <= block["end"]:
                    block_merges[idx].append(ref)
                    break
    for idx, block in enumerate(blocks):
        block["mergeRefs"] = block_merges[idx]

    op_blocks = {}
    pre_blocks = defaultdict(list)
    post_blocks = defaultdict(list)
    op_order_in_template = []
    for idx, block in enumerate(blocks):
        if block["kind"] == "op":
            op_blocks[block["opKey"]] = block
            op_order_in_template.append(block["opKey"])
            continue
        prev_op = None
        next_op = None
        for left in range(idx - 1, -1, -1):
            if blocks[left]["kind"] == "op":
                prev_op = blocks[left]["opKey"]
                break
        for right in range(idx + 1, len(blocks)):
            if blocks[right]["kind"] == "op":
                next_op = blocks[right]["opKey"]
                break
        if next_op:
            pre_blocks[next_op].append(block)
        elif prev_op:
            post_blocks[prev_op].append(block)

    return {
        "headerRows": header_rows,
        "footerRows": footer_rows,
        "headerMerges": header_merges,
        "footerMerges": footer_merges,
        "footerStart": footer_start,
        "opBlocks": op_blocks,
        "preBlocks": pre_blocks,
        "postBlocks": post_blocks,
        "allRows": rows,
    }


def clone_block_rows(block: dict, target_start: int) -> tuple[list[ET.Element], list[str]]:
    offset = target_start - block["start"]
    rows = [clone_row_with_offset(row, offset) for row in block["rows"]]
    merges = [shift_range(ref, offset) for ref in block.get("mergeRefs", [])]
    return rows, merges


def rebuild_control_sheet(doc: ET.Element, shared_strings: list[str], state: dict) -> None:
    structure = build_sheet_blocks(doc, shared_strings)
    sheet_data = doc.find(f"{NS_MAIN}sheetData")
    if sheet_data is None:
        raise RuntimeError("控制计划工作表缺少 sheetData")

    flow_by_base = {}
    ordered_bases = []
    for op in state["flowOps"]:
        base = op_base(op.get("id") or op.get("code"))
        if not base or base in flow_by_base:
            continue
        flow_by_base[base] = op
        ordered_bases.append(base)

    for row in state["fmeaRows"]:
        base = op_base(row.get("opId"))
        if base and base not in ordered_bases:
            ordered_bases.append(base)

    fmea_by_base = defaultdict(list)
    for row in state["fmeaRows"]:
        base = op_base(row.get("opId"))
        if base:
            fmea_by_base[base].append(row)

    rebuilt_rows = []
    rebuilt_merges = []
    rebuilt_rows.extend(structure["headerRows"])
    rebuilt_merges.extend(structure["headerMerges"])

    cursor = DATA_START_ROW
    sample_block = next(iter(structure["opBlocks"].values()), None)
    for base in ordered_bases:
        if base in structure["preBlocks"]:
            for block in structure["preBlocks"][base]:
                rows, merges = clone_block_rows(block, cursor)
                rebuilt_rows.extend(rows)
                rebuilt_merges.extend(merges)
                cursor += len(rows)

        if base in structure["opBlocks"]:
            block = deepcopy(structure["opBlocks"][base])
            if base in flow_by_base:
                update_op_block(block, flow_by_base[base])
            rows, merges = clone_block_rows(block, cursor)
            rebuilt_rows.extend(rows)
            rebuilt_merges.extend(merges)
            cursor += len(rows)
        else:
            if sample_block is None:
                continue
            flow_op = flow_by_base.get(base, {"id": base, "code": base, "description": ""})
            records = synthesize_records(flow_op, fmea_by_base.get(base, []))
            for idx, record in enumerate(records):
                row_attrs = sample_block["row_attrs_first"] if idx == 0 else sample_block["row_attrs_cont"]
                style_map = sample_block["style_map_first"] if idx == 0 else sample_block["style_map_cont"]
                rebuilt_rows.append(build_row_from_record(cursor, row_attrs, style_map, record))
                cursor += 1

        if base in structure["postBlocks"]:
            for block in structure["postBlocks"][base]:
                rows, merges = clone_block_rows(block, cursor)
                rebuilt_rows.extend(rows)
                rebuilt_merges.extend(merges)
                cursor += len(rows)

    footer_offset = cursor - structure["footerStart"]
    for row in structure["footerRows"]:
        rebuilt_rows.append(clone_row_with_offset(row, footer_offset))
    rebuilt_merges.extend(shift_range(ref, footer_offset) for ref in structure["footerMerges"])

    while sheet_data:
        sheet_data.remove(sheet_data[0])
    for row in rebuilt_rows:
        sheet_data.append(row)

    merge_cells = doc.find(f"{NS_MAIN}mergeCells")
    if merge_cells is not None:
        merge_cells.clear()
        for ref in rebuilt_merges:
            node = ET.SubElement(merge_cells, f"{NS_MAIN}mergeCell")
            node.set("ref", ref)
        merge_cells.set("count", str(len(rebuilt_merges)))

    dimension = doc.find(f"{NS_MAIN}dimension")
    if dimension is not None:
        last_row = row_number(rebuilt_rows[-1]) if rebuilt_rows else DATA_START_ROW
        dimension.set("ref", f"A1:{SHEET_END_COL}{last_row}")


def load_state(chat_json: Path) -> dict:
    payload = json.loads(chat_json.read_text(encoding="utf-8"))
    if "workingState" in payload:
        return payload["workingState"]
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Export control plan workbook from PFMEA chat state.")
    parser.add_argument("--chat", default="pfmea/chats/latest.json", help="Chat JSON or plain workingState JSON")
    parser.add_argument("--template", default="/Users/huoyuan/Downloads/C7.1 TTA 控制计划1.2签字版.xlsx", help="Control plan template workbook")
    parser.add_argument("--output", default="pfmea/exports/C7.1 TTA 控制计划导出.xlsx", help="Exported control plan workbook path")
    args = parser.parse_args()

    root = Path.cwd()
    chat_path = (root / args.chat).resolve()
    template_path = Path(args.template).resolve()
    output_path = (root / args.output).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    state = load_state(chat_path)
    with ZipFile(template_path, "r") as zin:
        shared_strings = read_shared_strings(zin)
        workbook_meta = parse_workbook(zin)
        files = {name: zin.read(name) for name in zin.namelist()}

    control_sheets = []
    for sheet in workbook_meta:
        doc = ET.fromstring(files[sheet["path"]])
        first_cell = ""
        first_row = doc.find(f"{NS_MAIN}sheetData/{NS_MAIN}row")
        if first_row is not None:
            first_values = extract_row_values(first_row, shared_strings)
            first_cell = row_text(first_values, 0)
        if "控制计划" in sheet["name"] or first_cell.startswith("Control Plan"):
            control_sheets.append(sheet)

    for sheet in control_sheets:
        doc = ET.fromstring(files[sheet["path"]])
        rebuild_control_sheet(doc, shared_strings, state)
        files[sheet["path"]] = ET.tostring(doc, encoding="utf-8", xml_declaration=False)

    with ZipFile(output_path, "w", compression=ZIP_DEFLATED) as zout:
        for name, content in files.items():
            zout.writestr(name, content)

    print(output_path)


if __name__ == "__main__":
    main()
