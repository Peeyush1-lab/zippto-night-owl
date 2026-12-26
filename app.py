from pathlib import Path
import re

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# Zippto Night Owl | Phase 5 dashboard
# Presentation only: reads validated aggregate outputs, not raw/customer-level data.
ROOT = Path(__file__).resolve().parent
OUTPUTS = ROOT / "outputs"
FILES = {
    "business_answers": "business_questions_answers.csv",
    "day_night": "day_night_unit_economics.csv",
    "city_gmv": "net_gmv_by_city.csv",
    "night_city": "night_contribution_by_city.csv",
    "repeat": "night_repeat_rate.csv",
    "on_time": "on_time_by_period.csv",
    "refunds": "refund_rate_by_period.csv",
    "experiment_groups": "experiment_group_economics.csv",
    "experiment_tests": "experiment_statistical_test.csv",
    "city_hour": "unit_economics_by_city_hour.csv",
}
SCHEMA = {
    "business_answers": ["question", "business_question", "answer", "unit", "methodology"],
    "day_night": ["period", "orders", "gmv", "discounts", "delivery_fees", "net_revenue",
                  "rider_cost", "packaging_cost", "allocated_store_cost", "contribution_margin",
                  "contribution_per_order", "aov"],
    "city_gmv": ["city", "net_gmv", "rank"],
    "night_city": ["city", "night_orders", "contribution_margin", "contribution_per_night_order"],
    "repeat": ["night_customers", "repeat_night_customers", "single_night_order_customers",
               "night_repeat_rate_percentage"],
    "on_time": ["period", "on_time_percentage"],
    "refunds": ["period", "delivered_gmv", "refunded_gmv", "refund_rows", "refund_rate_percentage"],
    "experiment_groups": ["experiment_group", "assigned_users", "delivered_night_orders",
                          "night_orders_per_assigned_user", "variable_contribution_per_assigned_user_inr",
                          "variable_contribution_per_night_order_inr"],
    "experiment_tests": ["outcome", "treatment_n", "control_n", "treatment_mean", "control_mean",
                         "treatment_minus_control", "ci_95_lower", "ci_95_upper", "p_value_two_sided",
                         "statistically_significant_at_5pct", "relative_lift_percent"],
    "city_hour": ["city", "hour_band", "period", "orders", "contribution_margin",
                  "contribution_per_order", "aov"],
}
PERIOD_COLORS = {"Day": "#82C7F5", "Night": "#0877C8"}
CITY_COLORS = {"Bengaluru": "#42C7B9", "Mumbai": "#609BFA",
               "Gurugram": "#F5B75A", "Hyderabad": "#B8A0F5"}
GROUP_COLORS = {"Control": "#82C7F5", "Free delivery": "#0877C8"}
PERIOD_ORDER = ["Day", "Night"]
GROUP_ORDER = ["Control", "Free delivery"]
GROUP_LABELS = {"control": "Control", "free_delivery": "Free delivery"}
HOUR_LABELS = {
    "00-03": "00:00–03:59", "04-05": "04:00–05:59", "06-11": "06:00–11:59",
    "12-17": "12:00–17:59", "18-21": "18:00–21:59", "22-23": "22:00–23:59",
}
ORDER_OUTCOME = "delivered_night_orders_per_assigned_customer"
CM_OUTCOME = "night_variable_contribution_per_assigned_customer_inr"
OUTCOME_LABELS = {ORDER_OUTCOME: "Night orders / assigned user",
                  CM_OUTCOME: "Variable contribution / assigned user (INR)"}

st.set_page_config(page_title="Zippto Night Owl | Analytics", page_icon="🌙",
                   layout="wide", initial_sidebar_state="expanded")
st.markdown("""
<style>
.block-container {padding-top: 1.6rem; padding-bottom: 2.5rem;}
div[data-testid="stMetric"] {
    background: rgba(128, 128, 128, 0.08);
    border: 1px solid rgba(128, 128, 128, 0.18);
    padding: 14px 16px;
    border-radius: 10px;
}
</style>
""", unsafe_allow_html=True)


