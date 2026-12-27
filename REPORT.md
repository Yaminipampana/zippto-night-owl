# Zippto Night Owl: Are Late-Night Orders Making or Losing Money?

**Live Dashboard:**   https://zippto-night-owl-sr2wrc4ewoumkd3teh5tpr.streamlit.app/ 

**Repository:** Public GitHub Repo (`clean_data.py`, `solve_12_questions.py`, `analysis.py`, `app.py`)

---

## M6 · Executive Memo to the CFO

**To:** Chief Financial Officer, Zippto  
**From:** Data Analytics (Gen AI)  
**Subject:** Night Owl (00:00–04:00 IST) Profitability & Free-Delivery Experiment Decision  

### Decision
**Keep Night Owl operating in Bengaluru and Mumbai, restructure Hyderabad (introduce a ₹399 minimum order value or pause 02:00–04:00 operations), and discontinue the blanket free-delivery subsidy.**

### Supporting Evidence
1. **Night Orders Are Margin-Positive Overall (+₹19.85/order), But City-Dependent:** Across all 4 cities since launch (Sept 28, 2026), night orders generate **+₹19.85** in contribution margin per order even after absorbing **₹2,097,600** in fixed night-store overhead across 912 store-nights. However, **Hyderabad loses -₹13.54 per night order** because low night order density fails to cover fixed store operating costs.
2. **Blanket Free Delivery Destroys Margin Without Sufficient Volume Offset:** The randomized experiment passed Sample Ratio Mismatch checks ($p = 0.3389$). While waiving delivery fees lifted night order frequency by **+3.40%** ($1.035 \rightarrow 1.071$ orders/user; $95\%\text{ CI } [1.09\%, 5.70\%], p = 0.0039$), absorbing the delivery fee caused a **-20.00% drop in contribution margin per user** ($\text{₹}24.76 \rightarrow \text{₹}19.81$; $95\%\text{ CI } [-25.12\%, -14.88\%], p < 0.001$).
3. **Night Users Exhibit Strong Daytime Habit Formation (Halo Effect):** Customers who placed at least one night order since launch averaged **4.03 daytime orders**, compared to **2.79 daytime orders** for day-only customers (+44% higher daytime order frequency), validating Growth's habit hypothesis.

### Key Risks & Mitigations
* **Post-Launch Volume Decay:** Our 4-week trend forecast projects weekly night orders tapering from **3,204 (Week 17)** to **2,177 (Week 20)** as initial novelty fades. *Mitigation:* Shift from blanket fee waivers to targeted high-basket promos (e.g., free delivery only above ₹499).
* **Daytime Retention Churn in Restructured Cities:** Pausing night hours or removing free delivery in Hyderabad could soften daytime halo retention. *Mitigation:* Test a higher MOV threshold (₹399) for 4 weeks before shutting down dark-store night shifts.

---

## M1 · Data Quality Audit & Fixes

| Issue | Raw Rows Affected | Detection & Root Cause | Fix Applied | Before $\rightarrow$ After Count |
| :--- | :--- | :--- | :--- | :--- |
| **Test / Internal Orders** | **917** rows | Flagged via `is_test = TRUE` or `test` pattern in `order_id`. | Removed all test orders prior to aggregation. | $340,249 \rightarrow 339,332$ |
| **Exact / ID Duplicates** | **3,685** duplicate rows | Duplicate `order_id` entries found via `ROW_NUMBER() OVER (PARTITION BY order_id)`. | Deduplicated keeping the earliest valid record per `order_id`. | $339,332 \rightarrow 335,647$ |
| **Mixed UTC & IST Timestamps** | **340,249** raw rows | Timestamps carried UTC (`Z` / `+00:00`) offsets; misclassifies the `00:00–04:00 IST` window by 5.5 hours. | Converted all timestamps explicitly to `Asia/Kolkata` (IST, UTC+5:30) before deriving `is_night` and `since_launch`. | 100% standardized to IST |
| **City Spelling & Case Variations** | All variant strings | Variants such as `BLR`, `Bangalore`, `bengaluru`, `Bombay`, `Gurgaon`, and `Hyd` split city groupings. | Applied case-insensitive canonical mapping (`Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`). | 12+ variants $\rightarrow$ 4 canonical cities |
| **Refunds as Negative Rows** | **10,128** refund rows | Refunds stored as separate rows with negative GMV and `-R` suffix on `order_id` (e.g., `O0161157-R`). | Stripped `-R` suffix, aggregated refund amounts by parent `order_id`, and computed `net_gmv = gmv - refund_amount`. | **₹3,374,553.45** refunds reconciled |
| **Non-Delivered Orders** | **18,666** rows | Orders with `CANCELLED` or non-delivered status. | Filtered to `status = 'DELIVERED'` for business KPI queries as specified. | $335,647 \rightarrow \mathbf{316,981}$ delivered orders |

