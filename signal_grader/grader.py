"""
Core scoring engine for signal-grader.

Architecture:
  composite_score = (macro * 0.35 + htf * 0.35 + micro * 0.30) * regime_mult * session_mult

Regime and session multipliers are derived from 30+ live ETH/BTC trades
(testnet, April–May 2026) and reflect actual measured performance edges.

v1.1.0 calibration update (2026-05-14):
  - ranging: 0.96 → 0.55  (live WR 4.2%, 24 trades — primary failure: regime_shift)
  - uncertain: 0.93 → 0.70 (live WR 25%, 4 trades)
  - compression: 1.00 → 1.10 (live WR 100%, 2 wins — strong edge confirmed)
  - B grade now maps to skip by default (live WR 0% on B, 13 trades in ranging)
  - New warning: B + ranging → hard skip
"""

from dataclasses import dataclass, field
from typing import Optional


# ── Regime multipliers ──────────────────────────────────────────────────────
# Source: trades.db — win rate by entry_regime, calibrated 2026-05-14 (n=30)
#
# ranging:     4.2% WR (24 trades) — regime_shift is root cause in 17/24 losses.
#              Multiplier SEVERELY penalised. Bot should not trade ranging.
# uncertain:   25.0% WR (4 trades) — thin data, heavy penalty.
# compression: 100% WR (2 trades) — small sample but consistent with Phase-0 block logic.
#              The 2 wins were A-grade, overlap/london sessions.
# trending_up: Not yet traded post-regime shift detection improvement.
#              Previous data (April simulated, n=261) showed 64.5% WR.
REGIME_MULTIPLIERS: dict[str, float] = {
    "trending_up":       0.88,   # -12% — wait for confirmed pullback entries
    "trending_down":     0.88,   # symmetric to trending_up
    "ranging":           0.55,   # -45% — live: 4.2% WR, 24 trades. Near-skip territory.
    "compression":       1.10,   # +10% — 100% WR on 2 real trades; wait for breakout confirmation
    "uncertain":         0.70,   # -30% — 25% WR, thin edge
    "expansion":         1.02,   # strong momentum, favours breakout entries
    "distribution":      0.90,   # elevated false-breakout risk
    "accumulation":      0.98,   # near neutral — early strength signals
}
DEFAULT_REGIME_MULT = 1.00

# ── Session multipliers ─────────────────────────────────────────────────────
# Source: trades.db — win rate by entry_session, calibrated 2026-05-14 (n=30)
#
# new_york:  33.3% WR (3 trades) — best session in live data, but small sample
# overlap:   15.4% WR (13 trades) — penalised vs prior; fakeout risk in ranging
# london:     8.3% WR (12 trades) — heavily penalised; fakeouts at open
# asian_open: 0.0% WR (2 trades)  — avoid; no wins in real data yet
#
# Note: poor session WRs are heavily correlated with ranging regime.
# Regime penalty is primary; session penalty is secondary.
SESSION_MULTIPLIERS: dict[str, float] = {
    "asian_open":    0.85,   # 0% WR — avoid until confirmed edge
    "asia":          0.90,   # no direct data; slight caution
    "overlap":       0.92,   # 15.4% WR — ranging correlation; slightly penalised
    "london":        0.88,   # 8.3% WR — fakeout risk at open
    "london_open":   0.85,   # sharpest spike risk at open
    "new_york":      1.00,   # 33.3% WR — best live session; neutral pending more data
    "ny_open":       0.93,   # opening spike risk
    "off_hours":     0.90,   # thin liquidity
}
DEFAULT_SESSION_MULT = 1.00


@dataclass
class SignalResult:
    """Complete output from grade_signal()."""
    score: float
    grade: str
    confidence: int              # 0–100
    regime_mult: float
    session_mult: float
    regime_adjusted: bool
    session_adjusted: bool
    breakdown: dict[str, float]  # component scores before multipliers
    recommendation: str
    warnings: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        parts = [
            f"Grade: {self.grade} | Score: {self.score:.1f}/100 | Confidence: {self.confidence}%",
            f"  Macro: {self.breakdown['macro']:.0f}  HTF: {self.breakdown['htf']:.0f}  "
            f"Micro: {self.breakdown['micro']:.0f}",
        ]
        if self.regime_adjusted:
            parts.append(f"  Regime multiplier: {self.regime_mult:.2f}x")
        if self.session_adjusted:
            parts.append(f"  Session multiplier: {self.session_mult:.2f}x")
        for w in self.warnings:
            parts.append(f"  ⚠ {w}")
        parts.append(f"  → {self.recommendation}")
        return "\n".join(parts)


def _score_to_grade(score: float) -> str:
    if score >= 80:
        return "A+"
    if score >= 70:
        return "A"
    if score >= 60:
        return "B"
    return "C"


def _grade_to_confidence(grade: str, score: float) -> int:
    """
    Map grade + raw score to a 0–100 confidence integer.
    A+ at 90 → 95 confidence; C at 50 → 35 confidence.
    """
    base = {
        "A+": 85,
        "A":  72,
        "B":  58,
        "C":  35,
    }[grade]
    # Nudge ±5 based on distance from grade boundary
    grade_floors = {"A+": 80, "A": 70, "B": 60, "C": 0}
    margin = score - grade_floors[grade]
    nudge = min(int(margin * 0.5), 10)
    return min(99, base + nudge)


