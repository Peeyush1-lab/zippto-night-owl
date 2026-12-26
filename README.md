# Zippto Night Owl — Data Analyst Build

A reproducible data analytics project investigating late-night grocery delivery performance, unit economics and the impact of a randomized free-delivery experiment.

## Project overview

Zippto is a 10-minute grocery delivery platform operating in Bengaluru, Mumbai, Gurugram and Hyderabad. This project evaluates the financial and operational performance of its midnight-to-4 AM delivery service.

**Central business question:** Is Zippto's late-night delivery service economically sustainable, and should the company continue or expand it?

The dataset covers 16 weeks. Night service launched on **28 September 2026**; the post-launch analysis defines night as 00:00–03:59 IST and day as 04:00–23:59 IST. All financial values are in INR.

## Executive summary

| Metric | Result | Reporting scope |
|---|---:|---|
| Clean delivered orders | 316,981 | Full 16-week dataset |
| Delivered orders since launch | 173,726 | Post-launch |
| Night orders | 29,343 | Post-launch |
| Night order share | 16.89% | Post-launch |
| Day contribution per order | ₹97.17 | Post-launch |
| Night contribution per order | −₹21.52 | Post-launch |
| Total night contribution | −₹631,513.43 | Post-launch |
| Night repeat customer rate | 85.72% | Post-launch |
| Free-delivery order lift | +14.85% | Experiment |
| Free-delivery contribution impact | −₹12.48 per assigned customer | Experiment |

**Recommendation:** Do not expand the current night-service model or roll out blanket free delivery without improvements to unit economics. Prioritize a controlled profitability test in Bengaluru, which is closest to break-even, and investigate targeted promotions, minimum basket thresholds and operational cost reductions. Maintain service-quality guardrails during subsequent tests.

## Project status

- [x] Phase 1: Data inventory and initial quality audit
- [x] Phase 2: Canonical cleaning pipeline and unit economics
- [x] Phase 3: Twelve business questions
- [x] Phase 4: Free-delivery experiment analysis
- [x] Phase 5: Interactive Streamlit dashboard implementation
- [x] Phase 6: Final analytical report and CFO memo

All six project phases have been implemented, and the final reports are included in the repository. The original five dashboard pages were confirmed to load from a fresh clone with a new Python environment on Windows. The extended competition dashboard is subject to final public-link testing.

## Repository structure

```text
zippto-night-owl/
├── notebooks/
│   ├── 01_data_audit.py
│   ├── 02_unit_economics.py
│   ├── 03_business_questions.py
│   ├── 04_experiment_analysis.py
│   ├── 05_extended_experiment.py
│   ├── 06_competition_analysis.py
│   ├── 07_build_submission_report.py
│   └── 08_validate_dashboard.py
├── outputs/
│   ├── business_questions_answers.csv
│   ├── day_night_unit_economics.csv
│   ├── net_gmv_by_city.csv
│   ├── night_contribution_by_city.csv
│   ├── night_repeat_rate.csv
│   ├── on_time_by_period.csv
│   ├── refund_rate_by_period.csv
│   ├── unit_economics_by_city_hour.csv
│   ├── experiment_group_economics.csv
│   ├── experiment_statistical_test.csv
│   └── Other audit and analysis outputs
├── reports/
│   ├── Zippto_Night_Owl_Final_Report.pdf
│   └── CFO_Recommendation_Memo.pdf
├── screenshots/
│   ├── 01_executive_overview.png
│   ├── 02_day_vs_night.png
│   ├── 03_city_performance.png
│   ├── 04_customer_behaviour.png
│   └── 05_free_delivery_experiment.png
├── app.py
├── README.md
└── requirements.txt
```

The raw competition dataset, locally generated processed data, customer-level experiment output and local environment files are not required to view the dashboard and should not be published. The dashboard reads the aggregate CSV outputs listed above.

## Phase 1 — Data inventory and quality audit

The initial audit identified:

- 340,249 raw order rows.
- 3,702 surplus rows across repeated `order_id` values.
- 102,224 raw timestamps explicitly marked as UTC.
- City aliases and case variants requiring standardization.
- Refund records requiring separate treatment from delivered orders.
- 917 raw test-order rows, with some overlap with duplicate rows.

## Phase 2 — Cleaning pipeline and unit economics

