-- 业务问题：合同与在网组合中哪些分群贡献了流失月费敞口？输入表：dwd_customers。输出列：contract、tenure_segment、customers、churned、churned_mrr、exposure_share、cumulative_share、exposure_rank。
WITH grouped AS (
 SELECT Contract AS contract, tenure_segment, COUNT(*) AS customers, SUM(churn_flag) AS churned,
        SUM(CASE WHEN churn_flag=1 THEN MonthlyCharges ELSE 0 END) AS churned_mrr
 FROM dwd_customers GROUP BY Contract, tenure_segment
), ranked AS (SELECT *, RANK() OVER (ORDER BY churned_mrr DESC) AS exposure_rank FROM grouped)
SELECT contract, tenure_segment, customers, churned, churned_mrr,
  1.0*churned_mrr/(SELECT SUM(churned_mrr) FROM grouped) AS exposure_share,
  SUM(1.0*churned_mrr/(SELECT SUM(churned_mrr) FROM grouped)) OVER (ORDER BY exposure_rank) AS cumulative_share,
  exposure_rank FROM ranked;