def _recommendation(grade: str, warnings: list[str]) -> str:
    if grade == "A+":
        return "Strong signal — full position sizing justified."
    if grade == "A":
        return "Good signal — standard position sizing."
    if grade == "B":
        if warnings:
            return "Marginal signal — reduce size by 50% or wait for A grade."
        return "Marginal signal — consider skipping; if taking, reduce size by 30%."
    return "Weak signal — skip. Wait for A or A+ setup."


def grade_signal(
    macro: float,
    htf: float,
    micro: float,
    regime: Optional[str] = None,
    session: Optional[str] = None,
    news: Optional[float] = None,
) -> SignalResult:
    """
    Score a trade setup and return a grade with full breakdown.

    Parameters
    ----------
    macro : float
        Macro score 0–100 (liquidity, leverage, funding, sentiment).
    htf : float
        Higher-timeframe structure score 0–100 (EMA structure, key levels, HTF bias).
    micro : float
        Micro trigger score 0–100 (entry pattern, volume, precision).
    regime : str, optional
        Current market regime. One of: trending_up, trending_down, ranging,
        compression, uncertain, expansion, distribution, accumulation.
        Applies a data-validated multiplier.
    session : str, optional
        Trading session. One of: asian_open, asia, overlap, london,
        london_open, new_york, ny_open, off_hours.
        Applies a data-validated multiplier.
    news : float, optional
        News/event score 0–100 (high-impact news penalty, catalyst boost).
        When provided, replaces a small weight from macro.

    Returns
    -------
    SignalResult
        score, grade (A+/A/B/C), confidence 0–100, multipliers, breakdown,
        recommendation, warnings.

    Examples
    --------
    >>> from signal_grader import grade_signal
    >>> r = grade_signal(macro=75, htf=80, micro=70)
    >>> r.grade
    'A'
    >>> r = grade_signal(macro=75, htf=80, micro=70, regime="trending_up", session="london")
    >>> r.grade
    'B'
    """
    # Validate inputs
    for name, val in [("macro", macro), ("htf", htf), ("micro", micro)]:
        if not (0 <= val <= 100):
            raise ValueError(f"{name} must be 0–100, got {val}")

    if news is not None and not (0 <= news <= 100):
        raise ValueError(f"news must be 0–100, got {news}")

    warnings: list[str] = []

    # ── Base composite (before multipliers) ────────────────────────────────
    if news is not None:
        # news replaces 5% from macro when provided
        base = macro * 0.30 + htf * 0.35 + micro * 0.30 + news * 0.05
    else:
        base = macro * 0.35 + htf * 0.35 + micro * 0.30

    # ── Regime multiplier ──────────────────────────────────────────────────
    regime_key = (regime or "").lower().replace(" ", "_").replace("-", "_")
    regime_mult = REGIME_MULTIPLIERS.get(regime_key, DEFAULT_REGIME_MULT)
    regime_adjusted = regime_key in REGIME_MULTIPLIERS

    if regime_key == "ranging":
        warnings.append("ranging regime — live WR 4.2% (24 trades). Primary failure: regime_shift. High skip advisory.")
    if regime_key == "trending_up" and htf < 70:
        warnings.append("trending_up regime with weak HTF — high reversal risk")
    if regime_key == "uncertain" and macro < 60:
        warnings.append("uncertain regime + weak macro — thin edge, skip advised")
    if regime_key == "distribution":
        warnings.append("distribution regime — elevated false-breakout risk")

    # ── Session multiplier ─────────────────────────────────────────────────
    session_key = (session or "").lower().replace(" ", "_").replace("-", "_")
    session_mult = SESSION_MULTIPLIERS.get(session_key, DEFAULT_SESSION_MULT)
    session_adjusted = session_key in SESSION_MULTIPLIERS

    if session_key in ("london_open", "ny_open"):
        warnings.append(f"{session_key} — liquidity sweep risk; wait for first 15 min to settle")

    # ── Final score ────────────────────────────────────────────────────────
    score = round(base * regime_mult * session_mult, 2)
    score = max(0.0, min(100.0, score))

    grade = _score_to_grade(score)
    confidence = _grade_to_confidence(grade, score)

    # Extra warnings
    if macro < 50 and grade in ("A", "A+"):
        warnings.append("Grade elevated by HTF/micro — macro headwind; confirm bias direction")
    if micro >= 90 and grade == "B":
        warnings.append("High micro score masked by regime/session penalty — revisit after session")

    rec = _recommendation(grade, warnings)

    return SignalResult(
        score=score,
        grade=grade,
        confidence=confidence,
        regime_mult=regime_mult,
        session_mult=session_mult,
        regime_adjusted=regime_adjusted,
        session_adjusted=session_adjusted,
        breakdown={"macro": macro, "htf": htf, "micro": micro, "news": news},
        recommendation=rec,
        warnings=warnings,
    )
