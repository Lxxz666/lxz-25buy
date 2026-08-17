"""
lxz25buy — 25-Algorithm A-Share Quant Prediction & Trading Framework
=====================================================================
A production-grade, zero-dependency (Python stdlib only) quant trading
framework for China's A-share market (沪深主板).

Layers:
    S (Soul)     -> Portfolio philosophy & constraints
    R (Risk)     -> Risk control & position management
    P (Predict)  -> 7 core prediction algorithms
    V (Verify)   -> 9 auxiliary validation algorithms
    O (Output)   -> Composite scoring & signal synthesis
    E (Evolve)   -> Self-learning engines (gradient descent + ridge regression)

Author: 李祥洲 (Lxxz666)
License: MIT
"""

__version__ = "1.0.0"
__all__ = ["Algorithm25", "DB_PATH", "__version__"]

from .core.algorithms import Algorithm25, DB_PATH
