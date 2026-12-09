/* ===== 通用工具函数 ===== */

// 解析 URL 查询参数
function getQuery() {
  const q = {};
  new URLSearchParams(window.location.search).forEach((v, k) => q[k] = v);
  return q;
}

// 格式化俄语选项文本（去掉 A. / Б. 等前缀，返回选项内容本身）
function extractOptionText(optStr) {
  // 原始选项可能是 "А. чтобы" 或 "A. чтобы" 或无前缀 "чтобы"
  return optStr.replace(/^[А-Яа-яA-Z]\.\s*/, '').trim();
}

// 把 1-based 索引转为俄文字母
const RU_LETTERS = ['А', 'Б', 'В', 'Г', 'Д', 'Е', 'Ж', 'З', 'И', 'К'];
const EN_LETTERS = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J'];
function optionLetter(idx, lang = 'RU') {
  return (lang === 'RU' ? RU_LETTERS : EN_LETTERS)[idx - 1] || String.fromCharCode(64 + idx);
}

// 格式化当前时间
function fmtTime(ts) {
  const d = new Date(ts);
  return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')} ${String(d.getHours()).padStart(2,'0')}:${String(d.getMinutes()).padStart(2,'0')}`;
}

// 加载中/错误提示
function showLoading(el, text = '加载中…') {
  el.innerHTML = `<div class="loading">⏳ ${text}</div>`;
}
function showError(el, text) {
  el.innerHTML = `<div class="error">❌ ${text}</div>`;
}

// 确认对话框
function confirmDialog(msg) { return window.confirm(msg); }
