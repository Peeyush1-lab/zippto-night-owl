from pathlib import Path

import pandas as pd

# =========================================================
# 1. PROJECT CONFIGURATION
# =========================================================

ROOT = Path(__file__).resolve().parents[1]

RAW = ROOT / "data" / "raw"
OUTPUTS = ROOT / "outputs"
PROCESSED = ROOT / "data" / "processed"

OUTPUTS.mkdir(parents=True, exist_ok=True)
PROCESSED.mkdir(parents=True, exist_ok=True)

LAUNCH_DATE = pd.Timestamp("2026-09-28")
IST = "Asia/Kolkata"

ORDERS_FILE = RAW / "orders.csv"
ASSIGNMENTS_FILE = RAW / "experiment_assignment.csv"

print("=" * 65)
print("ZIPTO NIGHT OWL - PHASE 3: BUSINESS QUESTIONS")
print("=" * 65)


# =========================================================
# 2. HELPER FUNCTIONS
# =========================================================


def to_ist_naive(value):
    """Convert timestamps to IST and return timezone-naive values."""

    if pd.isna(value):
        return pd.NaT

    timestamp = pd.Timestamp(value)

    if timestamp.tzinfo is None:
        timestamp = timestamp.tz_localize(IST)
    else:
        timestamp = timestamp.tz_convert(IST)

    return timestamp.tz_localize(None)


def canonical_city(value):
    """Standardize city names."""

    if pd.isna(value):
        return "Unknown"

    city = str(value).strip().lower()

    aliases = {
        "mumbai": "Mumbai",
        "bombay": "Mumbai",
        "bengaluru": "Bengaluru",
        "bangalore": "Bengaluru",
        "blr": "Bengaluru",
        "gurugram": "Gurugram",
        "gurgaon": "Gurugram",
        "hyderabad": "Hyderabad",
        "hyd": "Hyderabad",
    }

    return aliases.get(city, str(value).strip().title())


def percentage(numerator, denominator):
    if denominator == 0:
        return 0.0

    return numerator / denominator * 100


def save_csv(dataframe, filename):
    path = OUTPUTS / filename
    dataframe.to_csv(path, index=False)
    print(f"Saved: outputs/{filename}")


# =========================================================
# 3. LOAD AND CLEAN RAW ORDERS
# =========================================================

print("\n[1/9] Loading and cleaning orders...")

raw_orders = pd.read_csv(ORDERS_FILE)

orders = raw_orders.copy()

orders["status"] = orders["status"].astype(str).str.strip().str.upper()

orders["created_at_ist"] = orders["created_at"].apply(to_ist_naive)

orders["city"] = orders["city"].apply(canonical_city)

numeric_columns = [
    "gmv",
    "discount",
    "delivery_fee",
    "promised_minutes",
    "delivered_minutes",
]

for column in numeric_columns:
    orders[column] = pd.to_numeric(
        orders[column],
        errors="coerce",
    )

orders["is_test"] = (
    orders["is_test"].astype(str).str.strip().str.lower().isin(["true", "1", "yes"])
)

# Count exact duplicate rows before removing them.
exact_duplicate_rows = int(orders.duplicated(keep="first").sum())

orders = orders.drop_duplicates(keep="first").copy()

# Prefer app records if equivalent order IDs exist in both systems.
if "source_system" in orders.columns:

    orders["_source_priority"] = (
        orders["source_system"]
        .astype(str)
        .str.strip()
        .str.lower()
        .map(
            {
                "app": 0,
                "legacy_pos": 1,
            }
        )
        .fillna(2)
    )

    orders = orders.sort_values(
        ["order_id", "_source_priority"],
        kind="stable",
    )

# Check repeated order IDs for conflicting information.
comparison_columns = [
    "customer_id",
    "city",
    "store_id",
    "rider_id",
    "status",
    "gmv",
    "discount",
    "delivery_fee",
    "promised_minutes",
    "delivered_minutes",
    "is_test",
    "created_at_ist",
]

comparison_columns = [col for col in comparison_columns if col in orders.columns]

duplicate_ids = orders[orders.duplicated("order_id", keep=False)]

for column in comparison_columns:

    conflicts = duplicate_ids.groupby("order_id")[column].nunique(dropna=False)

    if (conflicts > 1).any():
        raise ValueError(f"Conflicting duplicate order IDs in {column}")

repeated_order_id_rows = int(
    orders.duplicated(
        subset=["order_id"],
        keep="first",
    ).sum()
)

