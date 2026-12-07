-- Rank contract-tenure groups by monthly charges associated with churned customers.
WITH grouped AS (
    SELECT Contract AS contract, tenure_segment, COUNT(*) AS customers, SUM(churn_flag) AS churned,
           SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS churned_mrr
    FROM customers
    GROUP BY Contract, tenure_segment
), ranked AS (
    SELECT *, ROW_NUMBER() OVER (ORDER BY churned_mrr DESC, contract, tenure_segment) AS exposure_rank
    FROM grouped
)
SELECT contract, tenure_segment, customers, churned, churned_mrr,
       1.0 * churned_mrr / (SELECT SUM(churned_mrr) FROM grouped) AS exposure_share,
       SUM(1.0 * churned_mrr / (SELECT SUM(churned_mrr) FROM grouped))
           OVER (ORDER BY exposure_rank) AS cumulative_share,
       exposure_rank
FROM ranked
ORDER BY exposure_rank;
