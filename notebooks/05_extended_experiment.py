"""Phase 7: extended randomized experiment readout (aggregate exports only).

Run after phases 1-4: python notebooks/05_extended_experiment.py
Uses cleaned Phase 1/2 orders and local Phase 4 customer outcomes. All
customer-level joins remain in memory; only summary CSVs are written.
"""
from pathlib import Path
import json

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
OUT = ROOT / "outputs"
TZ = "Asia/Kolkata"
LAUNCH = pd.Timestamp("2026-09-28", tz=TZ)
GROUPS = ("control", "free_delivery")


def read(path, columns):
    if not path.is_file():
        raise FileNotFoundError(f"Missing {path}; run the upstream phases first.")
    return pd.read_csv(path, usecols=columns, dtype={c: "string" for c in
                       ("customer_id", "order_id") if c in columns})


def timestamps(series):
    # Naive dates/timestamps represent IST; offset-aware timestamps are converted.
    s = series.astype("string").str.strip()
    aware = s.str.contains(r"(?:Z|[+-]\d{2}:?\d{2})$", regex=True, na=False)
    result = pd.Series(pd.NaT, index=s.index, dtype=f"datetime64[ns, {TZ}]")
    result.loc[aware] = pd.to_datetime(s.loc[aware], format="mixed", utc=True,
                                      errors="raise").dt.tz_convert(TZ)
    result.loc[~aware] = pd.to_datetime(s.loc[~aware], format="mixed",
                                       errors="raise").dt.tz_localize(TZ)
    if result.isna().any():
        raise ValueError("Missing timestamps in required analysis inputs.")
    return result


def normalize_ids(frame):
    for col in ("customer_id", "order_id"):
        if col in frame:
            frame[col] = frame[col].str.strip()
            if frame[col].isna().any() or frame[col].eq("").any():
                raise ValueError(f"Missing {col}")
    return frame


def groups(frame):
    return [frame.loc[frame.experiment_group.eq(g)] for g in GROUPS]


def infer(mean_c, mean_t, var_c, var_t, n_c, n_t):
    """Welch/Satterthwaite interval on means or customer influence values."""
    delta = mean_t - mean_c
    if min(n_c, n_t) < 2 or not np.isfinite([mean_c, mean_t, var_c, var_t]).all():
        return delta, np.nan, np.nan, np.nan
    a, b = var_c / n_c, var_t / n_t
    se = np.sqrt(a + b)
    den = a * a / (n_c - 1) + b * b / (n_t - 1)
    if se == 0 or den == 0:
        # Do not invent a p-value when variance is degenerate.
        return delta, np.nan, np.nan, np.nan
    df = (a + b) ** 2 / den
    half = stats.t.ppf(0.975, df) * se
    return delta, delta - half, delta + half, 2 * stats.t.sf(abs(delta / se), df)


def estimate(frame, outcome, unit, numerator, denominator=None):
    """Ratios of totals use customer-cluster delta-method uncertainty.

    For AOV/margin per order the influence value is (Y_i - R*N_i)/mean(N_i),
    where R = sum(Y_i)/sum(N_i). This respects within-customer dependence.
    Customers with zero orders remain in the cluster sample.
    """
    results = []
    for group in groups(frame):
        y = group[numerator].to_numpy(dtype=float)
        if denominator is None:
            mean = y.mean() if len(y) else np.nan
            influence = y
        else:
            x = group[denominator].to_numpy(dtype=float)
            if not len(x) or x.sum() <= 0:
                mean = np.nan
                influence = np.full(len(x), np.nan)
            else:
                mean = y.sum() / x.sum()
                influence = (y - mean * x) / x.mean()
        variance = np.var(influence, ddof=1) if len(influence) > 1 else np.nan
        results.append((mean, variance, len(group)))
    (mc, vc, nc), (mt, vt, nt) = results
    diff, lo, hi, p = infer(mc, mt, vc, vt, nc, nt)
    return {"outcome": outcome, "unit": unit, "control_n": nc,
            "treatment_n": nt, "control": mc, "free_delivery": mt,
            "difference_t_minus_c": diff, "ci_95_lower": lo, "ci_95_upper": hi,
            "p_value_two_sided": p,
            "relative_lift_percent": (mt / mc - 1) * 100 if mc > 0 and np.isfinite(mc) else np.nan,
            "method": "Customer-cluster delta method (ratio of totals)" if denominator
                      else "Welch difference in assigned-customer means"}


