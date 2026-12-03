from math import radians, sin, cos, asin, sqrt
 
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
 
 
def sell_signal(history):
    """history: DataFrame with arrival_date and modal_price (one row per day).
    Returns (label, explanation)."""
    h = history.sort_values("arrival_date")
    if len(h) < 14:
        return "Unknown", "Not enough history to give a signal."
    last7 = h.tail(7)["modal_price"].mean()
    last30 = h.tail(30)["modal_price"].mean()
    change = (last7 - last30) / last30 * 100
    if change > 3:
        return "Rising", (f"Prices are up {change:.1f}% versus the 30-day average. "
                          "Momentum is positive: consider waiting a few days if the crop can be stored.")
    if change < -3:
        return "Falling", (f"Prices are down {abs(change):.1f}% versus the 30-day average. "
                           "Consider selling soon.")
    return "Stable", f"Prices are steady ({change:+.1f}% vs 30-day average). Sell when convenient."
 
 
def wait_outlook(history, crop, days=7):
    """Rough estimate of what waiting `days` days would do to take-home value.
    Uses recent price movement minus storage loss. An estimate, not a guarantee."""
    h = history.sort_values("arrival_date")
    if len(h) < 21:
        return None
    last7 = h.tail(7)["modal_price"].mean()
    prev7 = h.iloc[-14:-7]["modal_price"].mean()
    slope_per_day = (last7 - prev7) / 7
    price_change_pct = slope_per_day * days / last7 * 100
    storage_loss_pct = SPOILAGE_PER_DAY.get(crop, 0.002) * days * 100
    net_pct = price_change_pct - storage_loss_pct
    if net_pct > 2:
        verdict = f"Waiting {days} days looks worthwhile."
    elif net_pct < -2:
        verdict = "Sell now. Waiting is likely to lose money."
    else:
        verdict = "No big difference. Sell when convenient."
    return {"price_change_pct": price_change_pct,
            "storage_loss_pct": storage_loss_pct,
            "net_pct": net_pct, "verdict": verdict}