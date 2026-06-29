#!/usr/bin/env python3
import argparse
import json
import re
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from zipfile import ZipFile
from xml.etree import ElementTree as ET


NS_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"

FMEA_COLUMNS = [
    ("processFunction", "过程功能 / Process Function"),
    ("requirement", "要求 / Requirements"),
    ("failureMode", "潜在失效模式 / Potential Failure Mode"),
    ("effect", "失效后果 / Potential Consequences"),
    ("severity", "S"),
    ("classify", "分类"),
    ("cause", "潜在要因 / Potential Cause"),
    ("occurrence", "O"),
    ("prevention", "现有过程控制预防"),
    ("detectionControl", "现有过程控制探测"),
    ("detection", "D"),
    ("rpn", "RPN"),
    ("recommendedAction", "建议措施"),
    ("responsibility", "责任及目标完成日期"),
    ("actionTaken", "采取措施和生效日期"),
    ("resultS", "措施结果S"),
    ("resultO", "措施结果O"),
    ("resultD", "措施结果D"),
    ("resultRpn", "措施结果RPN"),
    ("sourceIssue", "来源问题"),
]


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def normalize(text: str) -> str:
    return re.sub(r"[，。；：、,.。;:()（）\[\]【】/\\_\-\s]+", "", str(text or "").lower())


def extract_op_code(text: str) -> str:
    match = re.search(r"OP\s*\d+(?:\s*\(\s*ST\s*\d+\s*\))?", str(text or ""), re.I)
    return re.sub(r"\s+", "", match.group(0)).upper() if match else ""


def op_base(code: str) -> str:
    match = re.search(r"OP\d+", str(code or "").upper())
    return match.group(0) if match else ""


def same_op_code(left: str, right: str) -> bool:
    a = op_base(left)
    b = op_base(right)
    return bool(a and b and a == b)


def calc_rpn(s: str, o: str, d: str) -> str:
    try:
        a = int(str(s).strip())
        b = int(str(o).strip())
        c = int(str(d).strip())
    except Exception:
        return ""
    return str(a * b * c) if a and b and c else ""


def col_to_index(ref: str) -> int:
    letters = "".join(ch for ch in str(ref or "") if ch.isalpha()) or "A"
    num = 0
    for ch in letters.upper():
        num = num * 26 + ord(ch) - 64
    return num - 1


def parse_shared_strings(zip_file: ZipFile) -> list[str]:
    try:
        root = ET.fromstring(zip_file.read("xl/sharedStrings.xml"))
    except KeyError:
        return []
    values = []
    for si in root.findall(f"{NS_MAIN}si"):
        values.append("".join(t.text or "" for t in si.iter(f"{NS_MAIN}t")))
    return values


def parse_sheet_rows(zip_file: ZipFile, sheet_path: str, shared_strings: list[str]) -> list[list[str]]:
    root = ET.fromstring(zip_file.read(sheet_path))
    sheet_data = root.find(f"{NS_MAIN}sheetData")
    rows = []
    if sheet_data is None:
        return rows
    for row_node in sheet_data.findall(f"{NS_MAIN}row"):
        row = []
        for cell in row_node.findall(f"{NS_MAIN}c"):
            idx = col_to_index(cell.attrib.get("r", "A1"))
            while len(row) <= idx:
                row.append("")
            cell_type = cell.attrib.get("t")
            if cell_type == "inlineStr":
                value = "".join(t.text or "" for t in cell.iter(f"{NS_MAIN}t"))
            else:
                value = cell.findtext(f"{NS_MAIN}v") or ""
                if cell_type == "s" and value.isdigit():
                    value = shared_strings[int(value)]
            row[idx] = value
        rows.append(row)
    return rows


def load_workbook(path: Path) -> dict:
    with ZipFile(path) as zip_file:
        wb_root = ET.fromstring(zip_file.read("xl/workbook.xml"))
        rel_root = ET.fromstring(zip_file.read("xl/_rels/workbook.xml.rels"))
        rel_map = {
            rel.attrib["Id"]: "xl/" + rel.attrib["Target"].lstrip("/").removeprefix("xl/")
            for rel in rel_root
        }
        shared_strings = parse_shared_strings(zip_file)
        sheets = []
        for sheet in wb_root.findall(f"{NS_MAIN}sheets/{NS_MAIN}sheet"):
            rid = sheet.attrib.get(f"{NS_REL}id")
            sheet_path = rel_map.get(rid)
            if not sheet_path:
                continue
            sheets.append(
                {
                    "name": sheet.attrib.get("name", ""),
                    "path": sheet_path,
                    "rows": parse_sheet_rows(zip_file, sheet_path, shared_strings),
                }
            )
        return {"sheets": sheets}


