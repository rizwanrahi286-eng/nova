"""Nova — Gemini client (our own implementation, stdlib only).

Two paths, one key (entered by the user, stored encrypted — never
hardcoded, never in chat, never in a file in plaintext, and never
echoed into an error message):

1. **Text API** (`GeminiText`) — `generateContent` over HTTPS via
   urllib.

2. **Gemini Live** (`LiveSession`) — the real-time voice loop over a
   WebSocket to Google's BidiGenerateContent endpoint (v1beta, the
   current Gemini Developer API Live endpoint). The WebSocket client
   is implemented here from scratch (RFC 6455 framing over a plain
   socket + ssl) because the stdlib has no WebSocket client.

Audio rates are NOT symmetric: mic audio goes up at 16 kHz 16-bit
mono PCM, model audio comes down at 24 kHz 16-bit mono PCM. Playing
the reply as 16 kHz was a root cause of the broken voice.

Live protocol (Gemini Developer API, v1beta):
    client -> server: {"setup": {model, generationConfig,
                        systemInstruction, inputAudioTranscription,
                        outputAudioTranscription, realtimeInputConfig}}
    server -> client: {"setupComplete": {}}   (only then: listening)
    client -> server: {"realtimeInput": {"audio": {"mimeType":
                        "audio/pcm;rate=16000", "data": base64}}}
    client -> server: {"realtimeInput": {"text": "..."}}
    client -> server: {"realtimeInput": {"audioStreamEnd": true}}
    server -> client: {"serverContent": {"modelTurn": {"parts":
                        [{"inlineData": {"mimeType": "audio/pcm;rate=24000",
                                         "data": base64}}]},
                        "inputTranscription": {"text": ...},
                        "outputTranscription": {"text": ...},
                        "interrupted": true, "generationComplete": true,
                        "turnComplete": true}}
    server -> client: {"goAway": {...}} / {"error": {...}} /
                      {"sessionResumptionUpdate": {...}} /
                      {"toolCall": {...}}
"""

from __future__ import annotations

import base64
import hashlib
import inspect
import json
import os
import re
import socket
import ssl
import struct
import threading
import time
import urllib.error
import urllib.request

TEXT_API_BASE = "https://generativelanguage.googleapis.com/v1beta"
LIVE_WS_HOST = "generativelanguage.googleapis.com"
LIVE_WS_PATH = ("/ws/google.ai.generativelanguage.v1beta."
                "GenerativeService.BidiGenerateContent")

# Model names — SINGLE place: change here, everything follows.
DEFAULT_TEXT_MODEL = "gemini-3.5-flash-lite"
# Trace View fallback (Day 22): pehla model jawab na de to ye
# dusra model khud sambhalta hai, trace mein saaf dikhta hai.
FALLBACK_TEXT_MODEL = "gemini-2.5-flash"
DEFAULT_LIVE_MODEL = "gemini-3.1-flash-live-preview"

AUDIO_INPUT_SAMPLE_RATE = 16000   # mic -> Live
AUDIO_OUTPUT_SAMPLE_RATE = 24000  # Live -> speaker
AUDIO_SAMPLE_RATE = AUDIO_INPUT_SAMPLE_RATE  # legacy alias (input)


class GeminiError(Exception):
    pass


class WebSocketTimeout(GeminiError, TimeoutError):
    """A recv timed out. This is NOT a close — the session lives."""


def _scrub(text: str, secret: str = "") -> str:
    """Remove API keys from any text that might reach the user/logs."""
    out = str(text or "")
    if secret:
        out = out.replace(secret, "[key hidden]")
    out = re.sub(r"([?&]key=)[^&\s'\"]+", r"\1[key hidden]", out)
    out = re.sub(r"(x-goog-api-key[:=]\s*)[^\s'\"]+", r"\1[key hidden]",
                 out, flags=re.IGNORECASE)
    return out


