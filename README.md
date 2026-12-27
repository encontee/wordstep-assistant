# 词阶 Wordstep · 我的智能小助手

一个真正能用的本地背单词工作台：**导入老师发的 Word/文本词表 → 按天分组 → 先看再测 → 英译汉 + 汉译英两轮 → 错词重练 → 记录进度**。缺少词性或释义时，可以用**可选**的大模型补全；没有模型也能完成所有核心流程。

> 面向本人和同班同学的小工具；Flask + SQLite + 原生 JS，不需要账号，默认只在本机 `127.0.0.1` 运行。
>
> ![词阶界面](docs/screenshot.png)

## 1. 5 分钟跑起来

要求：Python 3.10+（开发验证使用 Python 3.12）。

```powershell
cd wordstep-assistant
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 可选：启用 AI 补全时才需要
Copy-Item .env.example .env
# 编辑 .env，填入自己的 AI_API_KEY；不填也能跳过这步

.\.venv\Scripts\python.exe run.py
```

浏览器打开 **http://127.0.0.1:5000**。首次是空页面，点「载入示例词表」即可体验；示例词表里故意有缺失词性/释义，用来展示 AI 补全或手动编辑。

运行测试：

```powershell
.\.venv\Scripts\python.exe -m pytest
# 63 passed
```

测试不访问网络、不需要 API Key：所有模型测试都注入了 `tests/fakes.py` 的假模型。配置真实 Key 后可选手动运行：

```powershell
.\.venv\Scripts\python.exe scripts\live_ai_check.py
```

## 2. 现场演示顺序（约 3 分钟）

1. **空页面**：点「导入第一份词表」旁边的「载入示例词表」。
2. **今日**：看 10 个词、缺失标签、掌握环、每日计划；缺 2 个释义，所以测验按钮被禁用。
3. **AI 补全**（若无 Key，可跳过这一步，改在词库中手动编辑缺失项）：点「AI 补全」→「开始补全」，只填空缺，不覆盖已有；完成后按钮解锁。
4. **调整每日数量**：设置里改为 `5`，保存后当前未完成日重分为 5 个词，已完成历史保留。
5. **双向测验**：点「先看单词，再测验」→ 先看预览 →「开始测验」→ 答 10 题（英译汉 5 题 + 汉译英 5 题）→ 结果页 →「重练错词」。
6. **记录**：切到「记录」，看完成天数和成绩。
7. **词库与导入**：搜索、筛选、添加/编辑/删除；点「导入词表」粘贴文本或拖入 `.docx/.txt/.csv/.json`，先看可编辑预览再确认。
8. **持久化**：刷新浏览器，数据仍在；设置里可以导出/导入 JSON 备份。

## 3. 功能清单

| 模块 | 功能 |
| --- | --- |
| 导入 | `.docx` / `.txt` / `.md` / `.csv` / `.tsv` / `.json` / 粘贴；处理表头、单元标题、行号、音标、词性、续行、重复词、释义尾序号；可编辑预览；追加/替换 |
| 计划 | 每日 1–100 词（默认 30）；当前未完成日重分；已完成日保留；全部完成进入 ALL DONE |
| 今日 | 单词表、音标、词性、释义、状态、隐藏/显示释义、缺信息提示、掌握进度、进入测验 |
| 词库 | 单词/词性/释义搜索；全部/新词/复习中/已掌握/信息不全筛选；分页 50；增改删与校验 |
| 测验 | 预览后开始；两轮各一题/词；选项从词库抽取且去重；顺序打乱；即时反馈；数字键 / Enter；判分在服务端 |
| 掌握规则 | 最近一次测验里两个方向都答对 → 已掌握，否则复习中；错词可单独重练；重练不覆盖当天原成绩 |
| 记录 | 已掌握/复习中/新词、正确率、完成天数、每日历史成绩与错词数 |
| AI 补全 | 只发送缺字段的词；只补空字段；JSON 输出校验；失败不影响核心；API Key 只在服务端环境变量 |
| 数据 | SQLite 持久化；JSON 备份/恢复（不含 Key）；清空数据（有确认） |
| 外观 | 浅色/深色主题；响应式；沿用原“词阶”原型的视觉语言 |

## 4. AI 功能怎么配

1. `.env.example` 复制为 `.env`。
2. 在 `.env` 中填写（可从 DeepSeek 开放平台等获取 OpenAI 兼容接口）：

```dotenv
AI_API_KEY=sk-你的密钥
AI_MODEL=deepseek-chat
AI_BASE_URL=https://api.deepseek.com
AI_PROVIDER_NAME=DeepSeek
```

3. 重启 `python run.py`；打开「设置」应看到服务端 AI 状态，点「测试连接」。
4. 在今日/词库点「AI 补全」，后台按批最多 12 个单词调用模型；每次只接受与目标词匹配、词性合法、含中文的释义，写入时只更新空字段。
5. `.env` 被 `.gitignore` 忽略。**页面没有 API Key 输入框**；API 地址和 Key 也不接受浏览器提交，避免密钥进入浏览器、备份和日志。

边界：模型返回非 JSON 时接口返回 502 且不改数据；未配置时返回 503 提示，但导入/计划/测验/记录全部可用。真实模型的稳定性不由 pytest 保证，只提供 `scripts/live_ai_check.py` 做结构验收（4 个词，检查词性 + 中文释义，记录通过数）。

## 5. 目录结构

