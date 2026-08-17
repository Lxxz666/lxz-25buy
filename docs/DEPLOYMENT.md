# lxz-25buy 部署指南（DEPLOYMENT GUIDE）

> 25 算法 A 股量化预测交易框架 · 零第三方依赖（纯 Python 标准库）· 生产环境部署手册
> 适用版本：v1.0.0 · 适用平台：Windows / Linux / macOS

---

## 1. 项目简介

lxz-25buy 是一套面向 A 股沪深主板的量化预测与模拟交易框架，内置 **25 个核心算法**，按六层架构组织：

| 层级 | 代号 | 职责 |
|------|------|------|
| 灵魂层 | S (Soul) | 组合哲学与约束（复利收益积分、组合风险约束） |
| 风控层 | R (Risk) | 风险控制与仓位管理（信息熵、波动率聚类、动态止损止盈） |
| 预测层 | P (Predict) | 7 个核心预测算法（资金动力、成交量势能、跨周期传导、筹码重心等） |
| 验证层 | V (Verify) | 9 个辅助验证算法（方差、CAPM、几何布朗运动、戈登增长模型等） |
| 输出层 | O (Output) | 综合评分与信号合成（数学期望加权合成算法） |
| 进化层 | E (Evolve) | 自学习引擎（梯度下降误差修正、多维因子回归优化） |

框架通过 `算法元数据表（algorithm_metadata）` 对 25 个算法进行永久统一命名（S-001 ~ E-002），支持**权重持久化、梯度下降自学习、真实行情驱动**的完整闭环。

**核心特性：**

- ✅ 零第三方依赖：仅使用 Python 标准库（`urllib`、`sqlite3`、`json`、`argparse` 等），无需 pip 安装任何运行时依赖
- ✅ 自学习进化：每次预测与真实结果对比后，通过梯度下降修正算法权重，持续优化
- ✅ 真实数据驱动：行情、K 线、资金流向均实时抓取新浪财经接口
- ✅ 模拟交易引擎：完整的模拟盘买卖、持仓、计划管理（`sim` 子命令）
- ✅ 严格风控：评分 ≥ 85 且叠加政策利好才允许买入，单次最多买入 2 只

---

## 2. 环境要求

### 2.1 硬件与系统

| 项目 | 最低要求 | 推荐配置 |
|------|----------|----------|
| CPU | 单核 1.0 GHz | 双核及以上 |
| 内存 | 128 MB | 512 MB 及以上 |
| 磁盘 | 100 MB 可用空间 | 1 GB（含行情数据库增长） |
| 操作系统 | Windows 10 / Ubuntu 20.04 / CentOS 7 | Windows 11 / Ubuntu 22.04 |

### 2.2 软件要求

| 项目 | 要求 | 说明 |
|------|------|------|
| Python | **3.8+**（建议 3.11+） | 3.8 为最低支持版本，3.11 性能与稳定性最佳 |
| 第三方依赖 | **无** | 纯标准库，安装包仅依赖 `setuptools`（构建工具，自动处理） |
| 网络 | 可访问 `hq.sinajs.cn`、`money.finance.sina.com.cn` | 行情/资金流数据源，需外网直连 |
| SQLite | 随 Python 内置 | 数据库文件由框架自动创建，无需单独安装 |

### 2.3 版本验证

```bash
python --version          # 确认 ≥ 3.8
python -m pip --version   # 确认 pip 可用（用于安装）
```

---

## 3. 获取源码

```bash
git clone https://github.com/Lxxz666/lxz-25buy.git
cd lxz-25buy
```

仓库结构：

```
lxz-25buy/
├── lxz25buy/                  # 主包
│   ├── cli.py                 # 统一命令行入口
│   ├── core/algorithms.py     # 25 算法核心引擎（含权重加载/梯度下降）
│   ├── data/sources.py        # 数据源层（新浪行情/K线/资金流/板块）
│   ├── engine/simulator.py    # 模拟交易引擎
│   └── strategy/risk.py       # 风控与仓位管理
├── config/example_config.yaml # 示例配置文件
├── scripts/                   # cron 辅助脚本
│   ├── check_holdings.sh      # 持仓预检查（空仓检测）
│   ├── fill_data_layer.py     # 数据填充与学习闭环
│   └── cron_db_operations.py  # 数据库操作标准模板
├── tests/                     # 单元测试（pytest）
├── examples/quickstart.py     # 快速上手示例
└── pyproject.toml             # 项目元数据与打包配置
```

---

## 4. 安装方式

框架支持两种运行模式，**推荐方式 A（pip 安装）**；两者可同时存在，互不冲突。

### 4.1 方式 A：pip 安装（推荐）

在仓库根目录执行：

```bash
pip install .
```

安装完成后自动注册 `lxz-25buy` 命令行命令：

