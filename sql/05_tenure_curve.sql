-- 业务问题：不同合同下各在网月数客户的横截面流失率如何？输入表：dwd_customers。输出列：contract、tenure、customers、churned、churn_rate。
SELECT Contract AS contract, tenure, COUNT(*) AS customers, SUM(churn_flag) AS churned, 1.0*SUM(churn_flag)/COUNT(*) AS churn_rate
FROM dwd_customers GROUP BY Contract, tenure;
