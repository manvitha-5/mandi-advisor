from math import radians, sin, cos, asin, sqrt
import pandas as pd
 
# Fraction of value lost per day in transit (approximate, editable assumptions)
SPOILAGE_PER_DAY = {
    "Tomato": 0.015, "Onion": 0.003, "Potato": 0.004, "Cabbage": 0.004,
    "Cauliflower": 0.010, "Carrot": 0.003, "Brinjal": 0.008, "Beans": 0.012,
    "Green Chilli": 0.010, "Capsicum": 0.010, "Ladies Finger": 0.015,
    "Cucumber": 0.010, "Beetroot": 0.003, "Bitter Gourd": 0.010,
    "Wheat": 0.0005, "Rice": 0.0005,
}
 
 
def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    a = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * asin(sqrt(a))
 
 
def net_profit(price_per_q, qty_q, dist_km, crop,
               rate_per_q_km=0.5, commission_pct=0.03, speed_kmph=40,
               road_factor=1.25):
    """Take-home money after transport, commission and spoilage.
    road_factor converts straight-line distance to approximate road distance."""
    road_km = dist_km * road_factor
    revenue = price_per_q * qty_q
    transport = road_km * rate_per_q_km * qty_q
    commission = revenue * commission_pct
    days = road_km / speed_kmph / 24
    spoilage = revenue * SPOILAGE_PER_DAY.get(crop, 0.002) * days
    net = revenue - transport - commission - spoilage
    return net, {"revenue": revenue, "transport": transport,
                 "commission": commission, "spoilage": spoilage}
 
 
def rank_mandis(latest_prices, mandis, farmer_lat, farmer_lon, crop, qty_q, **kw):
    """latest_prices: one row per market with modal_price. Returns list sorted by net profit."""
    rows = []
    merged = latest_prices.merge(
    mandis[["market", "district", "lat", "lon"]],
    on=["market", "district"],
    validate="many_to_one")
    for _, m in merged.iterrows():
        d = haversine_km(farmer_lat, farmer_lon, m["lat"], m["lon"])
        profit, parts = net_profit(m["modal_price"], qty_q, d, crop, **kw)
        rows.append({
            "market": m["market"],
            "district": m["district"], 
            "price": int(m["modal_price"]),
            "distance_km": round(d * kw.get("road_factor", 1.25)),
            "net_profit": round(profit),
            "revenue": round(parts["revenue"]),
            "transport": round(parts["transport"]),
            "commission": round(parts["commission"]),
            "spoilage": round(parts["spoilage"]),
        })
    return sorted(rows, key=lambda r: r["net_profit"], reverse=True)
 
 

def prepare_price_history(history):
    """Clean price history and calculate one average per reporting date."""
    h = history.copy()

    h["arrival_date"] = pd.to_datetime(
        h["arrival_date"], errors="coerce"
    )
    h["modal_price"] = pd.to_numeric(
        h["modal_price"], errors="coerce"
    )

    h = h.dropna(subset=["arrival_date", "modal_price"])
    h = h[h["modal_price"] > 0]

    # Multiple mandi records on the same date become one daily average.
    h = (
        h.groupby("arrival_date", as_index=False)["modal_price"]
        .mean()
        .sort_values("arrival_date")
    )

    return h


def sell_signal(history):
    """Compare recent prices with the previous 30-day period."""
    h = prepare_price_history(history)

    if h["arrival_date"].nunique() < 14:
        return "Unknown", "Not enough distinct reporting days."

    latest_date = h["arrival_date"].max()
    recent_start = latest_date - pd.Timedelta(days=6)
    comparison_start = latest_date - pd.Timedelta(days=29)

    recent = h[h["arrival_date"] >= recent_start]["modal_price"]
    previous_30 = h[
        h["arrival_date"] >= comparison_start
    ]["modal_price"]

    if len(recent) < 4 or len(previous_30) < 10:
        return "Unknown", "Not enough recent price observations."

    baseline = previous_30.mean()

    if baseline <= 0:
        return "Unknown", "Price history is invalid."

    change = (recent.mean() - baseline) / baseline * 100

    if change > 3:
        return "Rising", f"Recent prices are up {change:.1f}% against the 30-day average."

    if change < -3:
        return "Falling", f"Recent prices are down {abs(change):.1f}% against the 30-day average."

    return "Stable", f"Prices are relatively stable ({change:+.1f}%)."


def wait_outlook(history, crop, days=3):
    """Estimate the effect of waiting, after estimated storage loss."""
    h = prepare_price_history(history)

    if h["arrival_date"].nunique() < 14:
        return None

    latest_date = h["arrival_date"].max()

    recent = h[
        h["arrival_date"] >= latest_date - pd.Timedelta(days=6)
    ]["modal_price"]

    previous = h[
        (h["arrival_date"] >= latest_date - pd.Timedelta(days=13))
        & (h["arrival_date"] <= latest_date - pd.Timedelta(days=7))
    ]["modal_price"]

    if len(recent) < 4 or len(previous) < 4:
        return None

    current_price = recent.mean()

    if current_price <= 0:
        return None

    # Approximate recent daily price movement.
    daily_change = (recent.mean() - previous.mean()) / 7

    price_change_pct = daily_change * days / current_price * 100
    storage_loss_pct = SPOILAGE_PER_DAY.get(crop, 0.002) * days * 100
    net_pct = price_change_pct - storage_loss_pct

    if net_pct > 2:
        verdict = f"Waiting {days} days may be worthwhile."
    elif net_pct < -2:
        verdict = "Selling now may be the better option."
    else:
        verdict = "There is no strong price advantage to waiting."

    return {
        "price_change_pct": price_change_pct,
        "storage_loss_pct": storage_loss_pct,
        "net_pct": net_pct,
        "verdict": verdict,
    }
