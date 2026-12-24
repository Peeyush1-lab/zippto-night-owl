# Zippto Night Owl — Data Analyst Build

A reproducible analysis of late-night grocery orders, unit economics and the free-delivery experiment.

## Project status
- [x] Phase 1: data inventory and initial quality audit
- [ ] Phase 2: canonical cleaning pipeline and validation
- [ ] Phase 3: 12 business questions and unit economics
- [ ] Phase 4: experiment analysis
- [ ] Phase 5: interactive dashboard
- [ ] Phase 6: final report and CFO memo

## Setup
1. Download the competition ZIP.
2. Extract its contents into `data/raw/` so that `orders.csv`, `customers.csv`, `stores.csv`, `riders.csv`, `experiment_assignment.csv`, `cost_sheet.json` and `cost_rider_by_hour.csv` are directly inside `data/raw/`.
3. Create an environment and install dependencies:
   ```bash
   python -m venv .venv
   # Windows: .venv\\Scripts\\activate
   # macOS/Linux: source .venv/bin/activate
   pip install -r requirements.txt
   ```
4. Run the initial audit:
   ```bash
   python notebooks/01_data_audit.py
   ```

## Phase 1 notes
The initial audit found:
- 340,249 raw order rows.
- 3,702 surplus rows across repeated `order_id` values. The repeated rows represent the same order after UTC-to-IST normalization; keep one row per `order_id`.
- 102,224 timestamps carry a trailing `Z` and are UTC. Rows without a timezone suffix are local IST, per the source-system convention in the data.
- City aliases/case variants map to Bengaluru, Mumbai, Gurugram and Hyderabad.
- Refunds are negative-GMV rows with status `REFUNDED`; retain them separately for refund calculations, not as delivered orders.
- 917 raw test-order rows (some overlap with duplicate rows); remove test orders after de-duplication.

The script's generated audit output is the source of truth for the counts. Re-run it if source data changes.