@st.cache_data(show_spinner=False)
def load_csv(filename: str, modified_ns: int) -> pd.DataFrame:
    # The file modification timestamp also invalidates stale cached data.
    path = OUTPUTS / filename
    return pd.read_csv(path, dtype={"hour_band": "string"} if filename == FILES["city_hour"] else None)


def load_data():
    result = {}
    for key, filename in FILES.items():
        path = OUTPUTS / filename
        if not path.is_file():
            raise FileNotFoundError(f"Required aggregate file not found: {path}")
        df = load_csv(filename, path.stat().st_mtime_ns)
        missing = sorted(set(SCHEMA[key]) - set(df.columns))
        if missing:
            raise ValueError(f"{filename}: missing columns: {', '.join(missing)}")
        if df.empty:
            raise ValueError(f"{filename}: contains no rows")
        result[key] = df
    return result


def money(value, decimals=2):
    if pd.isna(value):
        return "—"
    sign = "-" if value < 0 else ""
    return f"{sign}₹{abs(value):,.{decimals}f}"


def money_delta(value):
    # Streamlit detects a negative string from its first character.
    if pd.isna(value):
        return None
    return ("-" if value < 0 else "+" if value > 0 else "") + money(abs(value))


def pct(value, decimals=2):
    return "—" if pd.isna(value) else f"{value:,.{decimals}f}%"


def integer(value):
    return "—" if pd.isna(value) else f"{value:,.0f}"


def p_text(value):
    return "—" if pd.isna(value) else f"{value:.3e}"


def normalized_periods(df):
    result = df.copy()
    result["period"] = result["period"].astype(str).str.strip().str.title()
    return result


def one_row(df, column, value, filename):
    selected = df.loc[df[column] == value]
    if len(selected) != 1:
        raise ValueError(f"{filename}: expected one row for {column}={value!r}; found {len(selected)}")
    return selected.iloc[0]


def label_columns(mapping):
    return {key: st.column_config.Column(label) for key, label in mapping.items()}


def show_table(df, labels=None, formats=None, height=None):
    kwargs = {"width": "stretch", "hide_index": True}
    if labels:
        kwargs["column_config"] = label_columns({k: v for k, v in labels.items() if k in df.columns})
    if height is not None:
        kwargs["height"] = height
    if formats:
        df = df.style.format({k: v for k, v in formats.items() if k in df.columns}, na_rep="—")
    st.dataframe(df, **kwargs)


def render_chart(fig):
    fig.update_layout(margin=dict(l=12, r=12, t=55, b=18), height=350,
                      font=dict(size=12), legend_title_text="")
    st.plotly_chart(fig, width="stretch", config={"displaylogo": False})


def bar_chart(df, x, y, title, x_label, y_label, colors, order=None,
              category=None, grouped=False, text=".2f", currency=False,
              percent=False, zero=False, percent_max=None):
    color_column = category or x
    category_orders = {x: order} if order is not None else {}
    fig = px.bar(df, x=x, y=y, color=color_column, title=title,
                 labels={x: x_label, y: y_label, color_column: x_label if color_column == x else "City"},
                 color_discrete_map=colors, category_orders=category_orders,
                 barmode="group" if grouped else "relative", text_auto=text if text else False)
    fig.update_layout(showlegend=bool(category and grouped))
    # Explicit categorical axis prevents Plotly interpreting hour bands as dates.
    fig.update_xaxes(type="category", categoryorder="array" if order else "trace",
                     categoryarray=order if order else None)
    fig.update_traces(cliponaxis=False)
    if currency:
        fig.update_yaxes(tickprefix="₹", tickformat=",.0f")
    elif percent:
        fig.update_yaxes(ticksuffix="%")
    if percent_max is not None:
        fig.update_yaxes(range=[0, percent_max])
    if zero:
        fig.add_hline(y=0, line_dash="dash", line_color="gray")
    return fig


