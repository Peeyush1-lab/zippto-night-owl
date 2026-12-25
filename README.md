# Zippto Night Owl — Data Analyst Build

A reproducible data analytics project investigating late-night grocery delivery performance, unit economics, and the impact of a free-delivery experiment.

## Project Overview

Zippto is a 10-minute grocery delivery platform operating across four cities. This project evaluates the financial and operational performance of its midnight-to-4 AM delivery service.

The central business question is:

**Is Zippto's late-night delivery service economically sustainable, and should the company continue or expand it?**

The analysis covers order quality, customer behavior, contribution margin, city-level performance, and experiment outcomes.

## Project Status

- [x] Phase 1: Data inventory and initial quality audit
- [x] Phase 2: Canonical cleaning pipeline and validation
- [ ] Phase 3: 12 business questions and unit economics — In progress
- [ ] Phase 4: Free-delivery experiment analysis
- [ ] Phase 5: Interactive dashboard
- [ ] Phase 6: Final report and CFO memo

## Repository Structure

```text
zippto-night-owl/
├── notebooks/
│   ├── 01_data_audit.py
│   └── 02_unit_economics.py
├── outputs/
│   └── Generated analysis outputs
├── README.md
└── requirements.txt
```

The competition dataset and locally generated processed data are not included in this public repository. Place the source files in the expected local directory before running the scripts.

## Analysis Completed

### Phase 1 — Data Inventory and Quality Audit

The initial audit identified:

- 340,249 raw order rows.
- 3,702 surplus rows across repeated `order_id` values.
- 102,224 timestamps with a trailing `Z`, indicating UTC timestamps.
- City aliases and case variants requiring standardization.
- Refund records requiring separate treatment from delivered orders.
- 917 raw test-order rows, with some overlap with duplicate rows.

### Phase 2 — Cleaning Pipeline and Validation

The cleaning and validation workflow includes:

- Timestamp normalization to IST.
- Standardization of city names.
- Duplicate order identification and removal.
- Validation of repeated order IDs.
- Exclusion of test orders.
- Separation of delivered orders and refund records.
- Validation of financial fields and delivery metrics.

### Phase 3 — Unit Economics

The unit economics analysis evaluates:

- Day versus night order performance.
- Contribution margin per order.
- City-level and hourly contribution.
- Night store operating costs.
- Net revenue after discounts.
- Rider and packaging costs.

The analysis uses the competition's supplied cost assumptions.

## Phase 4: Experiment Statistical Analysis

### Objective
Evaluate whether free delivery increases midnight–4 AM order demand and whether the additional demand improves variable contribution.

### Experiment Design
- Total assigned customers: 42,000
- Control group: 20,902
- Free-delivery group: 21,098
- Analysis unit: Customer
- Outcome: Delivered night orders per assigned customer
- Statistical method: Welch's two-sample t-test with 95% confidence intervals.

### Key Findings

| Metric | Control | Free Delivery |
|---|---:|---:|
| Night orders | 13,589 | 15,754 |
| Orders per assigned customer | 0.6501 | 0.7467 |
| Delivery fee per order | ₹25.00 | ₹0.00 |
| Variable contribution per order | ₹61.99 | ₹37.26 |
| Variable contribution per assigned customer | ₹40.30 | ₹27.82 |

### Statistical Results

**Night-order volume**
- Relative lift: +14.85%
- Mean difference: +0.09658 orders per assigned customer
- 95% confidence interval: [0.06696, 0.12619]
- p-value: 1.66 × 10⁻¹⁰

**Variable contribution**
- Mean difference: −₹12.48 per assigned customer
- 95% confidence interval: [−₹14.16, −₹10.80]
- p-value: 5.50 × 10⁻⁴⁸

Both results are statistically significant at the 5% level.

### Business Recommendation

Free delivery significantly increases night-order demand but reduces variable contribution per assigned customer.

A blanket free-delivery rollout is therefore not recommended. Zippto should test targeted promotions and minimum basket thresholds before considering expansion.

### Methodology Limitations
- Assignment timestamps contain dates but no time component; dates were interpreted as midnight IST.
- Variable contribution excludes shared fixed night-store costs.
- Additional capacity and expansion costs are not estimated.
- Results measure the observed experiment period and should not automatically be extrapolated to future periods.

## Setup and Execution

### 1. Obtain the dataset

Download and extract the competition dataset locally.

Place the following files directly inside `data/raw/`:

- `orders.csv`
- `customers.csv`
- `stores.csv`
- `riders.csv`
- `experiment_assignment.csv`
- `cost_sheet.json`
- `cost_rider_by_hour.csv`

The `data/` directory is intentionally excluded from the public repository.

### 2. Create the Python environment

```bash
python -m venv .venv
```

Windows:

```powershell
.venv\Scripts\activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

### 3. Run the data audit

```bash
python notebooks/01_data_audit.py
```

### 4. Run unit economics analysis

```bash
python notebooks/02_unit_economics.py
```

Generated analysis outputs are saved locally in the `outputs/` directory.

## Business Analysis Scope

The final project will address 12 business questions covering:

1. Delivered order volume.
2. Net GMV by city.
3. Night order share.
4. Average order value by day and night.
5. On-time delivery performance.
6. Contribution margin per order.
7. City-level night profitability.
8. Night customer repeat rate.
9. Refund rate by day and night.
10. Duplicate order removal.
11. UTC timestamp identification.
12. Free-delivery experiment impact.

## Upcoming Deliverables

- Complete all 12 business questions.
- Evaluate the free-delivery experiment.
- Build an interactive business dashboard.
- Prepare a final analytical report.
- Write a CFO-focused recommendation memo.

---

**Project:** Zippto Night Owl
**Focus:** Data Analytics | SQL/Python | Unit Economics | Experiment Analysis | Business Intelligence