"""
signal-grader: Trade signal scoring library for systematic crypto traders.

Scores trade setups using macro, HTF structure, and micro flow components.
Applies regime and session multipliers validated against live ETH/BTC trades.

Outputs: composite grade (A+/A/B/C), confidence 0–100, breakdown by component.

Validated against 30 live ETH/BTC trades (testnet, April–May 2026):
  A grade, compression regime: 100% win rate (2/2)
  A grade overall:              23.5% win rate (data skewed by ranging regime)
  B grade:                       0.0% win rate (13 trades — skip B in ranging)
  Ranging regime:                4.2% win rate (24 trades — near-skip)

Key finding: regime context is the dominant factor. B-grade signals in a
ranging regime have near-zero edge. A-grade signals in compression have
meaningful edge. Always pass `regime` when available.

Usage:
    from signal_grader import grade_signal

    result = grade_signal(macro=75, htf=80, micro=70)
    print(result.grade)        # "A"
    print(result.score)        # 75.0
    print(result.confidence)   # 78

    # With regime and session context (recommended)
    result = grade_signal(
        macro=75, htf=80, micro=70,
        regime="ranging", session="london"
    )
    print(result.grade)        # "C" — heavy regime penalty applied (live WR: 4.2%)
    print(result.warnings)     # includes ranging skip advisory
"""

from .grader import grade_signal, SignalResult
from .version import __version__

__all__ = ["grade_signal", "SignalResult", "__version__"]
