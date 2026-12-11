# AIeyu · 俄语专四题库与解析助手

> **7 年真题 · 452 道选择题 · 每题全解析**

专为备考俄语专四（ТЕМ4）的同学设计的刷题与解析工具。纯静态网站，无需后端，打开浏览器就能用。

## ✨ 功能

| 功能 | 说明 |
|------|------|
| 📚 **真题库** | 2017–2024 共 7 年 × 语法/词汇/国情/阅读四大题型 |
| 🎯 **做题判分** | 在线作答、即时判分、错题本自动收集 |
| 📖 **完整解析** | 每题含中文翻译、正确选项理由、3 个干扰项为什么错、考点标签 |
| 🎲 **随机组卷** | 跨年份/题型/考点灵活抽题，模拟真实考试 |
| ⚡ **今日一练** | 一键抽 5 题，降低启动门槛 |
| 📊 **学习统计** | 各 section 完成度、正确率、历史测试记录 |
| 🔗 **同考点推荐** | 解析页底部自动推荐相同考点的其他真题 |
| 💾 **本地持久化** | 做题进度、错题本、历史全部存浏览器 localStorage |

## 🚀 在线访问

> 本仓库已配置 GitHub Pages，push 后自动部署。

访问地址：`https://reto111.github.io/traeeyu/site/`

## 🏃 本地运行

### 方式一：Python 内置服务器（推荐）

```bash
python -m http.server 8080
# 浏览器打开 http://localhost:8080/site/
```

### 方式二：直接打开 HTML（不推荐）

直接双击 `site/index.html` 也能看，但 `data.js` 里用 `fetch()` 加载 JSON 文件，部分浏览器会因 CORS 限制报错。**建议用方式一**。

## 📂 项目结构

```
AIEYU/
├── data/
│   ├── questions/           # 各年份真题（2017.json ~ 2024.json）
│   ├── analyses/            # 每题独立解析文件（452 个 JSON）
│   └── passages/            # 阅读原文（passages.json + 各年独立文件）
├── site/
│   ├── index.html           # 首页（年份列表 + 随机组卷 + 今日一练）
│   ├── year.html            # 年份详情页（分题型统计 + 考点筛选）
│   ├── quiz.html            # 做题页
│   ├── analysis.html        # 题目解析页（同考点推荐）
│   ├── wrong.html           # 错题本
│   ├── js/
│   │   ├── data.js          # DataLoader — 数据加载 + 相关题目推荐
│   │   ├── storage.js       # Store — localStorage 封装
│   │   └── app.js           # 通用工具函数
│   └── css/style.css        # 全站样式
├── tools/                   # PDF 提取工具（暂搁置）
└── prd/                     # PRD 文档
```

## 🛠 技术栈

- **纯静态 HTML + CSS + JavaScript**，无框架，无 API 依赖
- **localStorage** 持久化用户数据
- **JSON 数据文件** — 题目、解析、passage 完全分离，便于独立更新

## 📊 数据概览

```
年份:   2017 / 2018 / 2019 / 2021 / 2022 / 2023 / 2024
题型:   语法(16-35) + 词汇(36-55) + 国情(56-60) + 阅读(71-90)
题目:   452 道（2019 词汇缺 2 道，2024 阅读 1 道无解析）
解析:   452 条（全部 verified 状态）
阅读:   28 篇独立 passage（7 年 × 4 篇）
```

## 📝 数据格式

### 题目 JSON（单题）

```json
{
  "id": "2023-grammar-16",
  "year": 2023,
  "section": "grammar",
  "index": 16,
  "stem": "Все прохожие повернулись в ту сторону...",
  "options": ["А. то", "Б. куда", "В. какие", "Г. откуда"],
  "answer": 2,
  "status": "ok"
}
```

### 解析 JSON（单题）

```json
{
  "questionId": "2023-grammar-16",
  "state": "verified",
  "originalMeaning": "所有行人都转向那个方向...",
  "correctReason": "这里需要关系副词 куда，表示方向...",
  "distractorReasons": [
    { "optionIndex": 1, "reason": "то 是指示代词，不能引导从句" },
    { "optionIndex": 3, "reason": "какие 是疑问代词，性数格不符" },
    { "optionIndex": 4, "reason": "откуда 表示来源，语义不符" }
  ],
  "grammarPoints": ["关系副词", "定语从句"],
  "notes": "经自动校核，解析结构完整，答案与原卷一致，未经语法内容人工审核。"
}
```

## 📜 License

MIT