def find_sheet(workbook: dict, preferred_name: str) -> dict:
    for sheet in workbook["sheets"]:
        if sheet["name"] == preferred_name:
            return sheet
    for sheet in workbook["sheets"]:
        if normalize(preferred_name) in normalize(sheet["name"]):
            return sheet
    return workbook["sheets"][0]


def find_sheet_by_name(workbook: dict, preferred_name: str) -> Optional[dict]:
    for sheet in workbook["sheets"]:
        if sheet["name"] == preferred_name:
            return sheet
    for sheet in workbook["sheets"]:
        if normalize(preferred_name) in normalize(sheet["name"]):
            return sheet
    return None


def increment_version(version: str) -> str:
    text = str(version or "").strip()
    slash = re.match(r"^([A-Za-z]+/)(\d+)$", text)
    if slash:
        return f"{slash.group(1)}{int(slash.group(2)) + 1}"
    dotted = re.match(r"^(\d+)(?:\.(\d+))?$", text)
    if dotted:
        if dotted.group(2) is not None:
            return f"{dotted.group(1)}.{int(dotted.group(2)) + 1}"
        return f"{dotted.group(1)}.1"
    return text or "1.0"


def is_footer_fmea_row(row: dict) -> bool:
    text = normalize(" ".join(filter(None, [
        row.get("processFunction", ""),
        row.get("requirement", ""),
        row.get("failureMode", ""),
        row.get("effect", ""),
    ])))
    return bool(re.search(
        r"模板保存部门|评审工艺|评审质量|评审生产|批准工艺|批准质量|工艺评审|质量评审|生产评审|工艺批准|质量批准",
        text,
    ))


def derive_export_meta(workbook: dict) -> dict:
    change_sheet = find_sheet_by_name(workbook, "更改记录")
    directory_sheet = find_sheet_by_name(workbook, "一览表目录")
    meta = {
        "version": "",
        "date": today(),
        "description": "更新PFMEA问题总结及失效分析 / Update PFMEA issue summary and failure analysis",
        "reason": "根据问题总结更新PFMEA / Update PFMEA based on issue summary",
        "changeDocNo": "",
        "directoryDocNo": "",
        "directoryName": "CAT C7.1TTA",
        "directoryRemark": "A/1",
        "changeRecordNextRow": 0,
        "directoryNextRow": 0,
        "directorySeq": "",
    }

    if change_sheet:
        latest_row_number = 2
        latest_row = []
        for i in range(2, len(change_sheet["rows"])):
            row = change_sheet["rows"][i] or []
            if any(str(row[idx] if idx < len(row) else "").strip() for idx in [1, 2, 3, 4, 5]):
                latest_row_number = i + 1
                latest_row = row
        meta["changeDocNo"] = str(latest_row[1] if len(latest_row) > 1 else "").strip()
        meta["version"] = increment_version(latest_row[2] if len(latest_row) > 2 else "")
        meta["changeRecordNextRow"] = latest_row_number + 1

    if directory_sheet:
        latest_data_row = []
        latest_row_number = 5
        first_empty_row = 0
        for i in range(5, len(directory_sheet["rows"])):
            row = directory_sheet["rows"][i] or []
            has_data = any(str(row[idx] if idx < len(row) else "").strip() for idx in [1, 2, 3, 8])
            if has_data and str((row[1] if len(row) > 1 else "") or (row[2] if len(row) > 2 else "") or (row[3] if len(row) > 3 else "")).strip():
                latest_data_row = row
                latest_row_number = i + 1
            if not first_empty_row:
                probe = "".join(str(row[idx] if idx < len(row) else "").strip() for idx in [1, 2, 3, 8])
                if not probe:
                    first_empty_row = i + 1
        meta["directoryNextRow"] = first_empty_row or latest_row_number + 1
        seq_cell = ""
        if meta["directoryNextRow"] - 1 < len(directory_sheet["rows"]):
            seq_row = directory_sheet["rows"][meta["directoryNextRow"] - 1]
            if seq_row:
                seq_cell = str(seq_row[0] if len(seq_row) > 0 else "").strip()
        fallback_seq = str(int(str(latest_data_row[0]).strip() or "0") + 1) if latest_data_row else ""
        meta["directorySeq"] = seq_cell or fallback_seq
        meta["directoryName"] = str(latest_data_row[1] if len(latest_data_row) > 1 else meta["directoryName"]).strip() or meta["directoryName"]
        meta["directoryDocNo"] = str(latest_data_row[2] if len(latest_data_row) > 2 else "").strip()
        meta["directoryRemark"] = str(latest_data_row[8] if len(latest_data_row) > 8 else meta["directoryRemark"]).strip() or meta["directoryRemark"]

    return meta


