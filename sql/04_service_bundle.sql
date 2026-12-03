-- 业务问题：网络类型、技术支持与增值服务数对应的流失率如何？输入表：dwd_customers。输出列：network_type、tech_support、service_count、customers、churned、churn_rate。
SELECT network_type, TechSupport AS tech_support, service_count, COUNT(*) AS customers, SUM(churn_flag) AS churned, 1.0*SUM(churn_flag)/COUNT(*) AS churn_rate
FROM dwd_customers GROUP BY network_type, TechSupport, service_count;
