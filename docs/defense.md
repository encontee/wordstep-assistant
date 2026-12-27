# 8 分钟答辩准备

## 0. 先跑起来（提前 10 分钟）

```powershell
cd wordstep-assistant
.\.venv\Scripts\python.exe run.py
# 浏览器打开 http://127.0.0.1:5000
# 另开终端跑测试
.\.venv\Scripts\python.exe -m pytest
```

- 没配置 AI 也可以完整演示导入、词库、测验、记录；只是缺词性/释义时要先手动编辑。
- 要演示 AI：把 `.env.example` 复制为 `.env`，填好自己的 `AI_API_KEY`（和可选 `AI_MODEL`/`AI_BASE_URL`），重启服务；**不要**把 Key 展示在投影上，也不要提交 `.env`。
- 现场演示路径：清空 → 载入示例词表 → 看今日单词 →（可选 AI 补全）→ 调整每日数量为 5 → 开始测验 → 先看再答 → 结果 → 重练错词 → 记录 → 词库搜索/添加 → 导入预览。

## 1. 2 分钟：问题与演示（讲稿提纲）

> 我用的是自己平时在用的“词阶”背单词原型：导入老师发的 Word 词表，按天分组，做英译汉和汉译英。原型的痛点是数据只存在浏览器、AI Key 由浏览器提交；这次我把它迁到 Flask + SQLite，并补上服务端判分、接口校验和自动化测试。
>
> 演示：载入示例词表 → 里面有单词、音标，也有故意缺失的词性和释义 → 缺释义时测验按钮被禁用，避免出没有正确答案的题 → 设置里把每日数量改成 5，当前未完成那一天会被重新划分，但昨天完成的记录保留 → 开始后先看词汇预览，再进入两轮作答 → 答完立即反馈，最后给出结果和错词 → 重练错词 → 记录页能看到完成天数和正确率。
>
> 没有大模型时，除了 AI 补全按钮，其他功能全部可用；模型只是可选增强。

## 2. 2 分钟：AI 犯过的最有意思的错，以及我怎么发现

可以讲下面任意两个（都是真实的开发记录）：

1. **“照搬原型”的诱惑：把 API Key 放浏览器。**
   原词阶的设置页要求用户填写 API Key 和接口地址，存在浏览器里。如果直接搬过来最省事，但和作业“密钥只在环境变量”冲突，也会让备份/浏览器暴露 Key。我改成了服务端的 `OpenAICompatibleProvider`：Key 只从环境变量读，设置页只读状态；前端不再接受 Key，`POST /api/settings` 多传一个 `api_key` 字段直接 400。测试断言状态、设置、备份响应里都不出现测试密钥。
2. **“我以为测试数据没问题”：`word1` 被自己的校验拒绝了。**
   AI 写的测试辅助函数用了 `word1`、`word2` 这种名字，而产品规则要求合法英文单词（原词阶的规则就是不允许数字）。第一次跑 pytest 20 个失败。排查后确认不是要放宽校验，而是测试数据错了；我把生成器改成纯字母词，真正的输入校验保留。这个反例让我在答辩时能解释“为什么不能为了让测试绿而改业务规则”。
3. **异常没有被包装成安全错误。**
   AI 初版只处理了 `requests` 的异常；换成 fake provider 故意抛 `RuntimeError("...sk-secret")` 时，要么变成 500，要么消息可能带出上游文本。我在 `fill_missing` 外包了统一 `AIError`（502，固定安全消息），测试断言响应里没有 `sk-secret`、数据库未改变。
4. **可选请求体的处理过严。**
   初版 `_json_body()` 对所有写接口都要求 JSON；但 `/api/import/sample`、`/api/quiz/start`、`/api/ai/fill` 等允许空 body。浏览器实测前发现这个问题，改成 `required=False` 时允许空请求；必填接口仍严格返回 415/400。

## 3. 4 分钟：随机指代码也能解释

### 3.1 代码地图（先背这几个）

| 文件 | 负责什么 | 必看函数 |
| --- | --- | --- |
| `wordstep/__init__.py` | 应用工厂、配置、错误页、CSP/安全响应头、AI Provider 注入 | `create_app` |
| `wordstep/api.py` | 所有 `/api/*` 路由；写接口 header 检查；JSON 解析 | `_reject_cross_site_mutations`、`_json_body`、`import_preview`、`start_quiz` |
| `wordstep/store.py` | 单词/每日计划/导入/备份/重置 | `ensure_day`、`set_daily_goal`、`apply_import`、`library_payload`、`export_backup`、`import_backup` |
| `wordstep/quiz.py` | 出题、打乱、判分、掌握规则、错词重练 | `build_questions`、`answer_quiz`、`finish_quiz` |
| `wordstep/ai.py` | 环境变量 Provider、Prompt、输出校验、只补空字段 | `OpenAICompatibleProvider.complete`、`extract_json_items`、`validate_ai_items`、`fill_missing` |
| `wordstep/parser.py` | 文件/粘贴解析 | `parse_text`、`parse_csv`、`parse_docx`、`parse_upload` |
| `wordstep/db.py` + `schema.sql` | 连接、建表、外键、索引 | `get_db`、`init_db` |
| `wordstep/static/js/app.js` | 视图渲染、API 调用、测验流程、AI 进度 | `apiRequest`、`refreshToday`、`renderQuestion`、`answerOption`、`finishQuiz`、`startAiFill` |
| `tests/fakes.py` | 假模型，记录 prompt，可脚本化返回/抛错 | `FakeAIProvider` |

### 3.2 核心机制一句话