def import_flow(workbook: dict) -> list[dict]:
    sheet = find_sheet(workbook, "CAT 7.1TTA过程流程图")
    ops = []
    for row in sheet["rows"][8:]:
        code = str(row[0] if len(row) > 0 else "").strip()
        if not re.match(r"^OP\s*\d+", code, re.I):
            continue
        desc = str((row[5] if len(row) > 5 else "") or (row[6] if len(row) > 6 else "")).strip()
        ops.append(
            {
                "id": re.sub(r"\s+", "", code).upper(),
                "code": code,
                "type": "制造" if (len(row) > 1 and row[1]) else "移动" if (len(row) > 2 and row[2]) else "库存" if (len(row) > 3 and row[3]) else "检验" if (len(row) > 4 and row[4]) else "",
                "description": desc,
                "actionPlan": str((row[7] if len(row) > 7 else "") or (row[8] if len(row) > 8 else "")).strip(),
                "productCharacteristic": str((row[10] if len(row) > 10 else "") or (row[11] if len(row) > 11 else "")).strip(),
                "processCharacteristic": str(row[13] if len(row) > 13 else "").strip(),
            }
        )
    return ops


def import_fmea(workbook: dict) -> tuple[list[dict], dict]:
    sheet = find_sheet(workbook, "CAT 7.1TTA")
    rows = []
    current_process = ""
    current_op = ""
    for source in sheet["rows"][9:]:
        has_core = any(str(source[i] if i < len(source) else "").strip() for i in [1, 2, 3, 4, 7, 9, 10, 12])
        if not has_core:
            continue
        process = str(source[1] if len(source) > 1 else "").strip()
        if process:
            current_process = process
            current_op = extract_op_code(process) or current_op
        row = {
            "id": str(uuid.uuid4()),
            "opId": current_op,
            "processFunction": current_process,
            "requirement": str(source[2] if len(source) > 2 else "").strip(),
            "failureMode": str(source[3] if len(source) > 3 else "").strip(),
            "effect": str(source[4] if len(source) > 4 else "").strip(),
            "severity": str(source[5] if len(source) > 5 else "").strip(),
            "classify": str(source[6] if len(source) > 6 else "").strip(),
            "cause": str(source[7] if len(source) > 7 else "").strip(),
            "occurrence": str(source[8] if len(source) > 8 else "").strip(),
            "prevention": str(source[9] if len(source) > 9 else "").strip(),
            "detectionControl": str(source[10] if len(source) > 10 else "").strip(),
            "detection": str(source[11] if len(source) > 11 else "").strip(),
            "rpn": str(source[12] if len(source) > 12 else "").strip(),
            "recommendedAction": str(source[13] if len(source) > 13 else "").strip(),
            "responsibility": str(source[14] if len(source) > 14 else "").strip(),
            "actionTaken": str(source[15] if len(source) > 15 else "").strip(),
            "resultS": str(source[16] if len(source) > 16 else "").strip(),
            "resultO": str(source[17] if len(source) > 17 else "").strip(),
            "resultD": str(source[18] if len(source) > 18 else "").strip(),
            "resultRpn": str(source[19] if len(source) > 19 else "").strip(),
            "sourceIssue": "",
        }
        if not row["rpn"]:
            row["rpn"] = calc_rpn(row["severity"], row["occurrence"], row["detection"])
        if not is_footer_fmea_row(row):
            rows.append(row)
    meta = derive_export_meta(workbook)
    meta["fmeaSheetName"] = sheet.get("name", "CAT 7.1TTA")
    meta["fmeaSheetPath"] = sheet.get("path", "")
    change_sheet = find_sheet_by_name(workbook, "更改记录")
    directory_sheet = find_sheet_by_name(workbook, "一览表目录")
    meta["changeRecordSheetPath"] = change_sheet["path"] if change_sheet else ""
    meta["directorySheetPath"] = directory_sheet["path"] if directory_sheet else ""
    return rows, meta


