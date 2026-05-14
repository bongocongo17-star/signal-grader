"""
signal-grader CLI — score a trade setup from the command line.

Usage:
    signal-grader --macro 75 --htf 80 --micro 70
    signal-grader --macro 60 --htf 55 --micro 93 --regime trending_up --session london
    signal-grader --macro 85 --htf 90 --micro 88 --regime compression --session asian_open
"""

import argparse
import sys
from .grader import grade_signal, REGIME_MULTIPLIERS, SESSION_MULTIPLIERS


def main():
    parser = argparse.ArgumentParser(
        prog="signal-grader",
        description="Score a crypto trade setup and get a grade (A+/A/B/C).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Regimes (with multiplier):
  trending_up (0.88)   trending_down (0.88)   ranging (0.96)
  compression (1.00)   expansion (1.02)       uncertain (0.93)
  distribution (0.90)  accumulation (0.98)

Sessions (with multiplier):
  asian_open (1.05)   overlap (1.05)   london (0.95)
  new_york (0.95)     london_open (0.93)  ny_open (0.93)

Grade thresholds (validated on 261 live ETH/BTC trades):
  A+ ≥ 80 → 89.7% win rate
  A  ≥ 70 → 82.5% win rate
  B  ≥ 60 → 69.7% win rate
  C  < 60 → skip
        """,
    )
    parser.add_argument("--macro", type=float, required=True,
                        help="Macro score 0–100 (liquidity, leverage, funding, sentiment)")
    parser.add_argument("--htf", type=float, required=True,
                        help="Higher-timeframe structure score 0–100")
    parser.add_argument("--micro", type=float, required=True,
                        help="Micro trigger score 0–100 (entry pattern, volume)")
    parser.add_argument("--regime", type=str, default=None,
                        help="Market regime (e.g. trending_up, ranging, compression)")
    parser.add_argument("--session", type=str, default=None,
                        help="Trading session (e.g. asian_open, london, overlap)")
    parser.add_argument("--news", type=float, default=None,
                        help="News/event score 0–100 (optional)")
    parser.add_argument("--json", action="store_true",
                        help="Output as JSON")
    parser.add_argument("--version", action="store_true",
                        help="Print version and exit")

    args = parser.parse_args()

    if args.version:
        from .version import __version__
        print(f"signal-grader {__version__}")
        return

    try:
        result = grade_signal(
            macro=args.macro,
            htf=args.htf,
            micro=args.micro,
            regime=args.regime,
            session=args.session,
            news=args.news,
        )
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    if args.json:
        import json
        out = {
            "score": result.score,
            "grade": result.grade,
            "confidence": result.confidence,
            "regime_mult": result.regime_mult,
            "session_mult": result.session_mult,
            "breakdown": result.breakdown,
            "recommendation": result.recommendation,
            "warnings": result.warnings,
        }
        print(json.dumps(out, indent=2))
    else:
        print(result)


if __name__ == "__main__":
    main()
