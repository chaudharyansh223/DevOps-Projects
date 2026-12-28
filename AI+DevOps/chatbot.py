"""Zero-dependency HTTP web server chatbot for a locally running LLM (Docker-ready).

All configuration is hardcoded directly inside this file (no env vars, no .env).

Listens on 0.0.0.0:8000 and serves:
  - GET  /       : Browser chat UI
  - GET  /health : JSON status of the web server and LLM connection
  - POST /chat   : Send a chat message {"message": "...", "session_id": "..."}
  - POST /clear  : Clear conversation history {"session_id": "..."}

Supports:
  - openai : OpenAI-compatible servers (Ollama /v1, LM Studio, vLLM, llama.cpp, LocalAI)
  - ollama : Native Ollama API (/api/chat, /api/tags)
  - custom : Any custom HTTP server (e.g., FastAPI / Flask returning JSON)
  - auto   : Automatically detects openai vs. ollama on LLM_BASE_URL
             and selects the first available model if LLM_MODEL is empty.
"""

from __future__ import annotations

import json
import signal
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple


# =====================================================================
# CONFIGURATION (hardcoded — no environment variables required)
# =====================================================================

# Chatbot HTTP web server bind address (for Docker port mapping "8000:8000")
SERVER_HOST = "0.0.0.0"
SERVER_PORT = 8000

# Where the LLM service is running in Docker Compose.
LLM_BASE_URL = "http://ollama:11434"

# API mode: "ollama" (native /api/chat and /api/tags)
LLM_MODE = "ollama"

# Model served by Ollama
LLM_MODEL = "llama3.2:1b"

# Optional API key (not needed for local LLMs)
LLM_API_KEY = ""

# Request timeout in seconds (generous for local CPU/GPU inference)
LLM_TIMEOUT = 300.0

# Assistant system prompt
LLM_SYSTEM_PROMPT = "You are a helpful assistant."

# Optional generation settings (leave as None to use LLM server defaults)
LLM_TEMPERATURE: Optional[float] = None
LLM_MAX_TOKENS: Optional[int] = None

# Only used when LLM_MODE = "custom" (custom Flask/FastAPI JSON endpoint)
LLM_CUSTOM_PATH = "/chat"
LLM_REQUEST_FIELD = "prompt"
LLM_RESPONSE_FIELD = "response"

# =====================================================================

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
VALID_MODES = ("auto", "openai", "ollama", "custom")


