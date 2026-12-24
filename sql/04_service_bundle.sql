-- Churn by network type, technical support, and add-on service count.
SELECT
    network_type,
    TechSupport AS tech_support,
    service_count,
    COUNT(*) AS customers,
    CAST(SUM(churn_flag) AS SIGNED) AS churned,
    CAST(SUM(churn_flag) AS DOUBLE) / COUNT(*) AS churn_rate
FROM customers
GROUP BY network_type, TechSupport, service_count
ORDER BY network_type, TechSupport, service_count;
