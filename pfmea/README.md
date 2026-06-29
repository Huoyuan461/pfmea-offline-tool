# PFMEA Chats

该目录把离线包中的 Excel 数据落成可持续修改的 chat 数据。

## 结构

- `chats/<chat-id>.json`: 单个 chat 的完整状态。
- `chats/latest.json`: 当前最新 chat 快照。
- `chats/index.json`: chat 索引。
- `scripts/import_offline_package.py`: 从离线包重新生成或刷新 chat。

## 用法

首次或刷新导入：

```bash
python3 pfmea/scripts/import_offline_package.py
```

指定 chat id：

```bash
python3 pfmea/scripts/import_offline_package.py --chat-id my-chat
```

后续持续修改建议直接基于 `chats/latest.json` 或具体 `chats/<chat-id>.json` 的 `workingState` 继续变更，并同步更新 `messages`、`changeLog`、`updatedAt`。

## 控制计划导出

根据控制计划模板和当前 `chats/latest.json` 导出控制计划：

```bash
python3 pfmea/scripts/export_control_plan.py
```

默认输入：

- chat 状态：`pfmea/chats/latest.json`
- 控制计划模板：`/Users/huoyuan/Downloads/C7.1 TTA 控制计划1.2签字版.xlsx`

默认输出：

- `pfmea/exports/C7.1 TTA 控制计划导出.xlsx`

当前导出规则：

- 工序顺序以流程图 `flowOps` 为主，补充 FMEA 中存在但流程图里没有的工序。
- 控制计划模板中已有工序时，优先复用模板现有控制方式，仅更新当前工序编号和工序描述。
- 模板中夹在工序之间的非 `OP` 控制块会跟随相邻工序一起保留。
- 模板中没有的工序，按 FMEA 当前控制信息自动合成控制计划行。
