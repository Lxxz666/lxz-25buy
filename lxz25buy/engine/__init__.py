"""Engine: paper-trading simulator (module-level functions, CLI-driven)."""
from . import simulator
from .simulator import (
    do_buy,
    do_sell,
    do_status,
    do_time_exit,
    do_plan,
    get_account,
    get_holdings,
)

__all__ = [
    "simulator",
    "do_buy",
    "do_sell",
    "do_status",
    "do_time_exit",
    "do_plan",
    "get_account",
    "get_holdings",
]
