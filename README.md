# Agent Work Judge Studio (v3.0 — Universal Standalone Edition)

> **兼容所有 AI Agent 与所有 API 中转站的独立伴随审计软件。**
> 零第三方重型依赖（仅 Python 3.10+ 与 PyYAML），一套统一软件同时提供 **透明 API 反向代理网关** + **标准 MCP 服务器（stdio / HTTP）** + **独立桌面/Web 伴随审计控制台** + **Neuro-Symbolic 证据链离线核验引擎**。

---

## 核心升级亮点（对比原 DSH 专用版）

| 能力维度 | Agent Work Judge Studio v3.0 通用独立版 |
|---|---|
| **全 Agent 兼容（免插件）** | 通过透明 API 网关或标准 MCP，开箱兼容 **Claude Code、Cursor、Cline、Windsurf、Codex CLI、OpenClaw、DeepSeek Harness、LangGraph、AutoGen、CrewAI** 与任意自研 SDK |
| **全中转站兼容与防掉包体检** | 透明流式转发（SSE 零首字阻塞）OpenAI `/v1/chat/completions`、`/v1/responses` 与 Anthropic `/v1/messages`，支持 **One-API / New-API / LiteLLM / OpenRouter / 官方 API / 任意自建中转站**；自动统计每个中转站的**模型掉包率（`MDL-01/02`）**、**Token 虚报偏差（`MDL-04` + `SPRT/CUSUM`）**、**首字延迟（TTFT）**并给出 A~D 诚实度评级 |
| **标准 MCP 服务器** | 零依赖内置 JSON-RPC 2.0 MCP Server（同时支持 `stdio` 本地直连与 `POST /mcp` Streamable HTTP 远程接入），暴露 6 个原生工具供其他人的 Agent 直接调用 |
| **独立软件形态** | 双击 `Start-AWJ-Studio.bat`（Windows）或执行 `awj-studio serve --app` 即可自动以无地址栏独立桌面窗口启动；另附 `packaging/build_exe.py` 支持一键打包独立 `.exe` |
| **核心审计内核完整继承** | 零原文凭据脱敏与安全防线（`SEC-01~05`）、64 算法 Python AST 画像与数据泄露/方法论造假识别、行为循环检测（`BHV-01~05`）、Neuro-Symbolic 证据链核验（`H1~H13` 硬校验）与离线自包含中文 `report.html` |

---

## 30 秒快速启动（独立软件）

### 方式一：双击启动（Windows） / 脚本启动（macOS & Linux）

```bash
pip install PyYAML
```

- **Windows**：直接双击根目录的 **`Start-AWJ-Studio.bat`**（自动启动本地服务并以独立桌面窗口打开控制台）。
- **macOS / Linux**：运行 `./start-awj-studio.sh`。

### 方式二：安装为全局命令行工具

```bash
pip install -e .
awj-studio serve --app
```

启动后单端口（默认 `http://127.0.0.1:8780`）同时就绪全部能力：
- **Web 控制台**：`http://127.0.0.1:8780/`（含「实时伴随审计」「中转站体检与路由」「一键接入任意 Agent」三标签页）
- **OpenAI 透明代理入口**：`http://127.0.0.1:8780/v1`（或指定中转站 `http://127.0.0.1:8780/relay/<relay_id>/v1`）
- **Anthropic 透明代理入口**：`http://127.0.0.1:8780/v1/messages`（或 `http://127.0.0.1:8780/relay/<relay_id>/v1/messages`）
- **标准 MCP HTTP 端点**：`http://127.0.0.1:8780/mcp`

---

## 接入指南

### 1. 接入 Claude Code / Anthropic 协议客户端

```powershell
# 指向官方 Anthropic 或你在控制台登记的任意 Claude 中转站 ID
$env:ANTHROPIC_BASE_URL="http://127.0.0.1:8780/relay/anthropic"
claude
```

### 2. 接入 Cursor / Cline / Windsurf / Codex / ChatBox / OpenAI SDK

将客户端的 **OpenAI Base URL** 改为：
- 默认上游通道：`http://127.0.0.1:8780/v1`
- 指定某一个中转站（方便多中转站横向对比掉包率）：`http://127.0.0.1:8780/relay/<relay_id>/v1`

API Key 仍填你原来的 Key（代理仅透传鉴权头，磁盘零原文留存）。

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://127.0.0.1:8780/v1",
    api_key="YOUR_UPSTREAM_OR_RELAY_KEY",
    default_headers={
        "X-AWJ-Session": "risk-model-exp-01",
        "X-AWJ-Title": "Risk-Model-Audit-01",
    },
)
```

### 3. 作为标准 MCP 服务器供其他 Agent 直接调用

#### 本地 `stdio` 模式（Claude Code / Cursor / Windsurf / Cline / Antigravity / Codex）

```json
{
  "mcpServers": {
    "agent-work-judge": {
      "command": "python",
      "args": ["-m", "awj_studio", "mcp"]
    }
  }
}
```

#### 远程 Streamable HTTP 模式（LangGraph / CrewAI / OpenClaw / 容器 Agent）

直接向 `http://127.0.0.1:8780/mcp` 发送标准 MCP JSON-RPC 2.0 请求。

暴露的 6 个标准 MCP 工具：
- `awj_list_sessions`：列出活跃/历史审计会话（含人类可读标题与告警摘要）
- `awj_session_status`：查询实时安全告警、Token 消耗、SPRT/CUSUM 漂移与护栏状态
- `awj_algorithm_profile`：获取 AST 实跑算法画像、数据泄露诊断与方法论一致性结论
- `awj_auto_judge`：一键执行证据链深度核验（通过 `H1~H13`）并生成离线 `report.html`
- `awj_preflight_check`：执行高危命令/外发前同步安全闸门（`SEC-02/03/04`）
- `awj_relay_health`：输出所有中转站的模型掉包率、Token 偏差、TTFT 与诚实度评级（A~D）

### 4. 可选：打包为独立 Windows `.exe`

```bash
pip install pyinstaller
python packaging/build_exe.py
```

---

## 运行全部自动化测试

```bash
python tests/test_universal_studio.py     # 全 Agent 代理网关 + 多中转站体检 + MCP (HTTP & stdio)
python runtime-detect/tests/run_all.py    # 伴随安全/行为/算法/SPRT/CUSUM 全量测试 (16 项)
python tests/run_all.py                   # AWJ 确定性证据链与渲染全量测试 (14 项)
python tests/test_auto_claimer.py         # Neuro-Symbolic Auto-Claimer 闭环测试 (10 项)
node dsh-plugin/tests/plugin.test.mjs     # DeepSeek Harness 插件兼容测试 (13 项)
```

## 开源协议

MIT License
