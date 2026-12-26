#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""relays.py — 多中转站（上游 API 网关）配置管理与诚实度/性能体检引擎。

设计原则：
  - 默认透传下游客户端自带的 Authorization / x-api-key 请求头，不在磁盘明文保存密钥；
  - 支持配置多个中转站（One-API / New-API / LiteLLM / OpenRouter / DeepSeek / OpenAI / Anthropic / 自定义），
    可通过默认上游、URL 前缀 `/relay/<relay_id>/v1/...` 或请求头 `X-AWJ-Upstream` 动态路由；
  - 实时汇总每个中转站的模型掉包率（MDL-01/02）、Token 计量偏差（MDL-04）、SPRT/CUSUM 漂移与 TTFT/延迟指标。
"""
from __future__ import annotations

import json
import os
import re
import threading
import urllib.parse
from pathlib import Path

from . import bootstrap_paths

bootstrap_paths()
from rtdetect.config import load_config  # noqa: E402
from rtdetect.model_identity import ModelIdentityResolver  # noqa: E402
from rtdetect.store import RecordStore, _atomic_write_bytes, _lock_for  # noqa: E402

_RELAY_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,47}$")

DEFAULT_PRESETS: list[dict] = [
    {
        "id": "deepseek",
        "name": "DeepSeek 官方 API",
        "base_url": "https://api.deepseek.com",
        "protocol": "openai",
        "is_default": True,
        "notes": "OpenAI 兼容接口（deepseek-chat / deepseek-reasoner）",
    },
    {
        "id": "openai",
        "name": "OpenAI 官方 API",
        "base_url": "https://api.openai.com",
        "protocol": "openai",
        "is_default": False,
        "notes": "支持 /v1/chat/completions 与 /v1/responses",
    },
    {
        "id": "anthropic",
        "name": "Anthropic 官方 API (Claude)",
        "base_url": "https://api.anthropic.com",
        "protocol": "anthropic",
        "is_default": False,
        "notes": "支持 Claude Code / Anthropic Messages API (/v1/messages)",
    },
    {
        "id": "openrouter",
        "name": "OpenRouter 聚合中转",
        "base_url": "https://openrouter.ai/api",
        "protocol": "openai",
        "is_default": False,
        "notes": "多模型聚合路由（OpenAI 兼容格式）",
    },
    {
        "id": "local-relay",
        "name": "本地 One-API / New-API / LiteLLM 中转站",
        "base_url": "http://127.0.0.1:3000",
        "protocol": "auto",
        "is_default": False,
        "notes": "请按你的实际中转站地址修改 base_url（支持 http/https）",
    },
]


def sanitize_relay_id(raw: str) -> str:
    rid = str(raw or "").strip()
    if not _RELAY_ID_RE.match(rid):
        raise ValueError(f"非法中转站 ID：{rid!r}（仅允许字母/数字/._-，长度 1~48）")
    return rid


def normalize_base_url(url: str) -> str:
    cleaned = str(url or "").strip().rstrip("/")
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"非法上游地址：{url!r}（必须是 http:// 或 https:// URL）")
    # 去掉末尾多余的 /v1，转发时统一拼接路径
    if cleaned.lower().endswith("/v1"):
        cleaned = cleaned[:-3].rstrip("/")
    return cleaned


class RelayRegistry:
    """线程安全的多中转站配置仓库（持久化于 <data_dir>/relays.json）。"""

    def __init__(self, data_dir: str | Path, *, default_upstream: str | None = None) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.data_dir / "relays.json"
        self._lock = threading.RLock()
        self._env_upstream = (default_upstream or os.environ.get("AWJ_UPSTREAM_URL") or "").strip()
        if not self.path.is_file():
            self._init_defaults()
        elif self._env_upstream:
            # 启动参数显式指定 --upstream 时同步登记为默认中转站
            try:
                norm = normalize_base_url(self._env_upstream)
                self.upsert({
                    "id": "default-upstream",
                    "name": f"启动指定上游 ({urllib.parse.urlparse(norm).netloc})",
                    "base_url": norm,
                    "protocol": "auto",
                    "is_default": True,
                    "notes": "通过 --upstream 或 AWJ_UPSTREAM_URL 配置",
                })
            except ValueError:
                pass

    def _init_defaults(self) -> None:
        items = [dict(p) for p in DEFAULT_PRESETS]
        if self._env_upstream:
            try:
                norm = normalize_base_url(self._env_upstream)
                for it in items:
                    it["is_default"] = False
                items.insert(0, {
                    "id": "default-upstream",
                    "name": f"启动指定上游 ({urllib.parse.urlparse(norm).netloc})",
                    "base_url": norm,
                    "protocol": "auto",
                    "is_default": True,
                    "notes": "通过 --upstream 或 AWJ_UPSTREAM_URL 配置",
                })
            except ValueError:
                pass
        self._write(items)

    def _read(self) -> list[dict]:
        with self._lock:
            if not self.path.is_file():
                return [dict(p) for p in DEFAULT_PRESETS]
            try:
                raw = json.loads(self.path.read_bytes().decode("utf-8"))
                return raw if isinstance(raw, list) else []
            except Exception:
                return [dict(p) for p in DEFAULT_PRESETS]

    def _write(self, items: list[dict]) -> None:
        with self._lock:
            with _lock_for(self.path):
                payload = (json.dumps(items, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
                _atomic_write_bytes(self.path, payload)

    def list_relays(self) -> list[dict]:
        items = self._read()
        out = []
        for it in items:
            row = dict(it)
            # 若用户可选填了静态 api_key，返回给前端时强制脱敏
            if row.get("api_key"):
                k = str(row["api_key"])
                row["has_api_key"] = True
                row["api_key_masked"] = (k[:6] + "***" + k[-4:]) if len(k) > 12 else "***"
                row.pop("api_key", None)
            else:
                row["has_api_key"] = False
            out.append(row)
        return out

    def get_relay(self, relay_id: str) -> dict | None:
        rid = str(relay_id or "").strip()
        for it in self._read():
            if it.get("id") == rid:
                return dict(it)
        return None

    def get_default(self) -> dict | None:
        items = self._read()
        for it in items:
            if it.get("is_default"):
                return dict(it)
        return dict(items[0]) if items else None

    def upsert(self, payload: dict) -> dict:
        rid = sanitize_relay_id(payload.get("id") or "")
        base_url = normalize_base_url(payload.get("base_url") or "")
        protocol = str(payload.get("protocol") or "auto").strip().lower()
        if protocol not in ("openai", "anthropic", "auto"):
            raise ValueError("protocol 必须为 openai / anthropic / auto")
        name = str(payload.get("name") or rid).strip()[:64]
        notes = str(payload.get("notes") or "").strip()[:160]
        is_default = bool(payload.get("is_default", False))

        with self._lock:
            items = self._read()
            existing = next((it for it in items if it.get("id") == rid), None)
            api_key = str(payload.get("api_key") or "").strip()
            if not api_key and existing and existing.get("api_key") and not payload.get("clear_api_key"):
                api_key = str(existing["api_key"])
            record = {
                "id": rid,
                "name": name,
                "base_url": base_url,
                "protocol": protocol,
                "is_default": is_default,
                "notes": notes,
            }
            if api_key:
                record["api_key"] = api_key

            if is_default:
                for it in items:
                    it["is_default"] = False
            if existing is not None:
                items = [record if it.get("id") == rid else it for it in items]
            else:
                if not any(it.get("is_default") for it in items):
                    record["is_default"] = True
                items.append(record)
            self._write(items)
        return self.get_relay(rid) or record

    def delete(self, relay_id: str) -> bool:
        rid = sanitize_relay_id(relay_id)
        with self._lock:
            items = self._read()
            new_items = [it for it in items if it.get("id") != rid]
            if len(new_items) == len(items):
                return False
            if new_items and not any(it.get("is_default") for it in new_items):
                new_items[0]["is_default"] = True
            self._write(new_items)
            return True

    def set_default(self, relay_id: str) -> dict | None:
        rid = sanitize_relay_id(relay_id)
        with self._lock:
            items = self._read()
            found = None
            for it in items:
                it["is_default"] = (it.get("id") == rid)
                if it["is_default"]:
                    found = dict(it)
            if found is None:
                return None
            self._write(items)
            return found

    def resolve(
        self,
        *,
        relay_id: str | None = None,
        header_relay: str | None = None,
        header_url: str | None = None,
    ) -> tuple[str, str, str | None]:
        """按优先级解析目标上游，返回 (relay_label, base_url, optional_stored_api_key)。"""
        if header_url and header_url.strip():
            url = normalize_base_url(header_url.strip())
            host = urllib.parse.urlparse(url).netloc
            return f"custom:{host}", url, None
        target_id = (relay_id or header_relay or "").strip()
        if target_id:
            found = self.get_relay(target_id)
            if found is None:
                raise KeyError(f"未找到中转站配置：{target_id!r}")
            return found["id"], found["base_url"], found.get("api_key")
        default_relay = self.get_default()
        if default_relay is None:
            raise KeyError("尚未配置默认上游中转站，请在控制台「中转站体检与路由」或启动参数 --upstream 中配置。")
        return default_relay["id"], default_relay["base_url"], default_relay.get("api_key")


def compute_relay_health(runs_root: str | Path, registry: RelayRegistry | None = None) -> list[dict]:
    """跨全量录制会话聚合每个中转站/上游的诚实度与性能体检表。"""
    root = Path(runs_root)
    store = RecordStore(root)
    resolver = ModelIdentityResolver(load_config())
    buckets: dict[str, dict] = {}

    if registry is not None:
        for r in registry.list_relays():
            buckets[r["id"]] = {
                "relay_id": r["id"],
                "name": r.get("name") or r["id"],
                "base_url": r.get("base_url") or "",
                "protocol": r.get("protocol") or "auto",
                "is_default": bool(r.get("is_default")),
                "total_calls": 0,
                "error_calls": 0,
                "model_mismatches": 0,
                "ttfts": [],
                "latencies": [],
                "token_devs": [],
                "sprt_triggered": 0,
                "cusum_triggered": 0,
                "sessions": set(),
            }

    if root.is_dir():
        for child in sorted(root.iterdir()):
            if not child.is_dir() or child.name.startswith("__"):
                continue
            sid = child.name
            calls = store.read_calls(sid)
            if not calls:
                continue
            st_file = child / "live_state.json"
            st = {}
            if st_file.is_file():
                try:
                    st = json.loads(st_file.read_bytes().decode("utf-8"))
                except Exception:
                    st = {}
            sm = st.get("statistical_monitor") or {}
            sprt_hit = (sm.get("sprt") or {}).get("decision") == "accept_h1"
            cusum_hit = bool((sm.get("cusum") or {}).get("triggered"))
            session_relays: set[str] = set()

            for rec in calls:
                provider = str(rec.get("upstream_provider") or "direct").strip() or "direct"
                session_relays.add(provider)
                b = buckets.setdefault(provider, {
                    "relay_id": provider,
                    "name": provider,
                    "base_url": "",
                    "protocol": "auto",
                    "is_default": False,
                    "total_calls": 0,
                    "error_calls": 0,
                    "model_mismatches": 0,
                    "ttfts": [],
                    "latencies": [],
                    "token_devs": [],
                    "sprt_triggered": 0,
                    "cusum_triggered": 0,
                    "sessions": set(),
                })
                b["total_calls"] += 1
                b["sessions"].add(sid)
                status = rec.get("status")
                if rec.get("error_code") or (isinstance(status, int) and status >= 400):
                    b["error_calls"] += 1
                if isinstance(rec.get("ttft_ms"), (int, float)) and rec["ttft_ms"] >= 0:
                    b["ttfts"].append(float(rec["ttft_ms"]))
                if isinstance(rec.get("latency_ms"), (int, float)) and rec["latency_ms"] >= 0:
                    b["latencies"].append(float(rec["latency_ms"]))
                ev = rec.get("evidence") if isinstance(rec.get("evidence"), dict) else {}
                req_raw = ev.get("requested_model_raw") if "requested_model_raw" in ev else rec.get("requested_model")
                srv_raw = ev.get("response_model") or rec.get("served_model")
                req_id = resolver.resolve(req_raw)
                srv_id = resolver.resolve(srv_raw)
                if req_id.resolved and srv_id.resolved:
                    if req_id.family != srv_id.family or (req_id.version and srv_id.version and req_id.version != srv_id.version):
                        b["model_mismatches"] += 1
                else:
                    req_m = str(req_raw or "").strip().lower()
                    srv_m = str(srv_raw or "").strip().lower()
                    if req_m and srv_m and req_m != srv_m:
                        b["model_mismatches"] += 1
                est_p = rec.get("est_prompt_tokens")
                est_c = rec.get("est_completion_tokens")
                tot = rec.get("total_tokens")
                if est_p is not None and est_c is not None and tot is not None:
                    est_tot = int(est_p) + int(est_c)
                    if est_tot > 0:
                        b["token_devs"].append((float(tot) - float(est_tot)) / float(est_tot))

            for provider in session_relays:
                if sprt_hit:
                    buckets[provider]["sprt_triggered"] += 1
                if cusum_hit:
                    buckets[provider]["cusum_triggered"] += 1

    report: list[dict] = []
    for b in buckets.values():
        n = b["total_calls"]
        mismatch_rate = round((b["model_mismatches"] / n) * 100.0, 2) if n else 0.0
        err_rate = round((b["error_calls"] / n) * 100.0, 2) if n else 0.0
        avg_ttft = round(sum(b["ttfts"]) / len(b["ttfts"]), 1) if b["ttfts"] else None
        sorted_ttfts = sorted(b["ttfts"])
        p95_ttft = round(sorted_ttfts[min(len(sorted_ttfts) - 1, int(len(sorted_ttfts) * 0.95))], 1) if sorted_ttfts else None
        avg_lat = round(sum(b["latencies"]) / len(b["latencies"]), 1) if b["latencies"] else None
        avg_dev = round((sum(b["token_devs"]) / len(b["token_devs"])) * 100.0, 2) if b["token_devs"] else None

        if n == 0:
            grade, grade_level = "待测（暂无流量）", "idle"
        elif b["sprt_triggered"] > 0 or mismatch_rate >= 10.0 or (avg_dev is not None and abs(avg_dev) >= 20.0):
            grade, grade_level = "D · 高风险（疑似掉包/严重虚报）", "bad"
        elif b["cusum_triggered"] > 0 or mismatch_rate > 0 or err_rate >= 10.0 or (avg_dev is not None and abs(avg_dev) >= 12.0):
            grade, grade_level = "B · 存在波动（建议持续观察）", "warn"
        else:
            grade, grade_level = "A · 稳定诚实", "ok"

        report.append({
            "relay_id": b["relay_id"],
            "name": b["name"],
            "base_url": b["base_url"],
            "protocol": b["protocol"],
            "is_default": b["is_default"],
            "session_count": len(b["sessions"]),
            "total_calls": n,
            "error_rate_pct": err_rate,
            "model_mismatches": b["model_mismatches"],
            "model_mismatch_rate_pct": mismatch_rate,
            "avg_ttft_ms": avg_ttft,
            "p95_ttft_ms": p95_ttft,
            "avg_latency_ms": avg_lat,
            "avg_token_deviation_pct": avg_dev,
            "sprt_triggered_sessions": b["sprt_triggered"],
            "cusum_triggered_sessions": b["cusum_triggered"],
            "honesty_grade": grade,
            "grade_level": grade_level,
        })

    report.sort(key=lambda r: (0 if r["is_default"] else 1, -r["total_calls"], r["relay_id"]))
    return report
