/* ===== 数据加载模块 =====
 * 从 /data/questions/ 下加载所有年份 JSON 文件
 * 从 /data/analyses/ 下加载解析
 */

const DataLoader = (() => {
  let _allQuestions = null;  // { "2023": [...], "2022": [...] }
  let _allAnalyses = null;   // { "2023-vocab-01": {...}, ... }
  let _allPassages = null;   // { "2023-reading-text-1": {...}, ... }

  // 俄语专四题型（数据里实际出现的 section）
  const SECTION_LABELS = {
    grammar: '语法',
    lexicon: '词汇',
    culture: '国情',
    reading: '阅读'
  };

  // 需要导入的年份列表（后续可以自动扫描）
  const YEARS_TO_LOAD = [2024, 2023, 2022, 2021, 2019, 2018, 2017];

  async function loadAll() {
    if (_allQuestions !== null) return { questions: _allQuestions, analyses: _allAnalyses, passages: _allPassages };
    const TS = Date.now(); // cache busting

    _allQuestions = {};
    _allAnalyses = {};
    _allPassages = {};

    // 并行加载所有年份
    const yearPromises = YEARS_TO_LOAD.map(async (year) => {
      try {
        const resp = await fetch(`../data/questions/${year}.json?_t=${TS}`);
        if (!resp.ok) return; // 没有这个年份的文件，跳过
        const data = await resp.json();
        _allQuestions[year] = data.questions || [];
      } catch (e) {
        console.warn(`[DataLoader] Failed to load ${year}.json:`, e.message);
      }
    });
    await Promise.all(yearPromises);

    // 加载解析（按题独立文件，每题一个 JSON）
    const allQIds = [];
    Object.values(_allQuestions).forEach(arr => arr.forEach(q => allQIds.push(q.id)));
    const aPromises = allQIds.map(id =>
      fetch(`../data/analyses/${id}.json?_t=${TS}`)
        .then(r => r.ok ? r.json() : null)
        .then(a => {
          if (a) {
            // 兜底：有些 AI 生成的文件只有 id 没有 questionId
            if (!a.questionId && a.id) a.questionId = a.id;
            _allAnalyses[a.questionId || id] = a;
          }
        })
        .catch(() => { /* 这道题没有解析，正常 */ })
    );
    await Promise.all(aPromises);

    // 加载 passages（独立 JSON）
    try {
      const resp = await fetch(`../data/passages/passages.json`);
      if (resp.ok) {
        const data = await resp.json();
        if (typeof data === 'object') {
          _allPassages = data;
        }
      }
    } catch (e) { /* 没有 passages.json 很正常 */ }

    return { questions: _allQuestions, analyses: _allAnalyses, passages: _allPassages };
  }

  function getYears() {
    return Object.keys(_allQuestions || {}).map(Number).sort((a, b) => b - a);
  }

  function getYearQuestions(year) {
    return _allQuestions[year] || [];
  }

  // section 显示顺序（按专四真题实际先后）
  const SECTION_ORDER = ['grammar', 'lexicon', 'culture', 'reading'];

  function getYearSections(year) {
    const questions = getYearQuestions(year);
    const sections = {};
    questions.forEach(q => {
      if (!sections[q.section]) sections[q.section] = [];
      sections[q.section].push(q);
    });
    // 按 SECTION_ORDER 重排（Object 保持插入顺序）
    const ordered = {};
    SECTION_ORDER.forEach(sec => { if (sections[sec]) ordered[sec] = sections[sec]; });
    // 未知 section 放后面
    Object.keys(sections).forEach(sec => { if (!ordered[sec]) ordered[sec] = sections[sec]; });
    return ordered;
  }

  function getQuestion(year, section, index) {
    const questions = getYearQuestions(year);
    return questions.find(q =>
      q.section === section && Number(q.index) === Number(index)
    );
  }

  function getQuestionById(id) {
    for (const year in _allQuestions) {
      const found = _allQuestions[year].find(q => q.id === id);
      if (found) return found;
    }
    return null;
  }

  function getAnalysis(questionId) {
    return _allAnalyses[questionId] || null;
  }

  function getPassage(passageId) {
    return _allPassages ? (_allPassages[passageId] || null) : null;
  }

  // 随机抽题：从所有 status=ok 的题里按条件抽
  function pickRandomQuestions({ years, sections, count, grammarPoints }) {
    const pool = [];
    years.forEach(y => {
      const yearQs = getYearQuestions(y).filter(q =>
        (!sections || sections.includes(q.section)) &&
        q.status !== 'unverified' &&
        (!grammarPoints || grammarPoints.length === 0 || _hasGrammarPoint(q.id, grammarPoints))
      );
      pool.push(...yearQs);
    });
    // Fisher-Yates 洗牌
    for (let i = pool.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [pool[i], pool[j]] = [pool[j], pool[i]];
    }
    return pool.slice(0, Math.min(count, pool.length));
  }

  function _hasGrammarPoint(questionId, targetPoints) {
    const ana = _allAnalyses[questionId];
    if (!ana || !ana.grammarPoints) return false;
    return targetPoints.some(tp => ana.grammarPoints.includes(tp));
  }

  // 获取所有考点标签（按频次排序）
  function getAllGrammarPoints({ minCount = 1, section = null } = {}) {
    const counter = {};
    Object.values(_allAnalyses || {}).forEach(ana => {
      if (!ana.grammarPoints) return;
      if (section) {
        // 过滤 section：从 questionId 推断
        const parts = ana.questionId.split('-');
        if (parts[1] !== section) return;
      }
      ana.grammarPoints.forEach(t => {
        const k = t.trim();
        counter[k] = (counter[k] || 0) + 1;
      });
    });
    return Object.entries(counter)
      .filter(([, c]) => c >= minCount)
      .map(([tag, count]) => ({ tag, count }))
      .sort((a, b) => b.count - a.count);
  }

  // 按考点过滤某 section 的题目
  function filterQuestionsByGrammarPoints(questions, targetPoints) {
    if (!targetPoints || targetPoints.length === 0) return questions;
    return questions.filter(q => _hasGrammarPoint(q.id, targetPoints));
  }

  // 同考点相关推荐：优先共享 grammarPoints 最多的其他题
  // fallback：grammarPoints 无重叠时，退化为同 section + 同题号
  function getRelatedByGrammarPoints(questionId, limit = 5) {
    const ana = _allAnalyses[questionId];
    const parts = questionId.split('-');
    const myYear = parts[0], mySec = parts[1];
    const myIdx = parseInt(parts[2], 10);

    // ===== 阶段 1：按 grammarPoints 重叠匹配 =====
    if (ana && ana.grammarPoints && ana.grammarPoints.length > 0) {
      const myPoints = new Set(ana.grammarPoints);
      const scored = [];
      Object.values(_allAnalyses).forEach(other => {
        if (other.questionId === questionId) return;
        if (!other.grammarPoints) return;
        let overlap = 0;
        other.grammarPoints.forEach(t => { if (myPoints.has(t)) overlap++; });
        if (overlap > 0) {
          const op = other.questionId.split('-');
          const sameSec = op[1] === mySec ? 1 : 0;
          scored.push({
            id: other.questionId, overlap, sameSec,
            score: overlap * 2 + sameSec,
            year: op[0], sec: op[1]
          });
        }
      });
      scored.sort((a, b) => b.score - a.score);
      if (scored.length >= 2) return scored.slice(0, limit);
      // grammarPoints 匹配太少，继续走 fallback
    }

    // ===== 阶段 2 fallback：同 section + 同题号，跨年份均匀抽取 =====
    const byYear = {};  // { year: [{qid, year, sec}] }
    Object.keys(_allAnalyses).forEach(qid => {
      if (qid === questionId) return;
      const op = qid.split('-');
      if (op[1] !== mySec) return;
      const theirIdx = parseInt(op[2], 10);
      if (isNaN(theirIdx)) return;
      const year = op[0];
      if (year === myYear) return;
      // 匹配同题号优先，±5 范围内都可接受
      const dist = Math.abs(theirIdx - myIdx);
      if (dist > 5) return;
      if (!byYear[year]) byYear[year] = [];
      byYear[year].push({ id: qid, year, sec: op[1], dist });
    });
    // 每年取 dist 最小的那 1 题，按年份升序
    const fallback = Object.values(byYear).map(arr => {
      arr.sort((a, b) => a.dist - b.dist);
      return arr[0];
    }).sort((a, b) => a.year.localeCompare(b.year));
    return fallback.slice(0, limit);
  }

  return {
    loadAll, getYears, getYearQuestions, getYearSections,
    getQuestion, getQuestionById, getAnalysis, getPassage, pickRandomQuestions,
    getAllGrammarPoints, filterQuestionsByGrammarPoints, getRelatedByGrammarPoints,
    SECTION_LABELS
  };
})();
