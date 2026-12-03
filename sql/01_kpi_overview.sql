-- 业务问题：整体客户流失与月费敞口是多少？输入表：dwd_customers。输出列：customers、churned、churn_rate、arpu、mrr、churned_mrr、churned_mrr_share。
SELECT COUNT(*) AS customers, SUM(churn_flag) AS churned,
       1.0 * SUM(churn_flag) / COUNT(*) AS churn_rate,
       AVG(MonthlyCharges) AS arpu, SUM(MonthlyCharges) AS mrr,
       SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) AS churned_mrr,
       1.0 * SUM(CASE WHEN churn_flag = 1 THEN MonthlyCharges ELSE 0 END) / SUM(MonthlyCharges) AS churned_mrr_share
FROM dwd_customers;
