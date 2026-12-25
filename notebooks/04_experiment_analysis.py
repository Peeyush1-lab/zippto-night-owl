"""
Phase 4 — Experiment Statistical Analysis
Zippto Night Owl

Run from the project root:
    python notebooks/04_experiment_analysis.py

Inputs:
    data/raw/orders.csv
    data/raw/experiment_assignment.csv

Outputs:
    outputs/experiment_customer_outcomes.csv
    outputs/experiment_group_economics.csv
    outputs/experiment_statistical_test.csv

Method:
- Uses all assigned customers, including customers with zero qualifying night orders.
- Outcome is each customer's delivered night-order count after assignment.
- Uses Welch's two-sample t-test and Welch 95% confidence intervals.
- Compares customer-level variable contribution per assigned user as a
  separate economic outcome. Fixed store costs are excluded from this
  randomized group comparison because they are shared costs, not assigned
  to individual customers.
- Assignment dates contain no time component; date-only assignments are
  interpreted as midnight IST on the recorded date.
"""

from pathlib import Path
import json
import sys

import numpy as np
import pandas as pd
from scipy import stats


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
OUTPUT_DIR = PROJECT_ROOT / "outputs"

ORDERS_PATH = RAW_DIR / "orders.csv"
ASSIGNMENTS_PATH = RAW_DIR / "experiment_assignment.csv"

LAUNCH_DATE = pd.Timestamp("2026-09-28", tz="Asia/Kolkata")
NIGHT_START_HOUR = 0
NIGHT_END_HOUR = 4  # exclusive: hours 0, 1, 2, 3

GROSS_MARGIN_RATE = 0.22
PACKAGING_COST_PER_ORDER = 7.0
ALPHA = 0.05

RIDER_COST_BY_HOUR = {
    **{hour: 58.0 for hour in range(0, 4)},
    **{hour: 42.0 for hour in [4, 5, 22, 23]},
    **{hour: 34.0 for hour in range(6, 22)},
}

CITY_ALIASES = {
    "MUMBAI": "Mumbai",
    "BOMBAY": "Mumbai",
    "BENGALURU": "Bengaluru",
    "BANGALORE": "Bengaluru",
    "BLR": "Bengaluru",
    "GURUGRAM": "Gurugram",
    "GURGAON": "Gurugram",
    "HYDERABAD": "Hyderabad",
    "HYD": "Hyderabad",
}


def normalize_timestamp(value):
    """Convert timestamps to timezone-aware Asia/Kolkata; naive means IST."""
    parsed = pd.to_datetime(value, errors="coerce", utc=False)

    if pd.isna(parsed):
        return pd.NaT

    if parsed.tzinfo is None:
        return parsed.tz_localize("Asia/Kolkata")

    return parsed.tz_convert("Asia/Kolkata")


def normalize_group(value):
    text = str(value).strip().lower().replace("-", "_").replace(" ", "_")
    aliases = {
        "free_delivery": "free_delivery",
        "freedelivery": "free_delivery",
        "treatment": "free_delivery",
        "control": "control",
    }
    return aliases.get(text, text)