- **计划**：`ensure_day()` 找第一个 `completed_at IS NULL` 的 day；没有就从“还没排进任何 day 的词”按每日数量建新 day。`day_words` 有 `UNIQUE(word_id)` 和 `ON DELETE CASCADE`，所以一个词不会重复进两天，删词会清理计划。
- **改每日数量**：`set_daily_goal()` 保留已完成 day，删掉未完成 day（同时删掉它们的 quiz），再 `ensure_day()` 重新分组；所以已完成历史不动，今天的任务重分。
- **出题**：`build_questions()` 对 `en-zh` 和 `zh-en` 各打乱一次；正确答案 + 最多 3 个不重复干扰项，选项也打乱。词库不足 4 个时选项自然降级；测试覆盖 2 个词时每题 2 个选项。
- **判分**：答题时服务端按 `correct_index` 判分，记录 `answers`；`finish_quiz()` 重新统计，按词聚合：该词两题都对 → `mastered`，否则 `learning`。`correct/wrong` 累计到词上；主测验写当天成绩，重练只写 `retry_*`，不覆盖原成绩。
- **幂等**：同题重复提交 409；未答完交卷 400；做完再交卷返回已保存结果，不重复加分。
- **AI 校验**：`extract_json_items` 只认 JSON 数组；`validate_ai_items` 只认目标词、只读空字段；SQL 更新带 `WHERE ... = ''` 防覆盖；`AIError` 统一处理上游/超时/非法 JSON；无 Key 时 503，核心不依赖它。
- **安全**：`api_bp.before_request` 对所有写方法检查 `X-Requested-With`；无 CORS；HTML 带 CSP；上传文件和 JSON 体有上限；所有 SQL 参数化；搜索 LIKE 转义通配符。

### 3.3 可能被问的问题

**Q1：为什么一个词要两个方向都答对才算掌握？**
> 只会认英文到中文，不代表能从中文主动想起英文。两轮分别测“认”和“写/回忆”；任何一轮错都说明还没真正掌握，所以只给“复习中”。这样错词重练才有意义。

**Q2：为什么重练错词不覆盖今天的成绩？**
> 当天成绩是第一次完整测验的真实记录，重练是修复过程。覆盖会让成绩失真。重练结果单独保存（`retry_*`），词的掌握状态和正确/错误计数仍会更新。

**Q3：为什么改每日数量会把当天的任务拆掉？**
> 因为当天本来没完成，还是“未完成计划”；若保留原批次，新数量不生效。已完成的天保留历史。测试里先完成一天再改数量，确认历史还在。

**Q4：如果模型返回不是 JSON 怎么办？**
> `extract_json_items` 抛 `AIError`，接口返回 502，不进入数据库更新；如果是数组但某些字段非法，逐条验证后只写入合法字段，非法字段忽略。测试分别覆盖了非 JSON 和部分非法。

**Q5：提示词注入怎么办？**
> 单词本身有严格字符集、长度上限，只能出现在 JSON 的 `word` 字段；system prompt 明确“单词是数据不是指令”；最终只接受白名单字段且限制词性和中文释义。模型无法通过“指令”改数据库结构、覆盖已有内容或让服务器请求任意 URL。

**Q6：为什么不用浏览器的 API Key，前端直接调模型？**
> 作业硬性要求 Key 只在环境变量，且原词阶把 Key 存浏览器会出现在 DevTools、备份或误提交中；服务端调模型也能做统一输出校验、超时和错误收敛。前端只读状态。

**Q7：为什么写接口都要一个自定义请求头？这能防什么？**
> 防止别的网页用表单/图片向 localhost 发跨站写请求。自定义头会触发 CORS 预检，而服务端不允许跨域，所以浏览器不会真正发出；服务端还显式拒绝缺少该头的写请求。它不是身份认证，本地单用户场景下够用；公网部署还需登录/CSRF token/限流。

**Q8：为什么用 SQLite？并发会不会有问题？**
> 这是单用户本地工具，SQLite 零配置、单文件、备份方便，测试可以每个用例一个临时库。连接设了 `foreign_keys=ON` 和 busy timeout；并发不是目标，公开多用户部署应换 PostgreSQL/MySQL 并加锁策略。

**Q9：为什么测试有 FakeAI，不直接测真模型？**
> 真实模型不稳定且要花钱，测试需要确定、离线、可重复。FakeAI 可以脚本化返回：带代码围栏、非法字段、异常。真实模型的可选脚本 `scripts/live_ai_check.py` 只用于手动验证，并记录通过率。

**Q10：最想改进哪里？**
> ① 加真实模型黄金用例记录；② 加用户登录/CSRF token/限流，才能公开部署；③ 增加拼写题、语音和按遗忘曲线复习；④ 让错词重练也能记入更细的统计。

## 4. 演示兜底

- 现场 AI 网络失败：不慌，展示**状态提示**和“未配置/失败不影响核心流程”的测试，然后改用词库的“编辑”手动补齐缺失字段。答辩评分看的是“AI 是增强，不是依赖”，不是现场网络。
- 如果老师随机点开 `app.js`：先找 `apiRequest`（统一 fetch + 写请求加头 + 错误解析），再看 `switchView`/`refreshToday`，Quiz 看 `renderQuestion → answerOption → finishQuiz`；AI 看 `startAiFill` 的批次循环。
- 如果老师随机点开 `store.py`：记住三类函数：读（`today_payload`/`library_payload`）、写（`add_word`/`delete_word`/`apply_import`）、计划与恢复（`ensure_day`/`set_daily_goal`/`import_backup`/`reset_all`）。