# Total duplicate surplus rows removed across both deduplication stages.
# This includes exact duplicate rows plus repeated-order-ID surplus rows.
total_duplicate_rows_removed = (
    exact_duplicate_rows + repeated_order_id_rows
)

orders = orders.drop_duplicates(
    subset=["order_id"],
    keep="first",
).copy()

if "_source_priority" in orders.columns:
    orders = orders.drop(columns="_source_priority")

# Exclude test orders.
orders = orders[~orders["is_test"]].copy()

print(f"Raw order rows: {len(raw_orders):,}")
print(f"Exact duplicate rows removed: {exact_duplicate_rows:,}")
print(f"Repeated order ID surplus rows: {repeated_order_id_rows:,}")
print(f"Total duplicate surplus rows removed: {total_duplicate_rows_removed:,}")


# =========================================================
# 4. DELIVERED ORDERS SINCE LAUNCH
# =========================================================

print("\n[2/9] Preparing delivered orders...")

delivered = orders[orders["status"] == "DELIVERED"].copy()

delivered = delivered[delivered["created_at_ist"] >= LAUNCH_DATE].copy()

delivered["period"] = delivered["created_at_ist"].dt.hour.map(
    lambda hour: "Night" if 0 <= hour <= 3 else "Day"
)

delivered["is_night"] = delivered["period"] == "Night"

delivered["is_on_time"] = (
    delivered["delivered_minutes"] <= delivered["promised_minutes"]
)

print(f"Delivered orders since launch: {len(delivered):,}")


# =========================================================
# 5. REFUND MAPPING
# =========================================================

print("\n[3/9] Mapping refunds to original orders...")

# Get ALL clean delivered orders, including pre-launch orders.
all_clean_delivered = orders[orders["status"] == "DELIVERED"].copy()

# Determine original order's day/night period.
all_clean_delivered["original_period"] = all_clean_delivered[
    "created_at_ist"
].dt.hour.map(lambda hour: "Night" if 0 <= hour <= 3 else "Day")

# Build a lookup with uniquely named columns.
original_lookup = all_clean_delivered[
    [
        "order_id",
        "city",
        "created_at_ist",
        "original_period",
    ]
].rename(
    columns={
        "order_id": "original_order_id",
        "city": "original_city",
        "created_at_ist": "original_created_at_ist",
    }
)

# Load refund transactions.
refunds = orders[orders["status"] == "REFUNDED"].copy()

refunds["original_order_id"] = (
    refunds["order_id"].astype(str).str.replace(r"-R$", "", regex=True)
)

# Map refunds to their original delivered orders.
refunds = refunds.merge(
    original_lookup,
    on="original_order_id",
    how="left",
    validate="many_to_one",
    indicator=True,
)

unmatched_refunds = int((refunds["_merge"] != "both").sum())

print(f"Total refund records: {len(refunds):,}")
print(f"Unmatched refund records: {unmatched_refunds:,}")

if unmatched_refunds > 0:
    print("Sample unmatched refund IDs:")
    print(
        refunds.loc[refunds["_merge"] != "both", ["order_id", "original_order_id"]]
        .head(10)
        .to_string(index=False)
    )

    raise ValueError(
        "Some refund records could not be mapped to "
        "clean delivered orders. Investigate before continuing."
    )

# Keep refunds whose ORIGINAL orders were placed since launch.
refunds = refunds[refunds["original_created_at_ist"] >= LAUNCH_DATE].copy()

# Raw refund GMV is negative.
refunds["refund_gmv_signed"] = pd.to_numeric(
    refunds["gmv"],
    errors="coerce",
).fillna(0)

# Positive refunded amount for refund-rate calculations.
refunds["refunded_gmv"] = -refunds["refund_gmv_signed"]

if (refunds["refunded_gmv"] < 0).any():
    raise ValueError("Unexpected positive refund GMV found.")

print("Refund records linked to original orders since launch: " f"{len(refunds):,}")

print("Refunded GMV since launch: " f"₹{refunds['refunded_gmv'].sum():,.2f}")


# =========================================================
# 6. Q2 - NET GMV BY CITY
# =========================================================

print("\n[4/9] Calculating net GMV by city...")

city_delivered = delivered.groupby("city", as_index=False).agg(
    delivered_gmv=("gmv", "sum"),
    delivered_orders=("order_id", "nunique"),
)

