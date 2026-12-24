// ============================================================================
// 电信客户流失分析 —— Power Query M 参数化直连脚本（ADS 汇总表）
// 使用方式：
//   1. 在 Power BI Desktop 中新建文本参数 `OutputsFolder`，填入本地 outputs 目录绝对路径；
//      示例：D:\projects\telco-churn-analysis\outputs
//   2. 在“高级编辑器”中粘贴本脚本，或按表名拆分为独立查询后“关闭并应用”。
// 说明：直接复用 outputs/*.csv 聚合宽表，不在 Power BI 中重复执行 Python 清洗逻辑。
//       全部金额/ROI 均为离线留出集与情景测算结果，非线上真实财务回流。
// ============================================================================

let
    // 默认路径参数（建议在 Power BI 中替换为同名管理参数 OutputsFolder）
    OutputsFolder = "C:\path\to\telco-churn-analysis\outputs",

    LoadAdsCsv = (fileName as text, colTypes as list) as table =>
        let
            FullPath = Text.TrimEnd(OutputsFolder, "\") & "\" & fileName,
            RawDoc = Csv.Document(
                File.Contents(FullPath),
                [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
            ),
            Promoted = Table.PromoteHeaders(RawDoc, [PromoteAllScalars = true]),
            Typed = Table.TransformColumnTypes(Promoted, colTypes, "en-US")
        in
            Typed,

    // 1. 整体 KPI 与月费敞口
    #"01_kpi_overview" = LoadAdsCsv(
        "01_kpi_overview.csv",
        {
            {"customers", Int64.Type},
            {"churned", Int64.Type},
            {"churn_rate", type number},
            {"arpu", type number},
            {"mrr", type number},
            {"churned_mrr", type number},
            {"churned_mrr_share", type number}
        }
    ),

    // 2. 九维分群流失与敞口
    #"02_segment_churn" = LoadAdsCsv(
        "02_segment_churn.csv",
        {
            {"dimension", type text},
            {"segment", type text},
            {"customers", Int64.Type},
            {"churned", Int64.Type},
            {"churn_rate", type number},
            {"lift", type number},
            {"churn_share", type number},
            {"churned_mrr", type number},
            {"rate_rank", Int64.Type}
        }
    ),

    // 3. 合同类型 × 在网时长交叉表
    #"03_cross_contract_tenure" = LoadAdsCsv(
        "03_cross_contract_tenure.csv",
        {
            {"contract", type text},
            {"tenure_segment", type text},
            {"customers", Int64.Type},
            {"churned", Int64.Type},
            {"churn_rate", type number}
        }
    ),

    // 4. 网络类型 × 技术支持 × 增值服务数
    #"04_service_bundle" = LoadAdsCsv(
        "04_service_bundle.csv",
        {
            {"network_type", type text},
            {"tech_support", type text},
            {"service_count", Int64.Type},
            {"customers", Int64.Type},
            {"churned", Int64.Type},
            {"churn_rate", type number}
        }
    ),

    // 5. 合同类型 × 在网月数横截面曲线
    #"05_tenure_curve" = LoadAdsCsv(
        "05_tenure_curve.csv",
        {
            {"contract", type text},
            {"tenure", Int64.Type},
            {"customers", Int64.Type},
            {"churned", Int64.Type},
            {"churn_rate", type number}
        }
    ),

    // 6. 帕累托流失月费敞口
    #"06_pareto_exposure" = LoadAdsCsv(
        "06_pareto_exposure.csv",
        {
            {"contract", type text},
            {"tenure_segment", type text},
            {"customers", Int64.Type},
            {"churned", Int64.Type},
            {"churned_mrr", type number},
            {"exposure_share", type number},
            {"cumulative_share", type number},
            {"exposure_rank", Int64.Type}
        }
    ),

    // 7. 训练集阈值价值风险四象限
    #"07_value_risk_matrix" = LoadAdsCsv(
        "07_value_risk_matrix.csv",
        {
            {"quadrant", type text},
            {"customers", Int64.Type},
            {"churned", Int64.Type},
            {"active_customers", Int64.Type},
            {"churn_rate", type number},
            {"avg_monthly_charge", type number},
            {"churned_mrr", type number}
        }
    ),

    // 8. 144 组外呼情景模拟网格
    #"campaign_scenarios" = LoadAdsCsv(
        "campaign_scenarios.csv",
        {
            {"capacity", type number},
            {"contact_cost", type number},
            {"success_rate", type number},
            {"retain_months", Int64.Type},
            {"selected", Int64.Type},
            {"expected_retained", type number},
            {"expected_value", type number},
            {"net_value", type number},
            {"hit_avg_monthly_charge", type number},
            {"reference_expected_value", type number},
            {"reference_net_value", type number},
            {"reference_roi", type number}
        }
    ),

    // 9. 五种排序策略容量评估（5%-30%）
    #"campaign_capacity" = LoadAdsCsv(
        "campaign_capacity.csv",
        {
            {"capacity", type number},
            {"method", type text},
            {"selected", Int64.Type},
            {"hits", type number},
            {"hit_rate", type number},
            {"lift", type number},
            {"roc_auc", type number},
            {"pr_auc", type number},
            {"covered_churn_mrr", type number},
            {"covered_churn_mrr_share", type number},
            {"hit_avg_monthly_charge", type number}
        }
    ),

    // 10. A/B 分层随机分组协变量均衡检验
    #"ab_balance" = LoadAdsCsv(
        "ab_balance.csv",
        {
            {"covariate", type text},
            {"test", type text},
            {"smd", type number},
            {"p_value", type number}
        }
    ),

    // 11. 九维卡方效应量与多重检验校正
    #"dimension_tests" = LoadAdsCsv(
        "dimension_tests.csv",
        {
            {"dimension", type text},
            {"p_value", type number},
            {"cramers_v", type number},
            {"churn_rate_range", type number},
            {"p_adj_fdr", type number},
            {"p_adj_bonferroni", type number}
        }
    ),

    // 12. 去共线逻辑回归 OR 与置信区间
    #"driver_odds_ratios" = LoadAdsCsv(
        "driver_odds_ratios.csv",
        {
            {"feature", type text},
            {"coefficient", type number},
            {"odds_ratio", type number},
            {"ci_low", type number},
            {"ci_high", type number},
            {"p_value", type number},
            {"significant", type logical}
        }
    ),

    AdsBundle = [
        #"01_kpi_overview" = #"01_kpi_overview",
        #"02_segment_churn" = #"02_segment_churn",
        #"03_cross_contract_tenure" = #"03_cross_contract_tenure",
        #"04_service_bundle" = #"04_service_bundle",
        #"05_tenure_curve" = #"05_tenure_curve",
        #"06_pareto_exposure" = #"06_pareto_exposure",
        #"07_value_risk_matrix" = #"07_value_risk_matrix",
        #"campaign_scenarios" = #"campaign_scenarios",
        #"campaign_capacity" = #"campaign_capacity",
        #"ab_balance" = #"ab_balance",
        #"dimension_tests" = #"dimension_tests",
        #"driver_odds_ratios" = #"driver_odds_ratios"
    ]
in
    AdsBundle
