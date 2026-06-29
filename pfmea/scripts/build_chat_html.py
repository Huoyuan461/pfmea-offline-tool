#!/usr/bin/env python3
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SOURCE_HTML = ROOT / "fmea-tool.html"
CHAT_JSON = ROOT / "pfmea" / "chats" / "latest.json"
OUTPUT_HTML = ROOT / "pfmea-chat.html"


def inject_toolbar(html: str) -> str:
    old = """        <button id="exportCsvBtn">导出FMEA CSV</button>
        <button id="exportXlsxBtn">导出FMEA Excel</button>
        <button id="exportJsonBtn">导出项目JSON</button>
        <label class="file-label" for="importJson">导入项目JSON</label>
        <input id="importJson" type="file" accept=".json,application/json">
        <button id="clearBtn">清空本地数据</button>"""
    new = """        <button id="exportCsvBtn">导出FMEA CSV</button>
        <button id="exportXlsxBtn">导出FMEA Excel</button>
        <button id="exportChatBtn" class="primary">导出Chat JSON</button>
        <label class="file-label" for="importChat">导入Chat JSON</label>
        <input id="importChat" type="file" accept=".json,application/json">
        <button id="exportJsonBtn">导出项目JSON</button>
        <label class="file-label" for="importJson">导入项目JSON</label>
        <input id="importJson" type="file" accept=".json,application/json">
        <button id="clearBtn">清空本地数据</button>"""
    return html.replace(old, new, 1)


def inject_labels(html: str) -> str:
    html = html.replace("<title>PFMEA问题分析工具</title>", "<title>PFMEA Chats 持续修改工具</title>", 1)
    html = html.replace("<h1>PFMEA问题分析工具</h1>", "<h1>PFMEA Chats 持续修改工具</h1>", 1)
    html = html.replace(
        "读取流程图、现有FMEA和评分规则，新增问题后生成待确认FMEA建议",
        "内置当前 chat 基线，可持续修改 workingState，并导入导出 chat JSON",
        1,
    )
    return html


def build_injected_script(chat_payload: str) -> str:
    return f"""
    const CHAT_STORAGE_KEY = "pfmea_chat_runtime_v1";
    const EMBEDDED_CHAT = {chat_payload};
    let chatMeta = buildChatMeta(EMBEDDED_CHAT);

    function deepClone(value) {{
      return JSON.parse(JSON.stringify(value));
    }}

    function buildChatMeta(chat) {{
      return {{
        schemaVersion: chat.schemaVersion || "1.0",
        chatId: chat.chatId || "embedded-chat",
        title: chat.title || "PFMEA Chats 持续修改工具",
        createdAt: chat.createdAt || new Date().toISOString(),
        updatedAt: chat.updatedAt || new Date().toISOString(),
        source: chat.source || {{}},
        messages: Array.isArray(chat.messages) ? chat.messages : [],
        artifacts: chat.artifacts || {{}},
        stats: chat.stats || {{}},
        changeLog: Array.isArray(chat.changeLog) ? chat.changeLog : []
      }};
    }}

    function hydrateChatData(data) {{
      if (data && data.workingState) {{
        chatMeta = buildChatMeta(data);
        return deepClone(data.workingState);
      }}
      return deepClone(data || {{}});
    }}

    function computeChatStats() {{
      return {{
        flowOpCount: state.flowOps.length,
        fmeaRowCount: state.fmeaRows.length,
        severityRuleCount: (state.ratings.severity || []).length,
        occurrenceRuleCount: (state.ratings.occurrence || []).length,
        detectionRuleCount: (state.ratings.detection || []).length,
        issueCount: state.issues.length,
        historyIssueCount: state.historyIssues.length,
        suggestionCount: state.suggestions.length
      }};
    }}

    function buildChatPayload() {{
      return {{
        schemaVersion: chatMeta.schemaVersion || "1.0",
        chatId: chatMeta.chatId || "embedded-chat",
        title: chatMeta.title || "PFMEA Chats 持续修改工具",
        createdAt: chatMeta.createdAt || new Date().toISOString(),
        updatedAt: new Date().toISOString(),
        source: chatMeta.source || {{}},
        messages: Array.isArray(chatMeta.messages) ? chatMeta.messages : [],
        workingState: deepClone(state),
        artifacts: chatMeta.artifacts || {{}},
        stats: computeChatStats(),
        changeLog: Array.isArray(chatMeta.changeLog) ? chatMeta.changeLog : []
      }};
    }}

    function exportChat() {{
      const payload = buildChatPayload();
      const fileName = `${{payload.chatId || "pfmea-chat"}}.json`;
      downloadText(fileName, JSON.stringify(payload, null, 2), "application/json;charset=utf-8");
    }}

    async function importChat(file) {{
      const data = JSON.parse(await file.text());
      Object.assign(state, hydrateChatData(data));
      state.opSearch = "";
      persistChatRuntime();
      render();
      showToast("Chat JSON已导入");
    }}

    function persistChatRuntime() {{
      try {{
        localStorage.setItem(CHAT_STORAGE_KEY, JSON.stringify(buildChatPayload()));
      }} catch (err) {{
        console.warn(err);
      }}
    }}
    """


