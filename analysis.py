import pandas as pd
import numpy as np
import duckdb
import json
import os
import matplotlib.pyplot as plt
import seaborn as sns
from scipy import stats

# Connect to duckdb
con = duckdb.connect()

# 1. Load data
con.execute("CREATE OR REPLACE TABLE orders AS SELECT * FROM 'cleaned_orders.parquet'")
con.execute("CREATE OR REPLACE TABLE customers AS SELECT * FROM 'customers.csv'")
con.execute("CREATE OR REPLACE TABLE stores AS SELECT * FROM 'stores.csv'")
con.execute("CREATE OR REPLACE TABLE riders AS SELECT * FROM 'riders.csv'")
con.execute("CREATE OR REPLACE TABLE experiment AS SELECT * FROM 'experiment_assignment.csv'")
con.execute("CREATE OR REPLACE TABLE rider_costs AS SELECT * FROM 'cost_rider_by_hour.csv'")

# Fetch parameters from cost_sheet.json
with open('cost_sheet.json', 'r') as f:
    cost_params = json.load(f)

gross_margin = cost_params['gross_margin_on_goods']
pkg_cost_per_order = cost_params['packaging_cost_per_order']
night_store_cost = cost_params['night_store_cost_per_store_per_night_inr']

print("=== Starting Analysis ===")

# Part 1: M2 Unit Economics
active_days = con.execute("SELECT COUNT(DISTINCT CAST(created_at AS DATE)) FROM orders WHERE CAST(created_at AS DATE) >= '2026-09-28'").fetchone()[0]

active_night_stores = con.execute("SELECT COUNT(*) FROM stores WHERE night_enabled = true").fetchone()[0]

total_store_nights = active_night_stores * active_days
total_fixed_night_cost = total_store_nights * night_store_cost
print(f"Active days since launch: {active_days}, Night Stores: {active_night_stores}, Total Store Nights: {total_store_nights}")

# Query to build the detailed margin waterfall by City and Hour Band
con.execute(f"""
CREATE OR REPLACE TABLE base_unit_econ AS
SELECT 
    city,
    is_night,
    COUNT(order_id) as total_orders,
    SUM(gmv) as total_gmv,
    SUM(refund_amount) as total_refunds,
    SUM(net_gmv) as total_net_gmv,
    SUM(discount) as total_discounts,
    SUM(delivery_fee) as total_delivery_fees,
    SUM({gross_margin} * (gmv - discount) + delivery_fee) as total_net_revenue,
    SUM({pkg_cost_per_order}) as total_pkg_cost,
    SUM(r.rider_cost_per_order) as total_rider_cost
FROM orders o
LEFT JOIN rider_costs r ON EXTRACT(HOUR FROM o.created_at) = r.hour
WHERE since_launch = true
GROUP BY city, is_night
""")

con.execute("CREATE OR REPLACE TABLE night_stores_by_city AS SELECT city, COUNT(*) as num_stores FROM stores WHERE night_enabled = true GROUP BY city")

unit_econ_df = con.execute(f"""
SELECT 
    b.*,
    COALESCE(ns.num_stores, 0) as night_stores,
    CASE 
        WHEN b.is_night = true THEN COALESCE(ns.num_stores, 0) * {active_days} * {night_store_cost}
        ELSE 0.0
    END as total_night_store_fixed_cost
FROM base_unit_econ b
LEFT JOIN night_stores_by_city ns ON b.city = ns.city
""").df()

unit_econ_df['city'] = unit_econ_df['city'].str.capitalize()
unit_econ_df = unit_econ_df.groupby(['city', 'is_night']).sum().reset_index()

unit_econ_df['contribution_margin'] = (
    unit_econ_df['total_net_revenue'] - 
    unit_econ_df['total_pkg_cost'] - 
    unit_econ_df['total_rider_cost'] - 
    unit_econ_df['total_night_store_fixed_cost']
)
unit_econ_df['contribution_margin_per_order'] = unit_econ_df['contribution_margin'] / unit_econ_df['total_orders']

unit_econ_df.to_csv('outputs/unit_economics_waterfall.csv', index=False)
print("Saved M2 Unit Economics to outputs/unit_economics_waterfall.csv")