def import_rules(workbook: dict) -> dict:
    sheet = find_sheet(workbook, "PFMEA Rating Table")
    severity = []
    occurrence = []
    detection = []
    for row in sheet["rows"][2:]:
        if len(row) > 2 and row[2]:
            severity.append(
                {
                    "rank": row[2],
                    "title": (row[0] if len(row) > 0 else "") or (row[4] if len(row) > 4 else ""),
                    "criteria": " / ".join(x for x in [row[1] if len(row) > 1 else "", row[5] if len(row) > 5 else ""] if x),
                }
            )
        if len(row) > 9 and row[9]:
            occurrence.append(
                {
                    "rank": row[9],
                    "title": row[7] if len(row) > 7 else "",
                    "criteria": row[8] if len(row) > 8 else "",
                }
            )
        if len(row) > 13 and row[13]:
            detection.append(
                {
                    "rank": row[13],
                    "title": (row[11] if len(row) > 11 else "") or (row[14] if len(row) > 14 else ""),
                    "criteria": row[12] if len(row) > 12 else "",
                }
            )
    return {"severity": severity, "occurrence": occurrence, "detection": detection}


def build_state(data_dir: Path) -> dict:
    flow_book = load_workbook(data_dir / "流程图.xlsx")
    fmea_book = load_workbook(data_dir / "FMEA文件.xlsx")
    rule_book = load_workbook(data_dir / "规则.xlsx")
    flow_ops = import_flow(flow_book)
    fmea_rows, meta = import_fmea(fmea_book)
    ratings = import_rules(rule_book)
    return {
        "fileNames": {"flow": "流程图.xlsx", "fmea": "FMEA文件.xlsx", "rule": "规则.xlsx"},
        "flowOps": flow_ops,
        "fmeaRows": fmea_rows,
        "ratings": ratings,
        "issues": [],
        "historyIssues": [],
        "suggestions": [],
        "selectedOp": flow_ops[0]["id"] if flow_ops else "",
        "opSearch": "",
        "fmeaTemplateBase64": "",
        "fmeaSheetName": meta["fmeaSheetName"],
        "fmeaSheetPath": meta["fmeaSheetPath"],
        "changeRecordSheetPath": meta["changeRecordSheetPath"],
        "directorySheetPath": meta["directorySheetPath"],
        "exportMeta": {
            "version": meta["version"],
            "date": meta["date"],
            "description": meta["description"],
            "reason": meta["reason"],
            "changeDocNo": meta["changeDocNo"],
            "directoryDocNo": meta["directoryDocNo"],
            "directoryName": meta["directoryName"],
            "directoryRemark": meta["directoryRemark"],
            "changeRecordNextRow": meta["changeRecordNextRow"],
            "directoryNextRow": meta["directoryNextRow"],
            "directorySeq": meta["directorySeq"],
        },
    }