def city_table(df):
    labels = {"city": "City", "delivered_gmv": "Delivered GMV", "delivered_orders": "Delivered orders",
              "refund_gmv": "Refund GMV (signed)", "refunded_gmv": "Refunded GMV", "refund_rows": "Refund rows",
              "net_gmv": "Net GMV", "rank": "Rank", "night_orders": "Night orders",
              "contribution_margin": "Total contribution", "contribution_per_night_order": "Contribution / night order",
              "gmv": "GMV", "aov": "AOV", "discounts": "Discounts", "delivery_fees": "Delivery fees",
              "net_revenue": "Net revenue", "rider_cost": "Rider cost", "packaging_cost": "Packaging cost",
              "allocated_store_cost": "Allocated store cost", "orders": "Orders"}
    money_cols = {"delivered_gmv", "refund_gmv", "refunded_gmv", "net_gmv", "contribution_margin",
                  "contribution_per_night_order", "gmv", "aov", "discounts", "delivery_fees",
                  "net_revenue", "rider_cost", "packaging_cost", "allocated_store_cost"}
    formats = {key: money for key in money_cols}
    formats.update({key: integer for key in ("delivered_orders", "refund_rows", "rank", "night_orders", "orders")})
    show_table(df, labels, formats)


def band_key(value):
    # Recognize the six upstream categories without converting them into dates.
    if pd.isna(value):
        return None
    raw = str(value).strip().replace("–", "-").replace("—", "-")
    match = re.fullmatch(r"(\d{1,2})(?::00)?\s*-\s*(\d{1,2})(?::(?:00|59))?", raw)
    if not match:
        return None
    key = f"{int(match.group(1)):02d}-{int(match.group(2)):02d}"
    return key if key in HOUR_LABELS else None


# Sidebar is available even if loading a required file fails.
st.sidebar.title("🌙 Zippto Night Owl")
st.sidebar.caption("Late-night delivery | 16-week dataset")
page = st.sidebar.radio("Dashboard", ["Executive Overview", "Day vs Night", "City Performance",
                                      "Customer Behaviour", "Free-Delivery Experiment"])
st.sidebar.divider()
st.sidebar.caption("Data: validated Phase 2–4 aggregate CSV outputs")
st.sidebar.caption("Currency: INR (₹) | Night: 00:00–03:59 IST")
if st.sidebar.button("Refresh dashboard data", width="stretch"):
    st.cache_data.clear()
    st.rerun()

st.title("Zippto Night Owl")
st.caption("Late-night grocery delivery | Performance, unit economics and free-delivery experiment")
st.divider()

try:
    data = load_data()
    day_night = normalized_periods(data["day_night"])
    on_time = normalized_periods(data["on_time"])
    refunds = normalized_periods(data["refunds"])
    city_gmv = data["city_gmv"]
    night_city = data["night_city"]
    repeat = data["repeat"]
    groups = data["experiment_groups"].copy()
    groups["experiment_group"] = groups["experiment_group"].astype(str).str.strip().str.lower()
    tests = data["experiment_tests"]
    city_hour = data["city_hour"]
    answers = data["business_answers"]
    day = one_row(day_night, "period", "Day", FILES["day_night"])
    night = one_row(day_night, "period", "Night", FILES["day_night"])
    day_ontime = one_row(on_time, "period", "Day", FILES["on_time"])["on_time_percentage"]
    night_ontime = one_row(on_time, "period", "Night", FILES["on_time"])["on_time_percentage"]
    day_refund = one_row(refunds, "period", "Day", FILES["refunds"])["refund_rate_percentage"]
    night_refund = one_row(refunds, "period", "Night", FILES["refunds"])["refund_rate_percentage"]
    if len(repeat) != 1:
        raise ValueError(f"{FILES['repeat']}: expected one aggregate row")
    r = repeat.iloc[0]
    ctrl = one_row(groups, "experiment_group", "control", FILES["experiment_groups"])
    treat = one_row(groups, "experiment_group", "free_delivery", FILES["experiment_groups"])
    ot = one_row(tests, "outcome", ORDER_OUTCOME, FILES["experiment_tests"])
    ct = one_row(tests, "outcome", CM_OUTCOME, FILES["experiment_tests"])
