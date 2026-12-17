"""Single-provider, explicit live mode. Only this module opens an outbound connection."""
import copy
import getpass
import http.client
import json
import warnings
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

from . import db
from .privacy import contains_credential

MODEL = "glm-4.7-flash"
# Only models whose standard input and output are listed as free on BigModel.
FALLBACKS = ("glm-4-flash-250414", "glm-4.6v-flash")
MODELS = (MODEL,) + FALLBACKS
BUSY_CODES = {"1305"}
URL = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
FIXTURE = db.ROOT / "reports" / "glm-calls.jsonl"
ROLES = {"Supervisor", "GLMExtractAgent", "SemanticVerifier", "ConflictArbiter", "QueryPlanner"}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class ModelError(RuntimeError):
    """A sanitized, terminal failure. Never include an HTTP request or its headers."""


def credential():
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            key = getpass.getpass("智谱 API Key（本次运行，输入隐藏）: ").strip()
        except (getpass.GetPassWarning, EOFError) as exc:
            raise ValueError("无法隐藏输入，请在交互终端手动输入智谱 API Key") from exc
    if not key or not key.isascii() or any(ch.isspace() for ch in key):
        raise ValueError("请提供有效的智谱标准 API 密钥")
    return key


def _send(key, body):
    req = urllib.request.Request(URL, db.dump(body).encode(), headers={
        "Content-Type": "application/json", "Authorization": "Bearer " + key})
    with urllib.request.build_opener(NoRedirect()).open(req, timeout=30) as response:
        return json.load(response)


def _fingerprint(role, task, body):
    return db.sha([role, task, body])


def _load(path):
    index = {}
    with Path(path).open(encoding="utf-8") as file:
        for line in file:
            rec = json.loads(line)
            if rec["status"] != "ok":
                continue
            body = rec["request"]
            if (body["model"] not in MODELS or rec.get("returned_model") != body["model"]
                    or rec.get("model") != body["model"]):
                raise ValueError("回放模型不匹配")
            fp = _fingerprint(rec["role"], rec["task"], body)
            if fp != rec["fingerprint"] or db.sha(rec["response"]) != rec["response_sha256"]:
                raise ValueError("回放记录校验失败")
            # Cache identity is the original logical request, regardless of which
            # whitelisted model actually produced the successful response.
            logical = _fingerprint(rec["role"], rec["task"], dict(body, model=MODEL))
            index.setdefault(logical, []).append(rec)
    return index


