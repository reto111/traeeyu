"""
薄代理：前端 → 本 server → 通义 DashScope API（零 Flask 依赖，纯标准库）

用法:
  1) 复制 .env.example → .env，填入 DASHSCOPE_API_KEY
  2) python tools/server.py
     → 默认 http://localhost:8787

只在本地跑，密钥不进 Git。.env 已在 .gitignore。
"""

import os, sys, json, time, re, urllib.request, urllib.error
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

# ========== 读 .env（纯文件解析，不用 python-dotenv）==========
def _load_env():
    env_file = Path(__file__).resolve().parent.parent / ".env"
    if not env_file.exists(): return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line: continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v

try:
    from pathlib import Path
    _load_env()
except Exception:
    pass

API_KEY = os.getenv("DASHSCOPE_API_KEY", "")
MODEL = os.getenv("DASHSCOPE_MODEL", "qwen-plus")
ENDPOINT = os.getenv("DASHSCOPE_ENDPOINT",
                     "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions")
PORT = int(os.getenv("SERVER_PORT", "8787"))

SYSTEM_PROMPT = """你是一名中国高校俄语专业的资深教师，熟悉俄语专四（ТЕМ-4）的出题规律和考点。
请根据用户给出的俄语专四选择题题目，输出一份"三段式解析"。

输出必须是合法 JSON，严格遵循以下结构（不要加任何 markdown 代码块标记，直接返回 JSON 对象）：

{
  "originalMeaning": "俄语题干的中文翻译（准确、自然，不要逐词硬译）",
  "correctReason": "正确选项的理由，说明为什么这是正确答案",
  "distractorReasons": [
    {"optionIndex": 1, "reason": "干扰项 A 错在哪里"},
    {"optionIndex": 2, "reason": "干扰项 Б 错在哪里"},
    {"optionIndex": 4, "reason": "干扰项 Г 错在哪里"}
  ],
  "grammarPoints": ["考点1", "考点2", "考点3"],
  "notes": ""
}

要求：
1. distractorReasons 要列出所有非正确选项（共 3 个），optionIndex 对应选项序号 1-4
2. grammarPoints 是这道题考察的语法点/词汇点标签，2-5 个，用中文简短词组
3. 语言要专业但易懂，面向大二备考专四的学生
4. 如果涉及语法术语，用俄语原文加中文解释，例如 "видовые формы глагола（动词体）"
5. 请仔细核对正确答案，reason 要准确，不要自相矛盾"""


def _build_user_prompt(q):
    options_text = "\n".join(
        f"  {chr(ord('А') + i)}. {q['options'][i]}"
        for i in range(4)
    )
    return f"""题目 ID: {q.get('id', '?')}
年份: {q.get('year', '?')}
题型: {q.get('section', '?')}
正确答案: {chr(ord('А') + q.get('answer', 1) - 1)}

俄语题干:
{q.get('stem', '')}

选项:
{options_text}

请按要求输出 JSON 格式的三段式解析。"""


def _call_dashscope(messages):
    """调通义 API，返回 (raw_content, elapsed_sec) 或 raise"""
    payload = json.dumps({
        "model": MODEL,
        "messages": messages,
        "temperature": 0.3,
        "max_tokens": 1500,
    }).encode("utf-8")

    req = urllib.request.Request(
        ENDPOINT,
        data=payload,
        headers={
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = resp.read().decode("utf-8")
    elapsed = round(time.time() - t0, 2)
    parsed = json.loads(body)
    content = parsed["choices"][0]["message"]["content"].strip()
    # 去掉 markdown 包裹
    if content.startswith("```"):
        first = content.find("\n")
        last = content.rfind("```")
        if first > 0 and last > first:
            content = content[first + 1:last].strip()
    return content, elapsed


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write(f"[AI] {self.address_string()} - {fmt % args}\n")

    def _send_json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_body(self):
        n = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(n) if n else b""
        return json.loads(raw.decode("utf-8")) if raw else {}

    def do_OPTIONS(self):
        self._send_json(200, {"ok": True})

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            self._send_json(200, {
                "ok": True,
                "model": MODEL,
                "api_key_set": bool(API_KEY),
            })
        else:
            self._send_json(404, {"error": "not found"})

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/ai/analyze":
            self._handle_analyze()
        elif parsed.path == "/api/ai/batch":
            self._handle_batch()
        else:
            self._send_json(404, {"error": "not found"})

    def _handle_analyze(self):
        if not API_KEY:
            self._send_json(500, {"error": "API key 未配置。请在 .env 中设 DASHSCOPE_API_KEY"}); return
        data = self._read_body()
        q = data.get("question")
        if not q:
            self._send_json(400, {"error": "请求体需要 { question: {...} }"}); return

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": _build_user_prompt(q)},
        ]
        try:
            content, elapsed = _call_dashscope(messages)
            parsed = json.loads(content)
            parsed.setdefault("state", "draft")
            self._send_json(200, {
                "analysis": parsed,
                "meta": {"elapsed_sec": elapsed, "model": MODEL},
            })
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")[:500]
            self._send_json(500, {"error": f"API HTTP {e.code}", "detail": detail})
        except urllib.error.URLError as e:
            self._send_json(502, {"error": f"连接 API 失败: {e.reason}"})
        except json.JSONDecodeError as e:
            self._send_json(502, {"error": f"AI 输出不是合法 JSON: {e}", "raw": content[:800] if 'content' in dir() else ""})
        except Exception as e:
            self._send_json(500, {"error": str(e)})

    def _handle_batch(self):
        if not API_KEY:
            self._send_json(500, {"error": "API key 未配置"}); return
        data = self._read_body()
        questions = data.get("questions", [])
        if not questions:
            self._send_json(400, {"error": "需要 questions 数组"}); return
        if len(questions) > 10:
            self._send_json(400, {"error": "单次最多 10 题"}); return

        results = []
        for q in questions:
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": _build_user_prompt(q)},
            ]
            try:
                content, _ = _call_dashscope(messages)
                parsed = json.loads(content)
                parsed["state"] = "draft"
                results.append({"id": q.get("id"), "ok": True, "analysis": parsed})
            except Exception as e:
                results.append({"id": q.get("id"), "ok": False, "error": str(e)})
        self._send_json(200, {"results": results})


if __name__ == "__main__":
    print(f"[AI Server] model={MODEL}  endpoint={ENDPOINT}")
    print(f"[AI Server] API key {'OK' if API_KEY else 'MISSING - 请在 .env 填 DASHSCOPE_API_KEY'}")
    print(f"[AI Server] listening on http://localhost:{PORT}")
    HTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
