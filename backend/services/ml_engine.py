"""Forecasting & heuristic risk engine.

ForecastEngine:
    Aggregates transactions into a daily cash-position series and projects the
    balance 90 days forward. Prophet is used when importable; otherwise a
    rolling-average drift model produces the projection (per spec: "prophet OR
    daily rolling averages"), which keeps Render's free 512 MB instances viable.

HeuristicAnalyzer:
    * Recurring transaction profiling (subscription detection)
    * Standard-deviation spike flagging (anomaly detection)
    * Runway Risk Score: daily burn rate vs. baseline cash reserves
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

FORECAST_HORIZON_DAYS = 90
ANOMALY_SIGMA_THRESHOLD = 2.5
SUBSCRIPTION_MIN_OCCURRENCES = 3
SUBSCRIPTION_AMOUNT_TOLERANCE = 0.10   # ±10% amount drift still counts as recurring
SUBSCRIPTION_CADENCE_TOLERANCE = 4     # days of jitter around the median interval

try:  # pragma: no cover - environment-dependent
    from prophet import Prophet

    _PROPHET_AVAILABLE = True
except Exception:  # noqa: BLE001 - any import failure falls back gracefully
    _PROPHET_AVAILABLE = False


# --------------------------------------------------------------------------- #
# Result containers
# --------------------------------------------------------------------------- #

@dataclass(frozen=True)
class ForecastPoint:
    date: str
    predicted_balance: float
    lower_bound: float
    upper_bound: float


@dataclass(frozen=True)
class SubscriptionProfile:
    description: str
    average_amount_usd: float
    cadence_days: int
    occurrences: int


@dataclass(frozen=True)
class Anomaly:
    date: str
    description: str
    amount_usd: float
    sigma_deviation: float


@dataclass(frozen=True)
class RunwayRisk:
    score: int                  # 0 (safe) .. 100 (critical)
    level: str                  # 'low' | 'elevated' | 'high' | 'critical'
    daily_burn_rate_usd: float  # average net daily outflow (positive = burning)
    baseline_reserves_usd: float
    runway_days: float | None   # None when cashflow-positive


@dataclass(frozen=True)
class EngineResult:
    daily_balances: list[dict]
    forecast: list[ForecastPoint]
    subscriptions: list[SubscriptionProfile]
    anomalies: list[Anomaly]
    runway: RunwayRisk
    model_used: str = field(default="rolling_average")


# --------------------------------------------------------------------------- #
# Forecast engine
# --------------------------------------------------------------------------- #

class ForecastEngine:
    """Daily cash-position aggregation + 90-day balance projection."""

    def __init__(self, horizon_days: int = FORECAST_HORIZON_DAYS) -> None:
        self.horizon_days = horizon_days

    @staticmethod
    def build_daily_series(tx: pd.DataFrame) -> pd.DataFrame:
        """Collapse transactions into a contiguous daily net-flow + balance series.

        Expects columns: transaction_date (datetime-like), amount_usd (float).
        """
        frame = tx.copy()
        frame["transaction_date"] = pd.to_datetime(frame["transaction_date"])
        daily = (
            frame.groupby(frame["transaction_date"].dt.normalize())["amount_usd"]
            .sum()
            .rename("net_flow")
            .to_frame()
        )
        full_index = pd.date_range(daily.index.min(), daily.index.max(), freq="D")
        daily = daily.reindex(full_index, fill_value=0.0)
        daily.index.name = "date"
        daily["balance"] = daily["net_flow"].cumsum().round(2)
        return daily

    def forecast(self, daily: pd.DataFrame) -> tuple[list[ForecastPoint], str]:
        if _PROPHET_AVAILABLE and len(daily) >= 14:
            try:
                return self._forecast_prophet(daily), "prophet"
            except Exception:  # noqa: BLE001 - degrade rather than fail the request
                pass
        return self._forecast_rolling(daily), "rolling_average"

    def _forecast_prophet(self, daily: pd.DataFrame) -> list[ForecastPoint]:
        train = daily.reset_index().rename(columns={"date": "ds", "balance": "y"})[["ds", "y"]]
        model = Prophet(
            daily_seasonality=False,
            weekly_seasonality=True,
            yearly_seasonality=len(train) >= 365,
            interval_width=0.80,
        )
        model.fit(train)
        future = model.make_future_dataframe(periods=self.horizon_days, freq="D")
        prediction = model.predict(future).tail(self.horizon_days)
        return [
            ForecastPoint(
                date=row.ds.date().isoformat(),
                predicted_balance=round(float(row.yhat), 2),
                lower_bound=round(float(row.yhat_lower), 2),
                upper_bound=round(float(row.yhat_upper), 2),
            )
            for row in prediction.itertuples(index=False)
        ]

    def _forecast_rolling(self, daily: pd.DataFrame) -> list[ForecastPoint]:
        """Drift model: project the balance forward at the rolling mean daily
        net flow, widening uncertainty bands with sqrt(t) volatility scaling."""
        window = min(30, max(7, len(daily)))
        drift = float(daily["net_flow"].rolling(window, min_periods=1).mean().iloc[-1])
        volatility = float(daily["net_flow"].rolling(window, min_periods=2).std().iloc[-1] or 0.0)
        last_balance = float(daily["balance"].iloc[-1])
        last_date = daily.index[-1]

        points: list[ForecastPoint] = []
        for step in range(1, self.horizon_days + 1):
            day = last_date + pd.Timedelta(days=step)
            predicted = float(last_balance + drift * step)
            band = 1.28 * volatility * np.sqrt(step)  # ~80% interval
            points.append(
                ForecastPoint(
                    date=day.date().isoformat(),
                    predicted_balance=round(predicted, 2),
                    lower_bound=round(float(predicted - band), 2),
                    upper_bound=round(float(predicted + band), 2),
                )
            )
        return points


# --------------------------------------------------------------------------- #
# Heuristic analyzer
# --------------------------------------------------------------------------- #

class HeuristicAnalyzer:
    """Rules-based analytics over the cleaned transaction frame."""

    def detect_subscriptions(self, tx: pd.DataFrame) -> list[SubscriptionProfile]:
        outflows = tx[tx["amount_usd"] < 0].copy()
        if outflows.empty:
            return []
        outflows["transaction_date"] = pd.to_datetime(outflows["transaction_date"])
        outflows["merchant_key"] = (
            outflows["description"].str.lower().str.replace(r"[\d#*]+", "", regex=True).str.strip()
        )

        profiles: list[SubscriptionProfile] = []
        for key, group in outflows.groupby("merchant_key"):
            if len(group) < SUBSCRIPTION_MIN_OCCURRENCES or not key:
                continue
            group = group.sort_values("transaction_date")
            amounts = group["amount_usd"].abs()
            mean_amount = float(amounts.mean())
            if mean_amount == 0:
                continue
            amount_stable = float(amounts.std() or 0.0) / mean_amount <= SUBSCRIPTION_AMOUNT_TOLERANCE

            gaps = group["transaction_date"].diff().dt.days.dropna()
            if gaps.empty:
                continue
            median_gap = float(gaps.median())
            cadence_stable = bool(
                (gaps.sub(median_gap).abs() <= SUBSCRIPTION_CADENCE_TOLERANCE).all()
            ) and 5 <= median_gap <= 95

            if amount_stable and cadence_stable:
                profiles.append(
                    SubscriptionProfile(
                        description=str(group["description"].iloc[-1]),
                        average_amount_usd=round(mean_amount, 2),
                        cadence_days=int(round(median_gap)),
                        occurrences=int(len(group)),
                    )
                )
        return sorted(profiles, key=lambda p: p.average_amount_usd, reverse=True)

    def detect_anomalies(self, tx: pd.DataFrame) -> list[Anomaly]:
        amounts = tx["amount_usd"].astype(float)
        if len(amounts) < 5:
            return []
        mean = float(amounts.mean())
        std = float(amounts.std())
        if std == 0:
            return []

        flagged: list[Anomaly] = []
        for row in tx.itertuples(index=False):
            sigma = abs((float(row.amount_usd) - mean) / std)
            if sigma >= ANOMALY_SIGMA_THRESHOLD:
                flagged.append(
                    Anomaly(
                        date=pd.to_datetime(row.transaction_date).date().isoformat(),
                        description=str(row.description),
                        amount_usd=round(float(row.amount_usd), 2),
                        sigma_deviation=round(sigma, 2),
                    )
                )
        return sorted(flagged, key=lambda a: a.sigma_deviation, reverse=True)[:20]

    def runway_risk(self, daily: pd.DataFrame) -> RunwayRisk:
        window = min(30, len(daily))
        recent_flow = daily["net_flow"].tail(window)
        burn = -float(recent_flow.mean())  # positive value = net outflow per day
        reserves = float(daily["balance"].iloc[-1])

        if burn <= 0:
            runway_days: float | None = None
            score = 5 if reserves > 0 else 35
        elif reserves <= 0:
            runway_days = 0.0
            score = 100
        else:
            runway_days = reserves / burn
            # Map runway to risk: >=180d -> ~10, 90d -> ~45, 30d -> ~80, <=7d -> ~98
            score = int(np.clip(110 - 0.55 * runway_days, 5, 98))

        if score < 30:
            level = "low"
        elif score < 55:
            level = "elevated"
        elif score < 80:
            level = "high"
        else:
            level = "critical"

        return RunwayRisk(
            score=score,
            level=level,
            daily_burn_rate_usd=round(burn, 2),
            baseline_reserves_usd=round(reserves, 2),
            runway_days=round(runway_days, 1) if runway_days is not None else None,
        )


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #

def run_engine(tx: pd.DataFrame) -> EngineResult:
    """Full pass: daily aggregation -> forecast -> heuristics."""
    engine = ForecastEngine()
    analyzer = HeuristicAnalyzer()

    daily = engine.build_daily_series(tx)
    forecast_points, model_used = engine.forecast(daily)

    daily_balances = [
        {
            "date": idx.date().isoformat(),
            "net_flow": round(float(row.net_flow), 2),
            "balance": round(float(row.balance), 2),
        }
        for idx, row in daily.iterrows()
    ]

    return EngineResult(
        daily_balances=daily_balances,
        forecast=forecast_points,
        subscriptions=analyzer.detect_subscriptions(tx),
        anomalies=analyzer.detect_anomalies(tx),
        runway=analyzer.runway_risk(daily),
        model_used=model_used,
    )