city_refunds = (
    refunds.groupby("original_city", as_index=False)
    .agg(
        refund_gmv=("refund_gmv_signed", "sum"),
        refund_rows=("order_id", "count"),
    )
    .rename(columns={"original_city": "city"})
)

net_gmv_by_city = city_delivered.merge(
    city_refunds,
    on="city",
    how="left",
)

net_gmv_by_city["refund_gmv"] = net_gmv_by_city["refund_gmv"].fillna(0)

net_gmv_by_city["refund_rows"] = net_gmv_by_city["refund_rows"].fillna(0).astype(int)

net_gmv_by_city["net_gmv"] = (
    net_gmv_by_city["delivered_gmv"] + net_gmv_by_city["refund_gmv"]
)

net_gmv_by_city = net_gmv_by_city.sort_values(
    "net_gmv",
    ascending=False,
).reset_index(drop=True)

net_gmv_by_city["rank"] = (
    net_gmv_by_city["net_gmv"].rank(method="min", ascending=False).astype(int)
)

save_csv(
    net_gmv_by_city,
    "net_gmv_by_city.csv",
)


# =========================================================
# 7. Q5 - ON-TIME DELIVERY BY PERIOD
# =========================================================

print("\n[5/9] Calculating on-time delivery...")

on_time_by_period = delivered.groupby("period", as_index=False).agg(
    total_orders=("order_id", "nunique"),
    on_time_orders=("is_on_time", "sum"),
)

on_time_by_period["late_orders"] = (
    on_time_by_period["total_orders"] - on_time_by_period["on_time_orders"]
)

on_time_by_period["on_time_percentage"] = (
    on_time_by_period["on_time_orders"] / on_time_by_period["total_orders"] * 100
)

save_csv(
    on_time_by_period,
    "on_time_by_period.csv",
)


# =========================================================
# 8. Q8 - NIGHT REPEAT CUSTOMER RATE
# =========================================================

print("\n[6/9] Calculating night repeat rate...")

night_orders = delivered[delivered["is_night"]].copy()

night_orders_per_customer = night_orders.groupby("customer_id")["order_id"].nunique()

night_customers = len(night_orders_per_customer)

repeat_night_customers = int((night_orders_per_customer >= 2).sum())

night_repeat_rate = percentage(
    repeat_night_customers,
    night_customers,
)

night_repeat_output = pd.DataFrame(
    [
        {
            "night_customers": night_customers,
            "repeat_night_customers": repeat_night_customers,
            "single_night_order_customers": (night_customers - repeat_night_customers),
            "night_repeat_rate_percentage": night_repeat_rate,
        }
    ]
)

save_csv(
    night_repeat_output,
    "night_repeat_rate.csv",
)


# =========================================================
# 9. Q9 - REFUND RATE BY PERIOD
# =========================================================

print("\n[7/9] Calculating refund rate...")

refunds_by_period = (
    refunds.groupby("original_period", as_index=False)
    .agg(
        refunded_gmv=("refunded_gmv", "sum"),
        refund_rows=("order_id", "count"),
    )
    .rename(columns={"original_period": "period"})
)

delivered_gmv_by_period = delivered.groupby("period", as_index=False).agg(
    delivered_gmv=("gmv", "sum"),
)

refund_rate_by_period = delivered_gmv_by_period.merge(
    refunds_by_period,
    on="period",
    how="left",
)

refund_rate_by_period["refunded_gmv"] = refund_rate_by_period["refunded_gmv"].fillna(0)

refund_rate_by_period["refund_rows"] = (
    refund_rate_by_period["refund_rows"].fillna(0).astype(int)
)

refund_rate_by_period["refund_rate_percentage"] = (
    refund_rate_by_period["refunded_gmv"] / refund_rate_by_period["delivered_gmv"] * 100
)

save_csv(
    refund_rate_by_period,
    "refund_rate_by_period.csv",
)


# =========================================================
# 10. Q12 - EXPERIMENT ANALYSIS
# =========================================================

print("\n[8/9] Calculating experiment results...")

assignments = pd.read_csv(ASSIGNMENTS_FILE)

assignments["assigned_at_ist"] = assignments["assigned_at"].apply(to_ist_naive)

assignments["experiment_group"] = (
    assignments["experiment_group"].astype(str).str.strip().str.lower()
)

if assignments["customer_id"].duplicated().any():
    raise ValueError("Duplicate customer assignments found.")

if assignments["assigned_at_ist"].isna().any():
    raise ValueError("Missing experiment assignment dates found.")

