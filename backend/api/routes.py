"""FlowCast API routes."""

from __future__ import annotations

import pandas as pd
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import get_db
from models import Account, Insight, Transaction
from services.data_pipeline import PipelineError, run_pipeline
from services.ml_engine import EngineResult, run_engine

router = APIRouter(tags=["flowcast"])

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB cap keeps free-tier memory safe


def _persist_insights(db: Session, account_id: int, result: EngineResult) -> None:
    db.query(Insight).filter(Insight.account_id == account_id).delete()

    runway = result.runway
    severity = {"low": "info", "elevated": "warning", "high": "warning", "critical": "critical"}[
        runway.level
    ]
    runway_detail = (
        f"Daily burn rate of ${runway.daily_burn_rate_usd:,.2f} against reserves of "
        f"${runway.baseline_reserves_usd:,.2f}."
    )
    if runway.runway_days is not None:
        runway_detail += f" Estimated runway: {runway.runway_days:.0f} days."
    else:
        runway_detail += " Cashflow is currently net positive."

    db.add(
        Insight(
            account_id=account_id,
            insight_type="risk_score",
            title=f"Runway risk: {runway.level}",
            detail=runway_detail,
            severity=severity,
            numeric_value=float(runway.score),
        )
    )
    db.add(
        Insight(
            account_id=account_id,
            insight_type="burn_rate",
            title="Average daily burn rate",
            detail=f"Net daily outflow averaged over the most recent activity window.",
            severity="info",
            numeric_value=runway.daily_burn_rate_usd,
        )
    )
    for sub in result.subscriptions:
        db.add(
            Insight(
                account_id=account_id,
                insight_type="subscription",
                title=f"Recurring charge: {sub.description}",
                detail=(
                    f"${sub.average_amount_usd:,.2f} about every {sub.cadence_days} days "
                    f"({sub.occurrences} occurrences)."
                ),
                severity="info",
                numeric_value=sub.average_amount_usd,
            )
        )
    for anomaly in result.anomalies:
        db.add(
            Insight(
                account_id=account_id,
                insight_type="anomaly",
                title=f"Spike on {anomaly.date}: {anomaly.description}",
                detail=(
                    f"${anomaly.amount_usd:,.2f} deviates {anomaly.sigma_deviation}σ "
                    f"from this account's typical transaction size."
                ),
                severity="warning" if anomaly.sigma_deviation < 4 else "critical",
                numeric_value=anomaly.amount_usd,
            )
        )


@router.post("/upload")
async def upload_csv(
    file: UploadFile = File(...),
    account_name: str = Form(default="Primary Account"),
    db: Session = Depends(get_db),
) -> dict:
    """Receive raw CSV, run ingestion + FX normalization, run the forecast
    engine, persist transactions and insights, and return the new account id."""
    if file.content_type not in {"text/csv", "application/vnd.ms-excel", "application/octet-stream", None}:
        raise HTTPException(status_code=415, detail="Upload must be a CSV file.")

    raw = await file.read()
    if len(raw) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="CSV exceeds the 5 MB upload limit.")

    try:
        account, report, cleaned = run_pipeline(raw, db, account_name=account_name)
        engine_frame = cleaned.rename(columns={"parsed_date": "transaction_date"})[
            ["transaction_date", "description", "amount_usd"]
        ]
        result = run_engine(engine_frame)
        _persist_insights(db, account.id, result)
        db.commit()
    except PipelineError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {exc}") from exc

    return {
        "account_id": account.id,
        "account_name": account.name,
        "report": {
            "rows_received": report.rows_received,
            "rows_inserted": report.rows_inserted,
            "rows_dropped": report.rows_dropped,
            "currencies_seen": report.currencies_seen,
            "date_min": report.date_min,
            "date_max": report.date_max,
        },
        "model_used": result.model_used,
    }


@router.get("/dashboard/{account_id}")
def get_dashboard(account_id: int, db: Session = Depends(get_db)) -> dict:
    """Unified payload: normalized history, daily balances, 90-day forecast,
    and stored heuristic insights."""
    account = db.get(Account, account_id)
    if account is None:
        raise HTTPException(status_code=404, detail=f"Account {account_id} not found.")

    rows = db.execute(
        select(
            Transaction.transaction_date,
            Transaction.description,
            Transaction.amount_original,
            Transaction.currency_code,
            Transaction.amount_usd,
        )
        .where(Transaction.account_id == account_id)
        .order_by(Transaction.transaction_date.asc(), Transaction.id.asc())
    ).all()
    if not rows:
        raise HTTPException(status_code=404, detail="Account has no transactions.")

    tx_frame = pd.DataFrame(rows, columns=[
        "transaction_date", "description", "amount_original", "currency_code", "amount_usd",
    ])
    result = run_engine(tx_frame[["transaction_date", "description", "amount_usd"]])

    insights = db.execute(
        select(Insight).where(Insight.account_id == account_id).order_by(Insight.id.asc())
    ).scalars().all()

    return {
        "account": {
            "id": account.id,
            "name": account.name,
            "base_currency": account.base_currency,
        },
        "transactions": [
            {
                "date": r.transaction_date.isoformat(),
                "description": r.description,
                "amount_original": r.amount_original,
                "currency_code": r.currency_code,
                "amount_usd": r.amount_usd,
            }
            for r in rows
        ],
        "daily_balances": result.daily_balances,
        "forecast": [
            {
                "date": p.date,
                "predicted_balance": p.predicted_balance,
                "lower_bound": p.lower_bound,
                "upper_bound": p.upper_bound,
            }
            for p in result.forecast
        ],
        "runway": {
            "score": result.runway.score,
            "level": result.runway.level,
            "daily_burn_rate_usd": result.runway.daily_burn_rate_usd,
            "baseline_reserves_usd": result.runway.baseline_reserves_usd,
            "runway_days": result.runway.runway_days,
        },
        "insights": [
            {
                "id": i.id,
                "insight_type": i.insight_type,
                "title": i.title,
                "detail": i.detail,
                "severity": i.severity,
                "numeric_value": i.numeric_value,
            }
            for i in insights
        ],
        "model_used": result.model_used,
    }