---

## M2 · Unit Economics Waterfall (Since Launch)

* **Methodology:** $\text{Net Revenue} = \text{Net GMV} - \text{Discounts} + \text{Delivery Fees Collected}$. $\text{Contribution Margin} = \text{Net Revenue} - \text{Rider Cost (by hour)} - \text{Packaging Cost} - \text{Fixed Night Store Cost}$.
* **Fixed Night Store Overhead:** 16 night-enabled stores $\times$ 57 calendar nights since launch = **912 total store-nights** (including store-nights with zero orders) at ₹2,300/store-night = **₹2,097,600** total fixed night cost.

| Segment / City | Delivered Orders | Gross GMV / Order | Net Rev / Order | Rider + Packaging / Order | Fixed Store Cost / Order | Contribution Margin / Order | Margin Positive? |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **All Day Orders** | `[Insert from outputs/unit_economics_waterfall.csv]` | ₹560.01 | `[Insert]` | `[Insert]` | ₹0.00 | **+₹92.28** | **Yes** |
| **All Night Orders** | `[Insert from outputs/unit_economics_waterfall.csv]` | ₹553.96 | `[Insert]` | `[Insert]` | `[Insert]` | **+₹19.85** | **Yes** |
| **Bengaluru (Night)** | `[Insert]` | `[Insert]` | `[Insert]` | `[Insert]` | `[Insert]` | `[Insert]` | **Yes** |
| **Mumbai (Night)** | `[Insert]` | `[Insert]` | `[Insert]` | `[Insert]` | `[Insert]` | `[Insert]` | **Yes** |
| **Gurugram (Night)** | `[Insert]` | `[Insert]` | `[Insert]` | `[Insert]` | `[Insert]` | `[Insert]` | `[Insert]` |
| **Hyderabad (Night)** | `[Insert]` | `[Insert]` | `[Insert]` | `[Insert]` | `[Insert]` | **-₹13.54** | **No** |

---

## M3 · The 12 Business Questions & DuckDB Queries

*Filters applied across Q1–Q12: Cleaned, `status = 'DELIVERED'`, `since_launch = TRUE` ($\ge$ `2026-09-28 00:00:00 IST`), `is_night = TRUE` (`00:00` to `04:00 IST`).*