```bash
lxz-25buy version
# 输出：lxz25buy v1.0.0
```

如需可编辑模式（开发调试时修改源码即时生效）：

```bash
pip install -e .
```

卸载：

```bash
pip uninstall lxz25buy
```

### 4.2 方式 B：直接源码运行（免安装）

不执行安装，直接在仓库目录下用模块方式调用：

```bash
cd lxz-25buy
python -m lxz25buy.cli version
# 输出：lxz25buy v1.0.0
```

> 注意：`python -m lxz25buy.cli ...` 与 `lxz-25buy ...` 两种写法**完全等价**，下文统一使用 `python -m lxz25buy.cli` 形式。

### 4.3 运行单元测试（可选）

```bash
pip install pytest   # 仅测试需要，框架运行时不需要
python -m pytest tests/ -v
```

测试用例会自动把数据库指向内存（`:memory:`），不会污染生产数据。

---

## 5. 配置

### 5.1 环境变量：`A_STOCK_DB`

框架通过环境变量 `A_STOCK_DB` 指定 **SQLite 数据库文件路径**。数据库承载算法权重、学习样本、模拟持仓、价格监控等全部持久化数据。

**查找顺序（优先级从高到低）：**

1. 环境变量 `A_STOCK_DB`（显式指定，最高优先级）
2. 当前工作目录下的 `a-stock-trading-v1.1.db`
3. 用户目录下的 `~/AppData/Local/hermes/a-stock-trading-v1.1.db`（Windows 默认部署位置）
4. 以上均不存在时，回退到当前目录新建 `a-stock-trading-v1.1.db`

**设置方式：**

Linux / macOS（写入 shell 配置文件，如 `~/.bashrc` 或 `~/.profile`）：

```bash
export A_STOCK_DB=/data/a-stock/a-stock-trading-v1.1.db
```

Windows（PowerShell，持久化到用户环境变量）：

```powershell
[Environment]::SetEnvironmentVariable("A_STOCK_DB", "C:\Users\<用户名>\AppData\Local\hermes\a-stock-trading-v1.1.db", "User")
```

Windows（CMD）：

```cmd
setx A_STOCK_DB "C:\Users\<用户名>\AppData\Local\hermes\a-stock-trading-v1.1.db"
```

**验证配置：**

```bash
python -c "import os; from lxz25buy.core.algorithms import DB_PATH; print('DB_PATH =', DB_PATH)"
```

> ⚠️ **重要**：生产环境务必显式设置 `A_STOCK_DB`，避免因工作目录变化导致数据库漂移（不同 cron 任务指向不同库文件会造成权重不连续）。

### 5.2 配置文件

仓库提供 `config/example_config.yaml` 作为配置参考。框架核心参数（评分阈值 85、单次最大买入 2 只等）固化在代码中，配置项主要用于自定义自选股列表与调度参数，按需修改后随 cron 任务引用。

---

## 6. CLI 命令参考

统一入口：`python -m lxz25buy.cli <命令> [参数]`（或 `lxz-25buy <命令> [参数]`）。

| 命令 | 功能 | 退出码 |
|------|------|--------|
| `fetch` | 抓取实时行情 / K 线 / 资金流 / 板块排名 | 0=成功，1=失败 |
| `score` | 真实数据 → 25 算法综合评分 | 0=成功，1=失败 |
| `sim` | 模拟交易引擎（买卖/持仓/计划/到期退出） | 0=成功 |
| `risk` | 输出风控规则与仓位限制 | 0=成功 |
| `learn` | 单次梯度下降权重修正（自学习） | 0=成功 |
| `version` | 显示框架版本 | 0=成功 |

### 6.1 `fetch` — 数据抓取

抓取指定股票的实时报价、近 5 日 K 线尾部、近 3 日资金流向：

```bash
python -m lxz25buy.cli fetch --code 600519
```

- `--code`（必填）：6 位股票代码，如 `600519`（贵州茅台）、`000333`（美的集团）

抓取全市场板块排名（前 10）：

```bash
python -m lxz25buy.cli fetch --code __sector__
```

输出为 JSON（`indent=2`），含 `quote`（实时报价）、`kline_tail`（K 线尾部）、`money_flow`（资金流）。

### 6.2 `score` — 25 算法综合评分

抓取真实行情并运行全部 25 个算法，输出综合评分与操作建议：

```bash
python -m lxz25buy.cli score --code 600519 --name 贵州茅台 --sector 白酒
```

参数：

| 参数 | 必填 | 说明 |
|------|------|------|
| `--code` | ✅ | 6 位股票代码 |
| `--name` | 否 | 股票名称（用于报告可读性） |
| `--sector` | 否 | 所属板块 |
| `--sector-chg` | 否 | 板块涨跌幅（浮点，默认 0.0） |
| `--no-db` | 否 | 跳过数据库权重加载（使用初始权重） |