except (OSError, ValueError, KeyError) as exc:
    st.error(f"Dashboard data could not be loaded: {exc}")
    st.info("Run the Phase 2–4 analysis scripts and refresh the dashboard. Check the aggregate CSV headers if the error persists.")
    st.stop()

# Use the same Day/Night and experiment ordering for all charts and tables.
day_night = day_night.loc[day_night["period"].isin(PERIOD_ORDER)].sort_values("period")
on_time = on_time.loc[on_time["period"].isin(PERIOD_ORDER)].sort_values("period")
refunds = refunds.loc[refunds["period"].isin(PERIOD_ORDER)].sort_values("period")
group_view = groups.loc[groups["experiment_group"].isin(GROUP_LABELS)].copy()
group_view["experiment_group"] = group_view["experiment_group"].map(GROUP_LABELS)
city_gmv_sorted = city_gmv.sort_values("rank")
night_city_sorted = night_city.sort_values("contribution_per_night_order")

if page == "Executive Overview":
    st.subheader("Executive Overview")
    st.caption("Since night-service launch | Q1, Q10 and Q11 below refer to the broader data audit.")
    total_orders = day["orders"] + night["orders"]
    total_gmv = day["gmv"] + night["gmv"]
    total_cm = day["contribution_margin"] + night["contribution_margin"]
    night_share = night["orders"] / total_orders * 100 if total_orders else float("nan")
    repeat_rate = r["night_repeat_rate_percentage"]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Delivered orders since launch", integer(total_orders))
    c2.metric("Delivered GMV", money(total_gmv, 0))
    c3.metric("Night order share", pct(night_share))
    c4.metric("Day + night contribution", money(total_cm, 0))
    st.markdown("#### What the numbers say")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Night contribution / order", money(night["contribution_per_order"]))
    c2.metric("Total night contribution", money(night["contribution_margin"], 0))
    c3.metric("Night on-time rate", pct(night_ontime))
    c4.metric("Night repeat rate", pct(repeat_rate))
    statement = (f"Night contribution per order is {money(night['contribution_per_order'])}; "
                 f"on-time delivery is {pct(night_ontime)} and repeat usage is {pct(repeat_rate)}. "
                 f"Refunded GMV is {pct(night_refund)} at night vs {pct(day_refund)} during the day.")
    if night["contribution_per_order"] < 0:
        st.warning(statement)
    else:
        st.info(statement)

    left, right = st.columns(2)
    with left:
        render_chart(bar_chart(day_night, "period", "orders", "Delivered orders: Day vs Night",
                               "Period", "Orders", PERIOD_COLORS, PERIOD_ORDER, text=",.0f"))
    with right:
        render_chart(bar_chart(day_night, "period", "contribution_per_order", "Contribution margin per order",
                               "Period", "INR / order", PERIOD_COLORS, PERIOD_ORDER, currency=True, zero=True))

    st.markdown("#### Business question tracker")
    concise = answers[["question", "business_question", "answer", "unit"]].copy()
    concise["answer"] = concise["answer"].astype(str)
    # Resolve references from the exact aggregate tables, not hard-coded screenshot values.
    resolved = {
        "Q2": "; ".join(f"{row.city}: {money(row.net_gmv)}" for row in city_gmv_sorted.itertuples(index=False)),
        "Q5": f"Day: {pct(day_ontime)}; Night: {pct(night_ontime)}",
        "Q9": f"Day: {pct(day_refund)}; Night: {pct(night_refund)}",
        "Q12": (f"Control: {ctrl['night_orders_per_assigned_user']:.4f}; "
                f"Free delivery: {treat['night_orders_per_assigned_user']:.4f}"),
    }
    qids = concise["question"].astype(str).str.strip().str.upper()
    for qid, answer in resolved.items():
        concise.loc[qids == qid, "answer"] = answer
    show_table(concise, {"question": "ID", "business_question": "Business question", "answer": "Answer", "unit": "Unit"}, height=460)
    st.caption("Full answers, including the city-level breakdown, are available in the expander below.")
    with st.expander("View full answers and methodology for all business questions"):
        for _, row in answers.iterrows():
            qid = str(row["question"]).strip().upper()
            st.markdown(f"**{row['question']} — {row['business_question']}**")
            st.write(f"Answer: {resolved.get(qid, row['answer'])}")
            st.write(str(row["methodology"]))
            st.divider()

