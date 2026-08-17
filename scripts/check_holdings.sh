#!/bin/bash
# 持仓检查脚本 - 用于cron任务预检查
# 使用方法：bash ~/AppData/Local/hermes/scripts/check_holdings.sh
# 返回：EMPTY（空仓）或 HAS_HOLDINGS:N（N为持仓股数）

DB_PATH="$HOME/AppData/Local/hermes/a-stock-trading-v1.1.db"

if [ ! -f "$DB_PATH" ]; then
    echo "EMPTY"
    exit 0
fi

COUNT=$(sqlite3 "$DB_PATH" "SELECT COUNT(*) FROM current_holdings;" 2>/dev/null)

if [ "$COUNT" = "" ] || [ "$COUNT" = "0" ]; then
    echo "EMPTY"
else
    echo "HAS_HOLDINGS:$COUNT"
fi