# Part 2: M4 Experiment Readout
user_stats = con.execute(f"""
SELECT 
    e.customer_id,
    e.experiment_group,
    COUNT(CASE WHEN o.since_launch = true AND o.is_night = true THEN o.order_id END) as night_orders,
    COALESCE(SUM(CASE WHEN o.since_launch = true AND o.is_night = true THEN o.gmv END), 0) as night_gmv,
    COALESCE(SUM(CASE WHEN o.since_launch = true AND o.is_night = true THEN o.net_gmv END), 0) as night_net_gmv,
    COALESCE(SUM(CASE WHEN o.since_launch = true AND o.is_night = true THEN ({gross_margin} * (o.gmv - o.discount) + o.delivery_fee) END), 0) as night_net_rev,
    COALESCE(SUM(CASE WHEN o.since_launch = true AND o.is_night = true THEN r.rider_cost_per_order + {pkg_cost_per_order} END), 0) as night_var_cost
FROM experiment e
LEFT JOIN orders o ON e.customer_id = o.customer_id
LEFT JOIN rider_costs r ON EXTRACT(HOUR FROM o.created_at) = r.hour
GROUP BY e.customer_id, e.experiment_group
""").df()

tot_exp_night_orders = user_stats['night_orders'].sum()
fixed_cost_per_order = total_fixed_night_cost / tot_exp_night_orders if tot_exp_night_orders > 0 else 0
user_stats['night_cm'] = user_stats['night_net_rev'] - user_stats['night_var_cost'] - (user_stats['night_orders'] * fixed_cost_per_order)

observed = user_stats['experiment_group'].value_counts()
total_obs = observed.sum()
chi2, p_srm = stats.chisquare(f_obs=observed.values, f_exp=[total_obs/2, total_obs/2])
srm_flag = "FAILED (SRM present)" if p_srm < 0.01 else "PASSED"
print(f"SRM Check: {srm_flag} (p-value: {p_srm:.4f})")

groups = user_stats.groupby('experiment_group')
summary_data = []
for name, group in groups:
    n_users = len(group)
    converted = (group['night_orders'] > 0).sum()
    conv_rate = converted / n_users
    orders_mean = group['night_orders'].mean()
    orders_std = group['night_orders'].std()
    
    converted_users = group[group['night_orders'] > 0]
    aov_mean = (converted_users['night_gmv'] / converted_users['night_orders']).mean() if len(converted_users) > 0 else 0
    
    cm_mean = group['night_cm'].mean()
    cm_std = group['night_cm'].std()
    
    summary_data.append({
        'group': name,
        'n_users': n_users,
        'converted': converted,
        'conversion_rate': conv_rate,
        'orders_mean': orders_mean,
        'orders_std': orders_std,
        'aov_mean': aov_mean,
        'cm_mean': cm_mean,
        'cm_std': cm_std,
        'raw_orders': group['night_orders'].sum(),
        'raw_cm': group['night_cm'].sum()
    })

summary_df = pd.DataFrame(summary_data).set_index('group')
print("\n=== Experiment Summary Table ===")
print(summary_df.to_string())

control = user_stats[user_stats['experiment_group'] == 'control']
treatment = user_stats[user_stats['experiment_group'] == 'free_delivery']

p1, p2 = summary_df.loc['control', 'conversion_rate'], summary_df.loc['free_delivery', 'conversion_rate']
n1, n2 = summary_df.loc['control', 'n_users'], summary_df.loc['free_delivery', 'n_users']
p_pool = (summary_df.loc['control', 'converted'] + summary_df.loc['free_delivery', 'converted']) / (n1 + n2)
se_conv = np.sqrt(p_pool * (1 - p_pool) * (1/n1 + 1/n2))
z_conv = (p2 - p1) / se_conv
p_val_conv = 2 * (1 - stats.norm.cdf(abs(z_conv)))
conv_lift = (p2 - p1) / p1
conv_ci_lower = conv_lift - 1.96 * se_conv / p1
conv_ci_upper = conv_lift + 1.96 * se_conv / p1

t_freq, p_val_freq = stats.ttest_ind(treatment['night_orders'], control['night_orders'], equal_var=False)
freq_lift = (treatment['night_orders'].mean() - control['night_orders'].mean()) / control['night_orders'].mean()
se_freq = np.sqrt(treatment['night_orders'].var()/n2 + control['night_orders'].var()/n1)
freq_ci_lower = freq_lift - 1.96 * se_freq / control['night_orders'].mean()
freq_ci_upper = freq_lift + 1.96 * se_freq / control['night_orders'].mean()

