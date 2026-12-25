from pathlib import Path
import json
import sys

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]

RAW_DIR = PROJECT_ROOT / "data" / "raw"
OUTPUT_DIR = PROJECT_ROOT / "outputs"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

ORDERS_FILE = RAW_DIR / "orders.csv"
STORES_FILE = RAW_DIR / "stores.csv"
COST_SHEET_FILE = RAW_DIR / "cost_sheet.json"
RIDER_COST_FILE = RAW_DIR / "cost_rider_by_hour.csv"

LAUNCH_DATE = pd.Timestamp("2026-09-28").date()
TIMEZONE = "Asia/Kolkata"

required_files = [
    ORDERS_FILE,
    STORES_FILE,
    COST_SHEET_FILE,
    RIDER_COST_FILE,
]

missing_files = [str(path) for path in required_files if not path.exists()]

if missing_files:
    raise FileNotFoundError(
        "The following required files are missing:\n"
        + "\n".join(missing_files)
        + "\n\nCheck that the original CSV and JSON files are in data/raw/."
    )

print("Loading source files...")

orders = pd.read_csv(ORDERS_FILE)
stores = pd.read_csv(STORES_FILE)
rider_costs = pd.read_csv(RIDER_COST_FILE)

with open(COST_SHEET_FILE, "r", encoding="utf-8") as file:
    cost_sheet = json.load(file)

print(f"Raw order rows: {len(orders):,}")
print(f"Store rows: {len(stores):,}")

required_order_columns = [
    "order_id",
    "customer_id",
    "store_id",
    "rider_id",
    "city",
    "created_at",
    "source_system",
    "status",
    "gmv",
    "discount",
    "delivery_fee",
    "promo_code",
    "promised_minutes",
    "delivered_minutes",
    "is_test",
]

required_store_columns = [
    "store_id",
    "city",
    "night_enabled",
]

missing_order_columns = [
    column for column in required_order_columns if column not in orders.columns
]

missing_store_columns = [
    column for column in required_store_columns if column not in stores.columns
]

if missing_order_columns:
    raise ValueError(f"Missing order columns: {missing_order_columns}")

if missing_store_columns:
    raise ValueError(f"Missing store columns: {missing_store_columns}")

