import os
from urllib.parse import quote
import pandas as pd
import streamlit as st
from logic import rank_mandis, sell_signal, wait_outlook
from translations import LANGS, TEXT, CROPS, DISTRICTS, SPEECH_LANG
from voice import parse_voice
 
try:
    from streamlit_mic_recorder import speech_to_text
    HAS_MIC = True
except Exception:
    HAS_MIC = False
 
st.set_page_config(page_title="Mandi Advisor", page_icon="🌾", layout="wide")
st.markdown("""
<style>
.block-container {max-width: 1100px; padding-top: 1.5rem;}
.hero {background: linear-gradient(135deg, #1b5e20, #43a047); padding: 32px 36px; border-radius: 18px; margin-bottom: 22px;}
.hero h1 {color: #fff; margin: 0 0 8px 0; font-size: 2.2rem;}
.hero p {color: #e8f5e9; margin: 0; font-size: 1.1rem;}
.best {background: #e8f5e9; border: 2px solid #43a047; border-radius: 16px; padding: 24px 28px; margin: 12px 0 18px 0; color: #1b3d1f;}
.best .label {font-size: .9rem; font-weight: 600; color: #2e7d32;}
.best .name {font-size: 2rem; font-weight: 700; margin: 4px 0;}
.best .money {font-size: 1.5rem; font-weight: 600;}
.card {background: #fff; border: 1px solid #dfe6df; border-radius: 14px; padding: 18px 20px; color: #1f2d1f;}
.card .title {font-size: 1.15rem; font-weight: 700; margin: 4px 0 8px 0;}
.card .net {font-size: 1.2rem; font-weight: 700; color: #2e7d32; margin-top: 8px;}
.badge {display: inline-block; padding: 8px 18px; border-radius: 999px; font-weight: 700; font-size: 1.1rem; color: #fff;}
.rise {background: #2e7d32;} .fall {background: #c62828;} .flat {background: #f9a825; color: #222;}
.footer {text-align: center; color: #888; font-size: .85rem; margin-top: 40px;}
</style>""", unsafe_allow_html=True)
 
EMOJI = {"Tomato": "🍅", "Onion": "🧅", "Potato": "🥔", "Cabbage": "🥬", "Cauliflower": "🥦",
         "Carrot": "🥕", "Brinjal": "🍆", "Beans": "🫘", "Green Chilli": "🌶️", "Capsicum": "🫑",
         "Ladies Finger": "🌿", "Cucumber": "🥒", "Beetroot": "🟣", "Bitter Gourd": "🥒",
         "Wheat": "🌾", "Rice": "🍚"}
 
# ---------- Step 0: language screen ----------
if "lang" not in st.session_state:
    st.markdown('<div class="hero"><h1>🌾 Mandi Advisor · मंडी सलाहकार · ಮಂಡಿ ಸಲಹೆಗಾರ</h1></div>',
                unsafe_allow_html=True)
    st.markdown("### Choose your language · भाषा चुनें · ಭಾಷೆ ಆಯ್ಕೆಮಾಡಿ")
    for col, (label, code) in zip(st.columns(3), LANGS.items()):
        if col.button(label, width="stretch", type="primary", key=f"lang_{code}"):
            st.session_state.lang = code
            st.rerun()
    st.stop()
 
 
def _set_lang():
    st.session_state.lang = LANGS[st.session_state.lang_pick]
 
 
st.sidebar.selectbox("🌐 Language", list(LANGS), key="lang_pick", on_change=_set_lang,
                     index=list(LANGS.values()).index(st.session_state.lang))
lang = st.session_state.lang
 
 
def tr(key, **kw):
    s = TEXT[lang].get(key) or TEXT["en"][key]
    return s.format(**kw) if kw else s
 
 
def cname(c): return CROPS.get(c, {}).get(lang, c)
def dname(d): return DISTRICTS.get(d, {}).get(lang, d)
def place(m):
    base = m.split(" (")[0]
    return m.replace(base, dname(base))
