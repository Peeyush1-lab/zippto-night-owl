"""
Phase 1 — raw data inventory and quality audit.
Run from the repository root:
    python notebooks/01_data_audit.py

Assumptions from the supplied dataset README:
- `legacy_pos` timestamps with trailing Z are UTC.
- `app` timestamps without timezone information are IST.
- A repeated order_id is a duplicate representation of the same order.
- Refund rows (negative GMV, status REFUNDED) are retained as separate
  financial events and excluded from delivered-order counts.
"""
from pathlib import Path
import json
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "outputs"
PROCESSED = ROOT / "data" / "processed"
OUT.mkdir(parents=True, exist_ok=True)
PROCESSED.mkdir(parents=True, exist_ok=True)

required = ["orders.csv", "customers.csv", "stores.csv", "riders.csv",
            "experiment_assignment.csv", "cost_sheet.json",
            "cost_rider_by_hour.csv"]
missing = [name for name in required if not (RAW / name).exists()]
if missing:
    raise FileNotFoundError(
        f"Missing {missing}. Extract the competition ZIP directly into {RAW}"
    )

orders = pd.read_csv(RAW / "orders.csv")
customers = pd.read_csv(RAW / "customers.csv")
stores = pd.read_csv(RAW / "stores.csv")
riders = pd.read_csv(RAW / "riders.csv")
assignments = pd.read_csv(RAW / "experiment_assignment.csv")

# Preserve the raw count before any transformation.
raw_rows = len(orders)
utc_mask = orders["created_at"].astype(str).str.endswith("Z")
exact_duplicate_rows = int(orders.duplicated().sum())
city_whitespace_rows = int(orders["city"].astype(str).str.endswith(" ").sum())
duplicate_id_rows = int(orders["order_id"].duplicated(keep="first").sum())
duplicate_id_count = int(orders.loc[
    orders["order_id"].duplicated(keep=False), "order_id"
].nunique())

# Parse mixed timestamps into one canonical timezone-aware IST column.
def parse_to_ist(row):
    ts = pd.Timestamp(row["created_at"])
    if ts.tzinfo is None:
        return ts.tz_localize("Asia/Kolkata")
    return ts.tz_convert("Asia/Kolkata")

orders["created_at_ist"] = orders.apply(parse_to_ist, axis=1)

# Verify that repeated IDs refer to the same event after timezone conversion.
duplicate_groups = orders[orders["order_id"].duplicated(keep=False)]
timestamp_consistent_ids = int(
    (duplicate_groups.groupby("order_id")["created_at_ist"].nunique() == 1).sum()
)
duplicate_id_groups = int(duplicate_groups["order_id"].nunique())
if timestamp_consistent_ids != duplicate_id_groups:
    raise ValueError(
        "Some repeated order_ids have different normalized timestamps. "
        "Review duplicate groups before de-duplicating."
    )

# Prefer the app representation when both source systems contain the same
# event; otherwise keep the remaining row. Both timestamps normalize to IST.
orders["_source_preference"] = orders["source_system"].map(
    {"legacy_pos": 0, "app": 1}
).fillna(0)
orders = orders.sort_values(
    ["_source_preference"], kind="stable"
).drop_duplicates("order_id", keep="last").drop(columns="_source_preference")

city_map = {
    "bengaluru": "Bengaluru", "bangalore": "Bengaluru", "blr": "Bengaluru",
    "mumbai": "Mumbai", "bombay": "Mumbai",
    "gurugram": "Gurugram", "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad", "hyd": "Hyderabad",
}
orders["city_raw"] = orders["city"]
city_key = orders["city"].astype(str).str.strip().str.casefold()
unmapped_cities = sorted(set(city_key.dropna()) - set(city_map))
if unmapped_cities:
    raise ValueError(f"Unmapped city labels require review: {unmapped_cities}")
orders["city"] = city_key.map(city_map)

# Keep the full de-duplicated event table, including refunds and cancellations,
# so later analyses can reconcile gross sales and refunds.
orders["is_refund_row"] = orders["status"].eq("REFUNDED")
orders.to_csv(PROCESSED / "orders_deduplicated.csv", index=False)

