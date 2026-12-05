"""
Prepare Mandi Advisor datasets from historical and latest government mandi data.

Inputs (when present):
    data/raw/mandi_daily_2026.parquet
    data/live/mandi_latest.csv

Fallback:
    data/raw_prices_backup.csv

Outputs:
    data/prices.csv                 Overall commodity averages (app-compatible)
    data/prices_by_variety.csv      Variety/grade-level prices (preserved separately)
    data/mandis.csv                 Market coordinates used by the app

Run from any directory:
    python3 clean_data.py

Optional preview without changing output files:
    python3 clean_data.py --dry-run
"""

from pathlib import Path
import re
import sys

import pandas as pd


# ---------------------------------------------------------------------
# 1. Paths
# ---------------------------------------------------------------------

PROJECT_DIR = Path(__file__).resolve().parent
DATA_DIR = PROJECT_DIR / "data"

HISTORICAL_PARQUET = DATA_DIR / "raw" / "mandi_daily_2026.parquet"
LATEST_LIVE_CSV = DATA_DIR / "live" / "mandi_latest.csv"
LEGACY_RAW_CSV = DATA_DIR / "raw_prices_backup.csv"

# Fixed one-time download from agmarknet.gov.in ("All Type of Report",
# Karnataka, Vegetables, market-wise, date-wise). It gives the trend tab
# about a month of history. It is never modified, so it never grows.
HISTORY_CSV = DATA_DIR / "history" / "karnataka_history.csv"

OUTPUT_PRICES = DATA_DIR / "prices.csv"
OUTPUT_VARIETY_PRICES = DATA_DIR / "prices_by_variety.csv"
OUTPUT_MANDIS = DATA_DIR / "mandis.csv"

DRY_RUN = "--dry-run" in sys.argv


# ---------------------------------------------------------------------
# 2. Crop names supported by the existing Mandi Advisor app
# ---------------------------------------------------------------------

# Keep this list aligned with the crops the existing app already supports.
CROP_WORDS = [
    ("green chilli", "Green Chilli"),
    ("bitter gourd", "Bitter Gourd"),
    ("ladies finger", "Ladies Finger"),
    ("lady finger", "Ladies Finger"),
    ("bhindi", "Ladies Finger"),
    ("cucumbar", "Cucumber"),
    ("cucumber", "Cucumber"),
    ("tomato", "Tomato"),
    ("onion", "Onion"),
    ("potato", "Potato"),
    ("cabbage", "Cabbage"),
    ("cauliflower", "Cauliflower"),
    ("carrot", "Carrot"),
    ("brinjal", "Brinjal"),
    ("beans", "Beans"),
    ("capsicum", "Capsicum"),
    ("beetroot", "Beetroot"),
    ("wheat", "Wheat"),
    ("rice", "Rice"),
]


def map_crop(value):
    """Map a government commodity name to a crop known by the app."""
    name = re.sub(r"\s+", " ", str(value).strip().lower())

    for keyword, app_name in CROP_WORDS:
        # Match whole words/phrases to avoid accidental substring matches.
        pattern = r"(?<!\w)" + re.escape(keyword) + r"(?!\w)"
        if re.search(pattern, name):
            return app_name

    return None


# ---------------------------------------------------------------------
# 3. District aliases and approximate district-centre coordinates
# ---------------------------------------------------------------------

DISTRICT_ALIASES = {
    "bangalore": "Bengaluru",
    "bengaluru urban": "Bengaluru",
    "bangalore urban": "Bengaluru",
    "mysore": "Mysuru",
    "davangere": "Davanagere",
    # Ramanagara was officially renamed Bengaluru South in May 2025.
    # Keep historical and current records under one canonical district.
    "ramanagara": "Bengaluru South",
    "bengaluru south": "Bengaluru South",
    "tumkur": "Tumakuru",
    "belgaum": "Belagavi",
    "bellary": "Ballari",
    "bijapur": "Vijayapura",
    "gulbarga": "Kalaburagi",
    "shimoga": "Shivamogga",
    "chikmagalur": "Chikkamagaluru",
    "mangalore": "Dakshina Kannada",
    "dakshina kannada": "Dakshina Kannada",
    "uttara kannada": "Uttara Kannada",
    "karwar (uttar kannada)": "Uttara Kannada",
    "chamarajanagar": "Chamarajanagar",
    "chamaraj nagar": "Chamarajanagar",
    "chamrajnagar": "Chamarajanagar",
    "bangalore rural": "Bengaluru Rural",
    "vijayanagar": "Vijayanagara",
}