valid_groups = {
    "free_delivery",
    "control",
}

unexpected_groups = set(assignments["experiment_group"].unique()) - valid_groups

if unexpected_groups:
    raise ValueError(f"Unexpected experiment groups: {unexpected_groups}")

# Assignment dates have day-level precision.
# Interpret 2026-09-28 as midnight IST.
eligible_night_orders = night_orders.merge(
    assignments[
        [
            "customer_id",
            "experiment_group",
            "assigned_at_ist",
        ]
    ],
    on="customer_id",
    how="inner",
)

eligible_night_orders = eligible_night_orders[
    eligible_night_orders["created_at_ist"] >= eligible_night_orders["assigned_at_ist"]
].copy()

assigned_users = (
    assignments.groupby("experiment_group")["customer_id"]
    .nunique()
    .rename("assigned_users")
)

night_order_counts = (
    eligible_night_orders.groupby("experiment_group")["order_id"]
    .nunique()
    .rename("night_orders")
)

experiment_results = (
    pd.concat(
        [
            assigned_users,
            night_order_counts,
        ],
        axis=1,
    )
    .fillna(0)
    .reset_index()
)

experiment_results["assigned_users"] = experiment_results["assigned_users"].astype(int)

experiment_results["night_orders"] = experiment_results["night_orders"].astype(int)

experiment_results["night_orders_per_assigned_user"] = (
    experiment_results["night_orders"] / experiment_results["assigned_users"]
)

experiment_results["experiment_group"] = experiment_results["experiment_group"].replace(
    {
        "free_delivery": "Free delivery",
        "control": "Control",
    }
)

rates = experiment_results.set_index("experiment_group")[
    "night_orders_per_assigned_user"
]

control_rate = rates.get("Control", 0)
treatment_rate = rates.get("Free delivery", 0)

lift_percentage = (
    ((treatment_rate / control_rate) - 1) * 100 if control_rate > 0 else 0.0
)

experiment_results["lift_vs_control_percentage"] = 0.0

experiment_results.loc[
    experiment_results["experiment_group"] == "Free delivery",
    "lift_vs_control_percentage",
] = lift_percentage

save_csv(
    experiment_results,
    "experiment_results.csv",
)


# =========================================================
# 11. CONSOLIDATED BUSINESS ANSWERS
# =========================================================

print("\n[9/9] Building consolidated business answers...")

# Q1: All 16 weeks.
all_time_delivered = orders[orders["status"] == "DELIVERED"]

# Q3: Night share.
night_order_count = int(delivered["is_night"].sum())

total_launch_orders = len(delivered)

night_share = percentage(
    night_order_count,
    total_launch_orders,
)

# Load actual Phase 2 output files.
phase2_day_night = pd.read_csv(OUTPUTS / "day_night_unit_economics.csv")

phase2_city = pd.read_csv(OUTPUTS / "night_contribution_by_city.csv")

# Validate expected Phase 2 schema.
required_day_night = {
    "period",
    "aov",
    "contribution_per_order",
}

required_city = {
    "city",
    "contribution_per_night_order",
}

if not required_day_night.issubset(phase2_day_night.columns):
    raise ValueError(
        "Unexpected Phase 2 day/night columns: " f"{phase2_day_night.columns.tolist()}"
    )

if not required_city.issubset(phase2_city.columns):
    raise ValueError(
        "Unexpected Phase 2 city columns: " f"{phase2_city.columns.tolist()}"
    )

aov_lookup = phase2_day_night.set_index("period")["aov"]

cm_lookup = phase2_day_night.set_index("period")["contribution_per_order"]

worst_city_row = phase2_city.sort_values("contribution_per_night_order").iloc[0]

# Count explicit UTC timestamp markers in raw records.
utc_timestamp_rows = int(
    raw_orders["created_at"]
    .astype(str)
    .str.contains(
        r"(?:Z|[+-]00:00)$",
        regex=True,
    )
    .sum()
)