```text
wordstep-assistant/
├─ README.md
├─ AGENTS.md                    # 给 AI 的项目规则
├─ requirements.txt
├─ run.py                       # python run.py；默认 127.0.0.1:5000
├─ .env.example                 # 只有占位，没有真实密钥
├─ .gitignore                   # 忽略 .env / instance / *.sqlite 等
├─ docs/
│  ├─ spec.md                   # 一页纸规格 + 验收标准
│  ├─ ai-log.md                 # AI 协作日志（含反思）
│  ├─ security-review.md        # 安全审查 8 问
│  ├─ defense.md                # 8 分钟答辩准备和代码地图
│  └─ screenshot.png            # 真实页面截图
├─ samples/示例词表.docx         # 演示用 Word 词表（来自原词阶项目）
├─ scripts/live_ai_check.py     # 真实模型的显式选测脚本
├─ wordstep/
│  ├─ __init__.py               # 应用工厂、错误响应、CSP、安全头
│  ├─ api.py                    # /api/* 路由与请求校验
│  ├─ db.py / schema.sql        # SQLite 连接与建表
│  ├─ parser.py                 # 文件/文本解析
│  ├─ store.py                  # 单词、计划、导入、备份
│  ├─ quiz.py                   # 出题、判分、掌握规则
│  ├─ ai.py                     # Provider、Prompt、输出校验
│  ├─ templates/index.html
│  └─ static/css/styles.css、static/js/{theme-init,app}.js
└─ tests/                       # 63 项 pytest（parser / API / 安全 / AI / 备份）
```

## 6. 测试与质量

- 63 项自动化测试，全部使用临时 SQLite 数据库和 fake AI provider；`python -m pytest` 当前 **63 passed**。
- 覆盖：13 项解析器、13 项导入/页面、8 项词库/计划、9 项测验、4 项备份、9 项 AI、7 项安全。详细验收映射见 [docs/spec.md](docs/spec.md)。
- 边界用例包含：词库不足 4 个词的选项降级；同义选项去重；重复导入只补缺；全部词条无效；非法每日数量；代码围栏/非 JSON/非法字段的模型输出；非法备份；跨站写请求。
- 浏览器端（供开发验证的 Playwright 临时脚本，不在 pytest 依赖中）：在 Chromium 中用 fake AI 跑通了“载入示例 → AI 补全 → 改每日数量 → 预览 → 10 题测验 → 错词重练 → 记录 → 搜索/加词 → 导入预览 → 切主题 → 刷新持久化”的完整流程，页面无 JS 错误。
- 真实模型：本机没有可用 API Key，所以 `scripts/live_ai_check.py` 只验证了“无 Key 时正常跳过”，**没有编造真模型通过率**。

## 7. 安全与数据

- 密钥只从环境变量读取；`.env`、数据库文件、`.venv` 不入库；备份不包含 AI 配置。
- 所有写接口要求 `X-Requested-With: Wordstep`；不启用 CORS；HTML 设置 CSP，禁止内嵌脚本；API/页面带 `nosniff`、`DENY` 等响应头。
- 上传 ≤ 5 MB，请求体 ≤ 8 MB；仅允许白名单扩展名；字段长度与数量有上限；SQL 全部参数化。
- 错误响应是统一的 `{"error":{"code","message"}}`，不返回堆栈；AI 上游错误统一收敛，测试验证不泄露密钥。
- 详细 8 问见 [docs/security-review.md](docs/security-review.md)。

## 8. 与原“词阶”原型的关系

原项目是浏览器里直接打开的单页应用：版式与交互已经很成熟，但数据在 localStorage、AI Key 由浏览器保存并直连模型。本仓库沿用它的界面样式和产品功能，把：

- 词表解析迁到服务端（Python，支持多种格式，原 `parser.js` 的功能保留在 `wordstep/parser.py`）；
- 学习数据迁到 SQLite，跨刷新/浏览器保留，可备份恢复；
- 判分、掌握规则、错词重练迁到服务端，可自动化测试；
- AI 改为服务端 Provider，Key 只读环境变量，输出先校验再写入；
- 设置页不再接受 Key/接口地址，只显示 AI 状态与测试连接。

## 9. 已知限制（不做什么）

- 单用户本地工具，没有登录/权限/多端同步；**不要把 5000 端口直接暴露到公网**。
- 不支持旧版 `.doc`、PDF、图片 OCR、自动发音、听写/拼写题、遗忘曲线推送。
- 词库中可用的不同干扰项不足 3 个时，选项会少于 4 个（题目仍至少有正确答案）；这是为了不比已有词库造词/造假选项。
- AI 依赖所配置模型与网络；模型不可用时不影响核心。AI 只作为补全候选，不应当作唯一标准答案。
- 应用是本地开发服务器（`python run.py`）；课程演示足够，生产部署请使用 WSGI 服务并补认证/限流。

## 10. 提交与答辩

- 规格见 [docs/spec.md](docs/spec.md)，AI 协作过程见 [docs/ai-log.md](docs/ai-log.md)，安全自查见 [docs/security-review.md](docs/security-review.md)，答辩提纲与代码地图见 [docs/defense.md](docs/defense.md)。
- 8 分钟答辩建议：2 分钟问题与现场演示 → 2 分钟 AI 犯过的最有意思的错（如“浏览器 Key 被改成服务端环境变量”“测试数据 word1 被严格校验拒绝”）→ 4 分钟随机代码问答。
- 提交前请自己通读 `store.py`、`quiz.py`、`ai.py`、`api.py` 和 `app.js` 的核心路径，确保能解释每个取舍；`.env` 不要提交，真实 Key 不要出现在任何截图中。