DISTRICT_COORDINATES = {
    "Bagalkot": (16.18, 75.70),
    "Ballari": (15.14, 76.92),
    "Belagavi": (15.85, 74.50),
    "Bengaluru": (12.97, 77.59),
    "Bengaluru Rural": (13.30, 77.54),
    "Bidar": (17.91, 77.52),
    "Chamarajanagar": (11.93, 76.94),
    "Chikkaballapur": (13.44, 77.73),
    "Chikkamagaluru": (13.32, 75.78),
    "Chitradurga": (14.23, 76.40),
    "Dakshina Kannada": (12.91, 74.86),
    "Davanagere": (14.46, 75.92),
    "Dharwad": (15.46, 75.01),
    "Gadag": (15.42, 75.63),
    "Hassan": (13.01, 76.10),
    "Haveri": (14.79, 75.40),
    "Kalaburagi": (17.33, 76.83),
    "Kodagu": (12.42, 75.74),
    "Kolar": (13.14, 78.13),
    "Koppal": (15.35, 76.15),
    "Mandya": (12.52, 76.90),
    "Mysuru": (12.30, 76.64),
    "Raichur": (16.21, 77.34),
    "Bengaluru South": (12.72, 77.28),
    "Shivamogga": (13.93, 75.57),
    "Tumakuru": (13.34, 77.12),
    "Udupi": (13.34, 74.74),
    "Uttara Kannada": (14.80, 74.12),
    "Vijayanagara": (15.27, 76.39),
    "Vijayapura": (16.83, 75.71),
    "Yadgir": (16.77, 77.14),
}


def map_district(value):
    name = re.sub(r"\s+", " ", str(value).strip().lower())
    canonical = DISTRICT_ALIASES.get(name, name.title())
    return canonical if canonical in DISTRICT_COORDINATES else None


# ---------------------------------------------------------------------
# 4. Column and date standardisation
# ---------------------------------------------------------------------

def standardise_column_name(column):
    name = str(column).strip().lower()
    name = re.sub(r"_x0020_", "_", name, flags=re.IGNORECASE)
    name = re.sub(r"[\s\-]+", "_", name)
    name = re.sub(r"_+", "_", name)
    return name.strip("_")