def rupees(x): return f"₹{int(x):,}"
 
 
@st.cache_data
def load(prices_stamp, variety_stamp, mandis_stamp):
    """Load the overall prices, variety prices, and mandi coordinates."""
    prices = pd.read_csv("data/prices.csv", parse_dates=["arrival_date"])
    mandis = pd.read_csv("data/mandis.csv")

    variety_path = "data/prices_by_variety.csv"
    if os.path.exists(variety_path):
        variety_prices = pd.read_csv(variety_path, parse_dates=["arrival_date"])
    else:
        # Keep the original app usable if the optional variety file is absent.
        variety_prices = pd.DataFrame(columns=[
            "state", "district", "market", "commodity", "variety",
            "grade", "arrival_date", "min_price", "max_price", "modal_price",
        ])

    for frame in (prices, mandis, variety_prices):
        if "market" in frame.columns:
            frame["market"] = frame["market"].astype(str).str.strip()

    return prices, variety_prices, mandis


prices_stamp = os.path.getmtime("data/prices.csv")
variety_stamp = (
    os.path.getmtime("data/prices_by_variety.csv")
    if os.path.exists("data/prices_by_variety.csv")
    else None
)
mandis_stamp = os.path.getmtime("data/mandis.csv")

prices, variety_prices, mandis = load(prices_stamp, variety_stamp, mandis_stamp)
crops = sorted(prices["commodity"].dropna().unique())
districts = sorted(mandis["district"].dropna().unique())

 
st.markdown(f'<div class="hero"><h1>🌾 {tr("title")}</h1><p>{tr("tagline")}</p></div>',
            unsafe_allow_html=True)
 
# ---------- Voice input ----------
st.markdown(f"### {tr('voice')}")
st.caption(tr("voice_hint"))
spoken = None
if HAS_MIC:
    spoken = speech_to_text(language=SPEECH_LANG[lang], start_prompt=tr("start"),
                            stop_prompt=tr("stop"), just_once=True,
                            use_container_width=True, key=f"stt_{lang}")
else:
    st.warning("Voice needs:  python -m pip install streamlit-mic-recorder   (and use Google Chrome)")
if spoken:
    f = parse_voice(spoken, crops, districts)
    st.session_state.heard = (spoken, len(f) == 3)
    if "district" in f: st.session_state.w_district = f["district"]
    if "crop" in f: st.session_state.w_crop = f["crop"]
    if "qty" in f: st.session_state.w_qty = f["qty"]
    if len(f) == 3:
        st.session_state.query = (f["district"], f["crop"], f["qty"], 0, None)
if "heard" in st.session_state:
    said, ok = st.session_state.heard
    st.info(f"🗣️ {tr('heard')}: “{said}”")
    if not ok:
        st.warning(tr("not_clear"))
 
# ---------- Farmer inputs ----------
# These controls are outside a form so the variety list updates immediately
# when the farmer changes the selected crop.
st.session_state.setdefault("query", None)

c1, c2, c3, c4 = st.columns(4)
district = c1.selectbox(
    tr("location"), districts, key="w_district", format_func=dname
)
crop = c2.selectbox(
    tr("crop"),
    crops,
    key="w_crop",
    format_func=lambda c: f"{EMOJI.get(c, '🌾')} {cname(c)}",
)
qty = c3.number_input(
    tr("qty"), min_value=1, max_value=2000, value=20, key="w_qty"
)
target = c4.number_input(
    tr("target"), min_value=0, max_value=20000, value=0, step=50
)

crop_varieties = (
    variety_prices[variety_prices["commodity"] == crop]
    if not variety_prices.empty else variety_prices
)

variety_options = [None]
if not crop_varieties.empty:
    pairs = (
        crop_varieties[["variety", "grade"]]
        .dropna(subset=["variety"])
        .drop_duplicates()
        .sort_values(["variety", "grade"], na_position="last")
    )
    variety_options.extend(
        (str(row.variety), "" if pd.isna(row.grade) else str(row.grade))
        for row in pairs.itertuples(index=False)
    )


def variety_label(option):
    if option is None:
        return "Overall average"
    variety_name, grade_name = option
    return f"{variety_name} — {grade_name or 'Grade not specified'}"


variety_choice = st.selectbox(
    "Variety / grade",
    variety_options,
    format_func=variety_label,
    key=f"w_variety_{crop}",
    help="Choose Overall average or a specific variety and grade.",
)

submitted = st.button(tr("find"), type="primary", width="stretch")
if submitted:
    st.session_state.query = (district, crop, qty, target, variety_choice)

# ---------- Results ----------
if st.session_state.query is None:
    st.info(tr("start_msg"))