def classify_gemini_error(exc_or_text, api_key: str = "",
                          context: str = "") -> GeminiError:
    """Plain Roman Urdu classification of a Live/API failure:
    bad or missing key, model unavailable, network, quota, or a
    rejected setup — with scrubbed detail, never the key itself."""
    if isinstance(exc_or_text, GeminiError) and \
            any(w in str(exc_or_text) for w in
                ("API key", "model", "internet", "quota", "setup",
                 "connection", "session")) and \
            ("karein" in str(exc_or_text) or "hai" in str(exc_or_text)):
        return exc_or_text  # already classified
    detail = _scrub(str(exc_or_text or ""), api_key).strip()
    low = detail.lower()
    if any(k in low for k in ("no gemini api key", "api key missing",
                              "api key chahiye", "no api key")):
        msg = ("Gemini API key nahi hai — Settings mein apni Gemini "
               "API key daalein, phir voice start karein.")
    elif any(k in low for k in ("api key not valid", "api_key_invalid",
                                "invalid api key", "api key expired",
                                "401", "unauthenticated")):
        msg = ("Gemini API key ghalat hai ya expire ho gayi hai — "
               "Settings mein sahi key daal kar dobara try karein.")
    elif "403" in low or "permission_denied" in low or \
            "permission denied" in low:
        msg = ("Gemini API key ko is service ki permission nahi hai — "
               "key check karein (Google AI Studio se bani hui key "
               "honi chahiye), phir dobara try karein.")
    elif any(k in low for k in ("429", "resource_exhausted", "quota",
                                "rate limit", "too many requests")):
        msg = ("Gemini ki free quota / rate limit khatam ho gayi hai "
               "— thodi dair ruk kar dobara try karein.")
    elif any(k in low for k in ("404", "not found", "not supported",
                                "model") ) and \
            any(k in low for k in ("404", "not found", "not supported",
                                   "unavailable", "does not exist")):
        msg = ("Yeh Gemini Live model is key par available nahi hai "
               "— model name check karein ya thodi dair baad dobara "
               "try karein.")
    elif any(k in low for k in ("timed out", "timeout", "getaddrinfo",
                                "name or service not known",
                                "connection refused", "connection reset",
                                "network", "ssl", "certificate",
                                "unreachable", "eof occurred",
                                "broken pipe")):
        msg = ("Internet connection ka masla hai — connection check "
               "kar ke dobara try karein.")
    elif context == "setup":
        msg = ("Gemini Live session setup reject ho gaya — key aur "
               "model check kar ke dobara try karein.")
    elif context == "closed":
        msg = ("Gemini Live connection band ho gaya — dobara voice "
               "start karein.")
    else:
        msg = "Gemini Live mein masla aa gaya — dobara try karein."
    if detail and detail not in msg:
        msg = f"{msg} [detail: {detail[:240]}]"
    return GeminiError(msg)


# ── text API ───────────────────────────────────────────────────────────────