输出关键字段：

- `composite_score`：综合评分（0-100）
- `advice`：操作建议
- `factors`：25 个算法各自得分明细
- `risk`：风控报告
- `verdict`：`符合入场标准(评分≥85)` 或 `建议观察`

> 判定标准：**评分 ≥ 85 且叠加政策利好**才允许买入，单次最多买入 **2 只**。

### 6.3 `sim` — 模拟交易引擎

子命令：`buy` / `sell` / `status` / `plan` / `time_exit`。

```bash
# 查看当前模拟持仓
python -m lxz25buy.cli sim status

# 模拟买入
python -m lxz25buy.cli sim buy --code 600519 --name 贵州茅台

# 模拟卖出
python -m lxz25buy.cli sim sell --code 600519 --price 1450.00 --reason "触发止盈"

# 登记交易计划
python -m lxz25buy.cli sim plan --action buy --date 2026-08-17 --plan-json '{"code":"600519"}'

# 到期退出处理
python -m lxz25buy.cli sim time_exit --date 2026-08-17 --prices '{"600519":1450.0}'
```

- `buy`：`--code`、`--name` 必填
- `sell`：`--code`、`--price` 必填，`--reason` 可选（默认"模拟卖出"）
- `plan`：`--action`、`--date` 必填，`--plan-json` 可选
- `time_exit`：`--date`、`--prices` 可选

### 6.4 `risk` — 风控规则

输出完整风控规则与仓位限制（止损止盈边界、波动率分层、组合约束等）：

```bash
python -m lxz25buy.cli risk
```

### 6.5 `learn` — 自学习（梯度下降权重修正）

对指定算法的权重做单次梯度下降修正。**严格学习标准：方向正确 + 误差 ≤ 1.0%** 才记录为有效学习样本：

```bash
python -m lxz25buy.cli learn --algo E-001 --pred 1.2 --actual 0.9
```

- `--algo`（必填）：算法 ID（如 `E-001`、`P-001`、`O-001`）
- `--pred`（必填）：预测涨跌幅（%）
- `--actual`（必填）：实际涨跌幅（%）

### 6.6 `version` — 版本

```bash
python -m lxz25buy.cli version
# 输出：lxz25buy v1.0.0
```

---

## 7. 与 cron 集成

框架本身无守护进程，生产环境通过 **cron 定时任务**驱动，形成"盘前规划 → 盘中监控 → 盘后复盘 → 自学习"的完整闭环（详见 `CRON_SCHEDULE.md`）。

### 7.1 通用集成要点

1. **环境变量传递**：cron 环境通常不继承用户 shell 配置，必须在任务命令中显式注入 `A_STOCK_DB`：

   ```bash
   # crontab 示例
   export A_STOCK_DB=/data/a-stock/a-stock-trading-v1.1.db
   python -m lxz25buy.cli score --code 600519 --name 贵州茅台 --sector 白酒 >> /var/log/lxz25buy/score.log 2>&1
   ```

2. **绝对路径**：cron 的工作目录不可控，命令与脚本一律使用绝对路径。
3. **日志重定向**：每个任务输出重定向到独立日志文件，便于事后排查。
4. **执行权限**：shell 脚本需 `chmod +x`，Python 脚本用 `python` 显式调用。

### 7.2 Hermes cron（推荐，本系统实际使用）

通过 Hermes 的定时任务系统注册 9 个生产任务（任务清单与调度时间见 `CRON_SCHEDULE.md`）。Hermes cron 自带模型上下文、超时控制与结果回调，适合需要"采集 → 分析 → 生成报告"的复合任务。

### 7.3 系统 crontab（Linux）

```cron
# 盘前规划（交易日 08:30）
30 8 * * 1-5 /usr/bin/python -m lxz25buy.cli sim plan --action buy --date $(date +\%F)

# 持仓价格监控（交易时段每 10 分钟）
*/10 9-11 * * 1-5 bash /opt/lxz-25buy/scripts/check_holdings.sh
```

> 建议在任务命令头部自行判断交易日（节假日跳过），或使用第三方工具（如 `python-crontab` 结合交易日历）。

### 7.4 Windows 任务计划程序

1. 打开"任务计划程序" → 创建任务；
2. 触发器：按需求设定"每天/每 10 分钟"；
3. 操作：`程序或脚本` 填 `python.exe` 绝对路径，`添加参数` 填 `-m lxz25buy.cli score --code 600519 ...`；
4. 条件：勾选"只有在计算机使用交流电源时才启动"（可选）；
5. 在"常规"选项卡设置"使用最高权限运行"时注意脚本需支持管理员环境。

---

## 8. Windows / Linux 通用注意事项

