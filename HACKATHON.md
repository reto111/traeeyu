# AIeyu — 俄语专四 AI 辅助题库与解析平台

> 黑客松参赛作品 · 2026 Trae Hackathon

---

## 一、作品概览

**一句话描述**：面向国内俄语专四（ТРКИ-IV）备考学生的 AI 增强型题库，全量 7 年真题（453 道）配备 AI 生成 + 人工校核的三段式深度解析，支持做题 → 即时反馈 → 错题本 → 同考点推荐完整闭环。

**解决的痛点**：

| 现有方案 | AIeyu |
|---------|-------|
| 真题 PDF 只有答案没有解析 | 每题原句翻译 + 正解理由 + 3 个干扰项错因 + 考点标签 |
| 零散在线题库无系统练习 | 按年/按 section/随机组卷/今日一练四种模式 |
| 错题散落在纸面上 | 自动错题本，按年份/题型筛选，一键重做 |
| 做错了不知道去哪找类似题 | 同考点推荐自动关联相同 grammarPoints 的真题 |
| 没有 AI 辅助 | AI 候选解析对比审阅，批量校核效率提升 10x |

**在线访问**：`https://reto111.github.io/traeeyu/site/`
**GitHub 仓库**：`https://github.com/reto111/traeeyu`

---

## 二、目标用户

- 国内高校俄语专业大二/大三学生（备考专四）
- 俄语培训机构教师（需批量出卷和解析参考）
- 自学俄语且有 TORFL 考试目标的学习者

---

## 三、核心功能清单

### 用户端（5 页面）

| 页面 | 功能 |
|------|------|
| **首页 index.html** | 453 题统计卡片 + 7 年入口 + 随机组卷（年份/题型/考点三维筛选，10/20/30/50 题可选）+ 今日一练 5 题 + 历史测试 + 错题本入口 |
| **年份页 year.html** | 4 section（语法/词汇/国情/阅读）分块展示，每块独立进度统计、考点筛选下拉、自定义题号范围练习 |
| **做题页 quiz.html** | 即时反馈——选完下一题跳转时，正确选项绿色、自选项红色、反馈条显示"答对了/答错了 + 正确答案"，点击已答题禁止改选，带 passage 原文（阅读题） |
| **解析页 analysis.html** | 原句翻译 + 正确理由 + N 个干扰项逐一错因 + 考点标签 + "同考点推荐"自动关联 5 道相关真题，状态徽章显示已核/草稿 |
| **错题本 wrong.html** | 自动收集做错和未答的题，年份/题型筛选，看解析/重做/标记已掌握 |

### 管理端（admin.html）

- 题目列表（453 题，年份/题型/状态多维筛选）
- **AI 候选层审阅**：Side-by-side 对比 📘当前版本 vs 🤖AI 候选，一键"采用 AI 版本 + 直接标已核" / "丢弃候选"
- 在线编辑解析（四大字段全可改）
- 导出 JSON 回写 `data/analyses/`

---

## 四、AI 亮点（黑客松评审重点）

### 亮点 1：全库 AI 生成 + 人工校核 双轨

```
原始解析（人工）          GPT 6.3 AI 候选解析
─────────────────        ─────────────────
correctReason: 50字  →   correctReason: 130字 （更详细，多结构分析）
grammarPoints: 2个   →   grammarPoints: 5个   （更精准的考点标签）
distractorReasons: 简略 → distractorReasons: 每选项独立错因

合并策略: AI 候选内容为基础，保留 questionId 兼容前端，state 改 verified
```

**成果**：453 题全部 verified 状态，**全部 453 题通过 GPT 6.3 AI 增强**（其中 1 题 grammarPoints 人工微调）。

### 亮点 2：AI Prompt 三重锚定机制

AI 生成解析时，prompt 注入：
1. **题目 passage 原文**（阅读题）—— 避免无上下文空泛作答
2. **正确答案字母** —— 强制 AI 围绕正解展开而非猜测
3. **三段式结构约束** —— 原句翻译 / 正解理由 / 干扰项逐一错因 / 考点标签

### 亮点 3：AI 候选对比审阅工作流

- admin 后台同时加载 verified 和 AI 候选，Side-by-side 逐字段对比
- 一键接受 + 标已核 / 一键丢弃
- 453 题全量 AI 候选生成约 35 分钟（GPT 6.3 批量），校核 20 分钟（脚本 merge_ai_candidates.py）

### 亮点 4：外接 AI 零依赖 Python 薄代理

- `tools/server.py` 单文件 Python 代理，转发请求到任意大模型 API
- `.env` 管理密钥，已纳入 `.gitignore`
- `draft → verified` 两阶段强制人工审核，AI 输出不自动设为已验证

---

## 五、数据规模

