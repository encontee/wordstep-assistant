# 安全与审查清单（8 问）

> 结论先行：这是**单用户、本地运行**的小工具，不提供登录和公网服务；安全目标是“密钥不离开服务端、错误输入不破坏数据、模型输出不直接落库、不把跨站请求当成本人操作”。以下 8 个问题均有对应实现或测试；残余风险写在末尾。

### 1. 密钥、令牌或敏感配置有没有可能进入仓库、备份、日志或前端？

- **没有。** 服务端是唯一读取 `AI_API_KEY` 的地方：`wordstep/ai.py` 的 `provider_from_env()` 只从环境变量构造 Provider；浏览器从未拿到 Key。
- 前端 AI 设置区只显示状态、模型名和主机，页面没有 Key 输入框，也不能提交 Key；`POST /api/settings` 只允许 `daily_goal`，额外字段直接 400。
- 备份只导出单词、计划、成绩和设置，不包含 Provider 配置；`.env`、`*.sqlite`、`.venv` 均在 `.gitignore` 中；`.env.example` 只有空占位。
- 浏览器本地 `localStorage` 只保存主题（`wordstep:theme`），不保存学习数据或密钥。
- **证据**：`test_ai_status_never_exposes_api_key`、`test_daily_goal_validation_and_no_secret_override`、`test_backup_export_contains_no_key_and_round_trips`、`test_repository_ignores_secrets_and_database_files`。

### 2. 外部依赖和模型调用是真实的吗？测试有没有偷偷访问网络或把失败伪装成成功？

- `requirements.txt` 固定真实版本：Flask 3.1.3、python-docx 1.2.0、requests 2.34.2、python-dotenv 1.2.5、pytest 9.2.0。
- 生产 Provider 用 `requests.post` 调用 OpenAI 兼容的 `/chat/completions`，有超时与异常处理；没有硬件/网络伪造。
- pytest 全部注入 `FakeAIProvider`，不读取 `AI_API_KEY`、不调用真实模型；真实模型检查单独放在 `scripts/live_ai_check.py`，本机无 Key 时不会在测试里运行。
- **证据**：`tests/fakes.py`、`test_provider_from_environment`、`test_unconfigured_ai_is_optional`、`test_ai_batch_limit_and_automatic_batches`。全量测试运行时不需要网络。

### 3. 用户输入和文件上传有没有边界？

- 上传：扩展名白名单 `.docx/.txt/.md/.csv/.tsv/.json`；文件 ≤ 5 MB（`MAX_UPLOAD_BYTES`），请求体 ≤ 8 MB（`MAX_CONTENT_LENGTH`）；空文件、旧版 `.doc`、二进制内容、损坏的 docx、未知扩展名均有明确 4xx。
- 词条：英文单词短语 ≤ 80 字符并匹配 `^[A-Za-z][A-Za-z'’.\- ]*$`；音标 ≤ 60、词性 ≤ 24、释义 ≤ 500；JSON 请求体必须是对象；单次导入 ≤ 2000，词库 ≤ 3000，粘贴 ≤ 200,000 字符。
- 分页参数和每日数量有整数范围校验；每日数量必须为 1–100 的整数（拒绝 `30.5`、`True`、`0`、`101`）。
- **证据**：`test_upload_limit_and_type_validation`、`test_preview_text_limit`、`test_import_batch_limit_and_total_limit`、`test_word_crud_and_validation`、`test_daily_goal_validation_and_no_secret_override`、`test_entry_limit_is_enforced`、`test_oversized_json_request_is_rejected`。

### 4. 模型输出有没有校验？失败时会不会写入一半？

- 分三层：① `extract_json_items` 只接受 JSON 数组并限制响应长度；② `validate_ai_items` 只接受与“本批缺字段词”匹配的条目，词性必须过词性格式校验，释义必须含中文且 ≤ 500 字；已有词性/释义永远不会被更新，SQL 里也加了 `AND pos=''` / `AND meaning=''` 条件；③ 解析/Provider 失败抛 `AIError`，不会进入更新。
- 更新在一个事务内；失败回滚。返回给前端的只有安全错误消息和字段统计，不含原始上游异常细节或 Key。
- **证据**：`test_fill_only_sends_missing_words_and_only_fills_missing_fields`、`test_model_output_is_validated_and_never_overwrites_existing_fields`、`test_fenced_json_is_accepted_but_bad_output_changes_nothing`、`test_provider_error_becomes_safe_502_without_writing`。