CHAT_UI_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Local LLM Chatbot</title>
  <style>
    :root {
      --bg: #0f1117;
      --surface: #171a23;
      --surface-2: #1f2430;
      --border: #2a3142;
      --text: #e6e9f0;
      --muted: #94a0b8;
      --accent: #4f8cff;
      --accent-hover: #3b78eb;
      --user-bg: #244885;
      --ok: #2ecc71;
      --warn: #f39c12;
      --err: #ff5c6c;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      height: 100dvh;
      display: flex;
      justify-content: center;
    }
    .app {
      width: 100%;
      max-width: 880px;
      height: 100dvh;
      display: flex;
      flex-direction: column;
      background: var(--surface);
      border-left: 1px solid var(--border);
      border-right: 1px solid var(--border);
    }
    header {
      padding: 14px 18px;
      border-bottom: 1px solid var(--border);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      background: var(--surface-2);
    }
    .title-group h1 { font-size: 16px; font-weight: 600; }
    .status {
      margin-top: 4px;
      font-size: 12px;
      color: var(--muted);
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
    }
    .dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--warn);
      display: inline-block;
    }
    .dot.ok { background: var(--ok); }
    .dot.err { background: var(--err); }
    button {
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      padding: 7px 12px;
      border-radius: 8px;
      font-size: 13px;
      cursor: pointer;
    }
    button:hover:not(:disabled) { background: #262c3b; }
    button:disabled { opacity: 0.55; cursor: not-allowed; }
    #messages {
      flex: 1;
      overflow-y: auto;
      padding: 18px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    .empty {
      margin: auto;
      text-align: center;
      color: var(--muted);
      font-size: 14px;
      max-width: 420px;
      line-height: 1.5;
    }
    .msg {
      max-width: 82%;
      padding: 10px 14px;
      border-radius: 12px;
      line-height: 1.5;
      font-size: 14px;
      white-space: pre-wrap;
      word-wrap: break-word;
    }
    .msg.user {
      align-self: flex-end;
      background: var(--user-bg);
      border-bottom-right-radius: 4px;
    }
    .msg.bot {
      align-self: flex-start;
      background: var(--surface-2);
      border: 1px solid var(--border);
      border-bottom-left-radius: 4px;
    }
    .msg.error {
      align-self: flex-start;
      background: rgba(255, 92, 108, 0.12);
      border: 1px solid rgba(255, 92, 108, 0.4);
      color: #ffb3ba;
    }
    .meta {
      margin-top: 6px;
      font-size: 11px;
      color: var(--muted);
    }
    form {
      border-top: 1px solid var(--border);
      padding: 12px 16px;
      display: flex;
      gap: 10px;
      background: var(--surface-2);
    }
    textarea {
      flex: 1;
      resize: none;
      min-height: 44px;
      max-height: 160px;
      padding: 10px 12px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      font: inherit;
      font-size: 14px;
      line-height: 1.4;
      outline: none;
    }
    textarea:focus { border-color: var(--accent); }
    #sendBtn {
      background: var(--accent);
      border-color: var(--accent);
      color: #fff;
      font-weight: 600;
      padding: 0 18px;
    }
    #sendBtn:hover:not(:disabled) { background: var(--accent-hover); }
  </style>
</head>
<body>
  <div class="app">
    <header>
      <div class="title-group">
        <h1>Local LLM Chatbot</h1>
        <div class="status">
          <span class="dot" id="statusDot"></span>
          <span id="statusText">Checking LLM connection...</span>
        </div>
      </div>
      <div style="display:flex; gap:8px;">
        <button id="refreshBtn" type="button" title="Re-check LLM connection">Status</button>
        <button id="clearBtn" type="button">Clear</button>
      </div>
    </header>

    <main id="messages">
      <div class="empty" id="emptyState">
        Ask a question below. Messages are forwarded directly to your configured local LLM server.
      </div>
    </main>

    <form id="chatForm">
      <textarea id="input" rows="1" placeholder="Type your message... (Enter to send, Shift+Enter for newline)" autofocus></textarea>
      <button id="sendBtn" type="submit">Send</button>
    </form>
  </div>

  <script>
    const messagesEl = document.getElementById("messages");
    const emptyState = document.getElementById("emptyState");
    const form = document.getElementById("chatForm");
    const input = document.getElementById("input");
    const sendBtn = document.getElementById("sendBtn");
    const clearBtn = document.getElementById("clearBtn");
    const refreshBtn = document.getElementById("refreshBtn");
    const statusDot = document.getElementById("statusDot");
    const statusText = document.getElementById("statusText");

    function getSessionId() {
      let id = sessionStorage.getItem("chatbot_session_id");
      if (!id) {
        id = (window.crypto && crypto.randomUUID)
          ? crypto.randomUUID()
          : "sess-" + Math.random().toString(36).slice(2) + Date.now().toString(36);
        sessionStorage.setItem("chatbot_session_id", id);
      }
      return id;
    }

    const sessionId = getSessionId();

    function addMessage(text, kind, metaText) {
      if (emptyState) emptyState.style.display = "none";
      const div = document.createElement("div");
      div.className = "msg " + kind;
      div.textContent = text;
      if (metaText) {
        const meta = document.createElement("div");
        meta.className = "meta";
        meta.textContent = metaText;
        div.appendChild(meta);
      }
      messagesEl.appendChild(div);
      messagesEl.scrollTop = messagesEl.scrollHeight;
      return div;
    }

    async function checkHealth() {
      statusDot.className = "dot";
      statusText.textContent = "Checking LLM connection...";
      try {
        const res = await fetch("/health");
        const data = await res.json();
        if (res.ok && data.status === "ok") {
          statusDot.className = "dot ok";
          const modelLabel = data.model ? " · " + data.model : "";
          statusText.textContent = "Connected (" + data.mode + modelLabel + ") → " + data.llm_server;
        } else {
          statusDot.className = "dot err";
          statusText.textContent = "LLM unreachable: " + (data.detail || data.llm_server);
        }
      } catch (err) {
        statusDot.className = "dot err";
        statusText.textContent = "Chatbot server error: " + err.message;
      }
    }

    function autoResize() {
      input.style.height = "auto";
      input.style.height = Math.min(input.scrollHeight, 160) + "px";
    }

    input.addEventListener("input", autoResize);
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        form.requestSubmit();
      }
    });

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const text = input.value.trim();
      if (!text || sendBtn.disabled) return;

      input.value = "";
      autoResize();
      sendBtn.disabled = true;
      input.disabled = true;

      addMessage(text, "user");
      const thinking = addMessage("Thinking...", "bot");

      try {
        const res = await fetch("/chat", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message: text, session_id: sessionId }),
        });
        const data = await res.json();
        thinking.remove();

        if (!res.ok) {
          addMessage(data.error || ("HTTP " + res.status), "error");
        } else {
          const parts = [];
          if (data.model) parts.push(data.model);
          if (typeof data.elapsed_seconds === "number") parts.push(data.elapsed_seconds.toFixed(1) + "s");
          addMessage(data.response, "bot", parts.join(" · "));
        }
      } catch (err) {
        thinking.remove();
        addMessage("Request failed: " + err.message, "error");
      } finally {
        sendBtn.disabled = false;
        input.disabled = false;
        input.focus();
      }
    });

    clearBtn.addEventListener("click", async () => {
      try {
        await fetch("/clear", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ session_id: sessionId }),
        });
      } catch (_) {}
      messagesEl.innerHTML = "";
      if (emptyState) {
        emptyState.style.display = "";
        messagesEl.appendChild(emptyState);
      }
    });

    refreshBtn.addEventListener("click", checkHealth);
    checkHealth();
  </script>
