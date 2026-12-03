-- 业务问题：合同与在网组合的风险、价值象限表现如何？输入表：dwd_customers。输出列：quadrant、customers、churned、churn_rate、churned_mrr。
WITH risk AS (SELECT Contract, tenure_segment, 1.0*SUM(churn_flag)/COUNT(*) AS risk_rate FROM dwd_customers GROUP BY Contract, tenure_segment),
classified AS (SELECT d.*, CASE
 WHEN d.high_value=1 AND r.risk_rate >= (SELECT 1.0*SUM(churn_flag)/COUNT(*) FROM dwd_customers) THEN '高价值高风险'
 WHEN d.high_value=1 THEN '高价值低风险'
 WHEN r.risk_rate >= (SELECT 1.0*SUM(churn_flag)/COUNT(*) FROM dwd_customers) THEN '低价值高风险'
 ELSE '低价值低风险' END AS quadrant FROM dwd_customers d JOIN risk r ON d.Contract=r.Contract AND d.tenure_segment=r.tenure_segment)
SELECT quadrant, COUNT(*) AS customers, SUM(churn_flag) AS churned, 1.0*SUM(churn_flag)/COUNT(*) AS churn_rate, SUM(CASE WHEN churn_flag=1 THEN MonthlyCharges ELSE 0 END) AS churned_mrr FROM classified GROUP BY quadrant;
