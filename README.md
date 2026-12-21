# capital-consensus

本地运行的 A 股资金共识分析工作流，使用 Python、LangChain 和 SQLite 构建。项目从市场数据采集开始，经过跨日聚合、板块打分、产业逻辑分析、趋势阶段识别与估值判断，最后生成结构化日报。

> 个人研究工具，不构成投资建议。

## 工作流

工作流由项目内的异步编排器顺序调度，支持通过命令行选择步骤；当前没有使用 LangGraph。

| 步骤 | 功能 |
|---|---|
| 1 | 采集成交额榜数据 |
| 2 | 汇总多日记录并识别共识板块 |
| 3 | 对候选板块打分 |
| 4 | 结合新闻信息和大模型分析产业逻辑 |
| 5 | 根据 K 线判断板块趋势阶段 |
| 7 | 获取财务数据并进行估值判断 |
| 8 | 生成完整日报（Markdown，随流程自动执行并落盘） |

## 项目结构

- `src/capital_consensus/runner.py`：工作流编排与步骤选择
- `src/capital_consensus/steps/`：采集、聚合、打分、逻辑分析、阶段判断、估值和日报
- `src/capital_consensus/nodes/`：数据清洗、评分、分类等处理节点
- `src/capital_consensus/datasources/`：腾讯行情、东方财富财务与题材数据，以及可选新闻搜索
- `src/capital_consensus/storage.py`：SQLite 本地存储
- `src/capital_consensus/report.py`：日报落盘
- `reports/`：生成的日报（`<交易日>.md`）
- `prompts/`：产业逻辑分析提示词
- `tests/`：自动化测试；`tests/fixtures/` 存放离线样例

## 数据源与配置

- 腾讯：成交额榜和 K 线
- 东方财富：财务和题材信息（自动翻页取全，避免接口单页截断）
- Tavily：可选新闻搜索；未配置搜索密钥时，逻辑分析会按无相关新闻处理
- SQLite：默认存储于 `data/raw_daily.db`，可通过 `DB_PATH` 修改；自动保留最近 7 个有数据的交易日快照，较早记录会在读写时清理

项目要求 Python 3.12 或更高版本，并使用 `uv` 管理依赖。

```bash
uv sync
```

在项目根目录创建 `.env`，按需配置：

```bash
cp .env.example .env
```

```dotenv
LLM_API_KEY=your-llm-api-key
LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
LLM_MODEL=qwen3.8-flash
TAVILY_API_KEY=
# TAVILY_PROXY=http://127.0.0.1:10808
# DB_PATH=data/raw_daily.db
```

Step 4 需要可用的大模型 API 密钥；`.env` 可切换到任何 OpenAI 兼容端点。新闻搜索为可选功能。

## 运行

```bash
# 运行测试
uv run pytest

# 离线样例运行步骤 1–3
uv run python -m capital_consensus --offline --steps 1,2,3

# 在线运行指定步骤
uv run python -m capital_consensus --steps 1,2,3,4,5,7

# 指定交易日期并输出详细日志
uv run python -m capital_consensus --date 2026-11-17 --steps 1,2,3 -v
```

每次运行都会生成日报：打印到终端，同时写入 `reports/<交易日>.md`（可用 `REPORT_DIR` 改目录）。日报包含板块命中、连击、候选打分分项、产业逻辑、阶段指标、估值明细、结论，以及一段大模型点评（`REPORT_NARRATIVE=0` 可关闭）。

macOS 可通过 LaunchAgent 每个工作日 15:30 触发
`uv run --project <项目目录> python -m capital_consensus.scheduler`。调度器会先检查上证指数最新 K 线日期；没有当天 K 线时（如周末、节假日或行情数据未更新）跳过，不生成日报。任务仅在用户已登录时运行；电脑睡眠期间的任务通常会在唤醒后触发，关机或退出登录期间不会运行。

`--steps` 接受逗号分隔的步骤编号，日报步骤总会在流程结束时生成。离线模式使用 `tests/fixtures/sample_records.json`（可用 `SAMPLE_RECORDS` 覆盖），只借用样例历史、**不写入数据库**；离线模式不提供真实 K 线，因此估值步骤会跳过，产业逻辑分析仍需要大模型密钥。

只跑 Step 2/3 等下游步骤时，脚本会直接读取数据库中的既有快照，不会回落到离线样例。

## 当前范围

- 日报目前为结构化 Markdown 摘要。
- 市场数据接口由第三方提供，字段或可用性可能变化。
- 分析结果仅供个人研究参考，不构成投资建议。
