from __future__ import annotations
from dataclasses import dataclass

@dataclass
class CouncilVote:
    specialist: str
    score: float
    weight: float
    reason: str


def _clip(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, value))


def deliberate(signal, news_headlines=None):
    news_headlines = news_headlines or []
    votes = [
        CouncilVote("Chief Market Strategist", signal.score, 1.25, "Combined trend, momentum and price structure."),
        CouncilVote("Dip & Dislocation Specialist", _clip(0.50 + (0.10 if signal.rsi_14 < 35 else -0.05 if signal.rsi_14 > 72 else 0) + max(0, -signal.momentum_5d)), 0.85, "Pullback depth, RSI and recovery potential."),
        CouncilVote("Global Economist", _clip(0.56 - max(0, signal.volatility_20d - 0.35) * 0.30 + (0.05 if signal.regime != "risk-off" else -0.10)), 0.70, "Market regime and volatility backdrop."),
        CouncilVote("Sector Specialist", _clip(0.50 + signal.trend_strength * 2.5 + signal.momentum_20d), 0.95, "Sector trend and relative strength proxy."),
        CouncilVote("News Intelligence Specialist", _clip(0.50 + signal.news_sentiment * 0.35), 0.80 if news_headlines else 0.45, f"Reviewed {len(news_headlines)} available headlines."),
        CouncilVote("Sentiment Specialist", _clip(0.50 + signal.news_sentiment * 0.25 + (signal.volume_ratio - 1) * 0.06), 0.65, "News tone and unusual volume."),
        CouncilVote("Risk Specialist", _clip(0.78 - signal.volatility_20d * 0.35 - (0.12 if signal.regime == "risk-off" else 0)), 1.30, "Volatility, regime and downside protection."),
        CouncilVote("Opportunity Discovery Specialist", _clip(0.48 + max(0, signal.momentum_5d) * 1.8 + max(0, 35 - signal.rsi_14) / 100), 0.85, "Emerging momentum and overlooked pullbacks."),
        CouncilVote("Learning Specialist", _clip(signal.score * 0.9 + 0.05), 0.55, "Uses the base engine as the initial learned prior."),
    ]
    contradictions = sum((signal.regime == "risk-off", signal.momentum_5d < 0, signal.momentum_20d < 0, signal.news_sentiment < 0, signal.volatility_20d > 0.60))
    devil_score = _clip(0.78 - contradictions * 0.13)
    votes.append(CouncilVote("Devil's Advocate", devil_score, 1.15, "Challenges trend, news, volatility and regime assumptions."))

    weighted = sum(v.score * v.weight for v in votes) / sum(v.weight for v in votes)
    risk_score = next(v.score for v in votes if v.specialist == "Risk Specialist")
    devil = next(v.score for v in votes if v.specialist == "Devil's Advocate")
    if risk_score < 0.42 or devil < 0.40:
        weighted = min(weighted, 0.58)

    action = "BUY" if weighted >= 0.67 else "SELL" if weighted <= 0.38 else "HOLD"
    confidence = _clip(0.52 + abs(weighted - 0.5) * 1.2, 0.50, 0.97)
    top = sorted(votes, key=lambda x: x.score, reverse=True)[:3]
    low = sorted(votes, key=lambda x: x.score)[:2]
    explanation = "Council support: " + "; ".join(f"{v.specialist} {v.score:.0%}" for v in top)
    explanation += ". Opposition: " + "; ".join(f"{v.specialist} {v.score:.0%}" for v in low) + "."
    return {
        "score": float(weighted), "action": action, "confidence": float(confidence),
        "explanation": explanation,
        "votes": [v.__dict__ for v in votes],
    }