class Client:
    """Only a busy response enables failover. Credentials and endpoint stay fixed."""
    def __init__(self, mode, *, key=None, trace=None, fixture=FIXTURE, resume=None, retries=None,
                 private=False, probe_model=None):
        if mode not in ("llm", "replay") or (mode == "llm" and not key):
            raise ValueError("在线模式需要密钥，回放模式需要记录")
        self.mode = mode
        if probe_model is not None and (mode != "llm" or resume or probe_model not in MODELS):
            raise ValueError("单模型探针仅允许在线使用白名单模型")
        self.probe_model = probe_model
        self.model = probe_model or MODEL
        self._key = key if mode == "llm" else None
        self.calls = []
        self.private = private
        self.trace = Path(trace) if trace else None
        self._index = _load(fixture) if mode == "replay" else (_load(resume) if resume else {})
        self._lock = threading.Lock()
        self.retries = retries if retries is not None else (0 if probe_model else 7)
        if self.trace:
            self.trace.parent.mkdir(parents=True, exist_ok=True)

    def _record(self, row):
        encoded = db.dump(row)
        if contains_credential(encoded, self._key):
            raise ModelError("密钥保护触发，已停止记录")
        if self.private:
            # Interactive questions, unlike public benchmark inputs, are never replay fixtures.
            row = {k: v for k, v in row.items() if k not in ("request", "response")}
            encoded = db.dump(row)
        if self.trace:
            with self.trace.open("a", encoding="utf-8") as f:
                f.write(encoded + "\n")
        self.calls.append(row)

    def ask(self, role, task, prompt, payload, *, max_tokens=800):
        if self.probe_model and role != "GLMExtractAgent":
            raise ValueError("单模型探针只验证抽取接口")
        if role not in ROLES or not 1 <= max_tokens <= 4096:
            raise ValueError("角色或生成预算不在允许范围")
        body = dict(model=MODEL, messages=[{"role": "system", "content": prompt},
                    {"role": "user", "content": db.dump(payload)}],
                    thinking={"type": "disabled"}, response_format={"type": "json_object"},
                    max_tokens=max_tokens, temperature=0.1)
        serialized = db.dump([task, body])
        if contains_credential(serialized, self._key):
            raise ModelError("请求疑似含密钥，已拒绝")
        with self._lock:
            return self._ask(role, task, body)

    def _ask(self, role, task, body):
        fp = _fingerprint(role, task, body)
        base = dict(role=role, task=task, model=MODEL, fingerprint=fp, request=body)
        if fp in self._index:
            records = self._index[fp]
            # A semantic retry can send identical evidence a second time.
            saved = records.pop(0) if len(records) > 1 else records[0]
            self._record(dict(saved, started=db.now(), attempt=1, cached=True,
                              tokens=0, usage={}, elapsed_ms=0, http=None))
            return copy.deepcopy(saved["response"])
        if self.mode == "replay":
            self._record(dict(base, started=db.now(), attempt=1, cached=False, tokens=0,
                              status="error", elapsed_ms=0, error="replay_miss"))
            raise ModelError("没有匹配的离线记录")
        slot = MODELS.index(self.model)
        for idx in range(self.retries + 1):
            requested = MODELS[slot]
            request = dict(body, model=requested)
            base.update(model=requested, request=request, fingerprint=_fingerprint(role, task, request))
            row = dict(base, started=db.now(), attempt=idx+1, cached=False, status="error",
                       error=None, tokens=None, http=None)
            started = time.monotonic()
            retryable, busy = True, False
            try:
                reply = _send(self._key, request)
                row["http"] = 200
                if not isinstance(reply, dict):
                    raise ValueError()
                usage = reply.get("usage") or {}
                row["usage"] = {k: usage[k] for k in ("prompt_tokens", "completion_tokens", "total_tokens")
                                if type(usage.get(k)) is int}
                row["tokens"] = row["usage"].get("total_tokens")
                if reply.get("model") != requested:
                    retryable = False
                    raise ValueError()
                row["returned_model"] = requested
                choice = reply["choices"][0]
                if choice["finish_reason"] != "stop":
                    raise ValueError()
                result = json.loads(choice["message"]["content"])
                if not isinstance(result, dict):
                    raise ValueError()
                row.update(status="ok", response=result, response_sha256=db.sha(result))
            except urllib.error.HTTPError as exc:
                row.update(http=exc.code, error=f"HTTP {exc.code}")
                retryable = exc.code in (408, 429, 500, 502, 503, 504)
                code = None
                try:
                    code = str(json.load(exc)["error"]["code"])
                    if code.isdigit():
                        row["error"] += " / " + code
                        if exc.code == 429:
                            retryable = code in BUSY_CODES or code == "1302"
                except (ValueError, KeyError, TypeError, OSError):
                    pass
                finally:
                    exc.close()
                busy = exc.code == 503 or (exc.code == 429 and (code is None or code in BUSY_CODES))
                if slot and (exc.code == 404 or exc.code == 400 and code in {"1211", "1212", "1221", "1222"}):
                    # An unavailable backup must not block another free backup.
                    busy = retryable = True
            except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
                row["error"] = type(exc).__name__
                if slot and isinstance(exc, (OSError, http.client.HTTPException)):
                    busy = True
            row["elapsed_ms"] = round((time.monotonic() - started) * 1000)
            self._record(row)
            if row["status"] == "ok":
                return copy.deepcopy(result)
            if idx == self.retries or not retryable:
                raise ModelError(f"{role} 调用失败，{row['error']}")
            if busy and self.probe_model:
                time.sleep(min(30, 5 * 2 ** idx))
                continue
            if busy:
                slot = (slot + 1) % len(MODELS)
            elif idx >= 2:
                raise ModelError(f"{role} 重试仍失败，{row['error']}")
            time.sleep(1 if busy and slot else min(30, 2 ** (idx+1)))


def public_calls(rows):
    fields = ("role", "task", "model", "elapsed_ms", "status", "attempt", "tokens", "error", "cached")
    return [{k: row.get(k) for k in fields} for row in rows]


def usage(rows):
    return dict(attempts=len(rows), successful=sum(r["status"] == "ok" for r in rows),
                retries=sum(r["attempt"] > 1 for r in rows), cached=sum(r["cached"] for r in rows),
                tokens=sum(r["tokens"] or 0 for r in rows),
                usage_missing=sum(r["tokens"] is None for r in rows),
                by_role=dict(Counter(r["role"] for r in rows)),
                by_model=dict(Counter(r["model"] for r in rows)),
                delivered_by=dict(Counter(r["model"] for r in rows if r["status"] == "ok")))