elif page == "Day vs Night":
    st.subheader("Day vs Night Performance")
    st.caption("Since night-service launch | Night: 00:00–03:59 IST; Day: 04:00–23:59 IST")
    cols = st.columns(4)
    cols[0].metric("Day AOV", money(day["aov"]))
    cols[1].metric("Night AOV", money(night["aov"]), delta=money_delta(night["aov"] - day["aov"]))
    cols[2].metric("Day contribution / order", money(day["contribution_per_order"]))
    cols[3].metric("Night contribution / order", money(night["contribution_per_order"]),
                   delta=money_delta(night["contribution_per_order"] - day["contribution_per_order"]))
    st.caption("KPI deltas compare night minus day using the unrounded aggregate values.")
    left, right = st.columns(2)
    with left:
        render_chart(bar_chart(on_time, "period", "on_time_percentage", "On-time delivery rate", "Period",
                               "On-time delivery (%)", PERIOD_COLORS, PERIOD_ORDER, percent=True, percent_max=100))
    with right:
        render_chart(bar_chart(refunds, "period", "refund_rate_percentage", "Refunded GMV / delivered GMV",
                               "Period", "Refunded GMV (%)", PERIOD_COLORS, PERIOD_ORDER, percent=True))
    st.markdown("#### Unit economics")
    display_cols = SCHEMA["day_night"]
    labels = {"period": "Period", "orders": "Orders", "gmv": "Delivered GMV", "discounts": "Discounts",
              "delivery_fees": "Delivery fees", "net_revenue": "Net revenue", "rider_cost": "Rider cost",
              "packaging_cost": "Packaging cost", "allocated_store_cost": "Allocated store cost",
              "contribution_margin": "Total contribution", "contribution_per_order": "Contribution / order", "aov": "AOV"}
    formats = {key: money for key in display_cols if key not in ("period", "orders")}
    formats["orders"] = integer
    show_table(day_night[display_cols], labels, formats)
    st.caption("All monetary values are INR. Contribution includes allocated night-store costs as calculated in Phase 2.")

elif page == "City Performance":
    st.subheader("City-Level Performance")
    st.caption("Since night-service launch | Net GMV reflects refunds; contribution includes allocated store costs.")
    left, right = st.columns(2)
    with left:
        render_chart(bar_chart(city_gmv_sorted, "city", "net_gmv", "Net GMV by city", "City", "Net GMV (INR)",
                               CITY_COLORS, city_gmv_sorted["city"].tolist(), text=",.0f", currency=True))
    with right:
        render_chart(bar_chart(night_city_sorted, "city", "contribution_per_night_order", "Night contribution per order by city",
                               "City", "INR / night order", CITY_COLORS, night_city_sorted["city"].tolist(), currency=True, zero=True))

    worst = night_city_sorted.iloc[0]
    best = night_city_sorted.iloc[-1]
    st.caption(f"Lowest night contribution/order: {worst['city']} ({money(worst['contribution_per_night_order'])}). "
               f"Highest: {best['city']} ({money(best['contribution_per_night_order'])}).")
    st.markdown("#### Contribution by city and hour band")
    cities = ["All cities"] + sorted(city_hour["city"].dropna().unique().tolist())
    selected_city = st.selectbox("Filter city", cities)
    filtered = city_hour.copy() if selected_city == "All cities" else city_hour.loc[city_hour["city"] == selected_city].copy()
    filtered["band_key"] = filtered["hour_band"].map(band_key)
    if filtered.empty:
        st.info("No hour-band data are available for this selection.")
    elif filtered["band_key"].isna().any():
        unknown = filtered.loc[filtered["band_key"].isna(), "hour_band"].astype(str).unique().tolist()
        st.error("Unexpected hour-band labels in the source CSV: " + ", ".join(unknown))
        st.info("The chart is withheld to avoid silently dropping or misclassifying source rows.")
    elif filtered.duplicated(["city", "band_key"]).any():
        st.error("Multiple source rows exist for a city/hour band. Check the upstream aggregate before plotting rates.")
    else:
        filtered["hour_label"] = filtered["band_key"].map(HOUR_LABELS)
        fig = bar_chart(filtered, "hour_label", "contribution_per_order", "Contribution per order by hour band",
                        "Hour band (IST)", "INR / order", CITY_COLORS, list(HOUR_LABELS.values()),
                        category="city", grouped=True, text=None, currency=True, zero=True)
        fig.update_layout(height=420)
        fig.update_xaxes(tickangle=-20)
        # Preserve exact upstream values in hover rather than rounding/re-aggregating them.
        fig.update_traces(hovertemplate="%{x}<br>Contribution / order: ₹%{y:,.2f}<extra>%{fullData.name}</extra>")
        st.plotly_chart(fig, width="stretch", config={"displaylogo": False})
        st.caption("The 00:00–03:59 band is night service. Other bands show daytime contribution for comparison.")

    st.markdown("#### City-level tables")
    t1, t2 = st.tabs(["Net GMV", "Night contribution"])
    with t1:
        city_table(city_gmv_sorted)
        st.caption("Signed refund GMV is shown as recorded by the upstream aggregate.")
    with t2:
        city_table(night_city_sorted)