else:
    saved_query = st.session_state.query
    # Support a query created by an older app session that had no variety field.
    if len(saved_query) == 4:
        district, crop, qty, target = saved_query
        variety_choice = None
    else:
        district, crop, qty, target, variety_choice = saved_query

    farmer_rows = mandis[mandis["district"] == district]
    if farmer_rows.empty:
        st.error(f"No mandi coordinates were found for {district}. Check data/mandis.csv.")
        st.stop()
    farmer = farmer_rows.iloc[0]

    if variety_choice is None:
        cp = prices[prices["commodity"] == crop].copy()
        selected_price_label = "Overall average"
    else:
        selected_variety, selected_grade = variety_choice
        cp = variety_prices[
            (variety_prices["commodity"] == crop)
            & (variety_prices["variety"].astype(str) == selected_variety)
            & (variety_prices["grade"].fillna("").astype(str) == selected_grade)
        ].copy()
        selected_price_label = (
            f"{selected_variety} — {selected_grade or 'Grade not specified'}"
        )

    if cp.empty:
        st.warning(
            f"No price records are available for {crop} ({selected_price_label}). "
            "Choose Overall average or another variety."
        )
        st.stop()

    # Rank mandis only on fresh prices: the 3 newest reporting days (the live
    # window). Older history rows are used only for the trend tab.
    fresh_dates = sorted(prices["arrival_date"].dropna().unique())[-3:]
    fresh = cp[cp["arrival_date"].isin(fresh_dates)]
    if fresh.empty:
        st.warning(
            f"No mandi has reported a recent price for {crop} "
            f"({selected_price_label}). Try another crop or variety."
        )
        st.stop()
    latest = (
        fresh.sort_values("arrival_date")
        .groupby(["market", "district"])
        .tail(1)[["market", "district", "modal_price"]]
    )
    ranked = pd.DataFrame(
        rank_mandis(latest, mandis, farmer["lat"], farmer["lon"], crop, qty)
    )
    if len(ranked) < 2:
        st.error("Data problem: fewer than 2 markets in prices.csv match mandis.csv. "
                 "Run  python clean_data.py  (or  python make_sample_data.py  for sample data), "
                 "then restart the app.")
        st.stop()
    ranked["disp"] = (
    ranked["market"] + " (" + ranked["district"] + ")"
    )
    last30 = (
    cp.sort_values("arrival_date")
    .groupby(["market", "district"])
    .tail(30)
    )
    g = last30.groupby(["market", "district"])["modal_price"]
    swing = [
    (g.get_group((row["market"], row["district"])).std()
     / g.get_group((row["market"], row["district"])).mean() * 100)
    if (row["market"], row["district"]) in g.groups
    and g.get_group((row["market"], row["district"])).mean() != 0
    else 0
    for _, row in ranked.iterrows()
    ]
    ranked["stability"] = ["steady" if s < 4 else "moderate" if s < 8 else "volatile" for s in swing]
    best = ranked.iloc[0]
    top = ranked.sort_values("price", ascending=False).iloc[0]
 
    st.markdown(f"## {EMOJI.get(crop, '🌾')} " +
                tr("results", qty=qty, crop=cname(crop), district=dname(district)))
    st.caption(f"Price view: {selected_price_label}")
    st.markdown(f"""<div class="best"><div class="label">{tr('best')}</div>
        <div class="name">{best['disp']}</div>
        <div class="money">{tr('takehome', amt=rupees(best['net_profit']))}</div></div>""",
                unsafe_allow_html=True)
    if top["market"] != best["market"]:
        top_net = ranked[(ranked["market"] == top["market"]) & (ranked["district"] == top["district"])]["net_profit"].iloc[0]
        st.warning(tr("warn", m=top["disp"], d=rupees(best["net_profit"] - top_net)))
    if target > 0:
        hit = ranked[ranked["price"] >= target]
        if len(hit): st.success(tr("t_hit", m=", ".join(hit["disp"])))
        else: st.info(tr("t_miss"))
 
    m1, m2, m3 = st.columns(3)
    m1.metric(tr("price_today"), rupees(best["price"]))
    m2.metric(tr("distance"), f"{int(best['distance_km'])}")
    m3.metric(tr("costs"), rupees(best["transport"] + best["commission"] + best["spoilage"]))
 
    tabs = st.tabs([tr("tab1"), tr("tab2"), tr("tab3"), tr("tab4")])
 
    with tabs[0]:
        for col, medal, (_, r) in zip(st.columns(3), ["🥇", "🥈", "🥉"], ranked.head(3).iterrows()):
            col.markdown(f"""<div class="card"><div style="font-size:1.6rem">{medal}</div>
                <div class="title">{r['disp']}</div>
                <div>{rupees(r['price'])} · {int(r['distance_km'])} km</div>
                <div class="net">{rupees(r['net_profit'])}</div></div>""", unsafe_allow_html=True)
        st.markdown("&nbsp;")
        show = pd.DataFrame({tr("mandi"): ranked["disp"], tr("price"): ranked["price"],
                             tr("distance"): ranked["distance_km"], tr("net"): ranked["net_profit"],
                             tr("swings"): ranked["stability"].map(tr)})
        st.dataframe(show, width="stretch", hide_index=True)
 
    with tabs[1]:
        st.markdown(f"**{tr('net')}**")
        st.bar_chart(ranked.set_index("disp")["net_profit"])
        st.markdown(f"**{tr('costs')} (₹)**")
        costs = ranked.set_index("disp")[["transport", "commission", "spoilage"]]
        costs.columns = [tr("c_tr"), tr("c_co"), tr("c_sp")]
        st.bar_chart(costs)
 
    with tabs[2]:
        district_history = cp[cp["district"] == district].copy()

        trend = (
            district_history
            .groupby("arrival_date", as_index=False)["modal_price"]
            .mean()
            .sort_values("arrival_date")
        )

        label, explanation = sell_signal(trend)

        if label == "Unknown":
            st.info(
                "Not enough reliable price history for this crop "
                "in the selected district."
            )
        else:
            key = {
                "Rising": "rising",
                "Falling": "falling",
                "Stable": "stable"
            }[label]

            css = {
                "Rising": "rise",
                "Falling": "fall",
                "Stable": "flat"
            }[label]

            st.markdown(
                f'<span class="badge {css}">'
                f'{tr("trend")}: {tr(key)}</span>',
                unsafe_allow_html=True
            )

            st.write(explanation)

            out = wait_outlook(trend, crop, 3)

            if out:
                st.markdown(f"#### {tr('wait_title')}")

                w1, w2, w3 = st.columns(3)
                w1.metric(tr("chg"), f"{out['price_change_pct']:+.1f}%")
                w2.metric(tr("loss"), f"-{out['storage_loss_pct']:.1f}%")
                w3.metric(tr("netw"), f"{out['net_pct']:+.1f}%")

                v = (
                    "v_wait" if out["net_pct"] > 2
                    else "v_sell" if out["net_pct"] < -2
                    else "v_either"
                )

                st.markdown(f"**{tr(v)}**")

        if not trend.empty:
            trend_chart = (
                trend.set_index("arrival_date")["modal_price"]
                .asfreq("D")
            )

            st.markdown("#### Price history")
            st.line_chart(trend_chart.tail(90))

            latest_date = trend["arrival_date"].max()
            recent_dates = trend[
                trend["arrival_date"] >= latest_date - pd.Timedelta(days=6)
            ]["arrival_date"].nunique()

            st.caption(
                f"Latest reported price: {latest_date:%d %b %Y} "
                f"| Reporting days in the last 7 days: {recent_dates}"
            )
        else:
            st.info("No price history available for this selection.")
 
    with tabs[3]:
        lines = [
            tr("title"),
            tr("results", qty=qty, crop=cname(crop), district=dname(district)),
            f"Price view: {selected_price_label}",
            f"{tr('best')}: {best['disp']} ({tr('takehome', amt=rupees(best['net_profit']))})",
        ]
        for i, r in enumerate(ranked.head(3).itertuples(), 1):
            lines.append(f"{i}. {r.disp}: {rupees(r.price)}, {int(r.distance_km)} km, {rupees(r.net_profit)}")
        text = "\n".join(lines)
        st.write(tr("share_hint"))
        st.code(text, language=None)
        st.link_button(tr("wa"), "https://wa.me/?text=" + quote(text))
        st.download_button(tr("dl"), ranked.to_csv(index=False), "mandi_report.csv", "text/csv")
 
st.markdown(f'<div class="footer">{tr("footer")}</div>', unsafe_allow_html=True)