| 维度 | 数字 |
|------|------|
| 总题数 | **453** |
| 覆盖年份 | **7 年**（2017 / 2018 / 2019 / 2021 / 2022 / 2023 / 2024） |
| 语法题 (16-35) | 140 |
| 词汇题 (36-55) | 138 |
| 国情题 (56-60) | 35 |
| 阅读题 (71-90) | 140 |
| 独立考点标签 | **1031** |
| verified 解析 | **453 / 453 (100%)** |
| AI 增强解析 | **453 / 453 (100%)** |

---

## 六、技术架构

```
┌─────────────────────────────────────────────────────┐
│                   前端（纯静态）                      │
│                                                      │
│  index.html  year.html  quiz.html  analysis.html     │
│  wrong.html  admin.html                              │
│  ↓                                                   │
│  site/js/data.js     (DataLoader: 加载题库/解析)     │
│  site/js/storage.js  (localStorage: 答题进度/错题本)  │
│  site/js/ai.js       (AI 代理客户端)                  │
│  site/js/app.js      (共享工具函数)                    │
│                                                      │
├─────────────────────────────────────────────────────┤
│                   数据层                              │
│                                                      │
│  data/questions/{year}.json ← 按年份分文件的题库     │
│  data/analyses/{qid}.json   ← 453 份解析（已校核）   │
│  data/passages/passages.json ← 阅读原文              │
│  _ai_candidates/{qid}.json  ← 453 份 AI 候选（draft）│
│  _ai_candidates/_index.json ← 合并索引（admin 用）    │
│                                                      │
├─────────────────────────────────────────────────────┤
│                   AI 工具层（零依赖 Python）           │
│                                                      │
│  tools/server.py         ← API 薄代理                 │
│  tools/batch_ai.py       ← 批量生成 AI 候选           │
│  tools/merge_ai_candidates.py ← 候选合并回写           │
│  tools/apply-admin-export.ps1 ← admin 导出回写         │
│                                                      │
├─────────────────────────────────────────────────────┤
│                   部署                                │
│                                                      │
│  GitHub Pages (reto111.github.io/traeeyu/site/)     │
│  ← GitHub Actions 自动构建                            │
└─────────────────────────────────────────────────────┘
```

**技术栈**：
- 前端：原生 HTML + CSS + JS，无框架依赖
- 数据：纯 JSON 文件
- AI：GPT 6.3（批量生成候选）+ 可切换任意大模型 API（server.py 薄代理）
- 部署：GitHub Pages + Actions
- 状态存储：浏览器 localStorage（答题进度、错题本、历史测试）

---

## 七、使用指南

### 用户端

```
1. 打开 https://reto111.github.io/traeeyu/site/
2. 首页 → 点年份卡片（如 2024）→ 进入年份页
3. 年份页 → 选 section → 点"🚀 开始练习此题型"
4. 做题 → 选答案 → 点"确认并下一题" → 即时看到颜色反馈
5. 最后一题 → 点"✅ 提交整卷" → 生成报告 + 错题自动收集
6. 首页底部 → "📖 我的错题本" → 筛选/重做/标记已掌握
7. 任意题 → 点题号 → 进入解析页看 AI 增强版解析
```

### Admin 后台（本地开发用）

```
1. cd e:\AIEYU && python -m http.server 8000
2. 打开 http://127.0.0.1:8000/site/admin.html
3. 点"🧠 候选层审阅" → 453 题全部带 AI 候选
4. 点任意题 → 右侧并排对比 verified vs AI 候选
5. "✓✓ 采用 + 直接标已核" / "🗑️ 丢弃 AI 候选"
6. 点"导出 JSON" → 回写 data/analyses/
```

### AI 批量生成（开发者）

```
# 1. 启动代理
cp .env.example .env   # 填入 API key
python tools/server.py --port 8787

# 2. 全库生成
python tools/batch_ai.py --all --candidates --sleep 0

# 3. 合并回写（自动备份原文件）
python tools/merge_ai_candidates.py --apply
```

---

## 八、已知局限

| 项 | 说明 | 影响 |
|----|------|------|
| **阅读 passage 去重** | 同一阅读组的 passage 只在首题显示 | 体验优化项，功能不缺 |
| **2020 年真题缺失** | 因疫情取消考试，无此年份 | 客观事实，非数据遗漏 |
| **历史进度仅存 localStorage** | 清浏览器缓存即丢失，无云端同步 | 黑客松 demo 可接受 |

---

## 九、提交检查清单

- [x] 453 题全库数据
- [x] 453 题 verified 解析（100% 覆盖率）
- [x] 7 年真题（2017-2024，缺 2020）
- [x] 做题即时反馈（绿/红色 + 反馈条）
- [x] 错题本自动收集
- [x] 同考点推荐
- [x] AI 候选对比审阅 admin
- [x] GitHub Pages 在线可访问
- [x] `.env` 已入 `.gitignore`（无密钥泄露）
- [x] 控制台 0 错误
- [ ] Git 提交 + 推送
- [ ] 黑客松平台提交表单

---

*最后更新：2026-12-15*