| 主题 | 说明 |
|------|------|
| **路径分隔符** | Windows 用 `\`（Python 源码中建议原始字符串 `r'...'`），Linux 用 `/`；跨平台脚本用 `os.path.join` |
| **编码** | 涉及中文输出，Windows 下确保 `PYTHONUTF8=1` 或源码声明 `# -*- coding: utf-8 -*-`；控制台乱码时执行 `chcp 65001` |
| **时区** | 服务器时区统一为 `Asia/Shanghai`，否则 cron 的"交易日 08:30"会漂移；`timedatectl set-timezone Asia/Shanghai`（Linux） |
| **网络代理** | 若部署环境需代理访问外网，须为 cron 任务显式设置 `HTTP_PROXY` / `HTTPS_PROXY` |
| **SQLite 并发** | SQLite 单写多读，多个 cron 任务并发写库时设置 `timeout`（如 `sqlite3.connect(db, timeout=10)`）；避免两个任务同一分钟写同一表 |
| **数据库备份** | 定期备份 `a-stock-trading-v1.1.db`（cron 每日凌晨 `sqlite3 db ".backup 'bak.db'"` 或直接复制文件） |
| **内存泄漏防护** | 长期驻留进程注意 `urllib` 连接释放；cron 短任务天然无此问题 |
| **防火墙** | 放行对 `hq.sinajs.cn`、`money.finance.sina.com.cn` 的 443 出站连接 |
| **脚本换行符** | Windows 编辑的 `.sh` 文件含 CRLF，在 Linux 执行报 `bad interpreter` 时执行 `sed -i 's/\r$//' script.sh` |

---

## 9. 数据与存储

### 9.1 核心数据表（SQLite）

| 表名 | 用途 |
|------|------|
| `algorithm_metadata` | 25 算法元数据与**当前权重**（学习引擎的更新目标） |
| `current_holdings` | 模拟盘当前持仓（价格监控任务据此判断是否空仓） |
| `price_monitor_records` | 价格监控明细记录（代码、名称、实时价、涨跌幅、数据源、抓取时间、是否估算） |
| 学习样本表 | 每次"方向正确 + 误差 ≤ 1.0%"的有效预测记录，驱动权重进化 |

### 9.2 数据库位置

- 默认：`~/AppData/Local/hermes/a-stock-trading-v1.1.db`（Windows）
- 推荐：通过 `A_STOCK_DB` 显式指定，统一管理

---

## 10. 故障排查

| 现象 | 可能原因 | 处理 |
|------|----------|------|
| `fetch` 返回 `ok: false` | 网络不通 / 代码无效 | 检查外网连通性；确认 6 位代码正确（沪市 60 开头，深市 00 开头） |
| 输出乱码 | 终端编码问题 | Windows 执行 `chcp 65001`，或设置 `PYTHONUTF8=1` |
| `score` 提示 `no real data` | 行情接口限流或停牌 | 稍后重试；检查数据源可用性 |
| 权重"不学习" | 学习样本未达标 | 学习严格标准为**方向正确 + 误差 ≤ 1.0%**，不满足即不写入，属正常保护 |
| `database is locked` | 多任务并发写库 | 给 `sqlite3.connect` 加 `timeout`；错开任务执行时间 |
| 找不到数据库 | `A_STOCK_DB` 未设置且默认路径不存在 | 显式设置 `A_STOCK_DB` 后重启任务 |
| cron 中命令找不到 | PATH 未继承 | 使用 Python 绝对路径：`/usr/bin/python` 或 `C:\...\python.exe` |

---

## 11. 安全与免责声明

- 本框架输出仅为**量化研究信号**，不构成任何投资建议；实盘交易风险自负。
- 模拟交易引擎（`sim`）与真实资金完全隔离，请勿修改代码绕过风控阈值（评分 ≥ 85、单次 ≤ 2 只）。
- 行情数据来自新浪财经公开接口，请遵守数据源使用条款；接口变动可能导致部分功能降级，框架会自动降级为估算值并在数据中标记 `is_estimated`。

---

## 12. 快速上手（3 分钟验证部署）

```bash
# 1. 验证安装
python -m lxz25buy.cli version

# 2. 验证数据库配置
python -c "from lxz25buy.core.algorithms import DB_PATH; print(DB_PATH)"

# 3. 抓取真实行情（贵州茅台）
python -m lxz25buy.cli fetch --code 600519

# 4. 25 算法综合评分
python -m lxz25buy.cli score --code 600519 --name 贵州茅台 --sector 白酒

# 5. 查看风控规则
python -m lxz25buy.cli risk

# 6. 查看模拟持仓
python -m lxz25buy.cli sim status
```

以上全部通过即代表部署成功，可以接入 cron 定时任务体系（见 `CRON_SCHEDULE.md`）。

---

*文档版本：v1.0.0 · 最后更新：2026-08-17 · 配套文档：`CRON_SCHEDULE.md`（定时任务体系）、`ARCHITECTURE.md`（架构说明）*
