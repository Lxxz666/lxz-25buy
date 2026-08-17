# 🤖 AI Agent 集成指南

> 让 LLM Agent（Hermes / Claude Code / Codex / 自研 Agent）接管这套量化系统的日常运行。
> lxz-25buy 在设计之初就是 **Agent-First**：确定性决策全走代码，LLM 只做情报分析与报告解读。

## 1. 为什么 Agent-First？

A股量化最大的敌人不是模型精度，而是 **数据造假** 与 **执行偏差**：

| 风险 | 纯LLM方案 | lxz-25buy方案 |
|:-----|:----------|:--------------|
| 编造价格/涨跌幅 | ❌ LLM 会从训练记忆"脑补"价格 | ✅ 价格只能来自脚本真实爬取，脚本返回 None 就明确报"数据获取失败" |
| 编造持仓 | ❌ 跳过SQL查询直接编造9只持仓 | ✅ 预检查脚本返回 EMPTY 时 Agent 只能回复 [SILENT] |
| 手写报告时间 | ❌ 用自己的"常识时间" | ✅ 强制 `date` 命令真实输出 |
| 模糊预测 | ❌ "可能上涨/大概会跌" | ✅ 所有预测必须有具体数值 |
| 决策漂移 | ❌ 每次行为不一致 | ✅ 风控/准入/学习全走确定性代码 |

**核心原则：LLM 负责"看"和"说"，代码负责"算"和"做"。**

## 2. 集成模式

### 模式A：CLI 命令调用（推荐）

Agent 通过子进程调用 CLI，获取确定性结果：

```bash
# Agent 示例伪代码
quote = run("python -m lxz25buy.cli fetch --code 600519")   # 真实行情
score = run("python -m lxz25buy.cli score --code 600519")    # 25算法评分
status = run("python -m lxz25buy.cli sim status")            # 模拟盘状态
plan = run("python -m lxz25buy.cli sim plan --action write --plan-json '...'")
```

CLI 输出均为 JSON，LLM 直接解析，**无需自己编造任何数字**。

### 模式B：Python 库调用

```python
from lxz25buy.core.algorithms import Algorithm25
from lxz25buy.data.sources import fetch_realtime_quote, fetch_kline

algo = Algorithm25(load_weights_from_db=True)   # 自动加载历史学习权重

quote = fetch_realtime_quote("600519")          # 真实价格，None=失败
klines = fetch_kline("600519", n=60)

result = algo.calculate_comprehensive_score(stock_data, market_data)
print(result["综合评分"], result["操作建议"])
```

### 模式C：Agent 系统（Hermes cron）全自动

在 Hermes Agent 中注册定时任务，由 Agent 编排完整工作流：

```text
盘前(08:30)：新闻采集 → 候选池筛选 → 25算法评分 → 评分≥85+利好 → 模拟盘买入 → 写库
盘中(每10分钟)：持仓价格监控 → 止损止盈触发 → 异常报警（空仓静默）
盘中(每60分钟)：真实K线 → 25算法评分 → 预测文件 → 学习样本
午盘(11:30)：上午预测验证 → 梯度下降修正权重
收盘(15:00)：全天预测验证 → 权重修正 → 永久记录
晚间(20:30)：新闻联播分析 + 财报学习 → 规律沉淀
```

## 3. Agent 使用守则（prompt 模板）

> 把下面的守则注入 Agent 的 system prompt，即可安全接管本框架。

```
【A股量化 Agent 铁律】
1. 数据真实：价格/涨跌幅必须来自 CLI/脚本真实爬取，禁止估算编造。
   脚本失败时必须明确输出"数据获取失败"，绝不猜测替代。
2. 时间真实：报告第一行必须用 `date` 命令获取真实系统时间。
3. 具体数值：所有预测必须有具体数值（如 +2.3% / -1.8%），禁止"可能/大概"。
4. 确定性操作走脚本：买入/卖出/仓位计算必须调用 sim 引擎，禁止 Agent 直接改库。
5. 空仓静默：无持仓时监控任务不发送任何消息。
6. 敬畏市场：本金安全第一，永远不满仓。
```

## 4. 反造假验证链（证据链设计）

| 环节 | 证据 |
|:-----|:-----|
| 价格来源 | `price_monitor_records` 表记录每次爬取的 data_source + fetch_time |
| 学习记录 | `algorithm_learning_records` 表每条记录含 prediction/actual/error/weight_adjustment |
| 预测文件 | `.predictions_YYYYMMDD.json` 每小时写入，收盘后可审计 |
| 交易流水 | `trade_records` + `account_overview` 每次操作实时更新 |
| 权重进化 | `algorithm_weights` 表记录每次修正时间戳 |

**任何环节的数字都可以溯源 —— 这是系统与"演示项目"的本质区别。**

## 5. 与 Claude Code / Codex 集成

```bash
# 把数据通过 stdin 喂给 Codex/Claude 做情报分析（决策仍走本框架）
python -m lxz25buy.cli fetch --code 600519 | codex exec --sandbox danger-full-access "分析这份真实行情，给出政策面解读"
```

> ⚠️ 教训（2026-08实测）：Codex CLI 在无真实数据时会"拒绝工作"（声称无法访问实时数据）或输出高估预测（0.4×衰减）。**数据永远由本框架抓取，LLM 只做解读**，不做数据生产。

## 6. 部署检查清单

- [ ] `pip install .` 成功，`lxz-25buy version` 有输出
- [ ] `fetch --code 600519` 返回真实价格（非None）
- [ ] `score --code 600519` 输出综合评分与23个因子分
- [ ] 设置 `A_STOCK_DB` 环境变量指向生产数据库
- [ ] 首次运行自动建表（algorithm_weights 等）
- [ ] 配置 cron 任务（参考 docs/CRON_SCHEDULE.md）
