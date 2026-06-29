# Update Workflow

这个文档用于约定后续如何更新仓库，避免把 `chat` 状态、HTML 页面和导出结果更新乱掉。

## 日常更新流程

### 1. 修改工作状态

优先使用以下两种方式之一：

1. 打开 `pfmea-chat.html`，在页面中持续修改
2. 直接更新 `pfmea/chats/*.json`

推荐以 `pfmea/chats/latest.json` 作为当前主状态。

## 如果 Excel 数据更新

替换 `数据文件/` 下的原始 Excel 后，按下面顺序执行：

```bash
python3 pfmea/scripts/import_offline_package.py
python3 pfmea/scripts/build_chat_html.py
```

这样会同时刷新：

- `pfmea/chats/latest.json`
- `pfmea/chats/offline-package-initial.json` 或指定 chat
- `pfmea-chat.html`

## 如果 chat 状态更新

当你修改了 `pfmea/chats/latest.json` 或从页面导入导出过新的 chat 后，建议重新生成 HTML：

```bash
python3 pfmea/scripts/build_chat_html.py
```

否则 `pfmea-chat.html` 里内置的基线可能不是最新版本。

## 如果需要导出控制计划

确保 `pfmea/chats/latest.json` 是最新状态后执行：

```bash
python3 pfmea/scripts/export_control_plan.py
```

默认输出：

- `pfmea/exports/C7.1 TTA 控制计划导出.xlsx`

## Git 提交建议

推荐每次按下面顺序检查：

```bash
git status
git diff --stat
```

然后再提交：

```bash
git add .
git commit -m "Describe the update"
git push
```

## 推荐提交粒度

- Excel 刷新基线：单独一个提交
- chat 状态更新：单独一个提交
- README / 文档更新：单独一个提交
- 控制计划导出：如果只是结果文件变化，最好和触发它的状态更新放在同一个提交里

## 发布前检查

推送前建议确认：

- `pfmea-chat.html` 能正常打开
- `pfmea/chats/latest.json` 是最新状态
- README 中的说明仍然和当前文件结构一致
- 如果改了脚本，至少重新跑过一次对应命令