class GeminiText:
    """Synchronous Gemini text generation over HTTPS (urllib)."""

    def __init__(self, api_key: str, model: str = DEFAULT_TEXT_MODEL,
                 timeout: float = 60.0):
        if not api_key:
            raise GeminiError(
                "Gemini API key nahi hai — Settings mein apni Gemini "
                "API key daalein.")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def generate(self, prompt: str, system: str = "",
                 temperature: float = 0.7) -> str:
        url = (f"{TEXT_API_BASE}/models/{self.model}:generateContent"
               f"?key={self.api_key}")
        body: dict = {"contents": [{"parts": [{"text": prompt}]}],
                      "generationConfig": {"temperature": temperature}}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        req = urllib.request.Request(
            url, data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:300]
            raise classify_gemini_error(
                f"HTTP {exc.code}: {detail}", self.api_key)
        except Exception as exc:
            raise classify_gemini_error(str(exc), self.api_key)
        try:
            parts = data["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts).strip()
        except Exception:
            raise GeminiError(
                f"Gemini ne text jawab nahi diya. "
                f"[detail: {_scrub(str(data)[:240], self.api_key)}]")

    def generate_json(self, prompt: str, system: str = "") -> dict | None:
        """Ask for JSON; returns the parsed object, or None on any
        failure (callers must have a fallback)."""
        try:
            text = self.generate(
                prompt + "\n\nReply with JSON only, no other text.",
                system=system, temperature=0.2)
        except GeminiError:
            return None
        text = text.strip()
        if text.startswith("```"):
            text = text.strip("`").strip()
            if text.lower().startswith("json"):
                text = text[4:].strip()
        try:
            data = json.loads(text)
            return data if isinstance(data, dict) else None
        except Exception:
            return None


# ── minimal WebSocket client (RFC 6455) ────────────────────────────────────

def _ws_mask_payload(mask: bytes, payload: bytes) -> bytes:
    return bytes(b ^ mask[i % 4] for i, b in enumerate(payload))


def build_ws_frame(opcode: int, payload: bytes, masked: bool = True) -> bytes:
    """Build one WebSocket frame. Clients MUST mask (RFC 6455 §5.3)."""
    header = bytearray([0x80 | (opcode & 0x0F)])
    length = len(payload)
    mask_bit = 0x80 if masked else 0x00
    if length < 126:
        header.append(mask_bit | length)
    elif length < 65536:
        header.append(mask_bit | 126)
        header.extend(struct.pack(">H", length))
    else:
        header.append(mask_bit | 127)
        header.extend(struct.pack(">Q", length))
    if masked:
        mask = os.urandom(4)
        header.extend(mask)
        payload = _ws_mask_payload(mask, payload)
    return bytes(header) + payload


def parse_ws_frame(buf: bytes):
    """Parse ONE frame from the head of buf.

    Returns (opcode, payload, bytes_consumed, fin) or None if
    incomplete. A masked server frame is a protocol error."""
    if len(buf) < 2:
        return None
    b0, b1 = buf[0], buf[1]
    fin = bool(b0 & 0x80)
    opcode = b0 & 0x0F
    masked = bool(b1 & 0x80)
    length = b1 & 0x7F
    pos = 2
    if length == 126:
        if len(buf) < 4:
            return None
        length = struct.unpack(">H", buf[2:4])[0]
        pos = 4
    elif length == 127:
        if len(buf) < 10:
            return None
        length = struct.unpack(">Q", buf[2:10])[0]
        pos = 10
    if masked:
        raise GeminiError("server sent a masked frame (protocol error)")
    if len(buf) < pos + length:
        return None
    payload = buf[pos:pos + length]
    return opcode, payload, pos + length, fin


class WebSocketClient:
    """Minimal blocking WebSocket client, enough for Gemini Live.

    - Bytes arriving after the handshake headers are preserved as
      the start of the first frame (never discarded).
    - Handshake failure reports HTTP status + body detail, with any
      API key scrubbed out.
    - Sends are serialised with a lock (concurrent senders cannot
      interleave frames).
    - recv_text() raises WebSocketTimeout on timeout and returns
      None ONLY on close/EOF — silence never kills the session.
    - Close code/reason are captured; close() is idempotent.
    """

    def __init__(self, host: str, path: str, port: int = 443,
                 headers: dict | None = None, timeout: float = 30.0,
                 socket_factory=None):
        self.host = host
        self.path = path
        self.port = port
        self.timeout = timeout
        self.extra_headers = headers or {}
        # Test seam: factory(host, port, timeout) -> connected socket
        # (used as-is, no TLS wrap).
        self._socket_factory = socket_factory
        self._sock = None
        self._buf = b""
        self._frag_opcode: int | None = None
        self._frag_parts: list[bytes] = []
        self._send_lock = threading.Lock()
        self._close_lock = threading.Lock()
        self._closed = False
        self.close_code: int | None = None
        self.close_reason: str = ""

    @property
    def is_closed(self) -> bool:
        return self._closed or self._sock is None

    def connect(self) -> None:
        if self._socket_factory is not None:
            self._sock = self._socket_factory(self.host, self.port,
                                              self.timeout)
        else:
            raw = socket.create_connection((self.host, self.port),
                                           timeout=self.timeout)
            ctx = ssl.create_default_context()
            self._sock = ctx.wrap_socket(raw, server_hostname=self.host)
        try:
            self._sock.settimeout(self.timeout)
        except Exception:
            pass
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        lines = [
            f"GET {self.path} HTTP/1.1",
            f"Host: {self.host}",
            "Upgrade: websocket",
            "Connection: Upgrade",
            f"Sec-WebSocket-Key: {key}",
            "Sec-WebSocket-Version: 13",
        ]
        for k, v in self.extra_headers.items():
            lines.append(f"{k}: {v}")
        lines += ["", ""]
        try:
            self._sock.sendall("\r\n".join(lines).encode("ascii"))
            resp = b""
            while b"\r\n\r\n" not in resp:
                chunk = self._sock.recv(4096)
                if not chunk:
                    raise GeminiError(
                        "WebSocket handshake: connection closed")
                resp += chunk
                if len(resp) > 65536:
                    raise GeminiError(
                        "WebSocket handshake: response too large")
        except Exception:
            self._force_close_socket()
            raise
        head, _, leftover = resp.partition(b"\r\n\r\n")
        status_line = head.split(b"\r\n", 1)[0].decode("ascii", "replace")
        if " 101" not in status_line:
            body = leftover
            # Read a little more body for the error detail, bounded.
            content_length = 0
            for line in head.decode("ascii", "replace").split("\r\n")[1:]:
                if line.lower().startswith("content-length:"):
                    try:
                        content_length = int(line.split(":", 1)[1].strip())
                    except ValueError:
                        content_length = 0
            try:
                self._sock.settimeout(2.0)
                while len(body) < min(content_length, 4096):
                    chunk = self._sock.recv(4096)
                    if not chunk:
                        break
                    body += chunk
            except Exception:
                pass
            self._force_close_socket()
            detail = _scrub(
                f"{status_line} {body[:600].decode('utf-8', 'replace')}"
                .strip())
            raise GeminiError(f"WebSocket handshake failed: {detail}")
        accept = base64.b64encode(hashlib.sha1(
            (key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")
        ).digest()).decode("ascii")
        if accept not in head.decode("ascii", "replace"):
            self._force_close_socket()
            raise GeminiError(
                "WebSocket handshake: bad Sec-WebSocket-Accept")
        # Preserve any frame bytes that arrived with the headers.
        self._buf = leftover
        self._closed = False
        try:
            self._sock.settimeout(self.timeout)
        except Exception:
            pass

    def _force_close_socket(self) -> None:
        sock, self._sock = self._sock, None
        self._closed = True
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        with self._send_lock:
            if self._sock is None or self._closed:
                raise GeminiError("WebSocket not connected")
            self._sock.sendall(build_ws_frame(opcode, payload))

    def send_text(self, text: str) -> None:
        self._send_frame(0x1, text.encode("utf-8"))

    def send_json(self, obj: dict) -> None:
        self.send_text(json.dumps(obj))

    def recv_text(self, timeout: float | None = None) -> str | None:
        """Next complete text message.

        Returns None only on close/EOF. Raises WebSocketTimeout when
        nothing arrives within the timeout — the caller keeps the
        session alive and calls again."""
        if timeout is not None and self._sock is not None:
            try:
                self._sock.settimeout(max(0.01, timeout))
            except Exception:
                pass
        try:
            while True:
                while True:
                    parsed = parse_ws_frame(self._buf)
                    if parsed is None:
                        break
                    opcode, payload, consumed, fin = parsed
                    self._buf = self._buf[consumed:]
                    if opcode == 0x9:  # ping -> pong
                        try:
                            self._send_frame(0xA, payload)
                        except Exception:
                            pass
                        continue
                    if opcode == 0xA:  # pong
                        continue
                    if opcode == 0x8:  # close
                        if len(payload) >= 2:
                            self.close_code = struct.unpack(
                                ">H", payload[:2])[0]
                            self.close_reason = payload[2:].decode(
                                "utf-8", "replace")
                        else:
                            self.close_code = 1005
                            self.close_reason = ""
                        self._closed = True
                        return None
                    if opcode == 0x0:  # continuation
                        self._frag_parts.append(payload)
                        if fin and self._frag_opcode is not None:
                            full = b"".join(self._frag_parts)
                            self._frag_parts = []
                            op = self._frag_opcode
                            self._frag_opcode = None
                            if op in (0x1, 0x2):
                                return full.decode("utf-8", "replace")
                        continue
                    if not fin:
                        self._frag_opcode = opcode
                        self._frag_parts = [payload]
                        continue
                    if opcode in (0x1, 0x2):
                        return payload.decode("utf-8", "replace")
                if self._sock is None or self._closed:
                    return None
                try:
                    chunk = self._sock.recv(65536)
                except (socket.timeout, TimeoutError):
                    raise WebSocketTimeout("recv timed out")
                except OSError:
                    self._closed = True
                    if self.close_code is None:
                        self.close_code = 1006
                        self.close_reason = "connection lost"
                    raise
                if not chunk:
                    self._closed = True
                    if self.close_code is None:
                        self.close_code = 1006
                        self.close_reason = \
                            "connection closed without a close frame"
                    return None
                self._buf += chunk
        finally:
            if timeout is not None and self._sock is not None:
                try:
                    self._sock.settimeout(self.timeout)
                except Exception:
                    pass

    def close(self) -> None:
        with self._close_lock:
            if self._closed and self._sock is None:
                return
            sock = self._sock
            already_closed = self._closed
            self._closed = True
            if sock is not None and not already_closed:
                try:
                    with self._send_lock:
                        sock.sendall(build_ws_frame(0x8, b""))
                except Exception:
                    pass
            self._sock = None
            if sock is not None:
                try:
                    sock.close()
                except Exception:
                    pass


# ── Gemini Live voice session ──────────────────────────────────────────────

def build_setup_message(model: str, system_instruction: str = "",
                        voice_name: str = "Aoede") -> dict:
    """The first message a Live session sends — unit-testable."""
    model_name = model if str(model).startswith("models/") \
        else f"models/{model}"
    setup: dict = {
        "model": model_name,
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {
                "voiceName": voice_name or "Aoede"}}},
        },
        "inputAudioTranscription": {},
        "outputAudioTranscription": {},
        "realtimeInputConfig": {
            "automaticActivityDetection": {"disabled": False},
            "activityHandling": "START_OF_ACTIVITY_INTERRUPTS",
            "turnCoverage": "TURN_INCLUDES_ONLY_ACTIVITY",
        },
    }
    if system_instruction:
        setup["systemInstruction"] = {
            "parts": [{"text": system_instruction}]}
    return {"setup": setup}