def standardized_difference(frame, col):
    c, t = groups(frame)
    sd = np.sqrt((c[col].var() + t[col].var()) / 2)
    return (t[col].mean() - c[col].mean()) / sd if sd > 0 else np.nan


def main():
    OUT.mkdir(exist_ok=True)
    assigned = normalize_ids(read(OUT / "experiment_customer_outcomes.csv", [
        "customer_id", "experiment_group", "assigned_at_ist", "night_orders",
        "night_gmv", "night_variable_contribution"]))
    assigned["assigned_at_ist"] = timestamps(assigned["assigned_at_ist"])
    assigned["experiment_group"] = assigned["experiment_group"].astype(str).str.strip().str.lower()
    if assigned.customer_id.duplicated().any() or set(assigned.experiment_group) != set(GROUPS):
        raise ValueError("Invalid experiment customer assignments.")
    for col in ("night_orders", "night_gmv", "night_variable_contribution"):
        assigned[col] = pd.to_numeric(assigned[col], errors="raise")
        if not np.isfinite(assigned[col]).all():
            raise ValueError(f"Non-finite outcome: {col}")
    assigned["converted"] = assigned.night_orders.gt(0).astype(float)
    assigned["converted_percent"] = assigned.converted * 100

    effects = pd.DataFrame([
        estimate(assigned, "Night conversion", "% (difference in pp)", "converted_percent"),
        estimate(assigned, "Night orders per assigned user", "orders/user", "night_orders"),
        estimate(assigned, "Night orders per converted user", "orders/purchaser", "night_orders", "converted"),
        estimate(assigned, "Night AOV", "INR/order", "night_gmv", "night_orders"),
        estimate(assigned, "Variable contribution per assigned user", "INR/user", "night_variable_contribution"),
        estimate(assigned, "Variable contribution per night order", "INR/order", "night_variable_contribution", "night_orders"),
    ])

    # Randomization checks: expected 50:50 allocation and pre-treatment behavior.
    c, t = groups(assigned)
    srm = stats.chisquare([len(c), len(t)], f_exp=[len(assigned)/2]*2)
    balance = [{"check": "Sample ratio mismatch (expected 50:50)",
                "control": len(c), "free_delivery": len(t),
                "p_value_two_sided": srm.pvalue, "statistic": srm.statistic,
                "standardized_difference": np.nan,
                "note": "Chi-square goodness of fit; allocation count alone cannot prove randomization."}]
    full = normalize_ids(read(PROCESSED / "delivered_orders_clean.csv", [
        "order_id", "customer_id", "created_at_ist", "gmv"]))
    full["created_at_ist"] = timestamps(full.created_at_ist)
    full["gmv"] = pd.to_numeric(full.gmv, errors="raise")
    if full.order_id.duplicated().any():
        raise ValueError("Phase 1 cleaned orders contain repeated IDs.")
    cutoff = min(LAUNCH, assigned.assigned_at_ist.min())
    pre = full.loc[full.created_at_ist.lt(cutoff)]
    if not pre.empty:
        pre_metrics = pre.groupby("customer_id").agg(pre_orders=("order_id", "size"), pre_gmv=("gmv", "sum"))
        baseline = assigned[["customer_id", "experiment_group"]].merge(pre_metrics, on="customer_id", how="left", validate="one_to_one")
        baseline[["pre_orders", "pre_gmv"]] = baseline[["pre_orders", "pre_gmv"]].fillna(0)
        baseline["pre_active_percent"] = baseline.pre_orders.gt(0).astype(float) * 100
        for col, name, unit in [("pre_orders", "Pre-treatment orders/user", "orders/user"),
                                ("pre_gmv", "Pre-treatment GMV/user", "INR/user"),
                                ("pre_active_percent", "Pre-treatment active users (%)", "percentage points")]:
            row = estimate(baseline, name, unit, col)
            balance.append({"check": name, "control": row["control"], "free_delivery": row["free_delivery"],
                            "p_value_two_sided": row["p_value_two_sided"], "statistic": np.nan,
                            "standardized_difference": standardized_difference(baseline, col),
                            "note": f"Common pre-treatment window: before {cutoff.isoformat()}; zero-order users included."})
    else:
        balance.append({"check": "Pre-treatment balance unavailable", "note": "No orders before the earliest assignment/launch cutoff."})
    balance = pd.DataFrame(balance)

    # Reconstruct eligible orders using cleaned Phase 2 timestamps and cost inputs.
    launch_orders = normalize_ids(read(PROCESSED / "delivered_orders_since_launch.csv", [
        "order_id", "customer_id", "created_at_ist", "gmv", "discount", "delivery_fee"]))
    launch_orders["created_at_ist"] = timestamps(launch_orders.created_at_ist)
    if launch_orders.order_id.duplicated().any() or launch_orders.created_at_ist.lt(LAUNCH).any():
        raise ValueError("Unexpected Phase 2 cleaned-order population.")
    day_night = pd.read_csv(OUT / "day_night_unit_economics.csv")
    if len(launch_orders) != day_night.orders.sum():
        raise ValueError("Post-launch delivered order count does not reconcile; rerun Phase 2.")
    end_date = launch_orders.created_at_ist.max().normalize()
    night = launch_orders.loc[launch_orders.created_at_ist.dt.hour.lt(4)].copy()
    if len(night) != day_night.loc[day_night.period.str.lower().eq("night"), "orders"].sum():
        raise ValueError("Night order count does not reconcile with Phase 2.")
    night = night.merge(assigned[["customer_id", "experiment_group", "assigned_at_ist"]], on="customer_id", how="inner", validate="many_to_one")
    night = night.loc[night.created_at_ist.ge(night.assigned_at_ist)].copy()
    cost = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8-sig"))
    rider = pd.read_csv(RAW / "cost_rider_by_hour.csv")
    hc = next(c for c in rider if c.strip().lower() in {"hour", "order_hour"})
    rc = next(c for c in rider if "cost" in c.lower())
    rider_lookup = rider.set_index(hc)[rc].to_dict()
    for col in ("gmv", "discount", "delivery_fee"):
        night[col] = pd.to_numeric(night[col], errors="raise")
    night["variable_contribution"] = (float(cost["gross_margin_on_goods"]) * (night.gmv - night.discount)
        + night.delivery_fee - night.created_at_ist.dt.hour.map(rider_lookup)
        - float(cost["packaging_cost_per_order"]))
    if not np.isfinite(night[["gmv", "variable_contribution"]]).all().all():
        raise ValueError("Missing/non-finite eligible-order cost or GMV.")
    rec = night.groupby("customer_id").agg(n_orders=("order_id", "size"), gmv=("gmv", "sum"), cm=("variable_contribution", "sum"))
    check = assigned.merge(rec, on="customer_id", how="left", validate="one_to_one")
    for original, rebuilt in [("night_orders", "n_orders"), ("night_gmv", "gmv"), ("night_variable_contribution", "cm")]:
        if not np.allclose(check[original], check[rebuilt].fillna(0), rtol=0, atol=1e-6):
            raise ValueError(f"Phase 4 customer outcomes do not reconcile: {original}. Review upstream inputs before continuing.")

    # Weekly outcomes for the same assigned-by-launch cohort, including zero users.
    # Fixed cohort avoids changes in exposure/composition across calendar weeks.
    cohort = assigned.loc[assigned.assigned_at_ist.le(LAUNCH), ["customer_id", "experiment_group"]].copy()
    if min(map(len, groups(cohort))) < 2:
        raise ValueError("Insufficient assigned-by-launch users for fixed-cohort weekly analysis. Review assignment timing.")
    n_weeks = int((end_date - LAUNCH).days + 1) // 7
    weekly_rows = []
    weekly_counts = []
    for w in range(n_weeks):
        start = LAUNCH + pd.Timedelta(days=7*w)
        stop = start + pd.Timedelta(days=7)
        sub = night.loc[night.created_at_ist.ge(start) & night.created_at_ist.lt(stop)]
        agg = sub.groupby("customer_id").agg(orders=("order_id", "size"), gmv=("gmv", "sum"), cm=("variable_contribution", "sum"))
        week = cohort.merge(agg, on="customer_id", how="left", validate="one_to_one")
        week[["orders", "gmv", "cm"]] = week[["orders", "gmv", "cm"]].fillna(0)
        week["converted_percent"] = week.orders.gt(0).astype(float) * 100
        weekly_counts.append(week.orders.to_numpy())
        for label, unit, num, den in [("Orders per assigned user", "orders/user", "orders", None),
                                      ("Conversion", "% (difference in pp)", "converted_percent", None),
                                      ("AOV", "INR/order", "gmv", "orders"),
                                      ("Variable contribution per assigned user", "INR/user", "cm", None)]:
            row = estimate(week, label, unit, num, den)
            weekly_rows.append({"week": w+1, "week_start_ist": start.date().isoformat(),
                                "week_end_ist": (stop - pd.Timedelta(days=1)).date().isoformat(), **row})
    weekly = pd.DataFrame(weekly_rows)
    if n_weeks >= 2:
        # Within-customer later-minus-first-week average; compare these changes across arms.
        novelty_frame = cohort.copy()
        novelty_frame["change"] = np.mean(weekly_counts[1:], axis=0) - weekly_counts[0]
        novelty = pd.DataFrame([estimate(novelty_frame, "Change in weekly order frequency: weeks 2+ average minus week 1", "orders/user/week", "change")])
        novelty["relative_lift_percent"] = np.nan
        novelty["complete_weeks"] = n_weeks
        novelty["interpretation"] = "Negative treatment-minus-control change suggests attenuation; exploratory, not proof of novelty."
    else:
        novelty = pd.DataFrame([{"outcome": "Novelty comparison unavailable", "complete_weeks": n_weeks}])

    # Only aggregate tables leave this script; no IDs or customer records exported.
    outputs = {"experiment_extended_effects.csv": effects, "experiment_randomization_checks.csv": balance,
               "experiment_weekly_effects.csv": weekly, "experiment_novelty_test.csv": novelty}
    for filename, frame in outputs.items():
        frame.to_csv(OUT / filename, index=False)
    print(f"Reconciled {len(night):,} eligible orders across {len(assigned):,} assigned users.")
    print(f"Weekly cohort: {len(cohort):,} users; {n_weeks} complete calendar weeks (partial final week excluded).")
    for title, frame in [("EXTENDED EFFECTS", effects), ("RANDOMIZATION CHECKS", balance),
                         ("WEEKLY ORDER FREQUENCY", weekly.loc[weekly.outcome.eq("Orders per assigned user")] if not weekly.empty else weekly),
                         ("NOVELTY TEST", novelty)]:
        print(f"\n{title}\n{frame.to_string(index=False, float_format=lambda x: f'{x:.6g}')}")
    print("\nWritten aggregate CSVs:")
    for name in outputs:
        print(f"  outputs/{name}")
    print("\nIntervals are nominal 95%; multiple outcomes/weekly comparisons are exploratory. AOV and margin/order are ratios conditional on observed purchasing, not pure user-level causal effects. No shared fixed store cost in experiment contribution.")


if __name__ == "__main__":
    main()
