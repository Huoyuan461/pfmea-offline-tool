# Changelog

## 2026-06-29

### Added

- 初始化 Git 仓库并发布到 GitHub 公共仓库 `Huoyuan461/pfmea-offline-tool`
- 新增仓库根目录 `README.md`
- 在 README 中补充：
  - 项目亮点
  - 页面截图预览
  - 典型使用路径
  - 持续修改工作流说明

## 2026-05-31

### Added

- 新增 `pfmea-chat.html`
- 新增 `pfmea/scripts/build_chat_html.py`
- 将 `fmea-tool.html` 与 `pfmea/chats/latest.json` 合成为可直接双击运行的持续修改页面
- 页面支持：
  - 导入 Chat JSON
  - 导出 Chat JSON
  - 使用 `workingState` 继续迭代

## 2026-05-15

### Added

- 新增 `pfmea/chats/` 持久化工作状态目录
- 新增 `pfmea/scripts/import_offline_package.py`
- 将离线包 Excel 导入为可持续修改的 chat 基线
- 生成初始 chat：
  - `pfmea/chats/offline-package-initial.json`
  - `pfmea/chats/latest.json`
  - `pfmea/chats/index.json`

### Verified baseline

- 80 个流程工序
- 911 条 FMEA 条目
- 10 条 Severity 规则
- 10 条 Occurrence 规则
- 10 条 Detection 规则