answers = [
    {
        "question": "Q1",
        "business_question": "How many clean delivered orders were there across all 16 weeks?",
        "answer": int(len(all_time_delivered)),
        "unit": "orders",
        "methodology": "Delivered orders after exact duplicate removal, order ID deduplication and test-order exclusion.",
    },
    {
        "question": "Q2",
        "business_question": "What was net GMV by city since launch?",
        "answer": "See net_gmv_by_city.csv",
        "unit": "INR",
        "methodology": "Delivered GMV plus signed refunds linked to original delivered orders since launch.",
    },
    {
        "question": "Q3",
        "business_question": "What share of orders since launch were night orders?",
        "answer": round(night_share, 2),
        "unit": "%",
        "methodology": "Delivered orders from 00:00 to 03:59 IST divided by all delivered orders since launch.",
    },
    {
        "question": "Q4",
        "business_question": "What was AOV for night versus day orders?",
        "answer": (
            f"Day: Rs {aov_lookup['Day']:.2f}; " f"Night: Rs {aov_lookup['Night']:.2f}"
        ),
        "unit": "INR/order",
        "methodology": "GMV divided by delivered order count.",
    },
    {
        "question": "Q5",
        "business_question": "What was on-time delivery percentage for night versus day?",
        "answer": "See on_time_by_period.csv",
        "unit": "%",
        "methodology": "Delivered orders with delivered minutes less than or equal to promised minutes.",
    },
    {
        "question": "Q6",
        "business_question": "What was contribution margin per order for night versus day?",
        "answer": (
            f"Day: Rs {cm_lookup['Day']:.2f}; " f"Night: Rs {cm_lookup['Night']:.2f}"
        ),
        "unit": "INR/order",
        "methodology": "Phase 2 contribution margin after discounts, rider cost, packaging and allocated store costs.",
    },
    {
        "question": "Q7",
        "business_question": "Which city had the most negative contribution margin per night order?",
        "answer": (
            f"{worst_city_row['city']}: "
            f"Rs {worst_city_row['contribution_per_night_order']:.2f}"
        ),
        "unit": "INR/night order",
        "methodology": "City with the lowest Phase 2 night contribution margin per order.",
    },
    {
        "question": "Q8",
        "business_question": "What was the night repeat customer rate?",
        "answer": round(night_repeat_rate, 2),
        "unit": "%",
        "methodology": "Customers with at least two distinct delivered night orders divided by customers with at least one delivered night order.",
    },
    {
        "question": "Q9",
        "business_question": "What was refunded GMV as a percentage of delivered GMV for night versus day?",
        "answer": "See refund_rate_by_period.csv",
        "unit": "%",
        "methodology": "Absolute refund GMV linked to original delivered orders divided by delivered GMV, classified by original order period.",
    },
    {
        "question": "Q10",
        "business_question": "How many duplicate order rows were removed?",
        "answer": total_duplicate_rows_removed,
        "unit": "rows",
        "methodology": (
            f"Total duplicate surplus rows removed: "
            f"{exact_duplicate_rows:,} exact duplicate rows plus "
            f"{repeated_order_id_rows:,} repeated-order-ID surplus rows."
        ),
    },
    {
        "question": "Q11",
        "business_question": "How many raw rows had UTC timestamps?",
        "answer": utc_timestamp_rows,
        "unit": "rows",
        "methodology": "Raw created_at values explicitly ending in Z or +00:00.",
    },
    {
        "question": "Q12",
        "business_question": "How many night orders per assigned user did free delivery generate versus control?",
        "answer": "See experiment_results.csv",
        "unit": "night orders/assigned user",
        "methodology": "Eligible delivered night orders after assignment divided by assigned users. Assignment dates interpreted as midnight IST.",
    },
]

answers_df = pd.DataFrame(answers)

save_csv(
    answers_df,
    "business_questions_answers.csv",
)


# =========================================================
# 12. FINAL OUTPUT SUMMARY
# =========================================================

print("\n" + "=" * 65)
print("PHASE 3 EXECUTION COMPLETE")
print("=" * 65)

print("\nNET GMV BY CITY")
print(net_gmv_by_city.to_string(index=False))

print("\nON-TIME DELIVERY")
print(on_time_by_period.to_string(index=False))

print("\nNIGHT REPEAT RATE")
print(night_repeat_output.to_string(index=False))

print("\nREFUND RATE")
print(refund_rate_by_period.to_string(index=False))

print("\nEXPERIMENT RESULTS")
print(experiment_results.to_string(index=False))

print("\nBUSINESS QUESTION ANSWERS")
print(answers_df.to_string(index=False))

print("\nGenerated files:")
print("1. business_questions_answers.csv")
print("2. net_gmv_by_city.csv")
print("3. on_time_by_period.csv")
print("4. night_repeat_rate.csv")
print("5. refund_rate_by_period.csv")
print("6. experiment_results.csv")

print("\nNext step: validate all six output files.")