</body>
</html>
"""


def _strip_v1(url: str) -> str:
    clean = url.rstrip("/")
    if clean.endswith("/v1"):
        return clean[:-3]
    return clean


def _join_url(base: str, path: str) -> str:
    return f"{base.rstrip('/')}/{path.lstrip('/')}"


def _make_opener(url: str) -> urllib.request.OpenerDirector:
    """Bypass system HTTP proxies when talking to loopback addresses."""
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if host in LOOPBACK_HOSTS:
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return urllib.request.build_opener()


@dataclass(frozen=True)
class LLMConfig:
    """Connection settings for both the web server and the target LLM."""

    base_url: str = LLM_BASE_URL
    mode: str = LLM_MODE
    model: str = LLM_MODEL
    api_key: str = LLM_API_KEY
    timeout: float = LLM_TIMEOUT
    system_prompt: str = LLM_SYSTEM_PROMPT
    temperature: Optional[float] = LLM_TEMPERATURE
    max_tokens: Optional[int] = LLM_MAX_TOKENS
    custom_path: str = LLM_CUSTOM_PATH
    request_field: str = LLM_REQUEST_FIELD
    response_field: str = LLM_RESPONSE_FIELD
    server_host: str = SERVER_HOST
    server_port: int = SERVER_PORT

    @property
    def normalized_base_url(self) -> str:
        return self.base_url.rstrip("/")

    @property
    def root_url(self) -> str:
        return _strip_v1(self.normalized_base_url)

    @property
    def openai_base_url(self) -> str:
        base = self.normalized_base_url
        return base if base.endswith("/v1") else f"{base}/v1"

    def chat_endpoint(self, effective_mode: str) -> str:
        if effective_mode == "ollama":
            return _join_url(self.root_url, "/api/chat")
        if effective_mode == "custom":
            return _join_url(self.normalized_base_url, self.custom_path)
        return _join_url(self.openai_base_url, "/chat/completions")

    def models_endpoint(self, effective_mode: str) -> str:
        if effective_mode == "ollama":
            return _join_url(self.root_url, "/api/tags")
        return _join_url(self.openai_base_url, "/models")

    def headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers


class LocalLLMClient:
    """HTTP client that forwards user messages to the configured local LLM server."""

    def __init__(self, config: LLMConfig) -> None:
        self.config = config
        self._lock = threading.Lock()
        self.effective_mode: str = "openai" if config.mode == "auto" else config.mode
        self.active_model: str = config.model

    @property
    def active_chat_endpoint(self) -> str:
        return self.config.chat_endpoint(self.effective_mode)

    def _request_json(
        self,
        url: str,
        method: str = "GET",
        payload: Optional[Dict[str, Any]] = None,
        timeout: Optional[float] = None,
    ) -> Any:
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(url, data=data, headers=self.config.headers(), method=method)
        opener = _make_opener(url)
        with opener.open(req, timeout=timeout or self.config.timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}

    def _probe_openai(self, probe_timeout: float) -> Tuple[bool, List[str], str]:
        url = self.config.models_endpoint("openai")
        try:
            data = self._request_json(url, method="GET", timeout=probe_timeout)
            models = [
                m["id"]
                for m in data.get("data", [])
                if isinstance(m, dict) and isinstance(m.get("id"), str) and m["id"]
            ]
            return True, models, f"OpenAI-compatible server reachable at {self.config.openai_base_url}."
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                return False, [], f"Auth required (HTTP {exc.code}) at {url}. Set LLM_API_KEY."
            return False, [], f"HTTP {exc.code} from {url}."
        except (urllib.error.URLError, json.JSONDecodeError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            return False, [], f"Unreachable ({reason}) at {url}."

    def _probe_ollama(self, probe_timeout: float) -> Tuple[bool, List[str], str]:
        url = self.config.models_endpoint("ollama")
        try:
            data = self._request_json(url, method="GET", timeout=probe_timeout)
            models = [
                m["name"]
                for m in data.get("models", [])
                if isinstance(m, dict) and isinstance(m.get("name"), str) and m["name"]
            ]
            return True, models, f"Ollama server reachable at {self.config.root_url}."
        except urllib.error.HTTPError as exc:
            return False, [], f"HTTP {exc.code} from {url}."
        except (urllib.error.URLError, json.JSONDecodeError, OSError) as exc:
            reason = getattr(exc, "reason", exc)
            return False, [], f"Unreachable ({reason}) at {url}."

    def _apply_model_selection(self, models: List[str], base_msg: str) -> str:
        with self._lock:
            if not models:
                if self.active_model:
                    return f"{base_msg} Using configured model '{self.active_model}'."
                return f"{base_msg} No models listed; set LLM_MODEL if your server requires one."

            if not self.active_model:
                self.active_model = models[0]
                return f"{base_msg} Auto-selected model '{self.active_model}'."

            if self.active_model in models:
                return f"{base_msg} Model '{self.active_model}' is available."

            preview = ", ".join(models[:5])
            return f"{base_msg} '{self.active_model}' not in list. Available: {preview}"

    def check_connection(self) -> Tuple[bool, str]:
        """Check reachability of the configured LLM server and auto-detect mode/model."""
        probe_timeout = min(self.config.timeout, 8.0)

        if self.config.mode == "custom":
            with self._lock:
                self.effective_mode = "custom"
            url = self.config.chat_endpoint("custom")
            parsed = urllib.parse.urlparse(url)
            root = f"{parsed.scheme}://{parsed.netloc}/"
            try:
                req = urllib.request.Request(root, method="GET")
                with _make_opener(root).open(req, timeout=probe_timeout):
                    return True, f"LLM host reachable. Chat route: {url}."
            except urllib.error.HTTPError as exc:
                return True, f"LLM server listening (HTTP {exc.code} on /). Chat route: {url}."
            except (urllib.error.URLError, OSError) as exc:
                reason = getattr(exc, "reason", exc)
                return False, f"Cannot reach LLM at {self.config.normalized_base_url} ({reason})."

        if self.config.mode == "ollama":
            with self._lock:
                self.effective_mode = "ollama"
            ok, models, msg = self._probe_ollama(probe_timeout)
            return ok, self._apply_model_selection(models, msg) if ok else msg

        if self.config.mode == "openai":
            with self._lock:
                self.effective_mode = "openai"
            ok, models, msg = self._probe_openai(probe_timeout)
            return ok, self._apply_model_selection(models, msg) if ok else msg

        ok, models, msg = self._probe_openai(probe_timeout)
        if ok:
            with self._lock:
                self.effective_mode = "openai"
            return True, self._apply_model_selection(models, msg)

        ok_ollama, ollama_models, msg_ollama = self._probe_ollama(probe_timeout)
        if ok_ollama:
            with self._lock:
                self.effective_mode = "ollama"
            return True, self._apply_model_selection(ollama_models, msg_ollama)

        return (
            False,
            f"Cannot reach LLM at {self.config.normalized_base_url}. "
            f"(openai: {msg} | ollama: {msg_ollama})",
        )

    def send_chat(self, messages: List[Dict[str, str]]) -> str:
        """Send conversation messages to the configured LLM and return the reply text."""
        with self._lock:
            mode = self.effective_mode
            model = self.active_model

        if self.config.mode == "custom":
            return self._send_custom(messages, model)
        if mode == "ollama":
            return self._send_ollama(messages, model)
        return self._send_openai(messages, model)

    def _send_openai(self, messages: List[Dict[str, str]], model: str) -> str:
        url = self.config.chat_endpoint("openai")
        payload: Dict[str, Any] = {"messages": messages}
        if model:
            payload["model"] = model
        if self.config.temperature is not None:
            payload["temperature"] = self.config.temperature
        if self.config.max_tokens is not None:
            payload["max_tokens"] = self.config.max_tokens

        data = self._call_or_raise(url, payload)
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(f"Unexpected OpenAI-style response from {url}: {str(data)[:500]}") from exc
        return content if isinstance(content, str) else json.dumps(content)

    def _send_ollama(self, messages: List[Dict[str, str]], model: str) -> str:
        url = self.config.chat_endpoint("ollama")
        if not model:
            raise RuntimeError("No model selected for Ollama. Set LLM_MODEL or wait for /health auto-detect.")
        payload: Dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": False,
        }
        options: Dict[str, Any] = {}
        if self.config.temperature is not None:
            options["temperature"] = self.config.temperature
        if self.config.max_tokens is not None:
            options["num_predict"] = self.config.max_tokens
        if options:
            payload["options"] = options

        data = self._call_or_raise(url, payload)
        try:
            content = data["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise RuntimeError(f"Unexpected Ollama response from {url}: {str(data)[:500]}") from exc
        return content if isinstance(content, str) else json.dumps(content)

    def _send_custom(self, messages: List[Dict[str, str]], model: str) -> str:
        url = self.config.chat_endpoint("custom")
        latest_user_msg = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        payload: Dict[str, Any] = {self.config.request_field: latest_user_msg}
        if model:
            payload["model"] = model
        if self.config.temperature is not None:
            payload["temperature"] = self.config.temperature
        if self.config.max_tokens is not None:
            payload["max_tokens"] = self.config.max_tokens

        data = self._call_or_raise(url, payload)
        if not isinstance(data, dict):
            return str(data)

        field = self.config.response_field
        if field in data:
            val = data[field]
            return val if isinstance(val, str) else json.dumps(val)

        for fallback in ("response", "reply", "text", "output", "answer", "message", "content"):
            if fallback in data:
                val = data[fallback]
                return val if isinstance(val, str) else json.dumps(val)

        keys = ", ".join(data.keys())
        raise RuntimeError(
            f"Field '{field}' not found in response from {url}. Returned keys: [{keys}]. "
            f"Set LLM_RESPONSE_FIELD to match your LLM server."
        )

    def _call_or_raise(self, url: str, payload: Dict[str, Any]) -> Any:
        try:
            return self._request_json(url, method="POST", payload=payload, timeout=self.config.timeout)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace").strip()
            raise RuntimeError(f"LLM error (HTTP {exc.code}) from {url}: {detail or exc.reason}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Could not connect to LLM at {url}: {exc.reason}") from exc
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"LLM at {url} did not return valid JSON: {exc}") from exc


class SessionStore:
    """Thread-safe per-session conversation history store."""

    def __init__(self, client: LocalLLMClient) -> None:
        self.client = client
        self._lock = threading.Lock()
        self._sessions: Dict[str, List[Dict[str, str]]] = {}

    def _initial_history(self) -> List[Dict[str, str]]:
        return [{"role": "system", "content": self.client.config.system_prompt}]

    def ask(self, session_id: str, user_input: str, reset: bool = False) -> Tuple[str, float]:
        with self._lock:
            if reset or session_id not in self._sessions:
                self._sessions[session_id] = self._initial_history()
            messages = list(self._sessions[session_id]) + [{"role": "user", "content": user_input}]

        start = time.perf_counter()
        reply = self.client.send_chat(messages)
        elapsed = time.perf_counter() - start

        with self._lock:
            history = self._sessions.setdefault(session_id, self._initial_history())
            history.append({"role": "user", "content": user_input})
            history.append({"role": "assistant", "content": reply})
        return reply, elapsed

    def clear(self, session_id: str) -> None:
        with self._lock:
            self._sessions[session_id] = self._initial_history()


def get_config() -> LLMConfig:
    """Return the hardcoded configuration defined at the top of this file."""
    mode = LLM_MODE.strip().lower()
    if mode not in VALID_MODES:
        raise ValueError(f"Invalid LLM_MODE '{mode}'. Expected one of: {', '.join(VALID_MODES)}")

    return LLMConfig(
        base_url=LLM_BASE_URL.strip(),
        mode=mode,
        model=LLM_MODEL.strip(),
        api_key=LLM_API_KEY.strip(),
        timeout=float(LLM_TIMEOUT),
        system_prompt=LLM_SYSTEM_PROMPT,
        temperature=LLM_TEMPERATURE,
        max_tokens=LLM_MAX_TOKENS,
        custom_path=LLM_CUSTOM_PATH,
        request_field=LLM_REQUEST_FIELD,
        response_field=LLM_RESPONSE_FIELD,
        server_host=SERVER_HOST,
        server_port=int(SERVER_PORT),
    )


def create_server(config: LLMConfig, client: Optional[LocalLLMClient] = None) -> ThreadingHTTPServer:
    """Create the ThreadingHTTPServer bound to config.server_host:config.server_port."""
    llm_client = client or LocalLLMClient(config)
    sessions = SessionStore(llm_client)

    class ChatbotWebHandler(BaseHTTPRequestHandler):
        def _send_bytes(self, status_code: int, content_type: str, body: bytes) -> None:
            self.send_response(status_code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()
            self.wfile.write(body)

        def _send_json(self, status_code: int, payload: Dict[str, Any]) -> None:
            self._send_bytes(
                status_code,
                "application/json; charset=utf-8",
                json.dumps(payload).encode("utf-8"),
            )

        def _read_json(self) -> Optional[Dict[str, Any]]:
            length_header = self.headers.get("Content-Length", "0")
            try:
                length = int(length_header)
            except ValueError:
                self._send_json(400, {"error": "Invalid Content-Length header."})
                return None
            if length <= 0:
                return {}
            raw = self.rfile.read(length).decode("utf-8", errors="replace")
            try:
                data = json.loads(raw)
            except json.JSONDecodeError as exc:
                self._send_json(400, {"error": f"Invalid JSON body: {exc}"})
                return None
            if not isinstance(data, dict):
                self._send_json(400, {"error": "JSON body must be an object."})
                return None
            return data

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()

        def do_GET(self) -> None:
            path = urllib.parse.urlparse(self.path).path.rstrip("/") or "/"
            if path == "/":
                self._send_bytes(200, "text/html; charset=utf-8", CHAT_UI_HTML.encode("utf-8"))
                return

            if path == "/health":
                ok, status_msg = llm_client.check_connection()
                self._send_json(
                    200 if ok else 503,
                    {
                        "status": "ok" if ok else "degraded",
                        "service_bind": f"{config.server_host}:{config.server_port}",
                        "llm_server": config.normalized_base_url,
                        "mode": llm_client.effective_mode,
                        "chat_route": llm_client.active_chat_endpoint,
                        "model": llm_client.active_model or None,
                        "detail": status_msg,
                    },
                )
                return

            self._send_json(404, {"error": f"Unknown route: {path}"})

        def do_POST(self) -> None:
            path = urllib.parse.urlparse(self.path).path.rstrip("/")
            if path == "/clear":
                data = self._read_json()
                if data is None:
                    return
                session_id = str(data.get("session_id", "default")).strip() or "default"
                sessions.clear(session_id)
                self._send_json(200, {"status": "cleared", "session_id": session_id})
                return

            if path == "/chat":
                data = self._read_json()
                if data is None:
                    return
                raw_msg = data.get("message", data.get("prompt", data.get("query", "")))
                user_msg = raw_msg.strip() if isinstance(raw_msg, str) else ""
                if not user_msg:
                    self._send_json(400, {"error": "Provide non-empty 'message' (or 'prompt'/'query')."})
                    return
                session_id = str(data.get("session_id", "default")).strip() or "default"
                reset = bool(data.get("reset", False))
                try:
                    reply, elapsed = sessions.ask(session_id, user_msg, reset=reset)
                except RuntimeError as exc:
                    self._send_json(502, {"error": str(exc), "llm_route": llm_client.active_chat_endpoint})
                    return
                self._send_json(
                    200,
                    {
                        "response": reply,
                        "session_id": session_id,
                        "model": llm_client.active_model or None,
                        "elapsed_seconds": round(elapsed, 3),
                    },
                )
                return

            self._send_json(404, {"error": f"Unknown route: {path}"})

        def log_message(self, format: str, *args: Any) -> None:
            print(f"[{self.log_date_time_string()}] {self.address_string()} - {format % args}", flush=True)

    return ThreadingHTTPServer((config.server_host, config.server_port), ChatbotWebHandler)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(line_buffering=True)

    config = get_config()
    client = LocalLLMClient(config)
    ok, status_msg = client.check_connection()
    server = create_server(config, client)

    def _handle_shutdown(signum: int, _frame: Any) -> None:
        print(f"Received signal {signum}, shutting down...", flush=True)
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, _handle_shutdown)
    signal.signal(signal.SIGINT, _handle_shutdown)

    print("=" * 64, flush=True)
    print("Local LLM Chatbot Web Server", flush=True)
    print(f"  Listening  : http://{config.server_host}:{config.server_port}", flush=True)
    print(f"  LLM Server : {config.normalized_base_url}", flush=True)
    print(f"  Mode       : {config.mode} (active: {client.effective_mode})", flush=True)
    print(f"  Chat Route : {client.active_chat_endpoint}", flush=True)
    print(f"  Model      : {client.active_model or '(auto-detect on connect)'}", flush=True)
    print("=" * 64, flush=True)
    print(f"[{'OK' if ok else 'WARN'}] {status_msg}", flush=True)
    print("Routes: GET / (Browser UI)  GET /health  POST /chat  POST /clear", flush=True)

    try:
        server.serve_forever()
    finally:
        server.server_close()
        print("Server stopped.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