# The cleaned delivered-order population excludes test orders.
delivered = orders[
    orders["status"].eq("DELIVERED") & ~orders["is_test"].astype(bool)
].copy()
delivered.to_csv(PROCESSED / "delivered_orders_clean.csv", index=False)

# Audit table: rows affected are explicitly defined per issue. Issues can
# overlap, so these counts must not be added together.
audit_rows = [
    ("Raw order rows", raw_rows, "Baseline", "No change; source rows loaded as supplied"),
    ("Rows stamped in UTC", int(utc_mask.sum()), "Timestamp normalization", "Convert trailing-Z timestamps from UTC to Asia/Kolkata; naive app timestamps are treated as IST"),
    ("Exact duplicate rows", exact_duplicate_rows, "Duplicate audit", "Subset of repeated order_id rows; one event retained per order_id"),
    ("Surplus rows from repeated order_id", duplicate_id_rows, "De-duplication", "Retain one row per order_id after verifying normalized timestamps match"),
    ("Raw city values with trailing whitespace", city_whitespace_rows, "City standardization", "Trim whitespace, normalize case and map aliases to four canonical cities"),
    ("Distinct order_id values repeated", duplicate_id_count, "De-duplication", "Repeated IDs represent duplicate event records"),
    ("Test-order rows before de-duplication", int(pd.read_csv(RAW / "orders.csv")["is_test"].sum()), "Test-order exclusion", "Exclude test orders from delivered-order analysis"),
    ("Test orders after de-duplication", int(orders["is_test"].sum()), "Test-order exclusion", "Exclude test orders from delivered-order analysis"),
    ("Refund rows after de-duplication", int(orders["status"].eq("REFUNDED").sum()), "Refund treatment", "Retain negative-GMV refund events for refund calculations; exclude from delivered-order denominator"),
    ("Cancelled rows after de-duplication", int(orders["status"].eq("CANCELLED").sum()), "Status filtering", "Exclude from delivered-order analysis"),
    ("Delivered rows after de-duplication, before test exclusion", int(orders["status"].eq("DELIVERED").sum()), "Status filtering", "Delivered status only"),
    ("Clean delivered orders", len(delivered), "Final analysis population", "Delivered status, unique order_id, non-test, canonical city and IST timestamp"),
]
audit = pd.DataFrame(audit_rows, columns=["issue_or_metric", "rows_or_count", "treatment", "fix_or_definition"])
audit.to_csv(OUT / "data_quality_log.csv", index=False)

city_audit = (pd.read_csv(RAW / "orders.csv")["city"]
              .value_counts(dropna=False).rename_axis("raw_city")
              .reset_index(name="raw_rows"))
city_audit["canonical_city"] = city_audit["raw_city"].astype(str).str.strip().str.casefold().map(city_map)
city_audit.to_csv(OUT / "city_spelling_audit.csv", index=False)

summary = {
    "raw_order_rows": raw_rows,
    "utc_timestamp_rows": int(utc_mask.sum()),
    "exact_duplicate_rows": exact_duplicate_rows,
    "raw_city_values_with_trailing_whitespace": city_whitespace_rows,
    "surplus_rows_from_repeated_order_id": duplicate_id_rows,
    "distinct_repeated_order_ids": duplicate_id_count,
    "repeated_id_groups_with_consistent_ist_timestamp": timestamp_consistent_ids,
    "raw_test_order_rows": int(pd.read_csv(RAW / "orders.csv")["is_test"].sum()),
    "test_orders_after_deduplication": int(orders["is_test"].sum()),
    "delivered_after_deduplication_before_test_filter": int(orders["status"].eq("DELIVERED").sum()),
    "clean_delivered_orders": len(delivered),
    "refund_rows_after_deduplication": int(orders["status"].eq("REFUNDED").sum()),
    "cancelled_rows_after_deduplication": int(orders["status"].eq("CANCELLED").sum()),
    "city_labels_unmapped": unmapped_cities,
}
(OUT / "phase1_audit_summary.json").write_text(json.dumps(summary, indent=2))
print(json.dumps(summary, indent=2))
print(f"\nWrote audit outputs to {OUT} and cleaned data to {PROCESSED}")