def inject_state_runtime(html: str, chat_payload: str) -> str:
    anchor = '    const STORAGE_KEY = "pfmea_offline_tool_v1";'
    injected = anchor + build_injected_script(chat_payload)
    return html.replace(anchor, injected, 1)


def patch_functions(html: str) -> str:
    html = html.replace(
        """    function saveState() {
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify({ ...state, opSearch: "" }));
      } catch (err) {
        console.warn(err);
        const slimState = { ...state, opSearch: "", fmeaTemplateBase64: "" };
        localStorage.setItem(STORAGE_KEY, JSON.stringify(slimState));
        showToast("本地空间不足，已保存数据；Excel模板需重新导入FMEA文件后导出");
      }
      render();
    }""",
        """    function saveState() {
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify({ ...state, opSearch: "" }));
      } catch (err) {
        console.warn(err);
        const slimState = { ...state, opSearch: "", fmeaTemplateBase64: "" };
        localStorage.setItem(STORAGE_KEY, JSON.stringify(slimState));
        showToast("本地空间不足，已保存数据；Excel模板需重新导入FMEA文件后导出");
      }
      persistChatRuntime();
      render();
    }""",
        1,
    )
    html = html.replace(
        """    function loadState() {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return;
      try {
        const saved = JSON.parse(raw);
        Object.assign(state, saved);
        state.opSearch = "";
      } catch (err) {
        console.warn(err);
      }
    }""",
        """    function loadState() {
      const chatRaw = localStorage.getItem(CHAT_STORAGE_KEY);
      if (chatRaw) {
        try {
          const savedChat = JSON.parse(chatRaw);
          Object.assign(state, hydrateChatData(savedChat));
          state.opSearch = "";
          return;
        } catch (err) {
          console.warn(err);
        }
      }
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        try {
          const saved = JSON.parse(raw);
          Object.assign(state, saved);
          state.opSearch = "";
          return;
        } catch (err) {
          console.warn(err);
        }
      }
      Object.assign(state, hydrateChatData(EMBEDDED_CHAT));
      state.opSearch = "";
    }""",
        1,
    )
    html = html.replace(
        """    function persistStateOnly() {
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify({ ...state, opSearch: "" }));
      } catch (err) {
        console.warn(err);
      }
    }""",
        """    function persistStateOnly() {
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify({ ...state, opSearch: "" }));
        persistChatRuntime();
      } catch (err) {
        console.warn(err);
      }
    }""",
        1,
    )
    html = html.replace(
        """    function exportJson() {
      downloadText("PFMEA项目.json", JSON.stringify(state, null, 2), "application/json;charset=utf-8");
    }""",
        """    function exportJson() {
      downloadText("PFMEA项目.json", JSON.stringify(state, null, 2), "application/json;charset=utf-8");
    }""",
        1,
    )
    html = html.replace(
        """    async function importJson(file) {
      const data = JSON.parse(await file.text());
      Object.assign(state, data);
      state.opSearch = "";
      saveState();
      showToast("项目JSON已导入");
    }""",
        """    async function importJson(file) {
      const data = JSON.parse(await file.text());
      Object.assign(state, hydrateChatData(data));
      state.opSearch = "";
      saveState();
      showToast(data && data.workingState ? "Chat JSON已按项目状态导入" : "项目JSON已导入");
    }""",
        1,
    )
    html = html.replace(
        """    document.getElementById("importJson").addEventListener("change", e => e.target.files[0] && importJson(e.target.files[0]));
    document.getElementById("addIssueBtn").addEventListener("click", addIssue);""",
        """    document.getElementById("importJson").addEventListener("change", e => e.target.files[0] && importJson(e.target.files[0]));
    document.getElementById("importChat").addEventListener("change", e => e.target.files[0] && importChat(e.target.files[0]));
    document.getElementById("exportChatBtn").addEventListener("click", exportChat);
    document.getElementById("addIssueBtn").addEventListener("click", addIssue);""",
        1,
    )
    html = html.replace(
        """      localStorage.removeItem(STORAGE_KEY);
      location.reload();""",
        """      localStorage.removeItem(STORAGE_KEY);
      localStorage.removeItem(CHAT_STORAGE_KEY);
      location.reload();""",
        1,
    )
    return html


def main() -> None:
    html = SOURCE_HTML.read_text(encoding="utf-8")
    chat = json.loads(CHAT_JSON.read_text(encoding="utf-8"))
    chat_payload = json.dumps(chat, ensure_ascii=False, indent=2)
    html = inject_labels(html)
    html = inject_toolbar(html)
    html = inject_state_runtime(html, chat_payload)
    html = patch_functions(html)
    OUTPUT_HTML.write_text(html, encoding="utf-8")
    print(OUTPUT_HTML)


if __name__ == "__main__":
    main()