def parse_arrival_dates(series):
    """Parse both ISO dates and government DD/MM/YYYY dates safely."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return pd.to_datetime(series, errors="coerce")

    values = series.astype("string").str.strip()

    # Try exact formats first: format="mixed" + dayfirst misreads ISO
    # dates such as 2026-12-04 as 12 April.
    iso = pd.to_datetime(values, format="%Y-%m-%d", errors="coerce")
    indian = pd.to_datetime(values, format="%d/%m/%Y", errors="coerce")
    other = pd.to_datetime(
        values.where(iso.isna() & indian.isna()), dayfirst=True, errors="coerce"
    )
    return iso.fillna(indian).fillna(other)


REQUIRED_COLUMNS = [
    "state",
    "district",
    "market",
    "commodity",
    "arrival_date",
    "min_price",
    "max_price",
    "modal_price",
]


def read_source(path, source_name):
    """Read one source file and attach its source label."""
    if path.suffix.lower() == ".parquet":
        raw = pd.read_parquet(path)
    else:
        raw = pd.read_csv(path, low_memory=False)

    raw.columns = [standardise_column_name(c) for c in raw.columns]

    missing = [column for column in REQUIRED_COLUMNS if column not in raw.columns]
    if missing:
        raise ValueError(
            f"{path.name} is missing required columns: {missing}. "
            f"Columns found: {raw.columns.tolist()}"
        )

    # Variety and grade may not exist in every historical export.
    if "variety" not in raw.columns:
        raw["variety"] = "Unknown"
    if "grade" not in raw.columns:
        raw["grade"] = "Unknown"

    raw["_source"] = source_name
    return raw


# ---------------------------------------------------------------------
# 5. Clean and validate one source
# ---------------------------------------------------------------------

def clean_source(raw, source_name):
    df = raw.copy()

    # Remove duplicate column names
    df.columns = df.columns.astype(str).str.strip()
    df = df.loc[:, ~df.columns.duplicated()].copy()

    initial_count = len(df)

    # Karnataka only. This avoids matching unrelated state names by substring.
    state_values = df["state"].astype("string").str.strip().str.casefold()
    df = df[state_values.eq("karnataka")].copy()

    # Standardise text fields without merging different market names.
    for column in ["district", "market", "commodity", "variety", "grade"]:
        df[column] = (
            df[column]
            .astype("string")
            .fillna("")
            .str.replace(r"\s+", " ", regex=True)
            .str.strip()
        )

    df["arrival_date"] = parse_arrival_dates(df["arrival_date"])

    price_columns = ["min_price", "max_price", "modal_price"]
    for column in price_columns:
        df[column] = pd.to_numeric(df[column], errors="coerce")

    # Drop records that cannot be used by the app.
    before_required_filter = len(df)
    df = df.dropna(
        subset=["arrival_date", "market", "commodity", "modal_price"]
    ).copy()
    missing_core_rows = before_required_filter - len(df)

    df = df[
        (df["market"] != "")
        & (df["commodity"] != "")
        & (df["modal_price"] > 0)
    ].copy()

    # Reject logically inconsistent prices, but do not remove high prices
    # merely because they are statistical outliers.
    invalid_price_mask = (
        (df["min_price"] < 0)
        | (df["max_price"] < 0)
        | (df["min_price"].notna() & (df["min_price"] > df["modal_price"]))
        | (df["max_price"].notna() & (df["modal_price"] > df["max_price"]))
        | (
            df["min_price"].notna()
            & df["max_price"].notna()
            & (df["min_price"] > df["max_price"])
        )
    )
    invalid_price_rows = int(invalid_price_mask.sum())
    df = df[~invalid_price_mask].copy()

    # Map only the app's supported crop categories.
    original_commodity = df["commodity"].copy()
    mapped_commodities = original_commodity.map(map_crop)
    unsupported_mask = mapped_commodities.isna()
    unsupported_crop_rows = int(unsupported_mask.sum())
    unsupported_crop_values = (
        original_commodity[unsupported_mask]
        .value_counts()
        .to_dict()
    )
    df["commodity"] = mapped_commodities
    df = df.dropna(subset=["commodity"]).copy()

    # Canonical district names. Unknown districts are reported and skipped
    # because the current app needs coordinates for every mandi.
    original_district = df["district"].copy()
    mapped_districts = original_district.map(map_district)
    unknown_district_mask = mapped_districts.isna()
    unknown_district_rows = int(unknown_district_mask.sum())
    unknown_district_values = (
        original_district[unknown_district_mask]
        .value_counts()
        .to_dict()
    )
    df["district"] = mapped_districts
    df = df.dropna(subset=["district"]).copy()

    # Title-case market/variety/grade for consistent display.
    # Deliberately do NOT alias Bengaluru/Bangalore market names: they may
    # represent different physical markets and need verification first.
    df["market"] = df["market"].str.title()
    df["variety"] = df["variety"].replace("", "Unknown").str.title()
    df["grade"] = df["grade"].replace("", "Unknown")
    df["state"] = "Karnataka"

    # Keep the source and priority for deterministic overlap handling.
    df["_source"] = source_name
    df["_source_priority"] = 2 if source_name == "latest_live" else 1

    report = {
        "source": source_name,
        "input_rows": initial_count,
        "karnataka_rows_after_filter": int((state_values == "karnataka").sum()),
        "missing_core_rows_removed": missing_core_rows,
        "invalid_price_rows_removed": invalid_price_rows,
        "unsupported_crop_rows_removed": unsupported_crop_rows,
        "unsupported_crop_values": unsupported_crop_values,
        "unknown_district_rows_removed": unknown_district_rows,
        "unknown_district_values": unknown_district_values,
        "clean_rows": len(df),
    }

    keep_columns = [
        "state",
        "district",
        "market",
        "commodity",
        "variety",
        "grade",
        "arrival_date",
        "min_price",
        "max_price",
        "modal_price",
        "_source",
        "_source_priority",
    ]
    return df[keep_columns].copy(), report


# ---------------------------------------------------------------------
# 6. Load available inputs
# ---------------------------------------------------------------------

def load_inputs():
    sources = []

    # Prefer the rolling live dataset (see KEEP_DAYS in fetch_live.py)
    if LATEST_LIVE_CSV.exists():
        sources.append((LATEST_LIVE_CSV, "latest_live"))

    # Use historical data only if live data is unavailable
    elif HISTORICAL_PARQUET.exists():
        sources.append((HISTORICAL_PARQUET, "historical"))

    elif LEGACY_RAW_CSV.exists():
        sources.append((LEGACY_RAW_CSV, "historical"))

    if not sources:
        raise FileNotFoundError(
            "No input dataset found."
        )

    cleaned_frames = []
    reports = []

    for path, source_name in sources:
        print(f"Reading {source_name} data: {path.relative_to(PROJECT_DIR)}")
        raw = read_source(path, source_name)
        cleaned, report = clean_source(raw, source_name)
        cleaned_frames.append(cleaned)
        reports.append(report)

    return pd.concat(cleaned_frames, ignore_index=True), reports


# ---------------------------------------------------------------------
# 7. Deduplicate while preserving variety and grade
# ---------------------------------------------------------------------

DETAIL_KEYS = [
    "state",
    "district",
    "market",
    "commodity",
    "variety",
    "grade",
    "arrival_date",
]
PRICE_COLUMNS = ["min_price", "max_price", "modal_price"]


def build_variety_dataset(combined):
    """
    Produce one row per market/crop/variety/grade/day.

    Repeated rows within a source are averaged at this exact grain.
    If the same key exists in both sources, latest_live takes precedence.
    """
    per_source = (
        combined.groupby(
            DETAIL_KEYS + ["_source", "_source_priority"],
            as_index=False,
            dropna=False,
        )[PRICE_COLUMNS]
        .mean()
    )

    per_source = per_source.sort_values(
        ["_source_priority"], kind="stable"
    )

    # Live observations win only when the full market/variety/grade/date key
    # matches. Similar-looking market names are not merged.
    variety_prices = per_source.drop_duplicates(
        subset=DETAIL_KEYS, keep="last"
    ).copy()

    variety_prices = variety_prices.sort_values(
        ["arrival_date", "district", "market", "commodity", "variety", "grade"]
    )

    variety_prices[PRICE_COLUMNS] = variety_prices[PRICE_COLUMNS].round(2)
    variety_prices["arrival_date"] = (
        variety_prices["arrival_date"].dt.strftime("%Y-%m-%d")
    )

    return variety_prices[
        DETAIL_KEYS + PRICE_COLUMNS
    ].reset_index(drop=True)


# ---------------------------------------------------------------------
# 8. Build overall commodity averages for the existing app
# ---------------------------------------------------------------------

APP_KEYS = [
    "state",
    "district",
    "market",
    "commodity",
    "arrival_date",
]


def build_app_prices(variety_prices):
    """
    Create one row per market/crop/day by averaging the preserved
    variety/grade-level records. This keeps the current app's expected
    one-row-per-market behaviour intact.
    """
    working = variety_prices.copy()
    working["arrival_date"] = pd.to_datetime(
        working["arrival_date"], errors="coerce"
    )

    app_prices = (
        working.groupby(APP_KEYS, as_index=False, dropna=False)
        .agg(
            min_price=("min_price", "mean"),
            max_price=("max_price", "mean"),
            modal_price=("modal_price", "mean"),
        )
    )

    app_prices[PRICE_COLUMNS] = app_prices[PRICE_COLUMNS].round(2)
    app_prices["arrival_date"] = (
        app_prices["arrival_date"].dt.strftime("%Y-%m-%d")
    )

    return app_prices[
        APP_KEYS + PRICE_COLUMNS
    ].sort_values(
        ["arrival_date", "district", "market", "commodity"]
    ).reset_index(drop=True)


# ---------------------------------------------------------------------
# 9. Build mandi coordinates
# ---------------------------------------------------------------------

def add_history(app_prices):
    """Add the fixed Agmarknet history to the overall app prices.

    Live data wins whenever the same market/crop/date is in both. History is
    only used for the overall price view (it has no variety detail).
    """
    if not HISTORY_CSV.exists():
        return app_prices

    raw = read_source(HISTORY_CSV, "history")
    cleaned, report = clean_source(raw, "history")
    print(f"History rows used: {report['clean_rows']} "
          f"(from {HISTORY_CSV.relative_to(PROJECT_DIR)})")

    history = (
        cleaned.groupby(APP_KEYS, as_index=False, dropna=False)[PRICE_COLUMNS]
        .mean()
    )
    history["arrival_date"] = history["arrival_date"].dt.strftime("%Y-%m-%d")
    history[PRICE_COLUMNS] = history[PRICE_COLUMNS].round(2)

    combined = pd.concat([history, app_prices], ignore_index=True)
    combined = combined.drop_duplicates(subset=APP_KEYS, keep="last")
    return combined.sort_values(
        ["arrival_date", "district", "market", "commodity"]
    ).reset_index(drop=True)


def build_mandis(app_prices):
    mandis = app_prices[["market", "district"]].drop_duplicates().copy()
    mandis["lat"] = mandis["district"].map(
        lambda district: DISTRICT_COORDINATES[district][0]
    )
    mandis["lon"] = mandis["district"].map(
        lambda district: DISTRICT_COORDINATES[district][1]
    )
    return mandis.sort_values(
        ["district", "market"]
    ).reset_index(drop=True)


# ---------------------------------------------------------------------
# 10. Safe output writing
# ---------------------------------------------------------------------

def write_csv_safely(dataframe, destination):
    """Write to a temporary file first, then replace the destination."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.stem + ".tmp" + destination.suffix)

    dataframe.to_csv(temporary, index=False)
    temporary.replace(destination)