def build_chat(chat_id: str, source_dir: Path, state: dict, existing: Optional[dict] = None) -> dict:
    created_at = existing.get("createdAt") if existing else now_iso()
    messages = existing.get("messages") if existing else [
        {
            "id": str(uuid.uuid4()),
            "role": "system",
            "content": "该 chat 维护 PFMEA 离线包导入后的持续工作状态。后续所有增量修改都应基于 workingState 继续演进。",
            "createdAt": now_iso(),
        },
        {
            "id": str(uuid.uuid4()),
            "role": "user",
            "content": "加载离线包的数据，在 pfmea 项目下面形成 chats，实现后续通过 chats 进行持续更改。",
            "createdAt": now_iso(),
        },
        {
            "id": str(uuid.uuid4()),
            "role": "assistant",
            "content": "已导入流程图、FMEA 与评分规则。后续可直接更新该 chat 的 messages、issues、suggestions、historyIssues 或 workingState。",
            "createdAt": now_iso(),
        },
    ]
    chat = {
        "schemaVersion": "1.0",
        "chatId": chat_id,
        "title": "PFMEA 离线包初始导入",
        "createdAt": created_at,
        "updatedAt": now_iso(),
        "source": {
            "kind": "pfmea-offline-package",
            "sourceDir": str(source_dir),
            "files": {
                "flow": str(source_dir / "流程图.xlsx"),
                "fmea": str(source_dir / "FMEA文件.xlsx"),
                "rule": str(source_dir / "规则.xlsx"),
            },
        },
        "messages": messages,
        "workingState": deepcopy(state),
        "artifacts": {
            "fmeaColumns": [{"key": key, "title": title} for key, title in FMEA_COLUMNS],
        },
        "stats": {
            "flowOpCount": len(state["flowOps"]),
            "fmeaRowCount": len(state["fmeaRows"]),
            "severityRuleCount": len(state["ratings"]["severity"]),
            "occurrenceRuleCount": len(state["ratings"]["occurrence"]),
            "detectionRuleCount": len(state["ratings"]["detection"]),
            "issueCount": len(state["issues"]),
            "historyIssueCount": len(state["historyIssues"]),
            "suggestionCount": len(state["suggestions"]),
        },
    }
    if existing and "changeLog" in existing:
        chat["changeLog"] = existing["changeLog"]
    else:
        chat["changeLog"] = [
            {
                "id": str(uuid.uuid4()),
                "type": "import",
                "createdAt": now_iso(),
                "summary": "从离线包 Excel 初始化 workingState。",
            }
        ]
    return chat


def update_index(chats_dir: Path, chat: dict) -> None:
    index_path = chats_dir / "index.json"
    index = {"schemaVersion": "1.0", "updatedAt": now_iso(), "chats": []}
    if index_path.exists():
        index = json.loads(index_path.read_text(encoding="utf-8"))
        index["updatedAt"] = now_iso()
    items = [item for item in index.get("chats", []) if item.get("chatId") != chat["chatId"]]
    items.insert(
        0,
        {
            "chatId": chat["chatId"],
            "title": chat["title"],
            "path": f"chats/{chat['chatId']}.json",
            "updatedAt": chat["updatedAt"],
            "stats": chat["stats"],
        },
    )
    index["schemaVersion"] = "1.0"
    index["chats"] = items
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Import PFMEA offline package into pfmea/chats.")
    parser.add_argument("--source-dir", default="数据文件", help="Directory containing 流程图.xlsx/FMEA文件.xlsx/规则.xlsx")
    parser.add_argument("--project-dir", default="pfmea", help="Target pfmea project directory")
    parser.add_argument("--chat-id", default="offline-package-initial", help="Chat id to write")
    args = parser.parse_args()

    root = Path.cwd()
    source_dir = (root / args.source_dir).resolve()
    project_dir = (root / args.project_dir).resolve()
    chats_dir = project_dir / "chats"
    chat_path = chats_dir / f"{args.chat_id}.json"
    latest_path = chats_dir / "latest.json"

    chats_dir.mkdir(parents=True, exist_ok=True)
    state = build_state(source_dir)
    existing = json.loads(chat_path.read_text(encoding="utf-8")) if chat_path.exists() else None
    chat = build_chat(args.chat_id, source_dir, state, existing)

    chat_path.write_text(json.dumps(chat, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    latest_path.write_text(json.dumps(chat, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    update_index(chats_dir, chat)

    summary = {
        "chatPath": str(chat_path),
        "latestPath": str(latest_path),
        "flowOpCount": len(state["flowOps"]),
        "fmeaRowCount": len(state["fmeaRows"]),
        "severityRuleCount": len(state["ratings"]["severity"]),
        "occurrenceRuleCount": len(state["ratings"]["occurrence"]),
        "detectionRuleCount": len(state["ratings"]["detection"]),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
