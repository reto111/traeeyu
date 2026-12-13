/**
 * AI 调用模块 —— 前端 ↔ 本地薄代理 server.py
 *
 * 用法:
 *   AI.isAvailable()        // → bool，检测 server 是否启动
 *   AI.analyze(questionObj) // → Promise<{analysis, meta}>
 *   AI.batch([..qs])        // → Promise<[{id, ok, analysis/error}]>
 *
 * server 默认 http://localhost:8787
 */
const AI = (() => {
  const BASE = (localStorage.getItem('ai_server_url') || 'http://localhost:8787').replace(/\/$/, '');

  async function isAvailable() {
    try {
      const r = await fetch(`${BASE}/api/health`, { method: 'GET' });
      const d = await r.json();
      return !!(d && d.ok);
    } catch { return false; }
  }

  async function analyze(questionObj) {
    const r = await fetch(`${BASE}/api/ai/analyze`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: questionObj }),
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || `HTTP ${r.status}`);
    return d;
  }

  async function batch(questions) {
    const r = await fetch(`${BASE}/api/ai/batch`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ questions }),
    });
    const d = await r.json();
    if (!r.ok) throw new Error(d.error || `HTTP ${r.status}`);
    return d;
  }

  // 小工具：把 AI 返回的 analysis 对象变成 admin.html 编辑器能识别的 draft
  function toDraft(aiResp, originalState = 'empty') {
    if (!aiResp || !aiResp.analysis) return null;
    const a = aiResp.analysis;
    return {
      state: 'draft',  // AI 生成一律 draft
      originalMeaning: a.originalMeaning || '',
      correctReason: a.correctReason || '',
      distractorReasons: (a.distractorReasons || []).map(d => ({
        optionIndex: Number(d.optionIndex),
        reason: d.reason || '',
      })),
      grammarPoints: a.grammarPoints || [],
      notes: `[AI 生成 · ${new Date().toLocaleString()}] ${a.notes || ''}`.trim(),
    };
  }

  return { BASE, isAvailable, analyze, batch, toDraft };
})();