# ---------------------------------------------------------------------
# 11. Main
# ---------------------------------------------------------------------

def main():
    combined, reports = load_inputs()

    print("\n========== CLEANING REPORT ==========")
    for report in reports:
        print(f"\nSource: {report['source']}")
        for key, value in report.items():
            if key == "source":
                continue
            if key in {"unsupported_crop_values", "unknown_district_values"}:
                heading = key.replace("_", " ").title()
                print(f"{heading}:")
                if value:
                    for name, count in value.items():
                        print(f"  {name}: {count}")
                else:
                    print("  None")
            else:
                print(f"{key.replace('_', ' ').title()}: {value}")

    if combined.empty:
        raise SystemExit(
            "\nNo usable Karnataka records remain after cleaning. "
            "Existing output files have not been changed."
        )

    variety_prices = build_variety_dataset(combined)
    app_prices = add_history(build_app_prices(variety_prices))
    mandis = build_mandis(app_prices)

    if app_prices.empty:
        raise SystemExit(
            "\nNo app-supported crop records remain. "
            "Existing output files have not been changed."
        )

    print("\n========== FINAL DATASET SUMMARY ==========")
    print(f"Variety/grade-level rows: {len(variety_prices)}")
    print(f"Overall app rows: {len(app_prices)}")
    print(f"Markets: {len(mandis)}")
    print(f"Crops: {app_prices['commodity'].nunique()}")
    print(
        "Date range:",
        app_prices["arrival_date"].min(),
        "to",
        app_prices["arrival_date"].max(),
    )
    print("Crops found:", sorted(app_prices["commodity"].unique()))

    if DRY_RUN:
        print("\nDRY RUN: no output files were changed.")
        print("Would write:")
        print(f" - {OUTPUT_PRICES}")
        print(f" - {OUTPUT_VARIETY_PRICES}")
        print(f" - {OUTPUT_MANDIS}")
        return

    write_csv_safely(app_prices, OUTPUT_PRICES)
    write_csv_safely(variety_prices, OUTPUT_VARIETY_PRICES)
    write_csv_safely(mandis, OUTPUT_MANDIS)

    print("\nDatasets saved successfully:")
    print(f" - {OUTPUT_PRICES}")
    print(f" - {OUTPUT_VARIETY_PRICES}")
    print(f" - {OUTPUT_MANDIS}")

    if app_prices["arrival_date"].nunique() < 14:
        print(
            "\nNOTE: Fewer than 14 distinct reporting days are available. "
            "The sell-now-or-wait forecast may be limited."
        )


if __name__ == "__main__":
    main()