elif page == "Customer Behaviour":
    st.subheader("Customer Behaviour, Repeat Usage and Refunds")
    st.caption("Since night-service launch")
    c1, c2, c3 = st.columns(3)
    c1.metric("Customers with a night order", integer(r["night_customers"]))
    c2.metric("Repeat night customers", integer(r["repeat_night_customers"]))
    c3.metric("Night repeat rate", pct(r["night_repeat_rate_percentage"]))
    fig = go.Figure(data=[go.Pie(labels=["Repeat night customers", "Single night-order customers"],
                                 values=[r["repeat_night_customers"], r["single_night_order_customers"]],
                                 hole=0.58, sort=False, textinfo="percent",
                                 marker=dict(colors=["#42C7B9", "#609BFA"]),
                                 hovertemplate="%{label}<br>%{value:,} customers (%{percent})<extra></extra>")])
    fig.update_layout(title="Night customer repeat split")
    render_chart(fig)
    st.caption("Repeat rate denominator: customers with at least one night order since launch.")
    st.markdown("#### Refund comparison")
    render_chart(bar_chart(refunds, "period", "refund_rate_percentage", "Refunded GMV / delivered GMV by period",
                           "Period", "Refunded GMV (%)", PERIOD_COLORS, PERIOD_ORDER, percent=True))
    show_table(refunds[SCHEMA["refunds"]],
               {"period": "Period", "delivered_gmv": "Delivered GMV", "refunded_gmv": "Refunded GMV",
                "refund_rows": "Refund rows", "refund_rate_percentage": "Refunded GMV (%)"},
               {"delivered_gmv": money, "refunded_gmv": money, "refund_rows": integer, "refund_rate_percentage": pct})
    st.caption("Refund rate uses refunded GMV divided by delivered GMV for the corresponding period; it is not the percentage of orders refunded.")

