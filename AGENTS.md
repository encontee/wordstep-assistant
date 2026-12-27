# AGENTS.md · 给 AI 的项目规则

你在这个仓库里协助开发“词阶 Wordstep”。开始任何改动前先读 `docs/spec.md` 和本文件。

## 硬约束

1. **技术栈固定**：Python 3.10+ + Flask + SQLite + 原生 JS/CSS。不要引入 React/Vue、ORM、前端构建链或新的运行时服务；需要新依赖时先说明理由并更新 `requirements.txt`。
2. **密钥只在环境变量**：只从 `AI_API_KEY`、`AI_MODEL`、`AI_BASE_URL`、`AI_PROVIDER_NAME` 读取 AI 配置。不得把 Key 写入源码、测试、日志、README、`.env.example`、SQLite、备份或浏览器页面。
3. **测试不碰网络**：自动化测试必须注入 `AI_PROVIDER`（通常是 `tests/fakes.py` 的 fake provider）。不得在 pytest 中请求真实模型。真实模型检查只能放在显式的可选脚本里。
4. **AI 是可选增强**：任何 AI 改动都不能让核心流程依赖模型。没有 `AI_API_KEY` 时，导入、计划、词库、测验、记录、备份、重置必须照常工作。
5. **AI 输出必须校验**：模型返回只作为候选数据。写入前必须经过 JSON 提取、目标词匹配、字段白名单、词性格式校验、中文释义校验；只允许补空字段，绝不能覆盖已有内容。
6. **不要采纳客户端提交的 AI 配置**：模型地址/密钥只能来自服务端环境变量；`POST /api/settings` 只允许 `daily_goal`。
7. **写接口防护**：所有 `POST/PUT/PATCH/DELETE` 请求要求 `X-Requested-With: Wordstep`；保持同源、无 CORS、CSP、上传大小和字段长度限制。
8. **输入即不可信**：SQL 一律参数化；文件上传检查大小、类型和解析错误；前端写入用户内容/模型内容只用 `textContent` 与 DOM API，不把数据拼进 `innerHTML`。
9. **改行为先补测试**：验收行为变更时同时新增或更新测试；结束前运行 `python -m pytest`，不得提交未经验证的“应该可以”。
10. **记录真实过程**：`docs/ai-log.md` 只写实际做过、实际验证过的事；不得编造用户试用、模型对比数据或测试结果。功能/API/环境变量改动时同步 `README.md` 和 `docs/spec.md`。

## 架构约定

- 业务与 HTTP 分离：`wordstep/parser.py`、`store.py`、`quiz.py`、`ai.py` 不依赖路由；`api.py` 只做参数转换和响应。
- AI 调用与业务分离：`OpenAICompatibleProvider` 可替换；通过 `app.extensions["ai_provider"]` 注入。测试使用 fake。
- SQLite 连接放在 Flask `g` 中；每个测试使用临时数据库。
- 用户可见的错误走 `ApiError` / `AIError`，返回 `{"error":{"code","message"}}`；不把堆栈或密钥拼进消息。

## 本地命令

```bash
python -m pytest          # 全部测试
python run.py             # 127.0.0.1:5000
python scripts/live_ai_check.py  # 可选：配置真实 AI Key 后手动检查
```