CITY_ALIASES = {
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


def canonical_city(value):
    """Standardize city spelling, aliases, and whitespace."""

    if pd.isna(value):
        return np.nan

    cleaned = str(value).strip().casefold()

    return CITY_ALIASES.get(cleaned, cleaned.title())


orders["city"] = orders["city"].apply(canonical_city)
stores["city"] = stores["city"].apply(canonical_city)


def to_ist(value):
    """
    Convert timestamps to Asia/Kolkata.

    Timestamps containing timezone information are converted.
    Naive timestamps are assumed to already represent IST.
    """

    if pd.isna(value):
        return pd.NaT

    timestamp = pd.Timestamp(value)

    if timestamp.tzinfo is None:
        timestamp = timestamp.tz_localize(TIMEZONE)
    else:
        timestamp = timestamp.tz_convert(TIMEZONE)

    return timestamp


orders["created_at_ist"] = pd.Series(
    [to_ist(value) for value in orders["created_at"]],
    index=orders.index,
)

if orders["created_at_ist"].isna().any():
    bad_count = int(orders["created_at_ist"].isna().sum())

    raise ValueError(f"{bad_count:,} orders have invalid or missing timestamps.")

raw_row_count = len(orders)

exact_duplicate_rows = int(orders.duplicated(keep="first").sum())

repeated_order_rows = int(orders.duplicated(subset=["order_id"], keep="first").sum())

repeated_order_ids = int(
    orders.loc[orders.duplicated(subset=["order_id"], keep=False), "order_id"].nunique()
)

print("\nDuplicate audit")
print("------------------------------")
print(f"Exact duplicate rows: {exact_duplicate_rows:,}")
print(f"Repeated order ID surplus rows: {repeated_order_rows:,}")
print(f"Distinct repeated order IDs: {repeated_order_ids:,}")

orders["city_normalized"] = orders["city"].apply(canonical_city)

orders["status_normalized"] = orders["status"].astype("string").str.strip().str.upper()

critical_columns = [
    "customer_id",
    "store_id",
    "rider_id",
    "status_normalized",
    "gmv",
    "discount",
    "delivery_fee",
    "promo_code",
    "promised_minutes",
    "delivered_minutes",
    "is_test",
]

comparison_columns = [
    "created_at_ist",
    "city_normalized",
] + critical_columns

duplicate_rows = orders[orders.duplicated(subset=["order_id"], keep=False)].copy()

conflict_records = []

for order_id, group in duplicate_rows.groupby("order_id"):

    conflicting_fields = []

    for column in comparison_columns:

        if group[column].nunique(dropna=False) > 1:
            conflicting_fields.append(column)

    if conflicting_fields:
        conflict_records.append(
            {
                "order_id": order_id,
                "conflicting_fields": ", ".join(conflicting_fields),
                "source_systems": ", ".join(
                    sorted(group["source_system"].dropna().astype(str).unique())
                ),
                "raw_rows": len(group),
            }
        )


conflict_report = pd.DataFrame(
    conflict_records,
    columns=[
        "order_id",
        "conflicting_fields",
        "source_systems",
        "raw_rows",
    ],
)

conflict_report.to_csv(
    OUTPUT_DIR / "duplicate_order_conflicts.csv",
    index=False,
)

print(f"Repeated order IDs with actual field conflicts: " f"{len(conflict_report):,}")

if not conflict_report.empty:

    print("\nSTOP: Some repeated order IDs have conflicting business fields.")

    print(f"Review: {OUTPUT_DIR / 'duplicate_order_conflicts.csv'}")

    raise ValueError(
        "Duplicate conflicts detected. Do not automatically remove "
        "these records until the conflicts have been investigated."
    )

# All repeated order IDs have passed the business-field comparison.
# Prefer the app record when both app and legacy_pos records exist.

source_priority = {
    "legacy_pos": 0,
    "app": 1,
}

orders["source_priority"] = (
    orders["source_system"]
    .astype("string")
    .str.strip()
    .str.lower()
    .map(source_priority)
    .fillna(0)
)

orders = (
    orders.sort_values(
        by=["source_priority"],
        ascending=True,
        kind="stable",
    )
    .drop_duplicates(
        subset=["order_id"],
        keep="last",
    )
    .copy()
)

orders.drop(
    columns=[
        "city_normalized",
        "status_normalized",
        "source_priority",
    ],
    inplace=True,
)

orders.reset_index(drop=True, inplace=True)

print(f"Rows after order ID deduplication: {len(orders):,}")


# Convert numeric fields.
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

# Financial fields must be present for unit economics.
financial_columns = [
    "gmv",
    "discount",
    "delivery_fee",
]

missing_financial = orders[financial_columns].isna().sum()

if missing_financial.any():
    print("\nMissing financial values:")
    print(missing_financial[missing_financial > 0])

    raise ValueError(
        "Missing financial values detected. "
        "Investigate before calculating unit economics."
    )

# Delivery-time fields are allowed to be missing at this stage.
# They will be audited separately for delivered orders.
print("\nMissing delivery-time values:")
print(orders[["promised_minutes", "delivered_minutes"]].isna().sum())


def to_bool(value):
    """Convert common CSV boolean representations to bool."""

    if isinstance(value, (bool, np.bool_)):
        return bool(value)

    if pd.isna(value):
        return False

    return str(value).strip().lower() in {
        "true",
        "1",
        "yes",
        "y",
    }


orders["is_test"] = orders["is_test"].apply(to_bool)
stores["night_enabled"] = stores["night_enabled"].apply(to_bool)

orders["status_clean"] = orders["status"].astype("string").str.strip().str.upper()

orders_before_test_filter = len(orders)

orders = orders.loc[~orders["is_test"]].copy()

test_orders_removed = orders_before_test_filter - len(orders)

delivered = orders.loc[orders["status_clean"].eq("DELIVERED")].copy()

print("\nCleaning summary")
print("------------------------------")
print(f"Test orders removed: {test_orders_removed:,}")
print(f"Clean delivered orders: {len(delivered):,}")

delivered["order_date"] = delivered["created_at_ist"].dt.date

delivered["hour"] = delivered["created_at_ist"].dt.hour

delivered["is_night"] = delivered["hour"].between(0, 3)

delivered["period"] = np.where(
    delivered["is_night"],
    "Night",
    "Day",
)

delivered["hour_band"] = pd.cut(
    delivered["hour"],
    bins=[-1, 3, 5, 11, 17, 21, 23],
    labels=[
        "00-03",
        "04-05",
        "06-11",
        "12-17",
        "18-21",
        "22-23",
    ],
).astype(str)

since_launch = delivered.loc[delivered["order_date"] >= LAUNCH_DATE].copy()

if since_launch.empty:
    raise ValueError("No delivered orders were found on or after the launch date.")

print(f"Delivered orders since launch: {len(since_launch):,}")

# Detect the hour and rider-cost columns rather than assuming
# a single exact naming convention.

rider_cost_columns = rider_costs.columns.tolist()

hour_candidates = [
    column
    for column in rider_cost_columns
    if column.strip().lower() in {"hour", "order_hour"}
]

cost_candidates = [
    column for column in rider_cost_columns if "cost" in column.strip().lower()
]

if not hour_candidates or not cost_candidates:
    raise ValueError(
        "Could not identify the hour and rider-cost columns in "
        f"{RIDER_COST_FILE}. Found columns: {rider_cost_columns}"
    )

hour_column = hour_candidates[0]
rider_cost_column = cost_candidates[0]

rider_costs[hour_column] = pd.to_numeric(
    rider_costs[hour_column],
    errors="coerce",
)

rider_costs[rider_cost_column] = pd.to_numeric(
    rider_costs[rider_cost_column],
    errors="coerce",
)

rider_costs = rider_costs.dropna(subset=[hour_column, rider_cost_column])

rider_cost_lookup = rider_costs.set_index(hour_column)[rider_cost_column].to_dict()

since_launch["rider_cost"] = since_launch["hour"].map(rider_cost_lookup)

if since_launch["rider_cost"].isna().any():
    missing_hours = sorted(
        since_launch.loc[
            since_launch["rider_cost"].isna(),
            "hour",
        ]
        .unique()
        .tolist()
    )

    raise ValueError(f"Missing rider-cost assumptions for hours: {missing_hours}")

gross_margin_rate = float(cost_sheet["gross_margin_on_goods"])

packaging_cost = float(cost_sheet["packaging_cost_per_order"])

night_store_cost = float(cost_sheet["night_store_cost_per_store_per_night_inr"])

# Net revenue:
# Gross margin on goods after discount + delivery fee.

since_launch["net_revenue"] = (
    gross_margin_rate * (since_launch["gmv"] - since_launch["discount"])
    + since_launch["delivery_fee"]
)

since_launch["contribution_before_store_cost"] = (
    since_launch["net_revenue"] - since_launch["rider_cost"] - packaging_cost
)

enabled_stores = stores.loc[stores["night_enabled"]].copy()

if enabled_stores.empty:
    raise ValueError("No night-enabled stores were found in stores.csv.")

enabled_stores = enabled_stores[["store_id", "city"]].drop_duplicates(
    subset=["store_id"]
)

first_night_date = LAUNCH_DATE

last_night_date = since_launch["order_date"].max()

calendar_dates = pd.date_range(
    start=first_night_date,
    end=last_night_date,
    freq="D",
).date

store_nights = (
    enabled_stores.assign(_key=1)
    .merge(
        pd.DataFrame(
            {
                "night_date": calendar_dates,
                "_key": 1,
            }
        ),
        on="_key",
    )
    .drop(columns="_key")
)

# Count delivered night orders for every enabled store-night.
night_order_counts = (
    since_launch.loc[since_launch["is_night"]]
    .groupby(
        ["store_id", "order_date"],
        as_index=False,
    )
    .agg(delivered_night_orders=("order_id", "nunique"))
    .rename(columns={"order_date": "night_date"})
)

store_nights = store_nights.merge(
    night_order_counts,
    on=["store_id", "night_date"],
    how="left",
)

store_nights["delivered_night_orders"] = (
    store_nights["delivered_night_orders"].fillna(0).astype(int)
)

store_nights["fixed_store_cost"] = night_store_cost

# Allocation is for order-level reporting only.
# Zero-order store-nights retain their full fixed cost.

store_nights["allocated_cost_per_delivered_order"] = np.where(
    store_nights["delivered_night_orders"] > 0,
    (store_nights["fixed_store_cost"] / store_nights["delivered_night_orders"]),
    0.0,
)

store_nights["unallocated_zero_order_cost"] = np.where(
    store_nights["delivered_night_orders"] == 0,
    store_nights["fixed_store_cost"],
    0.0,
)

store_nights.to_csv(
    OUTPUT_DIR / "store_night_cost_allocation.csv",
    index=False,
)

total_fixed_night_store_cost = float(store_nights["fixed_store_cost"].sum())

zero_order_store_night_count = int((store_nights["delivered_night_orders"] == 0).sum())

zero_order_store_night_cost = float(store_nights["unallocated_zero_order_cost"].sum())

print("\nNight store-cost audit")
print("------------------------------")
print(f"Night-enabled stores: {len(enabled_stores):,}")
print(f"Store-nights in cost grid: {len(store_nights):,}")
print(f"Zero-order store-nights: {zero_order_store_night_count:,}")
print(f"Total fixed night store cost: " f"₹{total_fixed_night_store_cost:,.2f}")
print(f"Cost from zero-order store-nights: " f"₹{zero_order_store_night_cost:,.2f}")

store_cost_lookup = store_nights[
    [
        "store_id",
        "night_date",
        "allocated_cost_per_delivered_order",
    ]
].copy()

since_launch = since_launch.merge(
    store_cost_lookup,
    left_on=["store_id", "order_date"],
    right_on=["store_id", "night_date"],
    how="left",
)

# CRITICAL:
# Day orders must never receive a night-store cost allocation.

since_launch["store_cost_per_order"] = np.where(
    since_launch["is_night"],
    since_launch["allocated_cost_per_delivered_order"].fillna(0),
    0.0,
)

since_launch.drop(
    columns=[
        "night_date",
        "allocated_cost_per_delivered_order",
    ],
    inplace=True,
)

since_launch["contribution_before_zero_order_cost"] = (
    since_launch["contribution_before_store_cost"]
    - since_launch["store_cost_per_order"]
)

fixed_cost_by_city = store_nights.groupby("city", as_index=False).agg(
    total_fixed_store_cost=("fixed_store_cost", "sum"),
    zero_order_store_cost=("unallocated_zero_order_cost", "sum"),
)

# Order-level contribution already includes the store-cost
# allocation for orders in each store-night.
#
# Therefore, only fixed costs from zero-order store-nights
# should be deducted again.

fixed_cost_by_city["additional_fixed_cost_to_subtract"] = fixed_cost_by_city[
    "zero_order_store_cost"
]

city_hour = since_launch.groupby(
    ["city", "hour_band", "period"],
    observed=True,
    as_index=False,
).agg(
    orders=("order_id", "nunique"),
    gmv=("gmv", "sum"),
    discounts=("discount", "sum"),
    delivery_fees=("delivery_fee", "sum"),
    net_revenue=("net_revenue", "sum"),
    rider_cost=("rider_cost", "sum"),
    packaging_cost=("order_id", "count"),
    allocated_store_cost=("store_cost_per_order", "sum"),
    contribution_before_zero_order_cost=(
        "contribution_before_zero_order_cost",
        "sum",
    ),
)

city_hour["packaging_cost"] = city_hour["packaging_cost"] * packaging_cost

city_hour = city_hour.merge(
    fixed_cost_by_city[
        [
            "city",
            "additional_fixed_cost_to_subtract",
            "total_fixed_store_cost",
            "zero_order_store_cost",
        ]
    ],
    on="city",
    how="left",
)

city_hour["additional_fixed_cost_to_subtract"] = city_hour[
    "additional_fixed_cost_to_subtract"
].fillna(0)

# Only night rows receive the additional fixed-cost adjustment.
city_hour["additional_fixed_cost_to_subtract"] = np.where(
    city_hour["period"].eq("Night"),
    city_hour["additional_fixed_cost_to_subtract"],
    0.0,
)

city_hour["contribution_margin"] = (
    city_hour["contribution_before_zero_order_cost"]
    - city_hour["additional_fixed_cost_to_subtract"]
)

city_hour["contribution_per_order"] = (
    city_hour["contribution_margin"] / city_hour["orders"]
)

city_hour["aov"] = city_hour["gmv"] / city_hour["orders"]

city_hour.to_csv(
    OUTPUT_DIR / "unit_economics_by_city_hour.csv",
    index=False,
)

day_night = since_launch.groupby("period", as_index=False).agg(
    orders=("order_id", "nunique"),
    gmv=("gmv", "sum"),
    discounts=("discount", "sum"),
    delivery_fees=("delivery_fee", "sum"),
    net_revenue=("net_revenue", "sum"),
    rider_cost=("rider_cost", "sum"),
    packaging_cost=("order_id", "count"),
    allocated_store_cost=("store_cost_per_order", "sum"),
    contribution_before_zero_order_cost=(
        "contribution_before_zero_order_cost",
        "sum",
    ),
)

day_night["packaging_cost"] = day_night["packaging_cost"] * packaging_cost

# Add all night-enabled store costs to the Night period.
# Day receives no night-store fixed cost.

day_night["additional_fixed_cost_to_subtract"] = np.where(
    day_night["period"].eq("Night"),
    (total_fixed_night_store_cost - day_night["allocated_store_cost"]),
    0.0,
)

day_night["contribution_margin"] = (
    day_night["contribution_before_zero_order_cost"]
    - day_night["additional_fixed_cost_to_subtract"]
)

day_night["contribution_per_order"] = (
    day_night["contribution_margin"] / day_night["orders"]
)

day_night["aov"] = day_night["gmv"] / day_night["orders"]

day_night.to_csv(
    OUTPUT_DIR / "day_night_unit_economics.csv",
    index=False,
)

night_orders = since_launch.loc[since_launch["is_night"]].copy()

night_city = night_orders.groupby("city", as_index=False).agg(
    night_orders=("order_id", "nunique"),
    gmv=("gmv", "sum"),
    net_revenue=("net_revenue", "sum"),
    rider_cost=("rider_cost", "sum"),
    packaging_cost=("order_id", "count"),
    allocated_store_cost=("store_cost_per_order", "sum"),
    contribution_before_zero_order_cost=(
        "contribution_before_zero_order_cost",
        "sum",
    ),
)

night_city["packaging_cost"] = night_city["packaging_cost"] * packaging_cost

night_city = night_city.merge(
    fixed_cost_by_city[
        [
            "city",
            "total_fixed_store_cost",
            "zero_order_store_cost",
            "additional_fixed_cost_to_subtract",
        ]
    ],
    on="city",
    how="left",
)

night_city["total_fixed_store_cost"] = night_city["total_fixed_store_cost"].fillna(0)

night_city["additional_fixed_cost_to_subtract"] = night_city[
    "additional_fixed_cost_to_subtract"
].fillna(0)

night_city["contribution_margin"] = (
    night_city["contribution_before_zero_order_cost"]
    - night_city["additional_fixed_cost_to_subtract"]
)

night_city["contribution_per_night_order"] = (
    night_city["contribution_margin"] / night_city["night_orders"]
)

night_city = night_city.sort_values(
    "contribution_per_night_order",
    ascending=True,
)

night_city.to_csv(
    OUTPUT_DIR / "night_contribution_by_city.csv",
    index=False,
)

# Day orders must have zero night-store cost allocation.

day_store_cost = float(
    since_launch.loc[
        ~since_launch["is_night"],
        "store_cost_per_order",
    ].sum()
)

if not np.isclose(day_store_cost, 0.0):
    raise AssertionError("Day orders have incorrectly received night-store costs.")

# All allocated night costs plus zero-order costs must equal
# the full fixed night-store cost pool.

allocated_night_cost = float(night_orders["store_cost_per_order"].sum())

reconciled_store_cost = allocated_night_cost + zero_order_store_night_cost

if not np.isclose(
    reconciled_store_cost,
    total_fixed_night_store_cost,
    atol=0.01,
):
    raise AssertionError(
        "Night store-cost allocation does not reconcile to "
        "the full fixed store-cost pool."
    )

# Night and day order counts must reconcile to total delivered orders.

if int(day_night["orders"].sum()) != int(since_launch["order_id"].nunique()):
    raise AssertionError("Day/night order counts do not reconcile.")

since_launch.to_csv(
    PROCESSED_DIR / "delivered_orders_since_launch.csv",
    index=False,
)

summary = {
    "raw_order_rows": int(raw_row_count),
    "exact_duplicate_rows": int(exact_duplicate_rows),
    "repeated_order_id_surplus_rows": int(repeated_order_rows),
    "distinct_repeated_order_ids": int(repeated_order_ids),
    "duplicate_conflict_ids": int(len(conflict_report)),
    "rows_after_deduplication_before_test_filter": int(orders_before_test_filter),
    "rows_after_test_filter": int(len(orders)),
    "test_orders_removed": int(test_orders_removed),
    "clean_delivered_orders_since_launch": int(since_launch["order_id"].nunique()),
    "night_orders_since_launch": int(night_orders["order_id"].nunique()),
    "day_orders_since_launch": int(
        since_launch.loc[
            ~since_launch["is_night"],
            "order_id",
        ].nunique()
    ),
    "night_enabled_stores": int(len(enabled_stores)),
    "store_nights_in_cost_grid": int(len(store_nights)),
    "zero_order_store_nights": int(zero_order_store_night_count),
    "total_fixed_night_store_cost_inr": round(
        total_fixed_night_store_cost,
        2,
    ),
    "zero_order_store_night_cost_inr": round(
        zero_order_store_night_cost,
        2,
    ),
    "allocated_night_store_cost_inr": round(
        allocated_night_cost,
        2,
    ),
    "day_order_night_store_cost_inr": round(
        day_store_cost,
        2,
    ),
}

with open(
    OUTPUT_DIR / "unit_economics_run_summary.json",
    "w",
    encoding="utf-8",
) as file:
    json.dump(
        summary,
        file,
        indent=4,
    )

print("\n" + "=" * 65)
print("ZIP P T O NIGHT OWL — UNIT ECONOMICS")
print("=" * 65)

print("\nDAY VS NIGHT")
print(day_night.to_string(index=False))

print("\nNIGHT CONTRIBUTION BY CITY")
print(night_city.to_string(index=False))

print("\nCITY / HOUR-BAND UNIT ECONOMICS")
print(city_hour.to_string(index=False))

print("\nRECONCILIATION")
print("------------------------------")
print(f"Full fixed night store-cost pool: " f"₹{total_fixed_night_store_cost:,.2f}")
print(f"Allocated to delivered night orders: " f"₹{allocated_night_cost:,.2f}")
print(f"Zero-order store-night costs: " f"₹{zero_order_store_night_cost:,.2f}")
print(f"Night-store cost charged to day orders: " f"₹{day_store_cost:,.2f}")

print("\nOUTPUT FILES")
print("------------------------------")
print(f"{OUTPUT_DIR / 'duplicate_order_conflicts.csv'}")
print(f"{OUTPUT_DIR / 'store_night_cost_allocation.csv'}")
print(f"{OUTPUT_DIR / 'unit_economics_by_city_hour.csv'}")
print(f"{OUTPUT_DIR / 'day_night_unit_economics.csv'}")
print(f"{OUTPUT_DIR / 'night_contribution_by_city.csv'}")
print(f"{OUTPUT_DIR / 'unit_economics_run_summary.json'}")
print(f"{PROCESSED_DIR / 'delivered_orders_since_launch.csv'}")

print("\nUnit economics run completed successfully.")
