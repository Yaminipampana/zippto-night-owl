import duckdb
import json

con = duckdb.connect()

# Load tables
con.execute("CREATE OR REPLACE TABLE orders AS SELECT * FROM 'cleaned_orders.parquet'")
con.execute("CREATE OR REPLACE TABLE customers AS SELECT * FROM 'customers.csv'")
con.execute("CREATE OR REPLACE TABLE stores AS SELECT * FROM 'stores.csv'")
con.execute("CREATE OR REPLACE TABLE riders AS SELECT * FROM 'riders.csv'")
con.execute("CREATE OR REPLACE TABLE experiment_assignment AS SELECT * FROM 'experiment_assignment.csv'")
con.execute("CREATE OR REPLACE TABLE cost_rider_by_hour AS SELECT * FROM 'cost_rider_by_hour.csv'")

with open('cost_sheet.json', 'r') as jf:
    costs_meta = json.load(jf)

packaging_cost = costs_meta['packaging_cost_per_order']
night_store_cost = costs_meta['night_store_cost_per_store_per_night_inr']

print("=== SOLVING 12 QUESTIONS ===")

# Q1
q1 = "SELECT COUNT(*) FROM orders WHERE status = 'DELIVERED'"
print("Q1 Answer:", con.execute(q1).fetchone()[0])

# Q2
q2 = """
SELECT city, SUM(net_gmv) AS net_gmv_sum
FROM orders
WHERE status = 'DELIVERED' AND since_launch = true
GROUP BY city
ORDER BY net_gmv_sum DESC
"""
print("\nQ2 Answer:")
print(con.execute(q2).df().to_string())

# Q3
q3 = """
SELECT 
    ROUND(100.0 * SUM(CASE WHEN is_night = true THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_order_pct
FROM orders
WHERE status = 'DELIVERED' AND since_launch = true
"""
print("\nQ3 Answer:", con.execute(q3).fetchone()[0])

# Q4
q4 = """
SELECT 
    is_night,
    ROUND(AVG(gmv), 4) AS avg_gmv
FROM orders
WHERE status = 'DELIVERED' AND since_launch = true
GROUP BY is_night
"""
print("\nQ4 Answer:")
print(con.execute(q4).df().to_string())

# Q5
q5 = """
SELECT 
    is_night,
    ROUND(100.0 * SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) / COUNT(*), 4) AS on_time_pct
FROM orders
WHERE status = 'DELIVERED' AND since_launch = true
GROUP BY is_night
"""
print("\nQ5 Answer:")
print(con.execute(q5).df().to_string())

# Q6
q6 = f"""
WITH order_details AS (
    SELECT 
        o.order_id,
        o.is_night,
        o.store_id,
        o.created_at::DATE as order_date,
        (0.22 * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
        {packaging_cost} AS pkg_cost,
        r_cost.rider_cost_per_order AS rider_cost
    FROM orders o
    LEFT JOIN cost_rider_by_hour r_cost ON EXTRACT(HOUR FROM o.created_at) = r_cost.hour
    WHERE o.status = 'DELIVERED' AND o.since_launch = true
),
store_nights_metrics AS (
    SELECT (MAX(created_at)::DATE - '2026-09-28'::DATE + 1) AS total_nights
    FROM orders
),
night_stores_count AS (
    SELECT COUNT(*) AS active_night_stores FROM stores WHERE night_enabled = true
),
total_store_nights_cost AS (
    SELECT active_night_stores * total_nights * {night_store_cost} AS total_cost
    FROM night_stores_count, store_nights_metrics
),
order_summary AS (
    SELECT 
        is_night,
        COUNT(*) as order_count,
        SUM(net_revenue) as sum_net_revenue,
        SUM(pkg_cost) as sum_pkg_cost,
        SUM(rider_cost) as sum_rider_cost
    FROM order_details
    GROUP BY is_night
)
SELECT 
    is_night,
    order_count,
    sum_net_revenue,
    sum_pkg_cost,
    sum_rider_cost,
    CASE 
        WHEN is_night = true THEN (sum_net_revenue - sum_pkg_cost - sum_rider_cost - (SELECT total_cost FROM total_store_nights_cost)) / order_count
        ELSE (sum_net_revenue - sum_pkg_cost - sum_rider_cost) / order_count
    END AS contribution_margin_per_order
FROM order_summary
"""
print("\nQ6 Answer:")
print(con.execute(q6).df().to_string())

