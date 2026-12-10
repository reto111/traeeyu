/* ===== localStorage 存储 =====
 * 保存用户的答题记录、错题、测试历史
 */

const Store = (() => {
  const K_ATTEMPTS = 'aieyu_attempts';    // 当前套卷/测试的作答
  const K_PROGRESS = 'aieyu_progress';    // 当前套卷的进度（currentIdx + meta）
  const K_HISTORY = 'aieyu_history';      // 历史测试记录
  const K_WRONG = 'aieyu_wrong';          // 错题本（questionId -> count）

  function _get(key, def) {
    try { return JSON.parse(localStorage.getItem(key)) ?? def; }
    catch { return def; }
  }
  function _set(key, val) {
    try { localStorage.setItem(key, JSON.stringify(val)); } catch {}
  }

  // === 当前作答 ===
  function saveAttempt(questions) {
    // questions: [{id, answer, userAnswer}]
    _set(K_ATTEMPTS, questions);
  }
  function getAttempt() { return _get(K_ATTEMPTS, null); }
  function clearAttempt() { localStorage.removeItem(K_ATTEMPTS); }

  // === 做题进度 ===
  function saveProgress(currentIdx, meta) {
    _set(K_PROGRESS, { currentIdx, meta, savedAt: Date.now() });
  }
  function getProgress() { return _get(K_PROGRESS, null); }
  function clearProgress() { localStorage.removeItem(K_PROGRESS); }

  // === 历史记录 ===
  function addHistory(entry) {
    const list = _get(K_HISTORY, []);
    list.unshift({ ...entry, time: Date.now() });
    _set(K_HISTORY, list.slice(0, 100));
  }
  function getHistory() { return _get(K_HISTORY, []); }

  // === 错题本 ===
  function markWrong(questionId) {
    const m = _get(K_WRONG, {});
    m[questionId] = (m[questionId] || 0) + 1;
    _set(K_WRONG, m);
  }
  function markMastered(questionId) {
    const m = _get(K_WRONG, {});
    delete m[questionId];
    _set(K_WRONG, m);
  }
  function isWrong(questionId) {
    const m = _get(K_WRONG, {});
    return !!m[questionId];
  }
  function getWrongList() {
    const m = _get(K_WRONG, {});
    return Object.keys(m);
  }
  function getWrongMap() {
    return _get(K_WRONG, {});
  }

  return {
    saveAttempt, getAttempt, clearAttempt,
    saveProgress, getProgress, clearProgress,
    addHistory, getHistory,
    markWrong, markMastered, isWrong, getWrongList, getWrongMap
  };
})();
