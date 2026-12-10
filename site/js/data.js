/* ===== 数据加载模块 =====
 * 从 /data/questions/ 下加载所有年份 JSON 文件
 * 从 /data/analyses/ 下加载解析
 */

const DataLoader = (() => {
  let _allQuestions = null;  // { "2023": [...], "2022": [...] }
  let _allAnalyses = null;   // { "2023-vocab-01": {...}, ... }
  let _allPassages = null;   // { "2023-reading-text-1": {...}, ... }

  const SECTION_LABELS = {
    grammar: '语法',
    lexicon: '词汇',
    culture: '国情',
    reading: '阅读',
    listening: '听力',
    cloze: '完形',
    translation: '翻译',
    writing: '写作'
  };

  // 需要导入的年份列表（后续可以自动扫描）
  const YEARS_TO_LOAD = [2024, 2023, 2022, 2021, 2019, 2018, 2017];

  async function loadAll() {
    if (_allQuestions !== null) return { questions: _allQuestions, analyses: _allAnalyses, passages: _allPassages };

    _allQuestions = {};
    _allAnalyses = {};
    _allPassages = {};

    // 并行加载所有年份
    const yearPromises = YEARS_TO_LOAD.map(async (year) => {
      try {
        const resp = await fetch(`../data/questions/${year}.json`);
        if (!resp.ok) return; // 没有这个年份的文件，跳过
        const data = await resp.json();
        _allQuestions[year] = data.questions || [];
      } catch (e) {
        console.warn(`[DataLoader] Failed to load ${year}.json:`, e.message);
      }
    });
    await Promise.all(yearPromises);

    // 尝试加载合并解析文件
    try {
      const resp = await fetch(`../data/analyses/analyses.json`);
      if (resp.ok) {
        const data = await resp.json();
        if (Array.isArray(data)) {
          data.forEach(a => _allAnalyses[a.questionId] = a);
        }
      }
    } catch (e) { /* 没有 analyses.json 很正常 */ }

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

  // section 显示顺序（按题目先后）
  const SECTION_ORDER = ['grammar', 'lexicon', 'culture', 'reading', 'listening', 'cloze', 'translation', 'writing'];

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
  function pickRandomQuestions({ years, sections, count }) {
    const pool = [];
    years.forEach(y => {
      const yearQs = getYearQuestions(y).filter(q =>
        (!sections || sections.includes(q.section)) &&
        q.status !== 'unverified'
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

  return {
    loadAll, getYears, getYearQuestions, getYearSections,
    getQuestion, getQuestionById, getAnalysis, getPassage, pickRandomQuestions,
    SECTION_LABELS
  };
})();