t_cm, p_val_cm = stats.ttest_ind(treatment['night_cm'], control['night_cm'], equal_var=False)
cm_lift = (treatment['night_cm'].mean() - control['night_cm'].mean()) / control['night_cm'].mean()
se_cm = np.sqrt(treatment['night_cm'].var()/n2 + control['night_cm'].var()/n1)
cm_ci_lower = cm_lift - 1.96 * se_cm / control['night_cm'].mean()
cm_ci_upper = cm_lift + 1.96 * se_cm / control['night_cm'].mean()

exp_metrics = pd.DataFrame({
    'Metric': ['Conversion Rate', 'Order Frequency', 'Contribution Margin per User'],
    'Control': [p1, control['night_orders'].mean(), control['night_cm'].mean()],
    'Treatment': [p2, treatment['night_orders'].mean(), treatment['night_cm'].mean()],
    'Lift (%)': [conv_lift*100, freq_lift*100, cm_lift*100],
    '95% CI Lower (%)': [conv_ci_lower*100, freq_ci_lower*100, cm_ci_lower*100],
    '95% CI Upper (%)': [conv_ci_upper*100, freq_ci_upper*100, cm_ci_upper*100],
    'p-value': [p_val_conv, p_val_freq, p_val_cm]
})

exp_metrics.to_csv('outputs/experiment_readout_metrics.csv', index=False)
print("\nSaved Experiment Metrics to outputs/experiment_readout_metrics.csv")
print(exp_metrics.to_string())

orders_wow = con.execute("""
SELECT 
    EXTRACT(WEEK FROM o.created_at) as wk,
    e.experiment_group,
    COUNT(o.order_id) * 1.0 / COUNT(DISTINCT e.customer_id) as orders_per_user
FROM experiment e
LEFT JOIN orders o ON e.customer_id = o.customer_id AND o.since_launch = true AND o.is_night = true
GROUP BY wk, e.experiment_group
ORDER BY wk, e.experiment_group
""").df()

plt.figure(figsize=(10, 5))
sns.lineplot(data=orders_wow, x='wk', y='orders_per_user', hue='experiment_group', marker='o')
plt.title('Week-over-Week Night Orders per Assigned User')
plt.xlabel('Week')
plt.ylabel('Orders per User')
plt.grid(True)
plt.savefig('outputs/wow_experiment_trend.png')
plt.close()

# Part 3: Bonus Insights & Halo Effect
con.execute("""
CREATE OR REPLACE TABLE user_day_night_activity AS
SELECT 
    customer_id,
    COUNT(CASE WHEN is_night = true THEN order_id END) as night_orders,
    COUNT(CASE WHEN is_night = false THEN order_id END) as day_orders
FROM orders
WHERE since_launch = true
GROUP BY customer_id
""")

halo_df = con.execute("""
SELECT 
    CASE WHEN night_orders > 0 THEN 'Night User' ELSE 'Day-Only User' END as user_segment,
    AVG(day_orders) as avg_day_orders,
    COUNT(customer_id) as user_count
FROM user_day_night_activity
GROUP BY user_segment
""").df()

halo_df.to_csv('outputs/halo_effect_analysis.csv', index=False)
print("\n=== Halo Effect Analysis ===")
print(halo_df.to_string())

weekly_demand = con.execute("""
SELECT 
    EXTRACT(WEEK FROM created_at) as wk,
    COUNT(order_id) as night_orders
FROM orders
WHERE since_launch = true AND is_night = true
GROUP BY wk
ORDER BY wk
""").df()

x = np.arange(len(weekly_demand))
y = weekly_demand['night_orders'].values
slope, intercept, r_val, p_val, std_err = stats.linregress(x, y)

forecast_weeks = np.array([len(weekly_demand) + i for i in range(4)])
forecast_vals = slope * forecast_weeks + intercept

forecast_df = pd.DataFrame({
    'Future_Week': [f'Week {17+i}' for i in range(4)],
    'Forecasted_Night_Orders': np.round(forecast_vals).astype(int)
})
forecast_df.to_csv('outputs/night_demand_forecast.csv', index=False)
print("\n=== 4-Week Night Demand Forecast ===")
print(forecast_df.to_string())

plt.figure(figsize=(10, 5))
plt.plot(weekly_demand['wk'], y, marker='o', label='Actual Night Orders')
plt.plot([f'W{17+i}' for i in range(4)], forecast_vals, marker='x', linestyle='--', color='red', label='Projected Forecast')
plt.title('Night Orders Trend and 4-Week Demand Forecast')
plt.xlabel('Week')
plt.ylabel('Night Orders Count')
plt.legend()
plt.grid(True)
plt.savefig('outputs/night_demand_forecast.png')
plt.close()

print("\n=== All Analysis Tasks Completed Successfully! ===")