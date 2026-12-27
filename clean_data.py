import pandas as pd
import duckdb

con = duckdb.connect()

# 1. Load raw data safely using null_padding
con.execute("CREATE OR REPLACE TABLE raw_orders AS SELECT * FROM read_csv('orders.csv', null_padding=true);")

total_raw_rows = con.execute("SELECT count(*) FROM raw_orders").fetchone()[0]
print(f'Total Raw Rows: {total_raw_rows}')

# 2. Extract and remove test/internal orders
test_rows_count = con.execute("SELECT count(*) FROM raw_orders WHERE COALESCE(is_test, false) = true OR order_id LIKE '%test%'").fetchone()[0]
print(f'Test Rows Identified: {test_rows_count}')

con.execute("CREATE OR REPLACE TABLE filtered_orders AS SELECT * FROM raw_orders WHERE COALESCE(is_test, false) = false AND order_id NOT LIKE '%test%'")

# 3. Handle duplicates: exact/ID duplicates (keeping the first, but they are exact duplicates based on order_id)
con.execute("CREATE OR REPLACE TABLE deduped_orders AS SELECT * FROM filtered_orders QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY created_at) = 1")

dedup_count = con.execute("SELECT count(*) FROM deduped_orders").fetchone()[0]
removed_dupes = con.execute("SELECT count(*) FROM filtered_orders").fetchone()[0] - dedup_count
print(f'Removed duplicates: {removed_dupes}')

# 4. Standardize City Names
con.execute("""
CREATE OR REPLACE TABLE standardized_orders AS
SELECT *,
    CASE
        WHEN lower(trim(city)) IN ('bengaluru', 'bangalore', 'blr') THEN 'Bengaluru'
        WHEN lower(trim(city)) IN ('mumbai', 'bombay') THEN 'Mumbai'
        WHEN lower(trim(city)) IN ('gurugram', 'gurgaon') THEN 'Gurugram'
        WHEN lower(trim(city)) IN ('hyderabad', 'hyd') THEN 'Hyderabad'
        ELSE trim(city)
    END AS clean_city
FROM deduped_orders
""")

# 5. Handle UTC to IST Timestamp Conversion
con.execute("CREATE OR REPLACE TABLE timestamped_orders AS SELECT *, CAST(created_at AT TIME ZONE 'Asia/Kolkata' AS TIMESTAMP) AS created_at_ist FROM standardized_orders")

# 6. Reconcile Negative/Refund Rows
con.execute("CREATE OR REPLACE TABLE refunds AS SELECT REGEXP_REPLACE(order_id, '-R$', '') AS clean_order_id, ABS(gmv) as refund_amount FROM timestamped_orders WHERE gmv < 0")

# Create final clean orders containing positive delivered orders only, joined with refunds
con.execute("""
CREATE OR REPLACE TABLE final_orders AS
SELECT
    o.order_id,
    o.customer_id,
    o.store_id,
    o.rider_id,
    o.clean_city AS city,
    o.created_at_ist AS created_at,
    o.source_system,
    o.status,
    o.gmv,
    o.discount,
    o.delivery_fee,
    o.promo_code,
    o.promised_minutes,
    o.delivered_minutes,
    COALESCE(r.refund_amount, 0.0) AS refund_amount,
    (o.gmv - COALESCE(r.refund_amount, 0.0)) AS net_gmv,
    CASE WHEN EXTRACT(HOUR FROM o.created_at_ist) >= 0 AND EXTRACT(HOUR FROM o.created_at_ist) < 4 THEN true ELSE false END AS is_night,
    CASE WHEN o.created_at_ist >= '2026-09-28 00:00:00' THEN true ELSE false END AS since_launch
FROM timestamped_orders o
LEFT JOIN refunds r ON o.order_id = r.clean_order_id
WHERE o.gmv >= 0
""")

# Save the final cleaned parquet file
con.execute("COPY final_orders TO 'cleaned_orders.parquet' (FORMAT PARQUET);")
print("Cleaned Parquet saved!")

# Output final checks
final_delivered_count = con.execute("SELECT count(*) FROM final_orders WHERE status = 'DELIVERED'").fetchone()[0]
sum_gmv = con.execute("SELECT sum(gmv) FROM final_orders").fetchone()[0]
sum_refunds = con.execute("SELECT sum(refund_amount) FROM final_orders").fetchone()[0]
print(f'Final Delivered Orders: {final_delivered_count}')
print(f'Sum of GMV: {sum_gmv}')
print(f'Sum of Refunds: {sum_refunds}')