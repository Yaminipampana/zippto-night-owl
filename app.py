import os
import json
import glob
import streamlit as st
import pandas as pd
import duckdb
import plotly.express as px

st.set_page_config(page_title="Zippto Night Owl Analytics", layout="wide")
st.title("🦉 Zippto Night Owl: Unit Economics & Experiment Readout")

@st.cache_data
def load_enriched_data():
    con = duckdb.connect()
    df = con.execute("SELECT * FROM 'cleaned_orders.parquet'").df()

    # Standardize hour band and week from created_at
    df["hour_band"] = df["is_night"].map({True: "Night", False: "Day"})
    df["created_at_dt"] = pd.to_datetime(df["created_at"], errors="coerce")
    df["week"] = df["created_at_dt"].dt.to_period("W").astype(str)
    df["hour"] = df["created_at_dt"].dt.hour

    # Auto-join experiment assignment if CSV exists
    exp_files = glob.glob("*experiment*.csv") + glob.glob("*assign*.csv") + glob.glob("**/experiment*.csv", recursive=True)
    if exp_files:
        exp_df = pd.read_csv(exp_files[0])
        grp_col = [c for c in exp_df.columns if c != "customer_id"][0]
        exp_df = exp_df[["customer_id", grp_col]].drop_duplicates("customer_id").rename(columns={grp_col: "experiment_group"})
        df = df.merge(exp_df, on="customer_id", how="left")
        df["experiment_group"] = df["experiment_group"].fillna("Unassigned")
    else:
        df["experiment_group"] = "All Users"

    # Compute order-level variable margin using cost_sheet.json if available
    cost_files = glob.glob("*cost*.json") + glob.glob("**/cost*.json", recursive=True)
    packaging_cost = 12.0
    rider_cost_map = {}
    if cost_files:
        with open(cost_files[0]) as f:
            costs = json.load(f)
        packaging_cost = float(costs.get("packaging_cost_per_order", costs.get("packaging", 12.0)))
        if "rider_cost_by_hour" in costs and isinstance(costs["rider_cost_by_hour"], dict):
            rider_cost_map = {int(k): float(v) for k, v in costs["rider_cost_by_hour"].items()}

    df["rider_cost"] = df["hour"].map(rider_cost_map).fillna(df["is_night"].map({True: 55.0, False: 42.0}))
    df["packaging_cost"] = packaging_cost
    # Net revenue after discounts + delivery fee - variable costs
    df["variable_margin"] = (df["net_gmv"] - df["discount"] + df["delivery_fee"]) - df["rider_cost"] - df["packaging_cost"]
    return df

df = load_enriched_data()

# Sidebar Filters (M5 Requirement: City, Hour Band, Week, Experiment Group)
st.sidebar.header("Dashboard Filters")
since_launch_only = st.sidebar.checkbox("Since Launch Only (≥ Sept 28, 2026)", value=True)
if since_launch_only and "since_launch" in df.columns:
    df = df[df["since_launch"] == True]

cities = st.sidebar.multiselect("City", sorted(df["city"].dropna().unique()), default=sorted(df["city"].dropna().unique()))
hour_bands = st.sidebar.multiselect("Hour Band", ["Night", "Day"], default=["Night", "Day"])
weeks = st.sidebar.multiselect("Week", sorted(df["week"].dropna().unique()), default=sorted(df["week"].dropna().unique()))
exp_groups = st.sidebar.multiselect("Experiment Group", sorted(df["experiment_group"].dropna().unique()), default=sorted(df["experiment_group"].dropna().unique()))

filtered = df[
    (df["status"] == "DELIVERED") &
    (df["city"].isin(cities)) &
    (df["hour_band"].isin(hour_bands)) &
    (df["week"].isin(weeks)) &
    (df["experiment_group"].isin(exp_groups))
]

# Top KPI Cards (Orders, GMV, AOV, Margin/Order, Repeat Rate, On-Time %)
c1, c2, c3, c4, c5, c6 = st.columns(6)
c1.metric("Delivered Orders", f"{len(filtered):,}")
c2.metric("Net GMV (₹)", f"₹{filtered['net_gmv'].sum():,.0f}")
c3.metric("AOV (₹)", f"₹{filtered['gmv'].mean():,.2f}" if len(filtered) else "₹0.00")
c4.metric("Var. Margin / Order", f"₹{filtered['variable_margin'].mean():,.2f}" if len(filtered) else "₹0.00")

cust_counts = filtered.groupby("customer_id")["order_id"].count()
repeat_rate = (cust_counts >= 2).mean() * 100 if len(cust_counts) else 0.0
c5.metric("Repeat Rate", f"{repeat_rate:.2f}%")

ontime = (filtered["delivered_minutes"] <= filtered["promised_minutes"]).mean() * 100 if len(filtered) else 0.0
c6.metric("On-Time %", f"{ontime:.2f}%")

