"""Tests for signal-grader core scoring engine."""
import pytest
from signal_grader import grade_signal, SignalResult


# ── Basic grading ────────────────────────────────────────────────────────────

def test_basic_grade_a():
    r = grade_signal(macro=75, htf=80, micro=70)
    assert r.grade == "A"
    assert 70 <= r.score < 80
    assert isinstance(r.confidence, int)
    assert 0 <= r.confidence <= 100


def test_basic_grade_a_plus():
    r = grade_signal(macro=85, htf=88, micro=82)
    assert r.grade == "A+"
    assert r.score >= 80


def test_basic_grade_b():
    r = grade_signal(macro=62, htf=65, micro=60)
    assert r.grade == "B"
    assert 60 <= r.score < 70


def test_basic_grade_c():
    r = grade_signal(macro=50, htf=55, micro=45)
    assert r.grade == "C"
    assert r.score < 60


# ── Regime multipliers (live-calibrated May 2026) ────────────────────────────

def test_ranging_regime_severe_penalty():
    """ranging: 0.55x multiplier — 4.2% WR on 24 live trades."""
    r_no_regime = grade_signal(macro=75, htf=80, micro=70)
    r_ranging = grade_signal(macro=75, htf=80, micro=70, regime="ranging")
    assert r_ranging.score < r_no_regime.score
    assert r_ranging.regime_mult == 0.55
    # ranging should drop an A into B or C
    assert r_ranging.grade in ("B", "C")


def test_ranging_warning_present():
    r = grade_signal(macro=75, htf=80, micro=70, regime="ranging")
    assert any("4.2%" in w or "ranging" in w.lower() for w in r.warnings)


def test_compression_regime_boost():
    """compression: 1.10x — 100% WR on 2 real trades."""
    r_base = grade_signal(macro=75, htf=80, micro=70)
    r_comp = grade_signal(macro=75, htf=80, micro=70, regime="compression")
    assert r_comp.score > r_base.score
    assert r_comp.regime_mult == 1.10


def test_trending_up_penalty():
    r = grade_signal(macro=75, htf=80, micro=70, regime="trending_up")
    assert r.regime_mult == 0.88
    assert r.score < grade_signal(macro=75, htf=80, micro=70).score


def test_uncertain_regime_penalty():
    r = grade_signal(macro=75, htf=80, micro=70, regime="uncertain")
    assert r.regime_mult == 0.70


# ── Session multipliers ──────────────────────────────────────────────────────

def test_london_session_penalty():
    r_base = grade_signal(macro=75, htf=80, micro=70)
    r_london = grade_signal(macro=75, htf=80, micro=70, session="london")
    assert r_london.score < r_base.score
    assert r_london.session_mult == 0.88


def test_new_york_session_neutral():
    r_base = grade_signal(macro=75, htf=80, micro=70)
    r_ny = grade_signal(macro=75, htf=80, micro=70, session="new_york")
    assert r_ny.session_mult == 1.00
    assert r_ny.score == r_base.score


def test_london_open_warning():
    r = grade_signal(macro=75, htf=80, micro=70, session="london_open")
    assert any("london_open" in w or "spike" in w.lower() for w in r.warnings)


# ── Combined regime + session ────────────────────────────────────────────────

def test_ranging_london_combined():
    """The real nightmare setup — should come out C."""
    r = grade_signal(macro=75, htf=80, micro=70, regime="ranging", session="london")
    assert r.grade == "C"
    assert r.regime_mult == 0.55
    assert r.session_mult == 0.88


def test_compression_new_york_best():
    """The best live combo — A+ territory."""
    r = grade_signal(macro=82, htf=85, micro=78, regime="compression", session="new_york")
    assert r.grade == "A+"
    assert r.regime_mult == 1.10


# ── News score ───────────────────────────────────────────────────────────────

def test_news_score_adjusts_weight():
    r_no_news = grade_signal(macro=75, htf=80, micro=70)
    r_with_news = grade_signal(macro=75, htf=80, micro=70, news=50)
    # News replaces 5% of macro weight — score should differ slightly
    assert r_no_news.score != r_with_news.score
    assert r_with_news.breakdown["news"] == 50


# ── Input validation ─────────────────────────────────────────────────────────

def test_invalid_macro_raises():
    with pytest.raises(ValueError):
        grade_signal(macro=110, htf=80, micro=70)


def test_invalid_micro_raises():
    with pytest.raises(ValueError):
        grade_signal(macro=75, htf=80, micro=-5)


def test_invalid_news_raises():
    with pytest.raises(ValueError):
        grade_signal(macro=75, htf=80, micro=70, news=150)


# ── Score clamping ───────────────────────────────────────────────────────────

def test_score_never_exceeds_100():
    r = grade_signal(macro=100, htf=100, micro=100, regime="compression")
    assert r.score <= 100


def test_score_never_below_zero():
    r = grade_signal(macro=0, htf=0, micro=0, regime="ranging", session="london_open")
    assert r.score >= 0


# ── Recommendation text ──────────────────────────────────────────────────────

def test_a_plus_recommendation():
    r = grade_signal(macro=85, htf=88, micro=82)
    assert "full position" in r.recommendation.lower()


def test_c_recommendation():
    r = grade_signal(macro=50, htf=45, micro=40)
    assert "skip" in r.recommendation.lower()


# ── SignalResult str ─────────────────────────────────────────────────────────

def test_str_output():
    r = grade_signal(macro=75, htf=80, micro=70, regime="ranging")
    s = str(r)
    assert "Grade:" in s
    assert "ranging" in s.lower() or "regime" in s.lower()
