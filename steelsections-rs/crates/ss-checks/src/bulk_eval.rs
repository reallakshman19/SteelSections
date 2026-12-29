use crate::invariant::{CheckStatus, StationEvalOut};
use crate::GoverningReceipt;
use ss_recovery::StationQueryResult;

pub fn sweep_stations_for_case<F>(
    case_id: &str,
    buf: &StationQueryResult,
    range: std::ops::Range<usize>,
    limit_ratio: f64,
    eval_station: F,
    gov: &mut GoverningReceipt,
) where
    F: Fn(f64, f64, f64, f64, f64, f64) -> StationEvalOut,
{
    for i in range {
        let (n, vy, vz, tx, my, mz) = (
            buf.n_kn[i],
            buf.vy_kn[i],
            buf.vz_kn[i],
            buf.tx_knm[i],
            buf.my_knm[i],
            buf.mz_knm[i],
        );
        let res = eval_station(n, vy, vz, tx, my, mz);

        if matches!(
            res.status,
            CheckStatus::Hold | CheckStatus::ElasticReferenceOnly
        ) && gov.status == CheckStatus::Pass
        {
            gov.status = res.status;
        }
        if res.utilization > gov.governing_utilization {
            gov.governing_utilization = res.utilization;
            gov.governing_clause = res.clause.to_string();
            gov.governing_case_id.clear();
            gov.governing_case_id.push_str(case_id);
            gov.governing_station_x_m = buf.station_x_m[i];
            gov.governing_side_flag = buf.side_flag[i];
            gov.section_class = res.section_class;
            gov.concurrent_demands_kn_knm = [n, vy, vz, tx, my, mz];
            if !matches!(
                gov.status,
                CheckStatus::Hold | CheckStatus::ElasticReferenceOnly
            ) {
                gov.status = if res.utilization <= limit_ratio {
                    CheckStatus::Pass
                } else {
                    CheckStatus::Fail
                };
            }
        }
    }
}