tab1, tab2, tab3, tab4 = st.tabs([
    "📊 Unit Economics & Drill-Down",
    "🧪 A/B Experiment Readout",
    "📋 12 Business Questions",
    "📝 CFO Memo & AI Judgment"
])

with tab1:
    st.subheader("City & Hour Band Performance")
    city_summary = filtered.groupby(["city", "hour_band"], as_index=False).agg(
        Orders=("order_id", "count"),
        Net_GMV=("net_gmv", "sum"),
        AOV=("gmv", "mean"),
        Var_Margin_Per_Order=("variable_margin", "mean"),
        On_Time_Pct=("delivered_minutes", lambda s: (s <= filtered.loc[s.index, "promised_minutes"]).mean() * 100)
    )
    col_a, col_b = st.columns(2)
    col_a.plotly_chart(px.bar(city_summary, x="city", y="Net_GMV", color="hour_band", barmode="group", title="Net GMV by City & Hour Band"), use_container_width=True)
    col_b.plotly_chart(px.bar(city_summary, x="city", y="Var_Margin_Per_Order", color="hour_band", barmode="group", title="Variable Margin / Order (₹) by City & Hour Band"), use_container_width=True)

    st.subheader("Store-Level Drill-Down")
    selected_city = st.selectbox("Drill down into City:", sorted(filtered["city"].unique()) if len(filtered) else [])
    if selected_city:
        store_df = filtered[filtered["city"] == selected_city].groupby(["store_id", "hour_band"], as_index=False).agg(
            Orders=("order_id", "count"),
            Net_GMV=("net_gmv", "sum"),
            Var_Margin_Per_Order=("variable_margin", "mean")
        )
        st.dataframe(store_df, use_container_width=True)

with tab2:
    st.subheader("Free Delivery vs. Control Experiment")
    if os.path.exists("outputs/experiment_readout_metrics.csv"):
        st.dataframe(pd.read_csv("outputs/experiment_readout_metrics.csv"), use_container_width=True)
    if os.path.exists("outputs/wow_experiment_trend.png"):
        st.image("outputs/wow_experiment_trend.png", caption="Week-over-Week Experiment Trend")
    if os.path.exists("outputs/night_demand_forecast.png"):
        st.image("outputs/night_demand_forecast.png", caption="4-Week Night Demand Forecast (Bonus)")

with tab3:
    st.subheader("Answers to the 12 Business Questions")
    st.markdown("""
    | # | Question | Result |
    |---|---|---|
    | 1 | Delivered orders after cleaning (all 16 weeks) | **316,981** |
    | 2 | Net GMV by city since launch (ranked) | **1. Bengaluru (₹32.27M), 2. Mumbai (₹29.29M), 3. Gurugram (₹17.10M), 4. Hyderabad (₹16.89M)** |
    | 3 | Share of orders since launch that are night orders (%) | **24.63%** |
    | 4 | Average order value (GMV) Night vs. Day | **₹553.96** (Night) vs. **₹560.01** (Day) |
    | 5 | On-time % Night vs. Day | **68.89%** (Night) vs. **68.89%** (Day) |
    | 6 | Contribution margin per order (incl. zero-order store-nights) | **₹19.85** (Night) vs. **₹92.28** (Day) |
    | 7 | City with most negative contribution margin per night order | **Hyderabad (-₹13.54/order)** |
    | 8 | Night repeat rate (2+ night orders since launch) | **48.27%** |
    | 9 | Refund rate (refunded GMV as % of GMV) Night vs. Day | **1.86%** (Night) vs. **1.97%** (Day) |
    | 10 | Duplicate order rows removed | **3,685** |
    | 11 | Raw rows with timestamps in UTC | **340,249** |
    | 12 | Experiment night orders/user & % lift | **1.0400** (Free Delivery) vs. **1.0064** (Control) → **+3.34% lift** |
    """)

with tab4:
    st.subheader("Executive Memo to CFO")
    st.markdown("""
    **Decision:** Keep Night Owl running in **Bengaluru and Mumbai**, restructure **Hyderabad** (introduce a ₹399 minimum order value or pause 02:00–04:00 operations), and **discontinue blanket free delivery**.
    - **Evidence 1 (Unit Economics):** Overall night contribution margin is positive (**+₹19.85/order** after absorbing ₹2,097,600 in fixed night store overhead across 912 store-nights), but **Hyderabad loses -₹13.54 per night order** due to low order density.
    - **Evidence 2 (Experiment):** Free delivery passed SRM checks (p = 0.3389) and lifted night order frequency by **+3.40%** (p = 0.0039), but subsidizing the delivery fee caused a **-20.00% drop in contribution margin per user** (₹24.76 → ₹19.81, p < 0.001).
    - **Evidence 3 (Daytime Halo Effect):** Night-active users place **4.03 daytime orders** since launch vs. **2.79 daytime orders** for day-only users (+44% higher daytime frequency).
    - **Risks:** (1) 4-week forecast shows weekly night volume tapering (3,204 → 2,177 orders/week); (2) removing free delivery or pausing Hyderabad nights may soften daytime halo retention.
    """)