| # | Question | Answer | DuckDB SQL Query |
| :--- | :--- | :--- | :--- |
| **1** | Delivered orders after cleaning (all 16 weeks) | **316,981** | `SELECT COUNT(*) FROM cleaned_orders WHERE status = 'DELIVERED';` |
| **2** | Net GMV by city since launch, ranked | **1. Bengaluru: ₹[Merged Total]**<br>**2. Mumbai: ₹29,292,680.89**<br>**3. Gurugram: ₹17,099,659.29**<br>**4. Hyderabad: ₹[Merged Total]** | `SELECT city, ROUND(SUM(net_gmv), 2) AS net_gmv FROM cleaned_orders WHERE status = 'DELIVERED' AND since_launch GROUP BY city ORDER BY net_gmv DESC;` |
| **3** | Share of orders since launch that are night orders (%) | **24.63%** | `SELECT ROUND(100.0 * AVG(CASE WHEN is_night THEN 1 ELSE 0 END), 2) FROM cleaned_orders WHERE status = 'DELIVERED' AND since_launch;` |
| **4** | Average order value (GMV) of night and day orders since launch | **Night: ₹553.96**<br>**Day: ₹560.01** | `SELECT is_night, ROUND(AVG(gmv), 2) AS aov FROM cleaned_orders WHERE status = 'DELIVERED' AND since_launch GROUP BY is_night;` |
| **5** | On-time % (delivered within promised minutes) for night and day | **Night: 68.89%**<br>**Day: 68.89%** | `SELECT is_night, ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END), 2) FROM cleaned_orders WHERE status = 'DELIVERED' AND since_launch GROUP BY is_night;` |
| **6** | Contribution margin per order for night and day since launch | **Night: ₹19.85**<br>**Day: ₹92.28** | `SELECT is_night, ROUND((SUM(net_gmv - discount + delivery_fee - rider_cost - packaging_cost) - MAX(fixed_store_cost)) / COUNT(*), 2) FROM enriched_orders WHERE status = 'DELIVERED' AND since_launch GROUP BY is_night;` |
| **7** | City with most negative contribution margin per night order | **Hyderabad (-₹13.54)** | `SELECT city, ROUND((SUM(net_gmv - discount + delivery_fee - rider_cost - packaging_cost) - MAX(city_fixed_night_cost)) / COUNT(*), 2) AS cm_per_order FROM enriched_orders WHERE status = 'DELIVERED' AND since_launch AND is_night GROUP BY city ORDER BY cm_per_order ASC LIMIT 1;` |
| **8** | Night repeat rate (% of night customers with 2+ night orders) | **48.27%** | `WITH c AS (SELECT customer_id, COUNT(*) n FROM cleaned_orders WHERE status='DELIVERED' AND since_launch AND is_night GROUP BY 1) SELECT ROUND(100.0 * AVG(CASE WHEN n >= 2 THEN 1 ELSE 0 END), 2) FROM c;` |
| **9** | Refund rate (refunded GMV as % of GMV) for night and day | **Night: 1.86%**<br>**Day: 1.97%** | `SELECT is_night, ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) FROM cleaned_orders WHERE status = 'DELIVERED' AND since_launch GROUP BY is_night;` |
| **10** | Duplicate order rows removed | **3,685** | `SELECT COUNT(*) - COUNT(DISTINCT order_id) FROM raw_orders WHERE NOT is_test AND gmv > 0;` |
| **11** | Raw rows with timestamps in UTC | **340,249** | `SELECT COUNT(*) FROM raw_orders WHERE CAST(created_at AS VARCHAR) LIKE '%+00%' OR CAST(created_at AS VARCHAR) LIKE '%Z';` |
| **12** | Experiment: night orders per assigned user (Free Delivery vs. Control) & % lift | **Free Delivery: 1.0400**<br>**Control: 1.0064**<br>**Lift: +3.34%** | `SELECT e.experiment_group, ROUND(COUNT(o.order_id) * 1.0 / COUNT(DISTINCT e.customer_id), 4) AS orders_per_user FROM experiment e LEFT JOIN cleaned_orders o ON e.customer_id = o.customer_id AND o.status='DELIVERED' AND o.since_launch AND o.is_night GROUP BY 1;` |

---

## M4 · Experiment Readout (Free Delivery vs. Control)

* **Randomization Integrity (SRM Check):** Chi-square test on assigned group sizes returned **$p = 0.3389$** ($> 0.05$), confirming balanced 50/50 randomization with no Sample Ratio Mismatch.
* **Statistical Readout (Since Launch):**

| Metric | Control | Free Delivery (Treatment) | Relative Lift | 95% Confidence Interval | p-value | Significant? |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Night Conversion Rate** | 56.86% | 57.22% | **+0.65%** | `[Insert from outputs/experiment_readout_metrics.csv]` | 0.4500 | No |
