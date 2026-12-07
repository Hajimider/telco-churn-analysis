-- Churn by network type, technical support, and add-on service count.
SELECT network_type, TechSupport AS tech_support, service_count, COUNT(*) AS customers,
       SUM(churn_flag) AS churned, 1.0 * SUM(churn_flag) / COUNT(*) AS churn_rate
FROM customers
GROUP BY network_type, TechSupport, service_count
ORDER BY network_type, TechSupport, service_count;
