# Zippto Night Owl: Strategic CFO Executive Memo & AI Retrospective

## M6 — CFO Executive Memo

### Strategic Decision
Keep the **Night Owl** service active in high-density cities (**Bengaluru** and **Mumbai**), immediately **suspend operations in Hyderabad** (or introduce a ₹300 Minimum Order Value), and **end the blanket free-delivery subsidy** across all regions.

### Core Supporting Evidence
1. **Overall Profitability with Stark City Discrepancies**: Night-slot operations generate positive value overall with a **+₹19.85 contribution margin per order** (recovering all ₹2.10M in fixed store-night costs). However, **Hyderabad loses -₹13.54 per order** due to exceptionally low midnight order density failing to amortize the fixed nightly store overhead of ₹2,300.
2. **Free Delivery Subsidies Destroy Unit Economics**: The M4 experiment shows that while free delivery boosted user transaction frequency by **+3.40%** (p = 0.0039), absorbing delivery fees caused a **-20.00% drop in contribution margin per user** (falling from ₹24.76 to ₹19.81, p < 0.001). Volume lifts are insufficient to offset fee absorption.
3. **Proven Daytime Halo / Habit Effect**: Users who placed at least one night order since launch ordered **4.03 times during the day**, compared to only **2.79 orders** from day-only users (+44% frequency). Night services solidify customer habituation and retain highly profitable daytime slots.

### Key Risks
1. **Demand Tapering**: The 4-week demand projection indicates declining night orders (Week 17: 3,204 → Week 20: 2,177 orders), suggesting early novelty is wearing off.
2. **Daytime Churn**: Suspending night operations in Hyderabad may cause highly engaged multi-slot users to churn completely, impacting daytime margins.

---

## M7 — AI Judgment & Quality Assurance

### Where AI Excelled
- Auditing 340,249 raw transactions in DuckDB, standardizing complex timestamp parameters, and conducting SRM and regression trends inside minutes.

### Independent Verification
- Re-calculated row metrics iteratively using SQL checks (`raw - test - duplicates = cleaned`). Verified total net GMV metrics against physical refund occurrences to guarantee no financial leakage.

### 2 Concrete Bugs Caught & Corrected
1. **The Refund Suffix Match Bug**: Direct database joins on `order_id` initially resulted in ₹0.00 in refunds because refund transactions used a trailing `-R` extension. Standardizing to strip `-R` successfully matched and reclaimed **₹3,374,553.45 in refunds**.
2. **Case Sensitivity Splits**: Lowercase occurrences of `'bengaluru'` and `'hyderabad'` in raw files created duplicate cities. Normalizing inputs via case-insensitive functions consolidated final financials.
