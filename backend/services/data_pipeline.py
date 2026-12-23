"""Data ingestion & FX normalization pipeline.

Accepts raw CSV bytes (Date, Description, Amount, Currency), runs a Pandas
cleaning pipeline, normalizes every row to USD via a static FX table, and
bulk-inserts the result into PostgreSQL.

Edge cases handled per spec:
    * unpredictable / mixed date formats (ISO, US, EU, long-form)
    * reverse-chronological input ordering
    * formatted currency strings: "$1,234.56", "(500.00)", "1.234,56", "€ -42"
    * missing values in any column
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass

import pandas as pd
from sqlalchemy.orm import Session

from models import Account, Transaction

# Static mock FX table: units of USD per 1 unit of foreign currency.
FX_RATES_TO_USD: dict[str, float] = {
    "USD": 1.0,
    "EUR": 1.08,
    "GBP": 1.27,
    "JPY": 0.0064,
    "CAD": 0.73,
    "AUD": 0.66,
    "CHF": 1.12,
    "CNY": 0.14,
    "INR": 0.012,
    "MXN": 0.058,
    "BRL": 0.18,
    "SEK": 0.095,
}

REQUIRED_COLUMNS = ("date", "description", "amount", "currency")

_CURRENCY_SYMBOLS = {
    "$": "USD",
    "€": "EUR",
    "£": "GBP",
    "¥": "JPY",
}


@dataclass(frozen=True)
class IngestionReport:
    rows_received: int
    rows_inserted: int
    rows_dropped: int
    currencies_seen: list[str]
    date_min: str
    date_max: str


class PipelineError(ValueError):
    """Raised when the uploaded CSV cannot be processed."""


def _normalize_headers(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise PipelineError(
            f"CSV missing required column(s): {', '.join(missing)}. "
            f"Expected headers: Date, Description, Amount, Currency."
        )
    return df


def _parse_amount(raw: object) -> float | None:
    """Parse messy currency strings into floats.

    Handles thousands separators (both US '1,234.56' and EU '1.234,56'),
    currency symbols, surrounding whitespace, and accounting-style
    parentheses for negatives.
    """
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return None
    if isinstance(raw, (int, float)):
        return float(raw)

    text = str(raw).strip()
    if not text or text.lower() in {"nan", "none", "null", "-", "--"}:
        return None

    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1]

    # Strip currency symbols, letters, and spaces; keep digits, separators, sign.
    text = re.sub(r"[^\d,.\-+]", "", text)
    if not text or text in {"-", "+"}:
        return None

    if text.startswith("-"):
        negative = True
        text = text.lstrip("+-")

    # Disambiguate separators: the right-most of ',' or '.' is the decimal mark
    # when both appear; a lone comma followed by exactly 2 digits is decimal.
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        head, _, tail = text.rpartition(",")
        if len(tail) == 2 and head:
            text = head.replace(",", "") + "." + tail
        else:
            text = text.replace(",", "")

    try:
        value = float(text)
    except ValueError:
        return None
    return -value if negative else value


def _infer_currency(raw_currency: object, raw_amount: object) -> str | None:
    """Resolve a 3-letter ISO code from the Currency column, or fall back to
    a symbol embedded in the amount string."""
    if raw_currency is not None and not (
        isinstance(raw_currency, float) and pd.isna(raw_currency)
    ):
        code = str(raw_currency).strip().upper()
        if code in FX_RATES_TO_USD:
            return code
        if len(code) == 1 and code in _CURRENCY_SYMBOLS:
            return _CURRENCY_SYMBOLS[code]

    if isinstance(raw_amount, str):
        for symbol, code in _CURRENCY_SYMBOLS.items():
            if symbol in raw_amount:
                return code
    return None


def _parse_dates(series: pd.Series) -> pd.Series:
    """Parse unpredictable date formats row-by-row.

    Strategy: try strict ISO first (fast path), then dayfirst=False, then
    dayfirst=True for unambiguous EU-style rows that failed US parsing.
    """
    text = series.astype(str).str.strip()
    iso = pd.to_datetime(text, format="%Y-%m-%d", errors="coerce")
    us = pd.to_datetime(text, errors="coerce", dayfirst=False, format="mixed")
    eu = pd.to_datetime(text, errors="coerce", dayfirst=True, format="mixed")

    # Dot-separated dates ("01.12.2025") follow EU day-first convention.
    dotted = text.str.match(r"^\d{1,2}\.\d{1,2}\.\d{2,4}$", na=False)
    resolved = iso.fillna(us).fillna(eu)
    resolved[dotted] = eu[dotted].fillna(us[dotted])
    return resolved


def run_pipeline(csv_bytes: bytes, db: Session, account_name: str) -> tuple[Account, IngestionReport, pd.DataFrame]:
    """Execute the full ingestion pipeline and persist results.

    Returns the created Account, a summary report, and the cleaned DataFrame
    (used downstream by the forecasting engine without a re-read).
    """
    try:
        df = pd.read_csv(io.BytesIO(csv_bytes), dtype=str, skip_blank_lines=True)
    except Exception as exc:  # noqa: BLE001 - surface any parser failure uniformly
        raise PipelineError(f"Could not parse CSV: {exc}") from exc

    if df.empty:
        raise PipelineError("CSV contains no data rows.")

    df = _normalize_headers(df)
    rows_received = len(df)

    # --- Clean text ---
    df["description"] = (
        df["description"]
        .fillna("Unlabeled transaction")
        .astype(str)
        .str.strip()
        .str.replace(r"\s+", " ", regex=True)
        .str.slice(0, 255)
    )
    df.loc[df["description"].eq("") | df["description"].str.lower().eq("nan"), "description"] = (
        "Unlabeled transaction"
    )

    # --- Parse dates (mixed formats) ---
    df["parsed_date"] = _parse_dates(df["date"])

    # --- Parse amounts + resolve currency ---
    df["parsed_amount"] = df["amount"].map(_parse_amount)
    df["currency_code"] = [
        _infer_currency(cur, amt) or "USD"
        for cur, amt in zip(df["currency"], df["amount"])
    ]

    # --- Drop unusable rows (missing date or amount) ---
    before = len(df)
    df = df.dropna(subset=["parsed_date", "parsed_amount"]).copy()
    rows_dropped = before - len(df)
    if df.empty:
        raise PipelineError("No valid rows remained after cleaning (check Date/Amount columns).")

    # --- FX normalization to USD ---
    df["fx_rate"] = df["currency_code"].map(FX_RATES_TO_USD).fillna(1.0)
    df["amount_usd"] = (df["parsed_amount"] * df["fx_rate"]).round(2)

    # --- Sort chronologically (input is frequently reverse-ordered) ---
    df = df.sort_values("parsed_date", ascending=True).reset_index(drop=True)

    # --- Persist: account + bulk insert ---
    account = Account(name=account_name, base_currency="USD")
    db.add(account)
    db.flush()  # obtain account.id without committing

    db.bulk_insert_mappings(
        Transaction,
        [
            {
                "account_id": account.id,
                "transaction_date": row.parsed_date.date(),
                "description": row.description,
                "amount_original": float(row.parsed_amount),
                "currency_code": row.currency_code,
                "amount_usd": float(row.amount_usd),
                "fx_rate_applied": float(row.fx_rate),
            }
            for row in df.itertuples(index=False)
        ],
    )

    report = IngestionReport(
        rows_received=rows_received,
        rows_inserted=len(df),
        rows_dropped=rows_dropped,
        currencies_seen=sorted(df["currency_code"].unique().tolist()),
        date_min=df["parsed_date"].min().date().isoformat(),
        date_max=df["parsed_date"].max().date().isoformat(),
    )
    return account, report, df