elif page == "Free-Delivery Experiment":
    st.subheader("Free-Delivery Experiment")
    st.caption("Post-assignment outcomes | All assigned users, including those with zero night orders")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Control orders / assigned user", f"{ctrl['night_orders_per_assigned_user']:.4f}")
    c2.metric("Free-delivery orders / assigned user", f"{treat['night_orders_per_assigned_user']:.4f}")
    c3.metric("Observed order lift", pct(ot["relative_lift_percent"]))
    c4.metric("Variable contribution / user impact", money(ct["treatment_minus_control"]))
    st.markdown("#### Experiment group outcomes")
    left, right = st.columns(2)
    with left:
        render_chart(bar_chart(group_view, "experiment_group", "night_orders_per_assigned_user", "Night orders per assigned user",
                               "Group", "Orders / user", GROUP_COLORS, GROUP_ORDER, text=".3f"))
    with right:
        render_chart(bar_chart(group_view, "experiment_group", "variable_contribution_per_assigned_user_inr",
                               "Variable contribution per assigned user", "Group", "INR / user", GROUP_COLORS, GROUP_ORDER,
                               currency=True, zero=True))
    st.markdown("#### Group economics")
    show_table(group_view[SCHEMA["experiment_groups"]],
               {"experiment_group": "Group", "assigned_users": "Assigned users", "delivered_night_orders": "Delivered night orders",
                "night_orders_per_assigned_user": "Orders / user", "variable_contribution_per_assigned_user_inr": "Variable contribution / user",
                "variable_contribution_per_night_order_inr": "Variable contribution / night order"},
               {"assigned_users": integer, "delivered_night_orders": integer,
                "night_orders_per_assigned_user": "{:.4f}", "variable_contribution_per_assigned_user_inr": money,
                "variable_contribution_per_night_order_inr": money})
    st.markdown("#### Statistical evidence")
    stat_cols = ["outcome", "treatment_n", "control_n", "treatment_mean", "control_mean", "treatment_minus_control",
                 "ci_95_lower", "ci_95_upper", "p_value_two_sided", "statistically_significant_at_5pct"]
    stat_view = tests[stat_cols].copy()
    stat_view["outcome"] = stat_view["outcome"].replace(OUTCOME_LABELS)
    # A string display column preserves the tiny nonzero p-values in Streamlit.
    stat_view["p_value_two_sided"] = stat_view["p_value_two_sided"].map(p_text)
    show_table(stat_view, {"outcome": "Outcome", "treatment_n": "Treatment N", "control_n": "Control N",
                          "treatment_mean": "Treatment mean", "control_mean": "Control mean",
                          "treatment_minus_control": "Difference (T − C)", "ci_95_lower": "95% CI lower",
                          "ci_95_upper": "95% CI upper", "p_value_two_sided": "Two-sided p-value",
                          "statistically_significant_at_5pct": "Significant at 5%"},
               {"treatment_n": integer, "control_n": integer, **{key: "{:.4f}" for key in
                ("treatment_mean", "control_mean", "treatment_minus_control", "ci_95_lower", "ci_95_upper")}})
    st.caption("Difference and confidence interval are treatment minus control, in the units of each outcome. P-values are shown in scientific notation.")

    st.markdown("#### Interpretation")
    order_statement = (f"Observed order lift: {pct(ot['relative_lift_percent'])}; "
                       f"difference: {ot['treatment_minus_control']:.4f} orders/user "
                       f"(95% CI {ot['ci_95_lower']:.4f} to {ot['ci_95_upper']:.4f}; p = {p_text(ot['p_value_two_sided'])}).")
    if ot["p_value_two_sided"] < 0.05 and ot["treatment_minus_control"] > 0:
        st.success("Free delivery increased night orders per assigned user. " + order_statement)
    else:
        st.info(order_statement)
    cm_statement = (f"Variable contribution impact: {money(ct['treatment_minus_control'])} per assigned user "
                    f"(95% CI {money(ct['ci_95_lower'])} to {money(ct['ci_95_upper'])}; p = {p_text(ct['p_value_two_sided'])}).")
    if ct["treatment_minus_control"] < 0:
        st.warning("Free delivery produced lower variable contribution per assigned user. " + cm_statement)
    else:
        st.info(cm_statement)
    if ot["p_value_two_sided"] < 0.05 and ct["p_value_two_sided"] < 0.05 and ot["treatment_minus_control"] > 0 and ct["treatment_minus_control"] < 0:
        st.markdown("**Business implication:** Do not roll out blanket free delivery on the strength of order lift alone. "
                    "Test targeted incentives or minimum-basket thresholds with contribution per assigned user as a primary economic guardrail.")
    st.caption("Variable contribution excludes shared fixed night-store costs. Assignment dates have no time component and were interpreted as midnight IST. Statistical significance does not by itself establish long-run profitability.")

st.divider()
st.caption("Zippto Night Owl | Analytical dashboard built from validated Phase 2–4 aggregate outputs. "
           "Refresh after rerunning upstream analysis scripts.")
