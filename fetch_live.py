"""
Fetch the latest Karnataka mandi prices and keep a rolling window of days.

How the window works (KEEP_DAYS = 3):
    Day 1 run -> file holds day 1
    Day 2 run -> file holds day 1, day 2
    Day 3 run -> file holds day 1, day 2, day 3
    Day 4 run -> day 4 is added and day 1 is deleted -> day 2, day 3, day 4
    ...and so on, so the file never grows past 3 days of data.

The window counts the distinct reporting dates actually present in the data,
not calendar days, so a mandi holiday (no new data) never wipes a good day.

Run:
    python fetch_live.py
"""

from pathlib import Path
import re
import sys

import pandas as pd
import requests

API_URL = "https://api.dharun.dev/v1/mandi"

PROJECT_DIR = Path(__file__).resolve().parent
LIVE_DIR = PROJECT_DIR / "data" / "live"
LIVE_FILE = LIVE_DIR / "mandi_latest.csv"

# How many reporting days to keep. Change this one number to keep more/less.
KEEP_DAYS = 3

REQUIRED = [
    "state", "district", "market", "commodity",
    "arrival_date", "min_price", "max_price", "modal_price",
]
OPTIONAL = ["variety", "grade"]
COLUMNS = REQUIRED[:4] + OPTIONAL + REQUIRED[4:]
KEYS = ["state", "district", "market", "commodity", "variety", "grade", "arrival_date"]


def normalise_columns(df):
    """Make column names match whatever source they came from.

    Handles the API's lowercase names ("modal_price", "date") and the
    data.gov.in export style ("Modal_x0020_Price", "Arrival_Date").
    """
    def clean(name):
        name = str(name).strip().lower()
        name = re.sub(r"_x0020_", "_", name)
        name = re.sub(r"[\s\-]+", "_", name)
        return re.sub(r"_+", "_", name).strip("_")

    df = df.rename(columns=clean)
    if "arrival_date" not in df.columns and "date" in df.columns:
        df = df.rename(columns={"date": "arrival_date"})
    df = df.loc[:, ~df.columns.duplicated()]
    return df


def parse_dates(series):
    """Parse ISO (2026-12-03) and Indian day-first (03/12/2026) dates correctly."""
    values = series.astype("string").str.strip()
    iso = pd.to_datetime(values, format="%Y-%m-%d", errors="coerce")
    indian = pd.to_datetime(values, format="%d/%m/%Y", errors="coerce")
    other = pd.to_datetime(values.where(iso.isna() & indian.isna()),
                           dayfirst=True, errors="coerce")
    return iso.fillna(indian).fillna(other)


def tidy(df, label):
    """Validate, keep Karnataka only, fix types. Returns columns in COLUMNS order."""
    df = normalise_columns(df)

    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"{label} is missing columns: {missing}. Found: {df.columns.tolist()}")

    for col in OPTIONAL:
        if col not in df.columns:
            df[col] = "Unknown"

    df = df[COLUMNS].copy()

    for col in ["state", "district", "market", "commodity", "variety", "grade"]:
        df[col] = df[col].astype("string").fillna("Unknown").str.strip()
    df = df[df["state"].str.casefold() == "karnataka"]

    df["arrival_date"] = parse_dates(df["arrival_date"]).dt.normalize()

    for col in ["min_price", "max_price", "modal_price"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=["arrival_date", "modal_price"])
    return df[df["modal_price"] > 0]


def fetch_from_api():
    print("Fetching latest Karnataka mandi prices...")
    response = requests.get(
        API_URL, params={"state": "Karnataka", "limit": 1000}, timeout=30
    )
    response.raise_for_status()
    records = response.json().get("data", [])
    return tidy(pd.DataFrame(records), "API response") if records else None


def load_saved():
    if not LIVE_FILE.exists():
        return None
    try:
        return tidy(pd.read_csv(LIVE_FILE, low_memory=False), LIVE_FILE.name)
    except ValueError as err:
        # An unreadable old file shouldn't block today's fetch.
        print(f"Ignoring old live file ({err})")
        return None


def roll_window(saved, new):
    """Merge new data into saved data and keep only the newest KEEP_DAYS dates."""
    frames = [f for f in (saved, new) if f is not None and not f.empty]
    combined = pd.concat(frames, ignore_index=True)

    # If a day is fetched twice, the newer fetch wins.
    combined = combined.drop_duplicates(subset=KEYS, keep="last")

    all_dates = sorted(combined["arrival_date"].unique())
    keep_dates = all_dates[-KEEP_DAYS:]
    dropped = all_dates[:-KEEP_DAYS]

    kept = combined[combined["arrival_date"].isin(keep_dates)]
    kept = kept.sort_values(["arrival_date", "district", "market", "commodity"])
    return kept, keep_dates, dropped


def fmt(dates):
    return ", ".join(pd.Timestamp(d).strftime("%Y-%m-%d") for d in dates) or "none"


def main():
    new = fetch_from_api()
    saved = load_saved()

    if new is None or new.empty:
        # Holiday / API hiccup: keep yesterday's window instead of failing.
        print("API returned no usable Karnataka records today. Live file left unchanged.")
        if saved is None:
            sys.exit("No saved data either - nothing to work with.")
        return

    print(f"Fetched {len(new)} rows for: {fmt(sorted(new['arrival_date'].unique()))}")

    kept, keep_dates, dropped = roll_window(saved, new)

    LIVE_DIR.mkdir(parents=True, exist_ok=True)
    out = kept.copy()
    out["arrival_date"] = out["arrival_date"].dt.strftime("%Y-%m-%d")
    temp = LIVE_FILE.with_suffix(".tmp.csv")
    out.to_csv(temp, index=False)
    temp.replace(LIVE_FILE)

    print(f"Days kept ({len(keep_dates)}/{KEEP_DAYS}): {fmt(keep_dates)}")
    print(f"Days deleted: {fmt(dropped)}")
    print(f"Rows saved: {len(out)} -> {LIVE_FILE.relative_to(PROJECT_DIR)}")


if __name__ == "__main__":
    main()