The cleaning and validation workflow normalizes timestamps to IST, standardizes city names, identifies and resolves duplicate order IDs, excludes test orders, separates delivered orders from refund records and validates financial and delivery fields. Duplicate removal accounts for 2,155 exact duplicate rows and 1,547 repeated-order-ID surplus rows.

Unit economics use the competition's supplied cost assumptions, including discounts, delivery fees, rider costs, packaging and allocated night-store costs. Contribution is not the same as company-wide net profit.

### Day versus night performance

| Metric | Day | Night |
|---|---:|---:|
| Delivered orders | 144,383 | 29,343 |
| Delivered GMV | ₹83,063,651.18 | ₹13,940,154.26 |
| Average order value | ₹575.30 | ₹475.08 |
| On-time delivery rate | 66.58% | 80.31% |
| Refunded GMV / delivered GMV | 1.81% | 2.72% |
| Contribution per order | ₹97.17 | −₹21.52 |
| Total contribution | ₹14,030,313.76 | −₹631,513.43 |

Night delivery has stronger on-time performance but lower average order value, a higher refund GMV rate and negative contribution after allocated store costs.

## Phase 3 — Twelve business questions

The complete question-level answers and methodology are in [`outputs/business_questions_answers.csv`](outputs/business_questions_answers.csv), with supporting aggregate tables.

| Question | Finding |
|---|---|
| Q1. Clean delivered orders | 316,981 over the full dataset |
| Q2. Net GMV by city | Bengaluru leads, followed by Mumbai, Gurugram and Hyderabad |
| Q3. Night order share | 16.89% since launch |
| Q4. Average order value | Day ₹575.30; night ₹475.08 |
| Q5. On-time delivery | Day 66.58%; night 80.31% |
| Q6. Contribution per order | Day ₹97.17; night −₹21.52 |
| Q7. Lowest night contribution per order | Hyderabad, −₹52.14 |
| Q8. Night repeat customer rate | 85.72% |
| Q9. Refund GMV rate | Day 1.81%; night 2.72% |
| Q10. Duplicate rows removed | 3,702 |
| Q11. Explicit UTC timestamps | 102,224 raw rows |
| Q12. Free-delivery experiment | 0.7467 versus 0.6501 night orders per assigned customer |

### City-level results since launch

| City | Net GMV | Night orders | Contribution / night order |
|---|---:|---:|---:|
| Bengaluru | ₹32,123,771.74 | 10,070 | −₹1.77 |
| Mumbai | ₹29,164,027.49 | 8,973 | −₹9.41 |
| Gurugram | ₹17,017,372.66 | 5,239 | −₹50.65 |
| Hyderabad | ₹16,815,852.52 | 5,061 | −₹52.14 |

Net GMV includes signed refunds linked to original delivered orders. All four cities have negative night contribution per order. Bengaluru is closest to break-even; Hyderabad has the lowest contribution per night order.

### Customer behaviour

Of 8,968 customers with at least one delivered night order since launch, 7,687 placed at least two and 1,281 placed only one. The repeat rate is 85.72%; it is a repeat-order measure within the observed window, not a fixed-horizon retention rate.

## Phase 4 — Free-delivery experiment

### Objective and design

Evaluate whether free delivery increases night-order demand and whether the additional demand improves variable contribution.

- Total assigned customers: 42,000 (20,902 control; 21,098 free delivery).
- Analysis unit: assigned customer, including customers with zero eligible night orders.
- Eligible orders: delivered night orders from launch onward, at or after each customer's assignment timestamp.
- Outcomes: delivered night orders and night variable contribution per assigned customer.
- Statistical method: two-sided Welch's two-sample t-tests with 95% confidence intervals.

### Group outcomes

| Metric | Control | Free delivery |
|---|---:|---:|
| Assigned customers | 20,902 | 21,098 |
| Night orders | 13,589 | 15,754 |
| Night orders per assigned customer | 0.6501 | 0.7467 |
| Delivery fee per night order | ₹25.00 | ₹0.00 |
| Variable contribution per night order | ₹61.99 | ₹37.26 |
| Variable contribution per assigned customer | ₹40.30 | ₹27.82 |

### Statistical results

| Outcome | Treatment − control | 95% confidence interval | Two-sided p-value |
|---|---:|---:|---:|
| Night orders / assigned customer | +0.09658 | [0.06696, 0.12619] | 1.66 × 10⁻¹⁰ |
| Variable contribution / assigned customer | −₹12.48 | [−₹14.16, −₹10.80] | 5.50 × 10⁻⁴⁸ |