def welch_comparison(treatment_values, control_values, outcome_name):
    """Return treatment-minus-control mean difference, Welch CI and p-value."""
    treatment = np.asarray(treatment_values, dtype=float)
    control = np.asarray(control_values, dtype=float)

    n_t = len(treatment)
    n_c = len(control)

    mean_t = float(np.mean(treatment)) if n_t else np.nan
    mean_c = float(np.mean(control)) if n_c else np.nan
    difference = mean_t - mean_c

    var_t = float(np.var(treatment, ddof=1)) if n_t > 1 else 0.0
    var_c = float(np.var(control, ddof=1)) if n_c > 1 else 0.0

    term_t = var_t / n_t if n_t else np.nan
    term_c = var_c / n_c if n_c else np.nan
    standard_error = float(np.sqrt(term_t + term_c))

    denominator = (
        (term_t ** 2 / (n_t - 1) if n_t > 1 else 0.0)
        + (term_c ** 2 / (n_c - 1) if n_c > 1 else 0.0)
    )

    if standard_error > 0 and denominator > 0:
        degrees_freedom = (term_t + term_c) ** 2 / denominator
        critical_value = float(stats.t.ppf(1 - ALPHA / 2, degrees_freedom))
        ci_low = difference - critical_value * standard_error
        ci_high = difference + critical_value * standard_error
        t_statistic = difference / standard_error
        p_value = float(2 * stats.t.sf(abs(t_statistic), degrees_freedom))
    else:
        degrees_freedom = np.nan
        ci_low = difference
        ci_high = difference
        t_statistic = np.nan
        p_value = 1.0 if difference == 0 else 0.0

    return {
        "outcome": outcome_name,
        "treatment_n": n_t,
        "control_n": n_c,
        "treatment_mean": mean_t,
        "control_mean": mean_c,
        "treatment_minus_control": difference,
        "standard_error": standard_error,
        "welch_degrees_freedom": degrees_freedom,
        "ci_95_lower": ci_low,
        "ci_95_upper": ci_high,
        "welch_t_statistic": t_statistic,
        "p_value_two_sided": p_value,
        "statistically_significant_at_5pct": bool(p_value < ALPHA),
    }


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for path in [ORDERS_PATH, ASSIGNMENTS_PATH]:
        if not path.exists():
            raise FileNotFoundError(
                f"Required input not found: {path}\n"
                "Run this script from the project with the expected data/raw files."
            )

    print("Loading orders and experiment assignments...")
    orders = pd.read_csv(ORDERS_PATH, low_memory=False)
    assignments = pd.read_csv(ASSIGNMENTS_PATH, low_memory=False)

    required_order_columns = {
        "order_id", "customer_id", "created_at", "status", "gmv",
        "discount", "delivery_fee", "is_test",
    }
    required_assignment_columns = {
        "customer_id", "experiment_group", "assigned_at",
    }

    missing_orders = required_order_columns - set(orders.columns)
    missing_assignments = required_assignment_columns - set(assignments.columns)

    if missing_orders:
        raise ValueError(f"orders.csv is missing columns: {sorted(missing_orders)}")
    if missing_assignments:
        raise ValueError(
            f"experiment_assignment.csv is missing columns: "
            f"{sorted(missing_assignments)}"
        )

    # Normalize customer/order IDs as strings to avoid numeric ID coercion.
    orders["order_id"] = orders["order_id"].astype("string").str.strip()
    orders["customer_id"] = orders["customer_id"].astype("string").str.strip()
    assignments["customer_id"] = (
        assignments["customer_id"].astype("string").str.strip()
    )

    if assignments["customer_id"].isna().any() or (
        assignments["customer_id"].str.len().fillna(0) == 0
    ).any():
        raise ValueError("Experiment assignments contain missing customer IDs.")

    if assignments["customer_id"].duplicated().any():
        duplicate_count = int(assignments["customer_id"].duplicated().sum())
        raise ValueError(
            f"Found {duplicate_count} repeated customer assignments. "
            "Resolve duplicate assignments before statistical testing."
        )

    assignments["experiment_group"] = assignments["experiment_group"].map(
        normalize_group
    )
    unexpected_groups = sorted(
        set(assignments["experiment_group"].dropna()) - {"free_delivery", "control"}
    )
    if unexpected_groups:
        raise ValueError(f"Unexpected experiment groups: {unexpected_groups}")

    if assignments["experiment_group"].isna().any():
        raise ValueError("Some assignments have missing experiment groups.")

    assignments["assigned_at_ist"] = assignments["assigned_at"].map(
        normalize_timestamp
    )
    if assignments["assigned_at_ist"].isna().any():
        raise ValueError("Some experiment assignment dates could not be parsed.")

    # Keep one row per order ID, following the project's existing deduplication:
    # exact duplicate removal, then prefer app over legacy_pos for repeated IDs.
    raw_rows = len(orders)
    exact_duplicate_rows = int(orders.duplicated(keep="first").sum())
    orders = orders.drop_duplicates(keep="first").copy()

    # Check repeated order IDs for material conflicts before selecting a source.
    repeated = orders[orders["order_id"].duplicated(keep=False)].copy()
    conflict_columns = [
        col for col in [
            "customer_id", "status", "gmv", "discount",
            "delivery_fee", "is_test",
        ] if col in repeated.columns
    ]

    if not repeated.empty and conflict_columns:
        conflict_counts = repeated.groupby("order_id")[conflict_columns].nunique(
            dropna=False
        )
        conflicting_ids = conflict_counts.index[
            (conflict_counts > 1).any(axis=1)
        ].tolist()
        if conflicting_ids:
            raise ValueError(
                f"Found {len(conflicting_ids)} order IDs with conflicting "
                "core fields. Resolve these before experiment analysis."
            )

    repeated_id_surplus = int(orders["order_id"].duplicated(keep="first").sum())

    if "source_system" in orders.columns:
        orders["_source_priority"] = (
            orders["source_system"].astype("string").str.strip().str.lower()
            .map({"app": 0, "legacy_pos": 1})
            .fillna(2)
        )
        orders = orders.sort_values(
            ["_source_priority"], kind="stable"
        ).drop_duplicates("order_id", keep="first")
        orders = orders.drop(columns=["_source_priority"])
    else:
        orders = orders.drop_duplicates("order_id", keep="first")

    orders["status_clean"] = (
        orders["status"].astype("string").str.strip().str.upper()
    )

    test_text = orders["is_test"].astype("string").str.strip().str.lower()
    is_test = test_text.isin(["true", "1", "yes", "y"])
    orders = orders.loc[~is_test].copy()

    orders["created_at_ist"] = orders["created_at"].map(normalize_timestamp)
    orders = orders.loc[orders["created_at_ist"].notna()].copy()

    for col in ["gmv", "discount", "delivery_fee"]:
        orders[col] = pd.to_numeric(orders[col], errors="coerce").fillna(0.0)

    # Select delivered orders in the launch window and night hours.
    orders = orders.loc[
        orders["status_clean"].eq("DELIVERED")
        & (orders["created_at_ist"] >= LAUNCH_DATE)
        & (orders["created_at_ist"].dt.hour >= NIGHT_START_HOUR)
        & (orders["created_at_ist"].dt.hour < NIGHT_END_HOUR)
    ].copy()

    orders["order_hour"] = orders["created_at_ist"].dt.hour
    orders["rider_cost"] = orders["order_hour"].map(RIDER_COST_BY_HOUR)

    if orders["rider_cost"].isna().any():
        raise ValueError("Rider cost could not be assigned to one or more orders.")

    # Match experiment customers, then enforce each customer's assignment time.
    orders = orders.merge(
        assignments[["customer_id", "experiment_group", "assigned_at_ist"]],
        on="customer_id",
        how="inner",
        validate="many_to_one",
    )

    orders = orders.loc[
        orders["created_at_ist"] >= orders["assigned_at_ist"]
    ].copy()

    # Direct variable contribution from observed night orders.
    # Delivery fee values are taken from the order data; this captures the
    # observed waiver if waived orders are recorded with a zero fee.
    orders["net_revenue"] = (
        GROSS_MARGIN_RATE * (orders["gmv"] - orders["discount"])
        + orders["delivery_fee"]
    )
    orders["packaging_cost"] = PACKAGING_COST_PER_ORDER
    orders["variable_contribution"] = (
        orders["net_revenue"]
        - orders["rider_cost"]
        - orders["packaging_cost"]
    )

    # Aggregate outcomes per assigned customer, retaining zero-order users.
    order_metrics = (
        orders.groupby("customer_id", as_index=False)
        .agg(
            night_orders=("order_id", "nunique"),
            night_gmv=("gmv", "sum"),
            night_discounts=("discount", "sum"),
            night_delivery_fees=("delivery_fee", "sum"),
            night_rider_cost=("rider_cost", "sum"),
            night_packaging_cost=("packaging_cost", "sum"),
            night_variable_contribution=("variable_contribution", "sum"),
        )
    )

    customer_outcomes = assignments.merge(
        order_metrics, on="customer_id", how="left", validate="one_to_one"
    )

    zero_fill_columns = [
        "night_orders", "night_gmv", "night_discounts", "night_delivery_fees",
        "night_rider_cost", "night_packaging_cost",
        "night_variable_contribution",
    ]
    customer_outcomes[zero_fill_columns] = (
        customer_outcomes[zero_fill_columns].fillna(0)
    )
    customer_outcomes["night_orders"] = (
        customer_outcomes["night_orders"].astype(int)
    )

    # Descriptive group-level summary.
    group_rows = []
    for group_name in ["control", "free_delivery"]:
        subset = customer_outcomes.loc[
            customer_outcomes["experiment_group"].eq(group_name)
        ]
        assigned_users = len(subset)
        total_orders = int(subset["night_orders"].sum())
        total_gmv = float(subset["night_gmv"].sum())
        total_delivery_fees = float(subset["night_delivery_fees"].sum())
        total_variable_contribution = float(
            subset["night_variable_contribution"].sum()
        )

        group_rows.append({
            "experiment_group": group_name,
            "assigned_users": assigned_users,
            "users_with_1plus_night_order": int(
                (subset["night_orders"] > 0).sum()
            ),
            "users_with_zero_night_orders": int(
                (subset["night_orders"] == 0).sum()
            ),
            "delivered_night_orders": total_orders,
            "night_orders_per_assigned_user": (
                total_orders / assigned_users if assigned_users else np.nan
            ),
            "night_gmv_inr": total_gmv,
            "night_delivery_fees_inr": total_delivery_fees,
            "delivery_fee_per_night_order_inr": (
                total_delivery_fees / total_orders if total_orders else np.nan
            ),
            "night_variable_contribution_inr": total_variable_contribution,
            "variable_contribution_per_assigned_user_inr": (
                total_variable_contribution / assigned_users
                if assigned_users else np.nan
            ),
            "variable_contribution_per_night_order_inr": (
                total_variable_contribution / total_orders
                if total_orders else np.nan
            ),
        })

    group_economics = pd.DataFrame(group_rows)

    treatment = customer_outcomes.loc[
        customer_outcomes["experiment_group"].eq("free_delivery")
    ]
    control = customer_outcomes.loc[
        customer_outcomes["experiment_group"].eq("control")
    ]

    order_test = welch_comparison(
        treatment["night_orders"],
        control["night_orders"],
        "delivered_night_orders_per_assigned_customer",
    )
    contribution_test = welch_comparison(
        treatment["night_variable_contribution"],
        control["night_variable_contribution"],
        "night_variable_contribution_per_assigned_customer_inr",
    )

    treatment_mean = order_test["treatment_mean"]
    control_mean = order_test["control_mean"]
    relative_lift = (
        (treatment_mean / control_mean - 1) * 100
        if control_mean != 0 else np.nan
    )

    treatment_n = order_test["treatment_n"]
    incremental_orders_estimate = (
        order_test["treatment_minus_control"] * treatment_n
    )
    incremental_orders_ci_low = order_test["ci_95_lower"] * treatment_n
    incremental_orders_ci_high = order_test["ci_95_upper"] * treatment_n

    order_test.update({
        "relative_lift_percent": relative_lift,
        "estimated_incremental_orders_in_treatment_cohort": (
            incremental_orders_estimate
        ),
        "incremental_orders_ci_95_lower": incremental_orders_ci_low,
        "incremental_orders_ci_95_upper": incremental_orders_ci_high,
        "assignment_date_interpretation": (
            "Date-only assigned_at values interpreted as midnight IST."
        ),
        "analysis_window": (
            "Delivered orders from 2026-09-28 onward, 00:00–03:59 IST, "
            "at or after each customer's assignment timestamp."
        ),
    })

    statistical_results = pd.DataFrame([order_test, contribution_test])

    # Persist detailed and summary outputs.
    customer_outcomes.to_csv(
        OUTPUT_DIR / "experiment_customer_outcomes.csv", index=False
    )
    group_economics.to_csv(
        OUTPUT_DIR / "experiment_group_economics.csv", index=False
    )
    statistical_results.to_csv(
        OUTPUT_DIR / "experiment_statistical_test.csv", index=False
    )

    summary = {
        "raw_order_rows": int(raw_rows),
        "exact_duplicate_rows_removed": exact_duplicate_rows,
        "repeated_order_id_surplus_rows_before_source_preference": (
            repeated_id_surplus
        ),
        "assigned_customers": int(len(assignments)),
        "assignment_group_counts": {
            str(k): int(v)
            for k, v in assignments["experiment_group"].value_counts().items()
        },
        "qualifying_delivered_night_orders": int(orders["order_id"].nunique()),
        "free_delivery_night_orders_per_assigned_user": treatment_mean,
        "control_night_orders_per_assigned_user": control_mean,
        "relative_lift_percent": relative_lift,
        "order_count_p_value": order_test["p_value_two_sided"],
        "order_count_ci_95": [
            order_test["ci_95_lower"],
            order_test["ci_95_upper"],
        ],
        "order_count_significant_at_5pct": (
            order_test["statistically_significant_at_5pct"]
        ),
        "variable_contribution_difference_per_assigned_user_inr": (
            contribution_test["treatment_minus_control"]
        ),
        "variable_contribution_p_value": (
            contribution_test["p_value_two_sided"]
        ),
        "variable_contribution_ci_95_inr": [
            contribution_test["ci_95_lower"],
            contribution_test["ci_95_upper"],
        ],
        "fixed_store_cost_treatment": (
            "Excluded from between-group per-customer comparison because "
            "it is a shared fixed cost. Additional capacity or step-fixed "
            "costs from expansion are not estimated."
        ),
        "assignment_timestamp_limitation": (
            "Assignment file has date-only timestamps; interpreted as "
            "midnight IST. If assignment occurred later in the day, "
            "within-day exposure cannot be isolated."
        ),
    }

    with open(
        OUTPUT_DIR / "experiment_analysis_summary.json",
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(summary, file, indent=2, ensure_ascii=False)

    print("\nPHASE 4 — EXPERIMENT ANALYSIS COMPLETE")
    print("--------------------------------------")
    print(f"Assigned customers: {len(assignments):,}")
    print(
        "Control: "
        f"{len(control):,} users | "
        f"{int(control['night_orders'].sum()):,} night orders | "
        f"{control['night_orders'].mean():.6f} orders/user"
    )
    print(
        "Free delivery: "
        f"{len(treatment):,} users | "
        f"{int(treatment['night_orders'].sum()):,} night orders | "
        f"{treatment['night_orders'].mean():.6f} orders/user"
    )
    print(f"Observed relative lift: {relative_lift:.2f}%")
    print(
        "Night-order count Welch p-value: "
        f"{order_test['p_value_two_sided']:.6g}"
    )
    print(
        "Night-order count 95% CI (treatment - control): "
        f"[{order_test['ci_95_lower']:.6f}, "
        f"{order_test['ci_95_upper']:.6f}] orders/user"
    )
    print(
        "Variable contribution difference: "
        f"₹{contribution_test['treatment_minus_control']:.2f} "
        "per assigned user"
    )
    print(
        "Variable contribution Welch p-value: "
        f"{contribution_test['p_value_two_sided']:.6g}"
    )
    print("\nCreated:")
    print(" - outputs/experiment_customer_outcomes.csv")
    print(" - outputs/experiment_group_economics.csv")
    print(" - outputs/experiment_statistical_test.csv")
    print(" - outputs/experiment_analysis_summary.json")
    print(
        "\nInterpretation note: statistical significance does not by itself "
        "establish profitability or justify expansion."
    )


if __name__ == "__main__":
    main()
