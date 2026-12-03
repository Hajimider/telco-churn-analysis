-- 业务问题：合同类型与在网分段的流失分布如何？输入表：dwd_customers。输出列：contract、tenure_segment、customers、churned、churn_rate。
SELECT Contract AS contract, tenure_segment, COUNT(*) AS customers, SUM(churn_flag) AS churned, 1.0*SUM(churn_flag)/COUNT(*) AS churn_rate
FROM dwd_customers GROUP BY Contract, tenure_segment;
