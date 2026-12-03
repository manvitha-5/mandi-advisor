
import requests
import pandas as pd
from pathlib import Path
from datetime import datetime

API_URL = "https://api.dharun.dev/v1/mandi"

DATA_DIR = Path("data")
LIVE_DIR = DATA_DIR / "live"
LIVE_FILE = LIVE_DIR / "mandi_latest.csv"

def fetch_live_prices():
    print("Fetching latest Karnataka mandi prices...")

    response = requests.get(
        API_URL,
        params={
            "state": "Karnataka",
            "limit": 1000
        },
        timeout=30
    )

    response.raise_for_status()
    result = response.json()

    records = result.get("data", [])

    if not records:
        raise ValueError("No live mandi records returned.")

    df = pd.DataFrame(records)
    df = df.rename(columns={"date": "arrival_date"})

    required = [
        "state", "district", "market", "commodity",
        "arrival_date", "min_price", "max_price", "modal_price"
    ]

    missing = [c for c in required if c not in df.columns]

    if missing:
        raise ValueError(f"API response is missing columns: {missing}")

    keep_columns = required + [
    c for c in ["variety", "grade"] if c in df.columns
    ]
    df = df[keep_columns].copy()

    df["state"] = df["state"].astype(str).str.strip()
    df = df[df["state"].str.casefold() == "karnataka"]

    df["arrival_date"] = pd.to_datetime(
        df["arrival_date"], errors="coerce"
    )

    for col in ["min_price", "max_price", "modal_price"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=["arrival_date", "modal_price"])
    df = df[df["modal_price"] > 0]

    if df.empty:
        raise ValueError("No valid Karnataka prices found.")

    # Merge today's fetch with previously saved live records
    if LIVE_FILE.exists():
        old_df = pd.read_csv(LIVE_FILE)
        df = pd.concat([old_df, df], ignore_index=True)

    # Ensure optional columns exist
    for col in ["variety", "grade"]:
        if col not in df.columns:
            df[col] = "Unknown"
    df["arrival_date"] = pd.to_datetime(
        df["arrival_date"], errors="coerce"
    )

    # Remove duplicate market/crop/variety/grade/day records
    keys = [
        "state", "district", "market", "commodity",
        "variety", "grade", "arrival_date"
    ]
    df = df.drop_duplicates(subset=keys, keep="last")

    # Keep only the latest 3 calendar days
    latest_date = df["arrival_date"].max().normalize()
    cutoff_date = latest_date - pd.Timedelta(days=2)
    df = df[df["arrival_date"] >= cutoff_date].copy()

    LIVE_DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(LIVE_FILE, index=False)

    print(f"Live records retained: {len(df)}")
    print(f"Keeping dates from {cutoff_date.date()} onward")

    print(f"Successfully fetched {len(df)} records.")
    print("State values:", df["state"].dropna().unique().tolist())
    print(f"Latest reporting date: {df['arrival_date'].max().date()}")
    print(f"Saved to: {LIVE_FILE}")

if __name__ == "__main__":
    fetch_live_prices()

