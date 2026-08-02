import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime

# ---------------------------------------------------------------
# PAGE CONFIG
# ---------------------------------------------------------------
st.set_page_config(
    page_title="Toronto Island Ferry Analytics",
    page_icon="⛴️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------
# DATA LOADING
# ---------------------------------------------------------------
@st.cache_data
def load_data():
    df = pd.read_csv("Toronto_Island_Ferry_Tickets.csv")
    df["Timestamp"] = pd.to_datetime(df["Timestamp"])
    df = df.sort_values("Timestamp").reset_index(drop=True)

    df["hour"] = df["Timestamp"].dt.hour
    df["date"] = df["Timestamp"].dt.date
    df["day_of_week"] = df["Timestamp"].dt.day_name()
    df["day_of_week_num"] = df["Timestamp"].dt.dayofweek
    df["month"] = df["Timestamp"].dt.month
    df["month_name"] = df["Timestamp"].dt.month_name()
    df["year"] = df["Timestamp"].dt.year
    df["is_weekend"] = df["day_of_week_num"] >= 5

    def get_season(m):
        if m in [12, 1, 2]:
            return "Winter"
        elif m in [3, 4, 5]:
            return "Spring"
        elif m in [6, 7, 8]:
            return "Summer"
        else:
            return "Fall"

    df["season"] = df["month"].apply(get_season)
    df["total_activity"] = df["Redemption Count"] + df["Sales Count"]
    df["net_movement"] = df["Sales Count"] - df["Redemption Count"]
    return df


df = load_data()

# ---------------------------------------------------------------
# SIDEBAR FILTERS
# ---------------------------------------------------------------
st.sidebar.title("⛴️ Filters")
st.sidebar.caption("Toronto Island Ferry Ticket Analytics")

min_date, max_date = df["date"].min(), df["date"].max()
date_range = st.sidebar.date_input(
    "Date range",
    value=(max_date - pd.Timedelta(days=90), max_date),
    min_value=min_date,
    max_value=max_date,
)
if len(date_range) == 2:
    start_date, end_date = date_range
else:
    start_date, end_date = min_date, max_date

hour_range = st.sidebar.slider("Hour of day", 0, 23, (0, 23))

seasons = st.sidebar.multiselect(
    "Season", options=["Winter", "Spring", "Summer", "Fall"],
    default=["Winter", "Spring", "Summer", "Fall"],
)

day_type = st.sidebar.radio("Day type", ["All", "Weekday only", "Weekend only"])

# Apply filters
mask = (
    (df["date"] >= start_date)
    & (df["date"] <= end_date)
    & (df["hour"] >= hour_range[0])
    & (df["hour"] <= hour_range[1])
    & (df["season"].isin(seasons))
)
if day_type == "Weekday only":
    mask &= ~df["is_weekend"]
elif day_type == "Weekend only":
    mask &= df["is_weekend"]

fdf = df.loc[mask].copy()

st.sidebar.markdown("---")
st.sidebar.caption(f"Showing **{len(fdf):,}** of {len(df):,} total intervals")

# ---------------------------------------------------------------
# HEADER
# ---------------------------------------------------------------
st.title("⛴️ Toronto Island Ferry — Real-Time Ticket Analytics")
st.caption("Jack Layton Ferry Terminal · Centre Island · Hanlan's Point · Ward's Island")

if fdf.empty:
    st.warning("No data matches the current filters. Adjust the filters in the sidebar.")
    st.stop()

# ---------------------------------------------------------------
# KPI CARDS
# ---------------------------------------------------------------
total_sales = int(fdf["Sales Count"].sum())
total_redemptions = int(fdf["Redemption Count"].sum())
net_movement = total_sales - total_redemptions

hourly_totals = fdf.set_index("Timestamp")[["Sales Count", "Redemption Count"]].resample("h").sum()
avg_sold_per_hour = hourly_totals["Sales Count"].mean() if len(hourly_totals) else 0
avg_redeemed_per_hour = hourly_totals["Redemption Count"].mean() if len(hourly_totals) else 0

peak_hour_row = fdf.groupby("hour")["total_activity"].mean()
peak_hour = int(peak_hour_row.idxmax()) if not peak_hour_row.empty else None

summer_avg = df[df["season"] == "Summer"]["total_activity"].mean()
offseason_avg = df[df["season"].isin(["Fall", "Winter"])]["total_activity"].mean()
utilization_index = offseason_avg / summer_avg if summer_avg else np.nan

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Total Tickets Sold", f"{total_sales:,}")
k2.metric("Total Tickets Redeemed", f"{total_redemptions:,}")
k3.metric("Net Passenger Movement", f"{net_movement:,}",
          help="Sales − Redemptions over the filtered period")
k4.metric("Avg Sold / Hour", f"{avg_sold_per_hour:,.1f}")
k5.metric("Peak Hour", f"{peak_hour}:00" if peak_hour is not None else "—")

st.markdown("---")

# ---------------------------------------------------------------
# TIME SERIES
# ---------------------------------------------------------------
st.subheader("📈 Ticket Activity Over Time")

resample_freq = st.radio(
    "Aggregation", ["15-min (raw)", "Hourly", "Daily"], horizontal=True, index=1,
)
freq_map = {"15-min (raw)": "15min", "Hourly": "h", "Daily": "D"}
ts = fdf.set_index("Timestamp")[["Sales Count", "Redemption Count"]].resample(freq_map[resample_freq]).sum()

# rolling averages (only meaningful at 15-min granularity)
if resample_freq == "15-min (raw)":
    ts["Sales — 1h Rolling Avg"] = ts["Sales Count"].rolling(4).mean()
    ts["Sales — 4h Rolling Avg"] = ts["Sales Count"].rolling(16).mean()

fig_ts = go.Figure()
fig_ts.add_trace(go.Scatter(x=ts.index, y=ts["Sales Count"], name="Sales", line=dict(color="#4C72B0")))
fig_ts.add_trace(go.Scatter(x=ts.index, y=ts["Redemption Count"], name="Redemption", line=dict(color="#DD8452")))
if "Sales — 1h Rolling Avg" in ts.columns:
    fig_ts.add_trace(go.Scatter(x=ts.index, y=ts["Sales — 1h Rolling Avg"], name="Sales 1h Rolling Avg",
                                 line=dict(color="#4C72B0", dash="dot")))
    fig_ts.add_trace(go.Scatter(x=ts.index, y=ts["Sales — 4h Rolling Avg"], name="Sales 4h Rolling Avg",
                                 line=dict(color="#C44E52", width=2)))
fig_ts.update_layout(height=420, margin=dict(t=20, b=20), legend=dict(orientation="h", y=1.1))
st.plotly_chart(fig_ts, use_container_width=True)

st.markdown("---")

# ---------------------------------------------------------------
# PEAK VS OFF-PEAK / PATTERNS
# ---------------------------------------------------------------
col1, col2 = st.columns(2)

with col1:
    st.subheader("🕐 Average Activity by Hour")
    hourly_avg = fdf.groupby("hour")[["Sales Count", "Redemption Count"]].mean().reset_index()
    fig_hour = px.line(hourly_avg, x="hour", y=["Sales Count", "Redemption Count"], markers=True)
    fig_hour.update_layout(height=350, margin=dict(t=20, b=20), xaxis_title="Hour of Day", yaxis_title="Avg Count")
    st.plotly_chart(fig_hour, use_container_width=True)

with col2:
    st.subheader("📅 Average Activity by Day of Week")
    dow_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    dow_avg = fdf.groupby("day_of_week")[["Sales Count", "Redemption Count"]].mean().reindex(dow_order).reset_index()
    fig_dow = px.bar(dow_avg, x="day_of_week", y=["Sales Count", "Redemption Count"], barmode="group")
    fig_dow.update_layout(height=350, margin=dict(t=20, b=20), xaxis_title="", yaxis_title="Avg Count")
    st.plotly_chart(fig_dow, use_container_width=True)

st.subheader("🔥 Peak Demand Heatmap (Day of Week × Hour)")
pivot = fdf.pivot_table(index="day_of_week", columns="hour", values="total_activity", aggfunc="mean")
pivot = pivot.reindex(["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])
fig_heat = px.imshow(pivot, color_continuous_scale="YlOrRd", aspect="auto",
                      labels=dict(x="Hour of Day", y="", color="Avg Activity"))
fig_heat.update_layout(height=350, margin=dict(t=20, b=20))
st.plotly_chart(fig_heat, use_container_width=True)

st.markdown("---")

# ---------------------------------------------------------------
# PEAK VS OFF-PEAK COMPARISON
# ---------------------------------------------------------------
st.subheader("⚖️ Peak vs Off-Peak Comparison")

c1, c2 = st.columns(2)
with c1:
    st.markdown("**Weekend vs Weekday**")
    wk = fdf.groupby("is_weekend")["total_activity"].mean().rename({True: "Weekend", False: "Weekday"})
    fig_wk = px.bar(wk, orientation="v", labels={"value": "Avg Activity", "index": ""}, color=wk.index,
                     color_discrete_sequence=["#4C72B0", "#DD8452"])
    fig_wk.update_layout(height=300, margin=dict(t=20, b=20), showlegend=False)
    st.plotly_chart(fig_wk, use_container_width=True)

with c2:
    st.markdown("**Seasonal Utilization**")
    season_avg_f = fdf.groupby("season")["total_activity"].mean().reindex(["Winter", "Spring", "Summer", "Fall"])
    fig_season = px.bar(season_avg_f, labels={"value": "Avg Activity", "index": ""},
                         color=season_avg_f.index, color_discrete_sequence=px.colors.qualitative.Set2)
    fig_season.update_layout(height=300, margin=dict(t=20, b=20), showlegend=False)
    st.plotly_chart(fig_season, use_container_width=True)

st.info(
    f"**Off-Season Utilization Index (full dataset): {utilization_index:.2f}** — "
    f"off-season demand runs at {utilization_index*100:.1f}% of peak summer levels. "
    "This index is computed on the complete dataset regardless of the sidebar filters."
)

st.markdown("---")

# ---------------------------------------------------------------
# RAW DATA
# ---------------------------------------------------------------
with st.expander("📋 View filtered raw data"):
    st.dataframe(
        fdf[["Timestamp", "Sales Count", "Redemption Count", "total_activity", "net_movement"]],
        use_container_width=True,
        height=300,
    )
    st.download_button(
        "Download filtered data as CSV",
        fdf.to_csv(index=False).encode("utf-8"),
        "filtered_ferry_data.csv",
        "text/csv",
    )

st.caption("Data: Toronto Island Ferry Tickets · 15-minute interval sales & redemption logs · Built for Parks, Forestry & Recreation operational planning.")