### 5. 写接口会不会被别的站点利用？CORS/CSP 怎么配？

- 所有 `POST/PUT/PATCH/DELETE /api/*` 都要求自定义请求头 `X-Requested-With: Wordstep`；跨站表单无法设置此头，跨站 fetch 会触发预检，而服务端不返回 `Access-Control-Allow-Origin`，所以跨站写请求会被拒绝。
- 没有启用 CORS；静态资源全部同源；HTML 响应带 CSP（`script-src 'self'`、禁止内嵌脚本、`frame-ancestors 'none'`）以及 `X-Content-Type-Options: nosniff`、`X-Frame-Options: DENY`。
- 没有账号系统，默认只监听 `127.0.0.1`；这对个人本机工具有限但可接受。**残余风险**：如果把 5000 端口暴露到公网，任何人都能访问数据/消耗 AI 额度。需要多用户时再上认证和用户隔离。
- **证据**：`test_mutating_api_requires_custom_header`、`test_security_headers_and_no_cors_on_api`、`test_html_has_no_inline_script_and_loads_local_assets`。

### 6. SQL、路径、命令等注入风险有没有避免？

- 所有数据库访问使用参数化 SQL，不拼接用户值；LIKE 搜索会转义 `\`、`%`、`_` 并声明 `ESCAPE '\'`。前端没有 `eval`/动态代码执行；备份文件只当 JSON 数据解析，不执行。
- **证据**：`test_library_search_filters_and_pagination` 中搜索 `' OR 1=1 --` 与 `%` 均不会改变查询语义。代码审阅可看 `store.py` 的 `library_payload` 和 `apply_import`。

### 7. 错误信息会不会泄露堆栈、密钥或内部路径？

- 业务错误走 `ApiError` / `AIError`，统一 `{"error":{"code","message"}}`；AI Provider 对网络失败、超时、上游非 2xx、非法 JSON、空回复分别包装成固定中文消息；上游错误正文截断 240 字符但不包含请求头。
- 未处理异常在非测试模式下只返回“服务器内部错误”；HTML 404/405 仍走原有错误页，API 404/405/413 返回 JSON。
- **证据**：`test_provider_error_becomes_safe_502_without_writing`、`test_api_errors_are_json_and_do_not_leak_stack_traces`；测试还验证了 `sk-secret` 不会出现在错响应里。
- 说明：`FakeAIProvider` 的异常里故意写了 `sk-secret`，只是测试数据，不是真实密钥。

### 8. 文档、忽略规则、依赖和代码是否一致、可复现？

- README 的五步启动、测试命令、可选 AI 配置和真实脚本与代码一致；`.env.example` 不含真实 Key；`.gitignore` 覆盖 `.env*`（保留 `.env.example`）、`instance/`、`*.sqlite*`、`.venv/`、`__pycache__/`、`.pytest_cache/`。
- 依赖在 `requirements.txt` 固定版本。数据库文件由 `instance/` 自动生成，首次启动自动建表；重置只清学习数据，不碰环境变量。
- **证据**：`test_repository_ignores_secrets_and_database_files`；按 README 重新安装并运行 `python -m pytest` 当前为 **63 passed**（本机）。
- 残余风险：单用户、无登录/审计日志、备份导入可清空现有数据（有二次确认，但这是产品设计上的破坏性操作）；AI 只在模型返回可识别的 JSON 时才可用，模型质量仍取决于所用模型，人工需要在真实模型上做可选脚本检查。

## 一票否决自查

- [x] 仓库无真实 API Key；无 `.env`；`.env.example` 为空模板；测试没有真实 Key。
- [x] 能解释核心代码：见 `docs/defense.md` 的代码地图、数据流和问答准备。
- [x] AI 日志按本次真实操作记录，并明确未做真实用户反馈/双模型对比。
- [x] 未抄袭他组；原“词阶”原型由本人提供，本仓库将其迁移为 Flask + SQLite 服务端版本，界面样式沿用原型。
