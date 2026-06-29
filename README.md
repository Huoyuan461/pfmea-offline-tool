# PFMEA Offline Tool

一个可离线运行的 PFMEA 问题分析工具数据包，包含：

- 原始离线网页工具
- 流程图 / FMEA / 评分规则 Excel 数据
- 基于 `pfmea/chats` 的持续修改工作流
- 控制计划导出脚本

## 快速开始

### 直接打开 HTML

推荐入口：

- `pfmea-chat.html`

这是当前仓库里最适合持续使用的页面。它已经内置了当前 `pfmea/chats/latest.json` 的基线数据，双击即可打开。

原始离线页面也保留在这里：

- `fmea-tool.html`

## 当前内置基线

当前导入基线来自离线包 Excel，已验证包含：

- 80 个流程工序
- 911 条 FMEA 条目
- 10 条 Severity 规则
- 10 条 Occurrence 规则
- 10 条 Detection 规则

基线 chat 文件：

- `pfmea/chats/latest.json`
- `pfmea/chats/offline-package-initial.json`

## 仓库结构

```text
.
├── pfmea-chat.html                 # 可直接双击使用的持续修改页面
├── fmea-tool.html                  # 原始离线网页工具
├── 数据文件/                        # 原始 Excel 数据
├── docs/images/                    # 页面说明截图
├── pfmea/
│   ├── chats/                      # 持续修改状态
│   ├── exports/                    # 导出结果
│   ├── scripts/                    # 数据导入/导出脚本
│   └── README.md                   # chats 与控制计划脚本说明
└── README.md
```

## 持续修改工作流

这个仓库不是一次性导入，而是把状态沉淀到 `pfmea/chats` 中，便于后续连续迭代。

建议工作方式：

1. 打开 `pfmea-chat.html`
2. 在页面中持续维护问题、建议、FMEA 状态
3. 用“导出Chat JSON”导出最新状态
4. 下次继续时，用“导入Chat JSON”接着改

chat 文件里的核心字段是：

- `messages`
- `workingState`
- `changeLog`
- `updatedAt`

其中 `workingState` 是页面实际使用的数据状态。

## 脚本

### 1. 重新导入离线包 Excel

把 `数据文件` 里的 Excel 重新生成到 `pfmea/chats`：

```bash
python3 pfmea/scripts/import_offline_package.py
```

指定 chat id：

```bash
python3 pfmea/scripts/import_offline_package.py --chat-id my-chat
```

### 2. 重新生成可运行 HTML

把 `fmea-tool.html` 和 `pfmea/chats/latest.json` 合成为新的 `pfmea-chat.html`：

```bash
python3 pfmea/scripts/build_chat_html.py
```

### 3. 导出控制计划

根据当前 `pfmea/chats/latest.json` 和控制计划模板生成控制计划：

```bash
python3 pfmea/scripts/export_control_plan.py
```

默认输出：

- `pfmea/exports/C7.1 TTA 控制计划导出.xlsx`

## 适用场景

这个仓库适合：

- 离线查看和维护 PFMEA
- 基于历史 chat 状态持续修改
- 从流程图 / FMEA / 评分规则重新构建工作状态
- 从当前 chat 状态导出控制计划

## 说明

- 原始 Excel 文件不会被网页直接修改
- 持续修改建议以 `pfmea/chats/*.json` 为主
- 如果更新了 `pfmea/chats/latest.json`，建议同步重新执行一次：

```bash
python3 pfmea/scripts/build_chat_html.py
```

这样 `pfmea-chat.html` 会带上最新基线