def _call_callback(callback, *args) -> None:
    """Call a callback with as many args as it accepts, so legacy
    1-/2-arg GUI callbacks keep working beside the full contract."""
    if callback is None:
        return
    try:
        params = list(inspect.signature(callback).parameters.values())
    except (TypeError, ValueError):
        callback(*args)
        return
    positional = [p for p in params if p.kind in
                  (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)]
    if any(p.kind == p.VAR_POSITIONAL for p in params):
        callback(*args)
    else:
        callback(*args[:len(positional)])


class LiveSession:
    """One Gemini Live voice session.

    Callbacks (set as attributes before start()):
        on_audio(pcm, sample_rate)   — model audio, 24 kHz PCM16 mono
        on_text(text)                — model text parts
        on_transcript(text, who, final) — aggregated "user"/"model"
                                       transcription; partial updates
                                       have final=False
        on_state(state)              — "listening" (only ever after
                                       setupComplete) | "speaking" |
                                       "interrupted" | "error" | "closed"
        on_error(message)            — Roman Urdu, once per failure
        on_turn_complete()           — optional, generation+turn done
        on_generation_complete()     — optional
        on_interrupted()             — optional

    start(timeout) blocks until setupComplete or raises GeminiError.
    The receive loop then runs on a daemon thread; a recv timeout
    never ends the session. stop() is idempotent and suppresses the
    expected-close error.
    """

    def __init__(self, api_key: str, model: str = DEFAULT_LIVE_MODEL,
                 system_instruction: str = "",
                 voice_name: str = "Aoede", ws_factory=None):
        self.api_key = api_key or ""
        self.model = model
        self.system_instruction = system_instruction
        self.voice_name = voice_name or "Aoede"
        self._ws_factory = ws_factory
        self.on_audio = None
        self.on_text = None
        self.on_transcript = None
        self.on_state = None
        self.on_error = None
        self.on_turn_complete = None
        self.on_generation_complete = None
        self.on_interrupted = None
        self.resumption_handle: str | None = None
        self._ws = None
        self._thread: threading.Thread | None = None
        self._running = False
        self._starting = False
        self._setup_complete = False
        self._stopping = False
        self._closed_emitted = True
        self._error_emitted = False
        self._speaking = False
        self._buffered: list[dict] = []
        self._input_transcript = ""
        self._output_transcript = ""
        self._lock = threading.Lock()

    @property
    def is_connected(self) -> bool:
        return bool(self._running and self._ws is not None
                    and not getattr(self._ws, "is_closed", False))

    @property
    def is_setup_complete(self) -> bool:
        return bool(self._setup_complete)

    # -- lifecycle ----------------------------------------------------------
    def start(self, timeout: float = 15.0) -> None:
        with self._lock:
            if self._running and self._setup_complete:
                return
            if self._starting:
                raise GeminiError(
                    "Gemini Live session pehle se start ho raha hai — "
                    "thoda intezar karein.")
            if not self.api_key:
                raise classify_gemini_error("no Gemini API key")
            self._starting = True
            self._stopping = False
            self._error_emitted = False
            self._closed_emitted = False
            self._setup_complete = False
            self._speaking = False
            self._buffered = []
            self._input_transcript = ""
            self._output_transcript = ""
        path = f"{LIVE_WS_PATH}?key={self.api_key}"
        if self._ws_factory is not None:
            ws = self._ws_factory(LIVE_WS_HOST, path)
        else:
            ws = WebSocketClient(
                LIVE_WS_HOST, path,
                timeout=max(1.0, min(30.0, float(timeout or 15.0))))
        self._ws = ws
        deadline = time.monotonic() + max(0.05, float(timeout or 15.0))
        try:
            ws.connect()
            ws.send_json(build_setup_message(
                self.model, self.system_instruction, self.voice_name))
            self._await_setup(ws, deadline)
        except GeminiError as exc:
            with self._lock:
                self._starting = False
            self._cleanup_ws()
            raise classify_gemini_error(
                str(exc), self.api_key, context="setup")
        except Exception as exc:
            with self._lock:
                self._starting = False
            self._cleanup_ws()
            raise classify_gemini_error(
                str(exc), self.api_key, context="setup")
        with self._lock:
            self._starting = False
            self._setup_complete = True
            self._running = True
            self._thread = threading.Thread(
                target=self._recv_loop, daemon=True, name="nova-live-recv")
            self._thread.start()
        # Listening is emitted only now — after setupComplete.
        self._emit_state("listening")

    def _await_setup(self, ws, deadline: float) -> None:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise GeminiError(
                    "Gemini Live setup timeout — server ne waqt par "
                    "jawab nahi diya, dobara try karein.")
            try:
                msg = ws.recv_text(timeout=remaining)
            except WebSocketTimeout:
                raise GeminiError(
                    "Gemini Live setup timeout — server ne waqt par "
                    "jawab nahi diya, dobara try karein.")
            if msg is None:
                code = getattr(ws, "close_code", None)
                reason = getattr(ws, "close_reason", "") or ""
                raise GeminiError(
                    f"connection closed during setup "
                    f"(code {code}: {reason})".strip())
            try:
                data = json.loads(msg)
            except Exception:
                continue
            if not isinstance(data, dict):
                continue
            if "setupComplete" in data:
                return
            if "error" in data:
                raise GeminiError(self._server_error_text(data["error"]))
            if "goAway" in data:
                raise GeminiError(
                    "Gemini server session band kar raha hai "
                    "(goAway) — dobara try karein.")
            # Anything else arriving during setup is handled after
            # setupComplete, in order, by the receive loop.
            self._buffered.append(data)

    def _cleanup_ws(self) -> None:
        ws, self._ws = self._ws, None
        self._running = False
        self._setup_complete = False
        if ws is not None:
            try:
                ws.close()
            except Exception:
                pass

    def stop(self) -> None:
        with self._lock:
            if self._ws is None and not self._running \
                    and not self._starting:
                return
            self._stopping = True
            self._running = False
            self._setup_complete = False
            ws, self._ws = self._ws, None
            thread = self._thread
        if ws is not None:
            try:
                ws.close()
            except Exception:
                pass
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2.0)
        self._emit_closed()

    # -- sending --------------------------------------------------------------
    def _require_ready(self):
        ws = self._ws
        if ws is None or not self._running or not self._setup_complete \
                or getattr(ws, "is_closed", False):
            raise GeminiError(
                "Gemini Live session connected nahi hai — pehle voice "
                "start karein, phir baat karein.")
        return ws

    def _send(self, payload: dict) -> None:
        ws = self._require_ready()
        try:
            ws.send_json(payload)
        except GeminiError:
            raise
        except Exception as exc:
            raise classify_gemini_error(str(exc), self.api_key,
                                        context="closed")

    def send_audio(self, pcm: bytes) -> None:
        """16 kHz 16-bit mono PCM from the mic."""
        if not pcm:
            self._require_ready()
            return
        pcm = bytes(pcm[:len(pcm) - (len(pcm) % 2)])
        self._send({"realtimeInput": {"audio": {
            "mimeType": f"audio/pcm;rate={AUDIO_INPUT_SAMPLE_RATE}",
            "data": base64.b64encode(pcm).decode("ascii")}}})

    def send_text(self, text: str) -> None:
        """Typed text into the same Live conversation."""
        text = str(text or "")
        if not text.strip():
            raise GeminiError("Khali text bheja nahi ja sakta.")
        self._send({"realtimeInput": {"text": text}})

    def send_audio_stream_end(self) -> None:
        self._send({"realtimeInput": {"audioStreamEnd": True}})

    def send_activity_start(self) -> None:
        self._send({"realtimeInput": {"activityStart": {}}})

    def send_activity_end(self) -> None:
        self._send({"realtimeInput": {"activityEnd": {}}})

    # -- receiving --------------------------------------------------------------
    def _recv_loop(self) -> None:
        ws = self._ws
        try:
            buffered, self._buffered = self._buffered, []
            for data in buffered:
                if not self._running:
                    return
                self._handle_message(data)
            while self._running and not self._stopping:
                try:
                    msg = ws.recv_text(timeout=1.0)
                except WebSocketTimeout:
                    continue  # silence is normal; session lives
                except Exception as exc:
                    if not self._stopping:
                        self._fail(classify_gemini_error(
                            str(exc), self.api_key, context="closed"))
                    return
                if msg is None:
                    if not self._stopping:
                        code = getattr(ws, "close_code", None)
                        reason = getattr(ws, "close_reason", "") or ""
                        detail = f"code {code}" + \
                            (f": {reason}" if reason else "")
                        self._fail(GeminiError(
                            "Gemini Live connection band ho gaya "
                            f"({detail}) — dobara voice start karein."))
                    return
                try:
                    data = json.loads(msg)
                except Exception:
                    continue
                if isinstance(data, dict):
                    try:
                        self._handle_message(data)
                    except Exception:
                        # A bad message must not kill the session.
                        continue
                    if not self._running:
                        return
        finally:
            if self._stopping:
                self._emit_closed()

    def _fail(self, error: GeminiError) -> None:
        """Unexpected close/error: on_error once, state error/closed."""
        self._running = False
        self._setup_complete = False
        self._speaking = False
        ws, self._ws = self._ws, None
        if ws is not None:
            try:
                ws.close()
            except Exception:
                pass
        if not self._error_emitted:
            self._error_emitted = True
            self._emit_error(str(error))
        self._emit_state("error")
        self._emit_closed()

    @staticmethod
    def _server_error_text(error) -> str:
        if isinstance(error, dict):
            parts = [str(error.get(k)) for k in ("code", "status", "message")
                     if error.get(k) not in (None, "")]
            return " ".join(parts) or json.dumps(error)[:240]
        return str(error)

    def _handle_message(self, msg: dict) -> None:
        if not isinstance(msg, dict):
            return
        if "setupComplete" in msg:
            self._setup_complete = True
            return
        if "error" in msg:
            self._fail(classify_gemini_error(
                self._server_error_text(msg["error"]), self.api_key))
            return
        if "goAway" in msg:
            go = msg.get("goAway") or {}
            time_left = go.get("timeLeft") if isinstance(go, dict) else None
            suffix = f" ({time_left} baqi)" if time_left else ""
            self._fail(GeminiError(
                "Gemini server yeh session band kar raha hai"
                f"{suffix} — dobara voice start karein."))
            return
        if "sessionResumptionUpdate" in msg:
            update = msg.get("sessionResumptionUpdate") or {}
            if isinstance(update, dict) and update.get("newHandle"):
                self.resumption_handle = str(update["newHandle"])
            return
        if "toolCall" in msg:
            self._answer_tool_call(msg.get("toolCall") or {})
            return
        if "toolCallCancellation" in msg or "usageMetadata" in msg:
            return

        content = msg.get("serverContent") or {}
        if not isinstance(content, dict):
            return

        if content.get("interrupted") is True:
            self._speaking = False
            self._finalize_transcript("model")
            _call_callback(getattr(self, "on_interrupted", None))
            self._emit_state("interrupted")
            self._emit_state("listening")
            # Other fields in the same message still count.
        # interrupted=false (or absent) is explicitly NOT an interrupt.

        turn = content.get("modelTurn") or {}
        for part in turn.get("parts", []) if isinstance(turn, dict) else []:
            if not isinstance(part, dict):
                continue
            inline = part.get("inlineData") or {}
            mime = str(inline.get("mimeType", ""))
            if mime.startswith("audio/") and inline.get("data"):
                try:
                    data = base64.b64decode(inline["data"])
                except Exception:
                    data = b""
                if data:
                    rate = AUDIO_OUTPUT_SAMPLE_RATE
                    match = re.search(r"rate=(\d+)", mime)
                    if match:
                        rate = int(match.group(1))
                    if not getattr(self, "_speaking", False):
                        self._speaking = True
                        self._emit_state("speaking")
                    _call_callback(getattr(self, "on_audio", None),
                                   data, rate)
            if part.get("text"):
                _call_callback(getattr(self, "on_text", None),
                               part["text"])

        self._handle_transcription(content.get("inputTranscription"),
                                   "user")
        self._handle_transcription(content.get("outputTranscription"),
                                   "model")

        if content.get("generationComplete") is True:
            self._finalize_transcript("model")
            _call_callback(getattr(self, "on_generation_complete", None))
        if content.get("turnComplete") is True:
            self._finalize_transcript("user")
            self._finalize_transcript("model")
            self._speaking = False
            _call_callback(getattr(self, "on_turn_complete", None))
            self._emit_state("listening")

    def _handle_transcription(self, transcription, who: str) -> None:
        if not isinstance(transcription, dict):
            return
        text = transcription.get("text") or ""
        if text:
            if who == "user":
                self._input_transcript = \
                    getattr(self, "_input_transcript", "") + text
                aggregated = self._input_transcript
            else:
                self._output_transcript = \
                    getattr(self, "_output_transcript", "") + text
                aggregated = self._output_transcript
            self._emit_transcript(aggregated, who, False)
        if transcription.get("finished") is True:
            self._finalize_transcript(who)

    def _finalize_transcript(self, who: str) -> None:
        if who == "user":
            text = getattr(self, "_input_transcript", "")
            self._input_transcript = ""
        else:
            text = getattr(self, "_output_transcript", "")
            self._output_transcript = ""
        if text:
            self._emit_transcript(text, who, True)

    def _emit_transcript(self, text: str, who: str, final: bool) -> None:
        callback = getattr(self, "on_transcript", None)
        if callback is None:
            return
        # Legacy 2-arg callbacks get the final transcript only, so
        # they never see the same line twice (partial + final).
        try:
            params = list(inspect.signature(callback).parameters.values())
            positional = [q for q in params if q.kind in
                          (q.POSITIONAL_ONLY, q.POSITIONAL_OR_KEYWORD)]
            legacy = not any(q.kind == q.VAR_POSITIONAL for q in params) \
                and len(positional) < 3
        except (TypeError, ValueError):
            legacy = False
        if legacy and not final:
            return
        _call_callback(callback, text, who, final)

    def _answer_tool_call(self, tool_call: dict) -> None:
        """No Live tools are declared, so answer every call with an
        error response — otherwise the session hangs waiting."""
        calls = tool_call.get("functionCalls") or []
        responses = []
        for call in calls:
            if not isinstance(call, dict):
                continue
            response = {"response": {"error":
                        "Nova Live tools available nahi hain."}}
            if call.get("id"):
                response["id"] = call["id"]
            if call.get("name"):
                response["name"] = call["name"]
            responses.append(response)
        if not responses:
            return
        ws = self._ws
        if ws is None:
            return
        try:
            ws.send_json({"toolResponse":
                          {"functionResponses": responses}})
        except Exception:
            pass

    # -- helpers ------------------------------------------------------------------
    def _emit_state(self, state: str) -> None:
        try:
            _call_callback(getattr(self, "on_state", None), state)
        except Exception:
            pass

    def _emit_error(self, message: str) -> None:
        try:
            _call_callback(getattr(self, "on_error", None), message)
        except Exception:
            pass

    def _emit_closed(self) -> None:
        if getattr(self, "_closed_emitted", True):
            return
        self._closed_emitted = True
        self._emit_state("closed")
