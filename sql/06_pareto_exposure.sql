-- Rank contract-tenure groups by monthly charges associated with churned customers.
WITH grouped AS (
    SELECT
        Contract AS contract,
        tenure_segment,
        COUNT(*) AS customers,
        CAST(SUM(churn_flag) AS SIGNED) AS churned,
        SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS churned_mrr
    FROM customers
    GROUP BY Contract, tenure_segment
),
ranked AS (
    SELECT
        contract,
        tenure_segment,
        customers,
        churned,
        CAST(churned_mrr AS DOUBLE) AS churned_mrr,
        ROW_NUMBER() OVER (ORDER BY churned_mrr DESC, contract, tenure_segment) AS exposure_rank,
        CAST(SUM(churned_mrr) OVER () AS DOUBLE) AS total_churned_mrr
    FROM grouped
)
SELECT
    contract,
    tenure_segment,
    customers,
    churned,
    churned_mrr,
    churned_mrr / NULLIF(total_churned_mrr, 0) AS exposure_share,
    SUM(churned_mrr / NULLIF(total_churned_mrr, 0))
        OVER (ORDER BY exposure_rank ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS cumulative_share,
    exposure_rank
FROM ranked
ORDER BY exposure_rank;
