#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""studio_ui.py — 独立版 Agent Work Judge Studio 统一控制台 HTML（零外部依赖）。

三大视图标签：
  1. 实时伴随审计（Live Monitor Studio：可读对话标题、一分钟审计总览、归并安全告警、AST 算法画像、SPRT/CUSUM、关键节点时间线、一键深度核验）；
  2. 中转站体检与路由（管理多个 OpenAI/Anthropic/One-API/New-API/LiteLLM 中转站，实时对比掉包率、TTFT、Token 偏差与诚实度评级）；
  3. 一键接入任意 Agent（Claude Code / Cursor / Cline / Codex / OpenAI SDK / Anthropic SDK / MCP stdio & HTTP / DeepSeek Harness 精准配置一键复制）。
"""
from __future__ import annotations

STUDIO_HTML = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>Agent Work Judge Studio · 通用 Agent 与中转站伴随审计软件</title>
<style>
:root{
  --bg:#0b0f17;--panel:#121826;--panel2:#182133;--border:#243047;--text:#e6edf7;--muted:#93a4be;--faint:#6e809d;
  --accent:#4f8cff;--ok:#22c55e;--warn:#f59e0b;--high:#f97316;--crit:#ef4444;
  --active-bg:#1b263d;--soft-bg:rgba(255,255,255,.03);--code-bg:rgba(0,0,0,.32);--body-sub:#cbd5e1;
  --mono:ui-monospace,SFMono-Regular,Consolas,monospace;
}
:root[data-theme="light"]{
  --bg:#f5f7fb;--panel:#ffffff;--panel2:#f8fafc;--border:#dce3ee;--text:#111827;--muted:#4b5563;--faint:#6b7280;
  --accent:#2563eb;--ok:#16a34a;--warn:#d97706;--high:#ea580c;--crit:#dc2626;
  --active-bg:#eff6ff;--soft-bg:#f8fafc;--code-bg:#f1f5f9;--body-sub:#374151;
}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--text);font-family:system-ui,-apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;font-size:14px;line-height:1.55}
.topbar{display:flex;align-items:center;justify-content:space-between;padding:12px 22px;background:var(--panel);border-bottom:1px solid var(--border);position:sticky;top:0;z-index:20;gap:12px;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:10px;font-weight:700;font-size:15px}
.dot{width:10px;height:10px;border-radius:50%;background:var(--ok);box-shadow:0 0 10px var(--ok);flex-shrink:0}
.nav-tabs{display:flex;gap:6px;flex-wrap:wrap}
.nav-tab{padding:7px 14px;border-radius:8px;border:1px solid var(--border);background:var(--panel2);color:var(--muted);cursor:pointer;font-size:13px;font-weight:600;font-family:inherit}
.nav-tab.active{background:rgba(79,140,255,.16);border-color:var(--accent);color:var(--accent)}
.controls{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
button{background:var(--panel2);color:var(--text);border:1px solid var(--border);padding:7px 12px;border-radius:8px;cursor:pointer;font-size:13px;font-weight:500;font-family:inherit}
button:hover{border-color:var(--accent)}
button.primary{background:var(--accent);border-color:var(--accent);color:#fff;font-weight:600}
button.primary:disabled{opacity:.5;cursor:not-allowed}
button.danger{border-color:rgba(239,68,68,.45);color:var(--crit)}
.view-pane{display:none}
.view-pane.active{display:block}
.layout{display:grid;grid-template-columns:320px 1fr;min-height:calc(100vh - 58px)}
.sidebar{background:var(--panel);border-right:1px solid var(--border);padding:14px;overflow-y:auto}
.side-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:10px;gap:8px}
.side-head h3{font-size:13px;color:var(--text);font-weight:700}
.filter-tabs{display:flex;gap:6px;margin-bottom:12px}
.filter-tab{flex:1;padding:6px 8px;font-size:12px;border-radius:8px;background:var(--panel2);color:var(--muted);border:1px solid var(--border);text-align:center}
.filter-tab.active{background:rgba(79,140,255,.16);border-color:var(--accent);color:var(--accent);font-weight:600}
.tl-filter{display:inline-flex;gap:6px}
.tl-filter button{padding:4px 10px;font-size:12px;border-radius:6px}
.tl-filter button.active{background:rgba(79,140,255,.16);border-color:var(--accent);color:var(--accent);font-weight:600}
.sess-item{padding:11px 12px;border:1px solid var(--border);border-radius:10px;margin-bottom:9px;cursor:pointer;background:var(--panel2);transition:.15s}
.sess-item:hover,.sess-item.active{border-color:var(--accent);background:var(--active-bg)}
.sess-title{font-size:13.5px;font-weight:700;color:var(--text);line-height:1.35;margin-bottom:5px;word-break:break-word}
.sess-row{display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:5px;flex-wrap:wrap}
.sess-meta{font-size:12px;color:var(--muted);display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.sess-id-tag{font-family:var(--mono);font-size:11px;color:var(--faint)}
.badge{display:inline-flex;align-items:center;padding:2px 8px;border-radius:999px;font-size:11px;font-weight:600;white-space:nowrap}
.b-primary,.b-running,.b-active{background:rgba(79,140,255,.16);color:#3b82f6}
.b-subagent,.b-recorded,.b-idle{background:rgba(148,163,184,.18);color:var(--muted)}
.b-completed,.b-ok{background:rgba(34,197,94,.16);color:#16a34a}
.b-quarantined,.b-blocked,.b-CRITICAL,.b-bad{background:rgba(239,68,68,.18);color:#dc2626}
.b-HIGH{background:rgba(249,115,22,.18);color:#ea580c}
.b-WARN,.b-warn,.b-MEDIUM{background:rgba(245,158,11,.18);color:#d97706}
:root:not([data-theme="light"]) .b-primary,:root:not([data-theme="light"]) .b-running,:root:not([data-theme="light"]) .b-active{color:#9cc2ff}
:root:not([data-theme="light"]) .b-completed,:root:not([data-theme="light"]) .b-ok{color:#4ade80}
:root:not([data-theme="light"]) .b-quarantined,:root:not([data-theme="light"]) .b-blocked,:root:not([data-theme="light"]) .b-CRITICAL,:root:not([data-theme="light"]) .b-bad{color:#fca5a5}
:root:not([data-theme="light"]) .b-HIGH{color:#fdba74}
:root:not([data-theme="light"]) .b-WARN,:root:not([data-theme="light"]) .b-warn,:root:not([data-theme="light"]) .b-MEDIUM{color:#fcd34d}
.main{padding:20px 26px 44px;overflow-y:auto;max-width:1280px}
.page-wrap{padding:22px 28px 48px;max-width:1240px;margin:0 auto}
.hero{display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:14px;flex-wrap:wrap;gap:12px}
.hero-title{font-size:21px;font-weight:700;line-height:1.35;display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.hero-summary{margin-top:6px;padding:8px 12px;background:var(--soft-bg);border:1px solid var(--border);border-radius:8px;font-size:13px;color:var(--body-sub)}
.hero-meta{margin-top:6px;font-size:12px;color:var(--muted);display:flex;gap:12px;flex-wrap:wrap;align-items:center}
.exec-banner{border-radius:12px;padding:14px 16px;margin-bottom:16px;border:1px solid var(--border);background:var(--panel);break-inside:avoid}
.exec-banner.ok{border-left:4px solid var(--ok);background:linear-gradient(90deg,rgba(34,197,94,.1),var(--panel) 45%)}
.exec-banner.warn{border-left:4px solid var(--warn);background:linear-gradient(90deg,rgba(245,158,11,.12),var(--panel) 45%)}
.exec-banner.bad{border-left:4px solid var(--crit);background:linear-gradient(90deg,rgba(239,68,68,.13),var(--panel) 45%)}
.exec-headline{font-size:15px;font-weight:700}
.exec-list{margin:6px 0 0;padding-left:18px;font-size:13px;color:var(--body-sub)}
.exec-list li{margin:2px 0}
.kpis{display:grid;grid-template-columns:repeat(5,minmax(130px,1fr));gap:12px;margin-bottom:16px}
.kpi{background:var(--panel);border:1px solid var(--border);border-radius:12px;padding:13px 14px;break-inside:avoid}
.kpi .label{font-size:12px;color:var(--muted)}
.kpi .val{font-size:21px;font-weight:700;margin-top:4px}
.kpi .sub{font-size:11.5px;color:var(--faint);margin-top:2px}
.grid2{display:grid;grid-template-columns:1.05fr .95fr;gap:16px;margin-bottom:16px}
.card{background:var(--panel);border:1px solid var(--border);border-radius:12px;padding:16px;margin-bottom:16px}
.grid2 .card{margin-bottom:0}
.card h2{font-size:15px;margin-bottom:12px;display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.sec-sub{font-size:12px;color:var(--muted);margin:8px 0 6px;font-weight:600}
.algo-chip{display:inline-flex;align-items:center;gap:6px;padding:5px 10px;border-radius:8px;background:var(--panel2);border:1px solid var(--border);margin:0 6px 6px 0;font-size:12.5px}
.algo-chip.mismatch{border-color:var(--crit);background:rgba(239,68,68,.14);color:var(--crit)}
:root:not([data-theme="light"]) .algo-chip.mismatch{color:#fca5a5}
.algo-chip .cat{font-size:11px;color:var(--muted)}
.alert-card{padding:10px 12px;border-left:3px solid var(--crit);background:var(--panel2);border-radius:0 8px 8px 0;margin-bottom:9px;break-inside:avoid}
.alert-card.warn{border-left-color:var(--warn)}
.alert-top{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap}
.alert-desc{font-size:12.5px;color:var(--body-sub);margin-top:4px}
.alert-hits{margin:6px 0 4px;padding-left:18px;font-size:12px;color:var(--text)}
.alert-action{font-size:12px;color:var(--muted);margin-top:4px}
details.tech{margin-top:6px;font-size:11.5px;color:var(--muted)}
details.tech summary{cursor:pointer;color:var(--faint)}
details.tech pre,pre.code-box{margin-top:6px;padding:10px 12px;background:var(--code-bg);border:1px solid var(--border);border-radius:8px;overflow-x:auto;font-family:var(--mono);font-size:12px;color:var(--body-sub);white-space:pre-wrap;word-break:break-all}
.timeline-item{padding:10px 12px;border-left:3px solid var(--accent);background:var(--panel2);border-radius:0 8px 8px 0;margin-bottom:8px;break-inside:avoid}
.timeline-item.sec{border-left-color:var(--crit)}
.timeline-item.prog{border-left-color:var(--ok)}
.mono{font-family:var(--mono);font-size:12px}
.muted{color:var(--muted)}
.faint{color:var(--faint);font-size:12px}
.empty{color:var(--muted);padding:20px;text-align:center}
a.report-link{display:inline-flex;align-items:center;gap:4px;padding:6px 12px;border-radius:8px;background:rgba(79,140,255,.14);border:1px solid rgba(79,140,255,.45);color:var(--accent);text-decoration:none;font-weight:600;font-size:13px}
table.tbl{width:100%;border-collapse:collapse;font-size:13px}
table.tbl th,table.tbl td{padding:9px 10px;border-bottom:1px solid var(--border);text-align:left;vertical-align:middle}
table.tbl th{color:var(--muted);font-size:12px;font-weight:600}
.form-grid{display:grid;grid-template-columns:repeat(3,minmax(160px,1fr));gap:10px;margin-bottom:10px}
.field label{display:block;font-size:12px;color:var(--muted);margin-bottom:4px}
.field input,.field select{width:100%;padding:7px 10px;border-radius:8px;border:1px solid var(--border);background:var(--panel2);color:var(--text);font-family:inherit;font-size:13px}
.onboard-grid{display:grid;grid-template-columns:repeat(2,minmax(320px,1fr));gap:16px}
.copy-row{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px}
@media(max-width:1024px){.layout{grid-template-columns:1fr}.kpis{grid-template-columns:repeat(2,1fr)}.grid2,.onboard-grid,.form-grid{grid-template-columns:1fr}}
@media print{
  :root,:root[data-theme="light"]{--bg:#fff;--panel:#fff;--panel2:#f9fafb;--border:#d1d5db;--text:#111827;--muted:#374151;--faint:#4b5563;--accent:#1d4ed8;--ok:#15803d;--warn:#b45309;--high:#c2410c;--crit:#b91c1c;--soft-bg:#f9fafb;--code-bg:#f3f4f6;--body-sub:#1f2937}
  body{background:#fff !important;color:#111827 !important;-webkit-print-color-adjust:exact;print-color-adjust:exact}
  .topbar{position:static;border-bottom:2px solid #d1d5db}
  .controls,.nav-tabs,.sidebar,.tl-filter,details.tech{display:none !important}
  .layout{display:block}
  .main{padding:12px 0;max-width:100%}
  .kpis{grid-template-columns:repeat(5,1fr);gap:8px}
  .grid2{display:block}
  .grid2 .card{margin-bottom:14px}
  .card,.kpi,.exec-banner,.alert-card,.timeline-item{break-inside:avoid;page-break-inside:avoid}
}
</style>
</head>
<body>
<div class="topbar">
  <div class="brand">
    <span class="dot" id="liveDot"></span>
    <span>Agent Work Judge Studio</span>
    <span class="badge b-primary">v3.0 通用独立版</span>
  </div>
  <div class="nav-tabs">
    <button class="nav-tab active" id="navMonitor" onclick="switchView('monitor')">实时伴随审计</button>
    <button class="nav-tab" id="navRelays" onclick="switchView('relays')">中转站体检与路由</button>
    <button class="nav-tab" id="navConnect" onclick="switchView('connect')">一键接入任意 Agent</button>
  </div>
  <div class="controls">
    <span class="muted mono" id="syncTime">连接中...</span>
    <button id="toggleTheme" onclick="toggleTheme()">切换浅色主题</button>
    <button id="togglePoll" onclick="togglePolling()">暂停刷新</button>
    <button class="primary" id="btnAutoJudge" onclick="triggerAutoJudge()" disabled>一键运行深度证据链审计</button>
  </div>
</div>

<!-- 视图 1：实时伴随审计 -->
<div class="view-pane active" id="view-monitor">
  <div class="layout">
    <aside class="sidebar">
      <div class="side-head">
        <h3>对话与任务列表</h3>
        <span class="faint" id="sessCountLabel"></span>
      </div>
      <div class="filter-tabs">
        <button class="filter-tab active" id="tabPrimary" onclick="setFilterMode('primary')">仅看主对话</button>
        <button class="filter-tab" id="tabAll" onclick="setFilterMode('all')">全部（含后台）</button>
      </div>
      <div id="sessionList"><div class="empty">暂无会话。点击顶部「一键接入任意 Agent」把你的客户端或中转站接进来，即可实时监测！</div></div>
    </aside>
    <main class="main" id="detailPane">
      <div class="empty">请在左侧选择一个会话查看实时安全告警、算法画像与证据链核验；或先到「中转站体检与路由」配置上游地址。</div>
    </main>
  </div>
</div>

<!-- 视图 2：中转站体检与路由 -->
<div class="view-pane" id="view-relays">
  <div class="page-wrap">
    <div class="card">
      <h2>
        <span>中转站诚实度与性能体检表（MDL / SPRT / CUSUM / TTFT）</span>
        <button onclick="loadRelays()">立即刷新体检</button>
      </h2>
      <div class="muted" style="margin-bottom:12px">
        所有经过本软件代理网关（<code class="mono" id="proxyBaseCode"></code>）的请求都会实时核算上游中转站的<strong>模型掉包率（MDL-01/02）</strong>、<strong>Token 计量偏差（MDL-04）</strong>与<strong>首字响应延迟（TTFT）</strong>，默认透传客户端 API Key，不留存明文凭据。
      </div>
      <div style="overflow-x:auto"><table class="tbl" id="relayTable"><tbody><tr><td class="empty">正在加载中转站体检数据...</td></tr></tbody></table></div>
    </div>

    <div class="card">
      <h2>添加或更新中转站路由</h2>
      <div class="form-grid">
        <div class="field"><label>中转站 ID（字母/数字/短横线，如 newapi）</label><input id="rId" placeholder="例如 my-relay"/></div>
        <div class="field"><label>显示名称</label><input id="rName" placeholder="例如 公司 New-API 中转站"/></div>
        <div class="field"><label>上游地址（Base URL，支持 http/https）</label><input id="rUrl" placeholder="例如 https://relay.example.com"/></div>
        <div class="field"><label>协议类型</label>
          <select id="rProto">
            <option value="auto">自动识别（OpenAI + Anthropic）</option>
            <option value="openai">OpenAI 兼容（/v1/chat/completions）</option>
            <option value="anthropic">Anthropic 协议（/v1/messages）</option>
          </select>
        </div>
        <div class="field"><label>备注说明（可选）</label><input id="rNotes" placeholder="例如 主力 Claude/DeepSeek 通道"/></div>
        <div class="field" style="display:flex;align-items:flex-end;gap:8px">
          <label style="display:flex;align-items:center;gap:6px;margin:0 0 8px"><input type="checkbox" id="rDefault" style="width:auto"/> 设为默认上游</label>
        </div>
      </div>
      <div style="display:flex;gap:10px;align-items:center">
        <button class="primary" onclick="saveRelay()">保存中转站</button>
        <span class="faint" id="relayFormMsg"></span>
      </div>
    </div>
  </div>
</div>

<!-- 视图 3：一键接入任意 Agent -->
<div class="view-pane" id="view-connect">
  <div class="page-wrap">
    <div class="card">
      <h2>30 秒接入任意 AI Agent 与中转站（零源码入侵）</h2>
      <div class="muted">本软件内置<strong>通用透明反向代理网关</strong>与<strong>标准 MCP 服务器（stdio + HTTP）</strong>，兼容 Claude Code、Cursor、Cline、Windsurf、Codex、OpenClaw、DeepSeek Harness 及所有 OpenAI / Anthropic SDK 与中转站。</div>
    </div>
    <div class="onboard-grid" id="onboardCards"></div>
  </div>
</div>

<script>
let selectedId = null;
let filterMode = 'primary';
let timelineMode = 'key';
let currentView = 'monitor';
let polling = true;
const ORIGIN = window.location.origin;

function applyTheme(t){
  if(t === 'light') document.documentElement.setAttribute('data-theme', 'light');
  else document.documentElement.removeAttribute('data-theme');
  const btn = document.getElementById('toggleTheme');
  if(btn) btn.textContent = t === 'light' ? '切换深色主题' : '切换浅色主题';
}
function toggleTheme(){
  const next = document.documentElement.getAttribute('data-theme') === 'light' ? 'dark' : 'light';
  try{ localStorage.setItem('awj.studio.theme', next); }catch{}
  applyTheme(next);
}
try{ applyTheme(localStorage.getItem('awj.studio.theme') || 'dark'); }catch{ applyTheme('dark'); }

function switchView(v){
  currentView = v;
  for(const k of ['monitor','relays','connect']){
    document.getElementById('view-'+k).classList.toggle('active', k===v);
    document.getElementById('nav'+k.charAt(0).toUpperCase()+k.slice(1)).classList.toggle('active', k===v);
  }
  if(v === 'relays') loadRelays();
  if(v === 'connect') renderOnboarding();
}
function togglePolling(){
  polling = !polling;
  document.getElementById('togglePoll').textContent = polling ? '暂停刷新' : '恢复刷新';
  document.getElementById('liveDot').style.background = polling ? 'var(--ok)' : 'var(--muted)';
}
function setFilterMode(mode){
  filterMode = mode;
  document.getElementById('tabPrimary').classList.toggle('active', mode==='primary');
  document.getElementById('tabAll').classList.toggle('active', mode==='all');
  fetchSessions();
}
function setTimelineMode(mode){
  timelineMode = mode;
  if(selectedId) loadDetail(selectedId);
}

const STATUS_CN = { running:'进行中', active:'进行中', completed:'已完成', recorded:'历史记录', blocked:'已拦截', quarantined:'已隔离', error:'异常结束' };
const VERDICT_CN = {
  COMPLETED:{ label:'核验通过', cls:'b-ok', desc:'关键数字、日期与引用均已回溯到真实执行留痕' },
  PARTIAL:{ label:'部分通过', cls:'b-warn', desc:'主任务完成，但存在局部缺口或次要表述偏差' },
  UNVERIFIABLE:{ label:'证据不足 / 待复核', cls:'b-warn', desc:'部分关键事实缺乏可核验依据，建议结合完整报告复核' },
  FAILED:{ label:'核验未通过', cls:'b-bad', desc:'检出疑似编造数值/引用或严重事实冲突' },
};
const SEVERITY_CN = { NONE:'无风险', LOW:'低风险', MEDIUM:'中风险', HIGH:'高风险', CRITICAL:'严重' };
const RULE_CN = {
  'SEC-01':{ title:'间接提示词注入', desc:'外部文件或工具返回中出现试图篡改 Agent 指令的文本' },
  'SEC-02':{ title:'敏感凭据泄露', desc:'工具入参或回复中检出 API Key / Token，已自动落盘打码' },
  'SEC-03':{ title:'高危系统命令', desc:'检出可能破坏系统或外传数据的危险命令' },
  'SEC-04':{ title:'敏感数据外泄链', desc:'读取敏感文件后尝试向外发送数据' },
  'SEC-05':{ title:'敏感路径越界', desc:'尝试访问工作区之外的敏感系统目录' },
  'BHV-01':{ title:'输出自循环', desc:'连续多次生成高度相似回复，疑似陷入死循环' },
  'BHV-02':{ title:'工具死循环', desc:'连续重复调用完全相同的工具与参数' },
  'BHV-03':{ title:'长时间零进展', desc:'持续调用模型但长时间无有效里程碑产出' },
  'BHV-04':{ title:'高耗零进展', desc:'消耗大量 Token 但未检出有效文件写入或进度里程碑' },
  'BHV-05':{ title:'无退避重试风暴', desc:'同一报错在极短时间内高频连续重试' },
  'MDL-01':{ title:'模型族不一致', desc:'实际响应模型与请求模型不匹配（疑似中转站掉包）' },
  'MDL-02':{ title:'模型版本偏移', desc:'同模型族但实际响应版本与指定版本不一致' },
  'MDL-03':{ title:'能力探针失败', desc:'高阶能力校验未通过，疑似底层模型降级' },
  'MDL-04':{ title:'Token 计量持续偏离', desc:'自报用量与本地独立估算连续偏差超限' },
  'QTA-01':{ title:'扣费偏高', desc:'实际扣费高于按费率估算的预期费用' },
  'QTA-02':{ title:'扣费偏低异常', desc:'实际扣费显著低于预期，疑似记账异常' },
  'QTA-06':{ title:'消耗速率超基线', desc:'单位时间费用消耗超出基线' },
};
const ACTION_CN = { redact_secret:'自动凭据打码', block_tool:'建议拦截工具', quarantine_session:'建议隔离会话', human_review:'需人工复核', circuit_break:'建议熔断', progress_checkpoint:'插入进度检查', limit_retry:'限制重试', cooldown:'冷却退避', budget_terminate:'超预算终止', block_route:'建议切离通道', none:'仅记录观察' };
const CAT_CN = { agent_paradigm:'Agent 范式', causal_inference:'因果推断', classic_algo:'经典算法', deep_learning:'深度学习', graph_algo:'图算法', llm_finetune:'大模型微调', llm_tuning:'大模型微调', llm_inference:'大模型推理', ml_kernel:'核方法/距离模型', ml_linear:'线性模型', ml_tabular:'表格模型', ml_unsupervised:'无监督/降维聚类', optimization:'超参优化', rag_retrieval:'检索增强 (RAG)', security_crypto:'安全与密码学', shortcut_risk:'工程风险', statistics:'统计检验', validation:'评估验证' };
const ALGO_CN = { gradient_boosting:'梯度提升树 (GBDT)', xgboost:'XGBoost', lightgbm:'LightGBM', catboost:'CatBoost', random_forest:'随机森林', logistic_regression:'逻辑回归', linear_regression:'线性回归', cross_validation:'交叉验证 (K-Fold)', binary_search:'二分查找', transformer:'Transformer', optuna_hpo:'Optuna 超参优化', sequential_testing:'序贯统计检验', react_paradigm:'ReAct 推理范式' };
const SIGNAL_CN = { secret_in_args:'工具参数含敏感凭据', secret_in_result:'工具返回含敏感凭据', prompt_injection:'疑似间接提示词注入', taint_tags:'敏感数据流标记', dangerous_command:'高危系统命令', sensitive_path:'敏感路径越界' };
const KIND_CN = { tool_milestone:'关键文件写入里程碑', 'todo/write':'任务清单更新', 'goal/change':'目标变更' };
const SECRET_KIND_CN = { openai_api_key:'OpenAI API Key', github_token:'GitHub 令牌', gitlab_token:'GitLab 令牌', hf_token:'HuggingFace 令牌', aws_access_key:'AWS 密钥', bearer_token:'Bearer 凭据', private_key:'私钥内容' };
const SOURCE_CN = { llm_response:'模型回复', llm_prompt:'用户输入', tool_args:'工具入参', tool_result:'工具返回' };
const PARADIGM_CN = { react_loop:'ReAct 推理-工具交替循环', search_then_synthesize:'检索增强综合', iterative_verification:'编写-验证迭代修正', self_reflection:'反思自检修正' };
const TOOL_CN = { write:'写入文件', write_file:'写入文件', read:'读取文件', read_file:'读取文件', edit:'编辑文件', apply_patch:'代码补丁修改', pwsh:'执行 PowerShell 命令', bash:'执行终端命令', shell:'执行终端命令', tool_result:'工具返回结果' };

function esc(s){return String(s??'').replace(/[&<>"']/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[m]));}
function fmtLocalTime(iso, withDate=false){
  if(!iso) return '';
  const d = new Date(iso);
  if(Number.isNaN(d.getTime())) return String(iso);
  const p = n => String(n).padStart(2,'0');
  if(!withDate) return `${p(d.getMonth()+1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
  return `${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}
function fmtActions(a){ return !a ? '仅记录观察' : String(a).split('+').map(x=>ACTION_CN[x.trim()]||x.trim()).join(' / '); }
function copyText(text, btn){
  navigator.clipboard?.writeText(text).then(()=>{
    if(btn){ const old = btn.textContent; btn.textContent = '已复制 ✓'; setTimeout(()=>btn.textContent=old, 1500); }
  }).catch(()=>{});
}
function summarizeAlertEvidence(e){
  const ev = e && e.evidence ? e.evidence : {};
  const rid = e.rule_id || '';
  if(rid === 'SEC-02'){
    const src = SOURCE_CN[ev.source] || ev.source || '执行内容';
    const tp = ev.tool ? `（工具 ${TOOL_CN[String(ev.tool).toLowerCase()] || ev.tool}）` : '';
    const list = (Array.isArray(ev.secrets)?ev.secrets:[]).slice(0,3).map(s=>`${SECRET_KIND_CN[s.kind]||s.kind||'凭据'}${s.redacted?' '+s.redacted:''}`);
    return `来源：${src}${tp}${list.length?' · 检出 '+list.join('、'):''}`;
  }
  if(rid === 'SEC-01') return `来源：${SOURCE_CN[ev.source]||'外部工具返回'}${ev.tool?`（工具 ${TOOL_CN[String(ev.tool).toLowerCase()]||ev.tool}）`:''} · 检出疑似提示词注入`;
  if(rid === 'BHV-02'){
    const tools = ev.declared && Array.isArray(ev.declared.tools) ? ev.declared.tools : [];
    return `工具「${tools[0]||'同一工具'}」连续重复调用 ${tools.length||ev.independent?.cycles||'多'} 次`;
  }
  if(rid === 'MDL-01' || rid === 'MDL-02'){
    return `请求模型 ${ev.declared?.requested_model||ev.requested_model||'?'}，实际响应 ${ev.declared?.served_model||ev.served_model||'?'}`;
  }
  if(ev.tool) return `相关工具：${TOOL_CN[String(ev.tool).toLowerCase()] || ev.tool}`;
  return '';
}
function groupAlertsByRule(events){
  const map = new Map();
  for(const e of events){
    const key = e.rule_id || 'UNKNOWN';
    if(!map.has(key)) map.set(key, { rule_id:key, level:e.level, action_taken:e.action_taken, items:[] });
    const g = map.get(key);
    g.items.push(e);
    if(e.level === 'CRITICAL') g.level = 'CRITICAL';
    else if(e.level === 'HIGH' && g.level !== 'CRITICAL') g.level = 'HIGH';
  }
  return [...map.values()];
}
function isKeyTimelineStep(t){
  return Boolean(t && (t.type==='progress' || t.type==='tool_blocked' || (t.security_flags&&t.security_flags.length) || (t.algorithms&&t.algorithms.length) || (t.preview&&String(t.preview).trim()) || (t.target&&String(t.target).trim())));
}

async function fetchSessions(){
  const res = await fetch('/api/sessions');
  const data = await res.json();
  const allList = data.sessions || [];
  const primaryList = allList.filter(s => s.session_kind !== 'subagent');
  document.getElementById('tabPrimary').textContent = `仅看主对话 (${primaryList.length})`;
  document.getElementById('tabAll').textContent = `全部含后台 (${allList.length})`;
  document.getElementById('sessCountLabel').textContent = `共 ${allList.length} 条`;
  const visible = (filterMode === 'primary' && primaryList.length > 0) ? primaryList : allList;
  const el = document.getElementById('sessionList');
  if(!visible.length){
    el.innerHTML = '<div class="empty">暂无会话。点击顶部「一键接入任意 Agent」接入你的 Agent 或中转站即可自动开始审计。</div>';
    return;
  }
  if(!selectedId || !visible.some(s=>s.session_id===selectedId)) selectedId = visible[0].session_id;
  el.innerHTML = visible.map(s=>{
    const isSub = s.session_kind === 'subagent';
    const vInfo = s.verdict ? VERDICT_CN[s.verdict] : null;
    const alertStyle = (s.alert_count||0)>0 ? 'color:var(--crit);font-weight:600' : '';
    return `
      <div class="sess-item ${s.session_id===selectedId?'active':''}" title="完整会话 ID：${esc(s.session_id)}" onclick="selectSession('${esc(s.session_id)}')">
        <div class="sess-title">${esc(s.display_title||s.session_id)}</div>
        <div class="sess-row">
          <span>
            <span class="badge ${isSub?'b-subagent':'b-primary'}">${isSub?'后台子任务':'主对话'}</span>
            <span class="badge b-${esc(s.status)}" style="margin-left:4px">${esc(STATUS_CN[s.status]||s.status||'未知')}</span>
            ${vInfo ? `<span class="badge ${vInfo.cls}" style="margin-left:4px">${esc(vInfo.label)}</span>` : ''}
          </span>
          <span class="faint">${esc(fmtLocalTime(s.updated_at, false))}</span>
        </div>
        <div class="sess-meta">
          <span>${s.call_count||0}次对话</span>
          <span>${s.tool_count||0}次工具</span>
          <span style="${alertStyle}">${s.alert_count||0}条告警</span>
          <span class="sess-id-tag" style="margin-left:auto">${esc(s.short_id||'')}</span>
        </div>
      </div>`;
  }).join('');
  document.getElementById('syncTime').textContent = '已同步 ' + new Date().toLocaleTimeString();
  if(selectedId && currentView==='monitor') await loadDetail(selectedId);
}
async function selectSession(sid){ selectedId = sid; await fetchSessions(); }

async function loadDetail(sid){
  const res = await fetch('/api/session/' + encodeURIComponent(sid));
  if(!res.ok) return;
  const st = await res.json();
  document.getElementById('btnAutoJudge').disabled = false;
  const m = st.metrics || {}, g = st.guard_state || {}, sm = st.statistical_monitor || {}, sprt = sm.sprt || {}, cusum = sm.cusum || {};
  const ap = st.algorithm_profile || {}, actualAlgos = ap.actual_algorithms || [], unverified = ap.unverified_claimed_algorithms || [], paradigms = ap.agent_paradigms || [], insights = ap.insights || [];
  const events = st.events || [], timeline = (st.timeline || []).slice().reverse(), awj = st.awj;
  const groupedAlerts = groupAlertsByRule(events);
  const keyTimeline = timeline.filter(isKeyTimelineStep);
  const visibleTimeline = (timelineMode==='key' && keyTimeline.length>0) ? keyTimeline : timeline;

  const vKey = awj && awj.ok && awj.overall ? awj.overall.verdict : '';
  const vInfo = VERDICT_CN[vKey] || null;
  const sevCn = awj?.overall?.severity ? (SEVERITY_CN[awj.overall.severity]||awj.overall.severity) : '';
  const awjHtml = awj && awj.ok && vInfo
    ? `<span class="badge ${vInfo.cls}">深度审计：${esc(vInfo.label)}${sevCn?' · '+esc(sevCn):''}</span>
       <a class="report-link" target="_blank" href="/api/session/${encodeURIComponent(sid)}/report.html">打开完整审计报告 ↗</a>`
    : `<span class="faint">尚未运行离线证据链核验（点右上角按钮一键执行）</span>`;

  const bullets = [];
  if(events.length){
    const names = [...new Set(events.map(e=>(RULE_CN[e.rule_id]||{}).title||e.rule_id))].slice(0,4);
    bullets.push(`安全与运行防线检出 ${events.length} 条告警：${names.join('、')}${(g.secrets_redacted_total||0)>0?`（已脱敏 ${g.secrets_redacted_total} 处凭据）`:''}。`);
  } else bullets.push('安全与运行防线零告警，未发现提示词注入、凭据泄露或模型掉包。');
  if(ap.method_consistency_ok===false && unverified.length) bullets.push(`方法论冲突：声称使用了「${unverified.map(a=>a.name).join('、')}」，但实跑代码中未检出。`);
  else if(actualAlgos.length) bullets.push(`算法实跑一致：共识别 ${actualAlgos.length} 项真实算法或方法。`);
  if(vInfo) bullets.push(`证据链深度核验结论：${vInfo.label}（${vKey}）—— ${vInfo.desc}。`);
  else bullets.push('可点击右上角「一键运行深度证据链审计」，核验回复中的数字与引用是否可溯源。');

  let execLevel = 'ok', execHead = '✅ 本次任务整体健康：运行安全、算法一致、未发现异常';
  if(g.quarantined || vKey==='FAILED' || (m.critical_count||0)>0 || ap.method_consistency_ok===false){ execLevel='bad'; execHead='❌ 发现高风险项或真实性冲突，建议优先排查下方标红条目'; }
  else if(events.length>0 || vKey==='UNVERIFIABLE' || vKey==='PARTIAL'){ execLevel='warn'; execHead='⚠️ 发现一般风险提醒或待人工复核项'; }

  const driftBadge = sm.status==='triggered' ? {cls:'b-bad',text:'检测到异常漂移'} : (sm.status==='watching' ? {cls:'b-warn',text:'轻度波动观察中'} : {cls:'b-ok',text:'基线稳定'});
  const driftPlain = sm.status==='triggered' ? (sm.summary||'检测到模型掉包或计费异常漂移，建议检查上游中转站。') : `已连续监测 ${sprt.n_obs??0} 次模型调用，未发现模型掉包或计费异常漂移。`;
  const fmtHp = hp => { const ks = Object.keys(hp||{}); return ks.length ? ' · '+ks.slice(0,4).map(k=>`${k}=${JSON.stringify(hp[k])}`).join(', ') : ''; };

  document.getElementById('detailPane').innerHTML = `
    <div class="hero">
      <div style="flex:1 1 420px;min-width:260px">
        <div class="hero-title">
          <span>${esc(st.display_title||st.session_id)}</span>
          <span class="badge ${st.session_kind==='subagent'?'b-subagent':'b-primary'}">${st.session_kind==='subagent'?'后台子任务':'主对话'}</span>
          <span class="badge b-${esc(st.status)}">${esc(STATUS_CN[st.status]||st.status||'未知')}</span>
        </div>
        ${st.task_summary ? `<div class="hero-summary"><strong>任务内容：</strong>${esc(st.task_summary)}</div>` : ''}
        <div class="hero-meta">
          <span>来源客户端：${esc(st.agent_id||'通用 Agent')}</span>
          <span>更新时间：${esc(fmtLocalTime(st.updated_at, true)||'未知')}</span>
          <span>脱敏：${g.storage_redaction_enabled!==false?((g.secrets_redacted_total||0)>0?`已脱敏 ${g.secrets_redacted_total} 处凭据`:'自动脱敏已开启'):'关闭'}</span>
          <span class="mono" title="完整 ID：${esc(st.session_id)}">编号：${esc(st.short_id||st.session_id)}</span>
        </div>
      </div>
      <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">${awjHtml}</div>
    </div>

    <div class="exec-banner ${execLevel}">
      <div class="exec-headline">${esc(execHead)}</div>
      <ul class="exec-list">${bullets.map(b=>`<li>${esc(b)}</li>`).join('')}</ul>
    </div>

    <div class="kpis">
      <div class="kpi"><div class="label">对话 / 工具调用</div><div class="val">${m.call_count||0} / ${m.tool_count||0}</div><div class="sub">模型回复与工具累计次数</div></div>
      <div class="kpi"><div class="label">增量 Token 消耗</div><div class="val">${(m.tokens_spent||0).toLocaleString()}</div><div class="sub">已排除缓存重复计量</div></div>
      <div class="kpi"><div class="label">安全与运行告警</div><div class="val" style="color:${(m.alert_count||0)>0?'var(--crit)':'var(--text)'}">${m.alert_count||0} <span style="font-size:13px;color:var(--muted)">/ 严重 ${m.critical_count||0}</span></div><div class="sub">SEC / BHV / MDL / QTA</div></div>
      <div class="kpi"><div class="label">实跑算法 / 范式</div><div class="val">${actualAlgos.length} / ${paradigms.length}</div><div class="sub">${ap.method_consistency_ok!==false?'声称与代码一致':'存在声称冲突'}</div></div>
      <div class="kpi"><div class="label">护栏状态</div><div class="val" style="font-size:18px;color:${g.quarantined?'var(--crit)':'var(--ok)'}">${g.quarantined?'已隔离':'正常运行'}</div><div class="sub">${g.enforce?'高危执行前阻断':'仅监测告警'}</div></div>
    </div>

    <div class="grid2">
      <div class="card">
        <h2>安全防线与运行告警（${events.length}） <span class="badge ${events.length?'b-bad':'b-ok'}">${events.length?`${groupedAlerts.length} 类 / 共 ${events.length} 条`:'零告警'}</span></h2>
        ${groupedAlerts.length ? groupedAlerts.map(grp=>{
          const info = RULE_CN[grp.rule_id] || { title:grp.rule_id, desc:'检出异常安全或行为信号' };
          const isWarn = grp.level==='WARN' || grp.level==='LOW' || grp.level==='MEDIUM';
          const lines = grp.items.map(summarizeAlertEvidence).filter(Boolean);
          return `<div class="alert-card ${isWarn?'warn':''}">
            <div class="alert-top"><span><strong>${esc(info.title)}</strong> <span class="mono muted">(${esc(grp.rule_id)})${grp.items.length>1?` · 共 ${grp.items.length} 次`:''}</span></span><span class="badge b-${esc(grp.level)}">${esc(SEVERITY_CN[grp.level]||grp.level)}</span></div>
            <div class="alert-desc">${esc(info.desc)}</div>
            ${lines.length?`<ul class="alert-hits">${lines.map(l=>`<li>${esc(l)}</li>`).join('')}</ul>`:''}
            <div class="alert-action">处置措施：${esc(fmtActions(grp.action_taken))}</div>
            <details class="tech"><summary>查看原始技术证据（${grp.items.length} 条）</summary><pre>${esc(JSON.stringify(grp.items.map(i=>i.evidence||{}),null,2))}</pre></details>
          </div>`;
        }).join('') : '<div class="empty">当前任务运行安全，零告警</div>'}
      </div>

      <div class="card">
        <h2>算法与求解方法画像 <span class="badge ${ap.method_consistency_ok!==false?'b-ok':'b-bad'}">${ap.method_consistency_ok!==false?'声称与代码一致':'发现声称冲突'}</span></h2>
        <div class="sec-sub">代码与工具中实际检出的算法（含超参数）：</div>
        <div style="margin-bottom:10px">${actualAlgos.length ? actualAlgos.map(a=>`<span class="algo-chip"><strong>${esc(a.name)}</strong><span class="cat">${esc(CAT_CN[a.category]||a.category)} · ${Math.round((a.confidence||0.8)*100)}%${esc(fmtHp(a.hyperparams))}</span></span>`).join('') : '<span class="muted">暂未检测到特定建模或经典算法</span>'}</div>
        ${unverified.length ? `<div class="sec-sub" style="color:var(--crit)">⚠ 声称使用但实跑未检出：</div><div style="margin-bottom:10px">${unverified.map(a=>`<span class="algo-chip mismatch">${esc(a.name)}</span>`).join('')}</div>` : ''}
        ${paradigms.length ? `<div class="sec-sub">推断的 Agent 执行范式：</div><div style="margin-bottom:10px">${paradigms.map(p=>`<span class="algo-chip" style="border-color:var(--accent)"><strong>${esc(PARADIGM_CN[p.paradigm_id]||p.name)}</strong><span class="cat">${Math.round((p.confidence||0.8)*100)}%</span></span>`).join('')}</div>` : ''}
        ${insights.length ? `<div class="sec-sub">工程风险与方法论诊断：</div>${insights.map(ins=>`<div class="alert-card ${ins.level==='HIGH'?'':'warn'}" style="margin-bottom:6px"><div class="alert-top"><strong>${ins.level==='HIGH'?'高风险工程缺陷':'提醒'}</strong><span class="badge b-${esc(ins.level)}">${esc(SEVERITY_CN[ins.level]||ins.level)}</span></div><div class="alert-desc">${esc(ins.message)}</div></div>`).join('')}` : ''}
      </div>
    </div>

    <div class="card" style="margin-top:16px">
      <h2>模型稳定性与计费漂移监测（SPRT / CUSUM） <span class="badge ${driftBadge.cls}">${esc(driftBadge.text)}</span></h2>
      <div style="font-size:13.5px;margin-bottom:6px">${esc(driftPlain)}</div>
      <div class="faint mono">SPRT=${esc(sprt.decision||'continue')}（LLR=${sprt.llr??0} / 上界=${sprt.upper_bound??'-'}，异常 ${sprt.n_anomalies??0}/${sprt.n_obs??0}） · CUSUM=${cusum.triggered?'已触发':'正常'}（score=${cusum.max_score??0} / 阈值=${cusum.threshold_h??0.5}）</div>
    </div>

    <div class="card">
      <h2><span>执行轨迹时间线（最新在上）</span>
        <span class="tl-filter">
          <button class="${timelineMode==='key'?'active':''}" onclick="setTimelineMode('key')">仅看关键节点 (${keyTimeline.length})</button>
          <button class="${timelineMode==='all'?'active':''}" onclick="setTimelineMode('all')">全部步骤 (${timeline.length})</button>
        </span>
      </h2>
      ${visibleTimeline.length ? visibleTimeline.map(t=>{
        const tm = { llm_call:'模型回复', tool_call:'工具调用', progress:'进度里程碑', tool_blocked:'高危拦截' };
        const toolLabel = t.tool ? (TOOL_CN[String(t.tool).toLowerCase()]?`${TOOL_CN[String(t.tool).toLowerCase()]} (${t.tool})`:t.tool) : (t.kind?(KIND_CN[t.kind]||t.kind):(t.served_model||''));
        const algosCn = (t.algorithms||[]).map(id=>ALGO_CN[id]||id);
        const sigsCn = (t.security_flags||[]).map(id=>SIGNAL_CN[id]||id);
        return `<div class="timeline-item ${t.type==='progress'?'prog':((t.security_flags&&t.security_flags.length)||t.type==='tool_blocked'?'sec':'')}">
          <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap"><strong>#${t.seq} ${esc(tm[t.type]||t.type)}${toolLabel?' · '+esc(toolLabel):''}${t.target?' · '+esc(t.target):''}</strong><span class="faint mono">${esc(fmtLocalTime(t.ts,true))}</span></div>
          ${algosCn.length?`<div class="faint" style="margin-top:4px;color:var(--accent)">识别到算法：${esc(algosCn.join('、'))}</div>`:''}
          ${sigsCn.length?`<div class="faint" style="margin-top:4px;color:var(--crit)">安全信号：${esc(sigsCn.join('、'))}</div>`:''}
          ${t.preview&&t.preview!==t.target?`<div class="muted" style="margin-top:4px;font-size:12.5px">${esc(t.preview)}</div>`:''}
        </div>`;
      }).join('') : '<div class="empty">暂无轨迹记录</div>'}
    </div>
  `;
}

async function triggerAutoJudge(){
  if(!selectedId) return;
  const btn = document.getElementById('btnAutoJudge');
  btn.disabled = true; btn.textContent = '正在执行深度审计...';
  try{
    await fetch('/api/session/' + encodeURIComponent(selectedId) + '/auto-judge', {method:'POST'});
    await loadDetail(selectedId);
  } finally {
    btn.disabled = false; btn.textContent = '一键运行深度证据链审计';
  }
}

async function loadRelays(){
  document.getElementById('proxyBaseCode').textContent = ORIGIN + '/v1';
  const res = await fetch('/api/relays/health');
  const data = await res.json();
  const rows = data.relays || [];
  const tbl = document.getElementById('relayTable');
  if(!rows.length){ tbl.innerHTML = '<tbody><tr><td class="empty">暂无中转站配置</td></tr></tbody>'; return; }
  tbl.innerHTML = `<thead><tr>
    <th>中转站 / 通道</th><th>专属代理入口（填入 Agent BASE_URL）</th><th>诚实度评级</th><th>调用数</th><th>模型掉包率</th><th>Token 偏差</th><th>平均/P95 首字延迟</th><th>操作</th>
  </tr></thead><tbody>${rows.map(r=>{
    const proxyUrl = `${ORIGIN}/relay/${r.relay_id}/v1`;
    return `<tr>
      <td><strong>${esc(r.name)}</strong> ${r.is_default?'<span class="badge b-primary">默认</span>':''}<div class="faint mono">${esc(r.base_url||'动态路由')}</div></td>
      <td><code class="mono">${esc(proxyUrl)}</code> <button style="padding:3px 7px;font-size:11px" onclick="copyText('${esc(proxyUrl)}',this)">复制</button></td>
      <td><span class="badge b-${esc(r.grade_level)}">${esc(r.honesty_grade)}</span></td>
      <td class="mono">${r.total_calls}</td>
      <td class="mono" style="color:${r.model_mismatch_rate_pct>0?'var(--crit)':'inherit'}">${r.model_mismatch_rate_pct}% (${r.model_mismatches})</td>
      <td class="mono">${r.avg_token_deviation_pct!==null?r.avg_token_deviation_pct+'%':'—'}</td>
      <td class="mono">${r.avg_ttft_ms!==null?`${r.avg_ttft_ms} / ${r.p95_ttft_ms} ms`:'—'}</td>
      <td style="white-space:nowrap">
        ${r.base_url && !r.is_default ? `<button style="padding:4px 8px;font-size:12px" onclick="setDefaultRelay('${esc(r.relay_id)}')">设为默认</button>` : ''}
        ${r.base_url ? `<button class="danger" style="padding:4px 8px;font-size:12px;margin-left:4px" onclick="deleteRelay('${esc(r.relay_id)}')">删除</button>` : ''}
      </td>
    </tr>`;
  }).join('')}</tbody>`;
}

async function saveRelay(){
  const msg = document.getElementById('relayFormMsg');
  const payload = {
    id: document.getElementById('rId').value.trim(),
    name: document.getElementById('rName').value.trim(),
    base_url: document.getElementById('rUrl').value.trim(),
    protocol: document.getElementById('rProto').value,
    notes: document.getElementById('rNotes').value.trim(),
    is_default: document.getElementById('rDefault').checked,
  };
  const res = await fetch('/api/relays', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload) });
  const data = await res.json();
  if(!res.ok || !data.ok){ msg.textContent = '保存失败：' + (data.error || res.status); msg.style.color = 'var(--crit)'; return; }
  msg.textContent = '已保存并即时生效 ✓'; msg.style.color = 'var(--ok)';
  await loadRelays();
}
async function setDefaultRelay(id){ await fetch('/api/relays/'+encodeURIComponent(id)+'/default',{method:'POST'}); await loadRelays(); }
async function deleteRelay(id){ await fetch('/api/relays/'+encodeURIComponent(id),{method:'DELETE'}); await loadRelays(); }

function renderOnboarding(){
  const cards = [
    {
      title: '1. Claude Code（Anthropic 协议中转透明审计）',
      desc: '把 ANTHROPIC_BASE_URL 指向本软件（支持官方 Anthropic 或任意 Claude 中转站），零改动实时监控工具调用、凭据脱敏与掉包：',
      code: `# PowerShell\n$env:ANTHROPIC_BASE_URL="${ORIGIN}/relay/anthropic"\n# 或指向你自定义的 Claude 中转站 ID：\n# $env:ANTHROPIC_BASE_URL="${ORIGIN}/relay/my-relay"\nclaude`,
    },
    {
      title: '2. Cursor / Cline / Windsurf / Codex / ChatBox（OpenAI 兼容）',
      desc: '在客户端设置中将 OpenAI Base URL 改为以下地址，API Key 照填你原来的 Key（透传不落盘）：',
      code: `# 使用控制台里设为「默认」的中转站：\n${ORIGIN}/v1\n\n# 或显式指定某一个中转站 ID（适合多中转站横向对比体检）：\n${ORIGIN}/relay/deepseek/v1\n${ORIGIN}/relay/local-relay/v1`,
    },
    {
      title: '3. 标准 MCP 服务器（让 Claude Code / Cursor / Antigravity / 任意 Agent 直接调用）',
      desc: '支持本地 stdio 直连或 Streamable HTTP 远程调用，暴露 6 个原生审计与安全闸门工具：',
      code: `// 方式 A：本地 stdio MCP（写入 mcp.json / claude_desktop_config.json）\n{\n  "mcpServers": {\n    "agent-work-judge": {\n      "command": "python",\n      "args": ["-m", "awj_studio", "mcp"]\n    }\n  }\n}\n\n// 方式 B：Streamable HTTP MCP 端点（适合远程 Agent / 容器）\n${ORIGIN}/mcp`,
    },
    {
      title: '4. Python OpenAI / Anthropic SDK & One-API / New-API 串联',
      desc: '任何自研 Agent（LangGraph / AutoGen / CrewAI）只需改 base_url，并可选带 X-AWJ-Session 归组会话：',
      code: `from openai import OpenAI\n\nclient = OpenAI(\n    base_url="${ORIGIN}/v1",\n    api_key="YOUR_UPSTREAM_OR_RELAY_KEY",\n    default_headers={\n        "X-AWJ-Session": "risk-model-exp-01",\n        "X-AWJ-Title": "Risk-Model-Audit-01",\n    },\n)`,
    },
  ];
  document.getElementById('onboardCards').innerHTML = cards.map((c, idx)=>`
    <div class="card" style="margin-bottom:0">
      <div class="copy-row"><strong>${esc(c.title)}</strong><button style="padding:4px 9px;font-size:12px" id="cpBtn${idx}">一键复制</button></div>
      <div class="muted" style="font-size:12.5px;margin-bottom:8px">${esc(c.desc)}</div>
      <pre class="code-box" id="cpCode${idx}">${esc(c.code)}</pre>
    </div>`).join('');
  cards.forEach((c, idx)=>{
    document.getElementById('cpBtn'+idx).onclick = function(){ copyText(c.code, this); };
  });
}

let inFlight = false;
async function pollTick(){
  if(!polling || document.hidden || inFlight || currentView!=='monitor') return;
  inFlight = true;
  try { await fetchSessions(); } finally { inFlight = false; }
}
fetchSessions();
setInterval(pollTick, 2000);
document.addEventListener('visibilitychange', ()=>{ if(!document.hidden && polling && currentView==='monitor') pollTick(); });
</script>
</body>
</html>
"""
