# Cleans the raw lead data and loads everything into SQLite
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"
DB = ROOT / "data" / "tax_clients.db"

SOURCE_MAP = {
    "website": "Website",
    "social media": "Social media",
    "client referral": "Client referral",
    "repeat client": "Repeat client",
    "partner firm": "Partner firm",
}


def clean_leads(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    log = {"raw_rows": len(df)}

    df = df.drop_duplicates()
    log["duplicates_removed"] = log["raw_rows"] - len(df)

    df["source"] = df["source"].str.strip().str.lower().map(SOURCE_MAP)
    df["state"] = df["state"].str.strip().str.upper()

    # fill missing quoted price with the median for that season and filing type
    missing = df["quoted_price_usd"].isna().sum()
    df["quoted_price_usd"] = df["quoted_price_usd"].fillna(
        df.groupby(["season", "filing_type"])["quoted_price_usd"].transform("median")
    )
    log["quoted_price_imputed"] = int(missing)

    for c in ["lead_date", "draft_sent_date", "decision_date"]:
        df[c] = pd.to_datetime(df[c])

    # extra columns
    df["price_gap_usd"] = df["quoted_price_usd"] - df["competitor_price_usd"]
    df["is_paid"] = (df["outcome"] == "Paid").astype(int)
    df["lead_month"] = df["lead_date"].dt.to_period("M").astype(str)
    df["days_to_decision"] = (df["decision_date"] - df["draft_sent_date"]).dt.days

    assert df["lead_id"].is_unique, "lead_id should be unique after de-duplication"
    assert df["source"].notna().all(), "unmapped source values"
    log["clean_rows"] = len(df)
    return df, log


def main():
    CLEAN.mkdir(parents=True, exist_ok=True)
    leads, log = clean_leads(pd.read_csv(RAW / "leads.csv"))
    payments = pd.read_csv(RAW / "payments.csv", parse_dates=["payment_date"])
    agents = pd.read_csv(RAW / "agents.csv")

    leads.to_csv(CLEAN / "leads_clean.csv", index=False)

    if DB.exists():
        DB.unlink()
    with sqlite3.connect(DB) as con:
        leads.assign(
            lead_date=leads["lead_date"].dt.date.astype(str),
            draft_sent_date=leads["draft_sent_date"].dt.date.astype(str),
            decision_date=leads["decision_date"].dt.date.astype(str),
        ).to_sql("leads", con, index=False)
        payments.assign(payment_date=payments["payment_date"].dt.date.astype(str)).to_sql(
            "payments", con, index=False
        )
        agents.to_sql("agents", con, index=False)

    print("Cleaning log:", log)
    return log


if __name__ == "__main__":
    main()