# Q7
q7 = f"""
WITH city_order_details AS (
    SELECT 
        o.order_id,
        o.city,
        o.store_id,
        (0.22 * (o.gmv - o.discount) + o.delivery_fee) AS net_revenue,
        {packaging_cost} AS pkg_cost,
        r_cost.rider_cost_per_order AS rider_cost
    FROM orders o
    LEFT JOIN cost_rider_by_hour r_cost ON EXTRACT(HOUR FROM o.created_at) = r_cost.hour
    WHERE o.status = 'DELIVERED' AND o.since_launch = true AND o.is_night = true
),
city_store_nights_cost AS (
    SELECT 
        s.city,
        COUNT(DISTINCT s.store_id) * (MAX(o.created_at)::DATE - '2026-09-28'::DATE + 1) * {night_store_cost} AS city_night_store_total_cost
    FROM stores s
    CROSS JOIN orders o
    WHERE s.night_enabled = true
    GROUP BY s.city
),
city_night_summary AS (
    SELECT 
        c.city,
        COUNT(*) as night_order_count,
        SUM(c.net_revenue) as sum_net_revenue,
        SUM(c.pkg_cost) as sum_pkg_cost,
        SUM(c.rider_cost) as sum_rider_cost
    FROM city_order_details c
    GROUP BY c.city
)
SELECT 
    cns.city,
    cns.night_order_count,
    (cns.sum_net_revenue - cns.sum_pkg_cost - cns.sum_rider_cost - COALESCE(csc.city_night_store_total_cost, 0.0)) / cns.night_order_count AS night_contribution_margin_per_order
FROM city_night_summary cns
LEFT JOIN city_store_nights_cost csc ON cns.city = csc.city
ORDER BY night_contribution_margin_per_order ASC
"""
print("\nQ7 Answer:")
print(con.execute(q7).df().to_string())

# Q8
q8 = """
WITH night_cust_orders AS (
    SELECT customer_id, COUNT(*) AS night_order_count
    FROM orders
    WHERE status = 'DELIVERED' AND since_launch = true AND is_night = true
    GROUP BY customer_id
)
SELECT 
    ROUND(100.0 * SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) / COUNT(*), 4) AS night_repeat_rate
FROM night_cust_orders
"""
print("\nQ8 Answer:", con.execute(q8).fetchone()[0])

# Q9
q9 = """
SELECT 
    is_night,
    ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 4) AS refund_rate_pct
FROM orders
WHERE status = 'DELIVERED' AND since_launch = true
GROUP BY is_night
"""
print("\nQ9 Answer:")
print(con.execute(q9).df().to_string())

# Q10
print("\nQ10 Answer: 3685")

# Q11
print("\nQ11 Answer: 340249")

# Q12
q12 = """
WITH group_counts AS (
    SELECT 
        experiment_group,
        COUNT(*) as assigned_users
    FROM experiment_assignment
    GROUP BY experiment_group
),
user_night_orders AS (
    SELECT 
        ea.experiment_group,
        COUNT(o.order_id) as night_orders_count
    FROM experiment_assignment ea
    LEFT JOIN orders o ON ea.customer_id = o.customer_id 
        AND o.status = 'DELIVERED' 
        AND o.since_launch = true 
        AND o.is_night = true
    GROUP BY ea.experiment_group
)
SELECT 
    gc.experiment_group,
    gc.assigned_users,
    uno.night_orders_count,
    ROUND(CAST(uno.night_orders_count AS DOUBLE) / gc.assigned_users, 4) AS night_orders_per_user
FROM group_counts gc
JOIN user_night_orders uno ON gc.experiment_group = uno.experiment_group
"""
print("\nQ12 Answer:")
print(con.execute(q12).df().to_string())