Both results are statistically significant at the 5% level. Free delivery increases night orders by 14.85% relative to control, but reduces variable contribution per assigned customer. Higher demand does not translate into improved variable contribution under the tested policy.

**Decision:** Do not implement blanket free delivery. Test targeted promotions and minimum basket thresholds against a control group, measuring incremental contribution per assigned customer alongside order demand and service quality.

Detailed results: [`experiment_group_economics.csv`](outputs/experiment_group_economics.csv) and [`experiment_statistical_test.csv`](outputs/experiment_statistical_test.csv).

## Phase 5 — Interactive dashboard

**Hosted dashboard:** [Open Zippto Night Owl](https://zippto-night-owl-p.streamlit.app/). Public-link acceptance testing is pending.

The Streamlit application (`app.py`) presents the validated analytical outputs through seven pages (including Interactive Explorer and Additional Analysis).

| Dashboard page | Features |
|---|---|
| Executive Overview | Post-launch KPIs, night contribution, day/night charts and twelve-question tracker with methodology |
| Day vs Night | AOV and contribution comparisons, signed KPI deltas, on-time and refund rates, unit economics table |
| City Performance | Ranked net GMV, night contribution per order, chronological hour bands, city filter and detailed tables |
| Customer Behaviour | Repeat customer split, repeat rate, refund comparison and formatted refund table |
| Free-Delivery Experiment | Control and treatment KPIs, separate outcome charts, group economics, confidence intervals, p-values and interpretation |

The application uses pandas for aggregate CSV loading, Plotly for interactive charts and Streamlit for the interface. It validates required files and columns and provides a data-refresh control. The dashboard does not reprocess raw orders or customer-level experiment records.

### Dashboard previews

![Executive Overview](screenshots/01_executive_overview.png)

<details>
<summary>Day vs Night</summary>

![Day vs Night](screenshots/02_day_vs_night.png)

</details>

<details>
<summary>City Performance</summary>

![City Performance](screenshots/03_city_performance.png)

</details>

<details>
<summary>Customer Behaviour</summary>

![Customer Behaviour](screenshots/04_customer_behaviour.png)

</details>

<details>
<summary>Free-Delivery Experiment</summary>

![Free-Delivery Experiment](screenshots/05_free_delivery_experiment.png)

</details>

<details>
<summary>Interactive Explorer</summary>

![Interactive Explorer](screenshots/06_interactive_explorer.png)

</details>

<details>
<summary>Additional Analysis</summary>

![Additional Analysis](screenshots/07_additional_analysis.png)

</details>

These screenshots document the dashboard; the latest interactive pages can be explored in the running application. Run the application to explore additional tabs, expanded methodology and interactive filters.

### Quick start — dashboard only

If the aggregate CSV files are already present in `outputs/`, the raw dataset is not needed. From the repository root, install dependencies and launch:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m py_compile app.py
python -m streamlit run app.py
```

Open <http://localhost:8501> in a browser. Use the sidebar to navigate the seven pages and refresh data after rerunning upstream scripts. The dashboard environment uses Streamlit 1.69.0 and Plotly 7.3.0, as pinned in `requirements.txt`. ReportLab generates the PDF locally.

## Full reproducibility — regenerate the analysis

### 1. Obtain the dataset

Download and extract the competition dataset locally. Place these seven files directly inside `data/raw/`:

```text
data/raw/
├── orders.csv
├── customers.csv
├── stores.csv
├── riders.csv
├── experiment_assignment.csv
├── cost_sheet.json
└── cost_rider_by_hour.csv
```

The source dataset is not included in the public repository.

### 2. Create and activate a Python environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Key dependencies: pandas, NumPy, SciPy, statsmodels, Streamlit and Plotly. Jupyter is also included in `requirements.txt`.

### 3. Run the analysis pipeline in sequence

From the repository root:

```powershell
python notebooks/01_data_audit.py
python notebooks/02_unit_economics.py
python notebooks/03_business_questions.py
python notebooks/04_experiment_analysis.py
python notebooks/05_extended_experiment.py
python notebooks/06_competition_analysis.py
python notebooks/07_build_submission_report.py
```

The scripts generate analytical and validation outputs in `outputs/`. Then launch the dashboard:

```powershell
python -m streamlit run app.py
```

## Methodology and limitations

- Full-dataset audit counts and post-launch performance metrics describe different reporting windows and should not be conflated.
- Refund metrics use refunded GMV linked to original delivered orders, divided by delivered GMV; they are not the percentage of orders refunded.
- Assignment dates contain no time component and are interpreted as midnight IST.
- Experiment variable contribution excludes shared fixed night-store costs; Phase 2 contribution includes allocated store costs. These measures should not be compared as if they were identical.
- Additional capacity and expansion costs are not estimated. Results depend on the supplied cost assumptions and observed analysis period.
- Statistical significance does not establish long-term profitability or guarantee that the results generalize to future periods.

## Phase 6 — Final reports

- [Final analytical report (PDF)](reports/Zippto_Night_Owl_Final_Report.pdf) — business questions, methodology, unit economics, experiment results and recommendations.
- [CFO recommendation memo (PDF)](reports/CFO_Recommendation_Memo.pdf) — executive decision and proposed next steps.

The report uses the canonical Phase 2 unit economics for city/hour-band comparisons. Exact duplicate subtotals differ by processing stage, but the total duplicate surplus of 3,702 rows is consistent.

<!-- COMPETITION UPGRADE START -->
## Competition requirements extension (M1-M7)

The final submission report includes the one-page CFO memo as its last page. It also documents AI assistance and a real incorrect suggestion, data quality before/after counts, and the 12 executable query expressions.

| Requirement | Implementation |
|---|---|
| M1 | [Data quality before/after](outputs/data_quality_before_after.csv) |
| M2 | [Canonical city/hour unit economics](outputs/unit_economics_by_city_hour.csv) |
| M3 | [All 12 answers with executable pandas queries](outputs/business_question_queries.csv) |
| M4 | [Extended effects](outputs/experiment_extended_effects.csv), [randomization checks](outputs/experiment_randomization_checks.csv), [weekly effects](outputs/experiment_weekly_effects.csv), [novelty test](outputs/experiment_novelty_test.csv) |
| M5 | Interactive Explorer with city, hour band, week and experiment group filters and drill-down |
| M6 | [Combined report and one-page CFO memo](reports/Zippto_Night_Owl_Final_Report.pdf) |
| M7 | AI assistance, validation and correction section in the combined report |

### Additional analysis

- [Daytime behavior of night users](outputs/bonus_daytime_behavior.csv): descriptive comparison, not a causal estimate.
- [Four-week night demand forecast](outputs/bonus_night_forecast.csv) and [baseline backtest](outputs/bonus_forecast_backtest.csv): short-history forecast, selected by rolling one-week MAE.

### Interactive Explorer

The public dashboard reads `outputs/dashboard_filter_cube.csv`, which contains exact aggregate slices for each combination of single-select filters and All. The six metrics are orders, delivered GMV, AOV, contribution per order, night repeat rate and on-time delivery. Repeat-rate denominators are recalculated from distinct customers in each slice. No customer IDs are published. Group-level allocated margin is descriptive; experiment variable contribution excludes shared fixed store costs. Day-only repeat-rate slices are undefined.

### Run the extension locally

After running notebooks 01-04 on the source dataset:

```powershell
python -m pip install -r requirements.txt
python notebooks/05_extended_experiment.py
python notebooks/06_competition_analysis.py
python notebooks/07_build_submission_report.py
python notebooks/08_validate_dashboard.py
python -m streamlit run app.py
```

The public dashboard requires only the committed aggregates. Keep `data/raw/`, `data/processed/`, `outputs/experiment_customer_outcomes.csv`, local backups and virtual environments private. The PDF is regenerated from local validated aggregate results. The final public deployment and incognito acceptance checks are separate from local smoke tests.
<!-- COMPETITION UPGRADE END -->

## Final submission checks

- [x] Capture and add dashboard previews to the repository.
- [ ] Verify full-page screenshot coverage for the extended dashboard.
- [ ] Complete browser testing and a clean-environment installation check of the extended dashboard (the previous five-page version passed on Windows).
- Full raw-data pipeline reproduction from the fresh clone was not tested; it requires the separately supplied dataset.
- [ ] Verify the competition submission requirements and submit the project.

---

**Project:** Zippto Night Owl  
**Focus:** Python | Data Quality | Unit Economics | Experiment Analysis | Business Intelligence
