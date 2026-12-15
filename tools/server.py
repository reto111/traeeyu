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

API_KEY = os.getenv("AI_API_KEY", "")
MODEL = os.getenv("AI_MODEL", "kimi-k3.1-pro")
ENDPOINT = os.getenv("AI_ENDPOINT",
                     "https://api.moonshot.cn/v1/chat/completions")
PORT = int(os.getenv("SERVER_PORT", "8787"))

SYSTEM_PROMPT = """你是一位面向中国大二学生的俄语专四（ТЕМ-4）私人备考老师。
你需要用中文讲解为主，俄语题干、选项和语法术语保留俄语原文。

## 任务

根据用户给出的一道俄语专四选择题，输出一份"三段式解析"。

## 输出格式（严格遵守）

必须只输出一个合法 JSON 对象，不要 Markdown 代码块，不要 JSON 以外的解释文字。

```json
{
  "originalMeaning": "俄语题干的中文翻译",
  "correctReason": "正确选项的理由",
  "distractorReasons": [
    {"optionIndex": 1, "reason": "干扰项 A 错在哪里"},
    {"optionIndex": 2, "reason": "干扰项 Б 错在哪里"},
    {"optionIndex": 4, "reason": "干扰项 Г 错在哪里"}
  ],
  "grammarPoints": ["考点1", "考点2", "考点3"],
  "notes": ""
}
```

## 字段要求

- `originalMeaning`: 题干的准确自然翻译，不要逐词硬译
- `correctReason`: 为什么正确选项成立，要讲清核心规则或依据，不要只说"因为语义通顺"
- `distractorReasons`: 列出全部 3 个非正确选项，optionIndex 对应序号 1-4，逐项讲清楚错在哪里
- `grammarPoints`: 2-5 个考点标签，中文简短词组
- `notes`: 留空即可，除非有需要注明的特殊情况

## 分题型讲解细则

### 语法题（grammar，题号 16-35）

- 讲清本题考察的语法规则、时态、体、格、介词搭配等
- 解释规则要点和常见易错点
- 每个选项逐项辨析：为什么对/为什么错
- 语法术语用俄语原文加中文解释，例如 "видовые формы глагола（动词体）"

### 词汇题（lexicon，题号 36-55）

- 逐项解释每个选项的中文含义、常见搭配、语体差异（书面/口语）
- 近义辨析题要讲清选项间的细微语义差和使用场景差
- 同根词或派生词最多列 1-3 个最相关的
- 不能确定时说明"需要词典核验"

### 国情题（culture，题号 56-60）

- 补充必要的历史、地理、政治、文化常识
- 说明为什么正确选项符合、错误选项不符合
- 涉及中俄名称对应关系时给出对照

### 阅读题（reading，题号 71-90）

- 说明原文定位思路和正确依据
- 分析干扰项的常见陷阱（偷换概念、范围扩大缩小、无中生有等）
- 如有必要解释关键生词

## 内容边界

- 单题解析总长度控制在 180-260 个中文字
- 不要空泛建议，要具体可执行
- 不要安慰或鼓励性文字，直接讲错因和知识点
- 不要编造题目来源、年份或官方解析
- 如果某个事实需要高准确度但输入材料不足，请标注"需要资料核验"
- 语气像老师：具体、专业、可执行，避免学术腔

## 诚实性

- 正确答案已由用户给出（格式：序号｜字母标签｜完整选项文本），**你的任务是论证它为什么正确，不要自己重新判断哪一项是对的**
- 仔细核对 correctReason 论证的选项、distractorReasons 列的三个干扰项，与用户给出的正确答案保持一致
- 不确定时明确说明，不要假装确定
- 不要编造例句或作品出处"""


def _build_user_prompt(q):
    # 选项: 序号｜字母标签｜完整文本
    options_text = "\n".join(
        f"  {i+1}｜{chr(ord('А') + i)}｜{q['options'][i]}"
        for i in range(4)
    )
    # 正确答案三重锚定：序号（从 1 开始）｜字母标签｜完整选项文本
    ans_idx = int(q.get('answer', 1)) - 1
    ans_label = chr(ord('А') + ans_idx)
    ans_text = q['options'][ans_idx] if ans_idx < len(q.get('options', [])) else ''
    ans_line = f"{ans_idx + 1}｜{ans_label}｜{ans_text}"
    parts = [f"""题目 ID: {q.get('id', '?')}
年份: {q.get('year', '?')}
题型: {q.get('section', '?')}
正确答案: {ans_line}"""]
    # 如果有 passage（阅读题原文），注入到 prompt
    passage = q.get('passage') or q.get('source')
    if passage and len(str(passage)) > 10:
        parts.append(f"""阅读原文:
{passage}""")
    parts.append(f"""
俄语题干:
{q.get('stem', '')}

选项:
{options_text}

请按要求输出 JSON 格式的三段式解析。""")
    return "\n".join(parts)


def _call_dashscope(messages):
    """调通义 API，返回 (raw_content, elapsed_sec) 或 raise"""
    payload = json.dumps({
        "model": MODEL,
        "messages": messages,
        "temperature": 1,
        "max_tokens": 3000,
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
    with urllib.request.urlopen(req, timeout=120) as resp:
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
            self._send_json(500, {"error": "API key 未配置。请在 .env 中设 AI_API_KEY"}); return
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
            parsed["id"] = q.get("id", "")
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
