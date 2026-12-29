//! Shared native and browser JSON transport for the qualified soil routines.

use crate::coupled_sleeper::{solve_coupled_sleeper_study, BilateralSeatLink};
use crate::footing::solve_rigid_footing_contact;
use crate::sleeper::{solve_standalone_winkler_sleeper, SleeperPointLoad, WinklerSleeperSpec};
use crate::SubgradeModulusKnM3;
use serde::Deserialize;
use ss_ir::{CaseId, StructuralModel};

#[derive(Deserialize)]
#[serde(
    tag = "operation",
    content = "input",
    rename_all = "snake_case",
    deny_unknown_fields
)]
enum Request {
    RigidFooting {
        bx_m: f64,
        bz_m: f64,
        ks: SubgradeModulusKnM3,
        p_down_kn: f64,
        mx_app_knm: f64,
        mz_app_knm: f64,
        hx_kn: f64,
        hz_kn: f64,
        mu_slide: f64,
    },
    WinklerSleeper {
        spec: WinklerSleeperSpec,
        loads: Vec<SleeperPointLoad>,
        include_self_weight: bool,
        max_elem_len_m: f64,
    },
    CoupledSleeper {
        frame_model: Box<StructuralModel>,
        sleepers: Vec<WinklerSleeperSpec>,
        seat_links: Vec<BilateralSeatLink>,
        case_id: String,
        primary_factors: Vec<(CaseId, f64)>,
        include_sleeper_self_weight: bool,
        coarse_max_elem_m: f64,
        source_binding_stale: bool,
    },
}

// The Workbench coupled study limits the refined sleeper part to 720 vertical
// and rotational coordinates. Bound the transport's allocation before meshing.
fn verify_mesh_budget(
    specs: &[WinklerSleeperSpec],
    max_element_m: f64,
    extra_stations: usize,
) -> Result<(), String> {
    if !max_element_m.is_finite() || max_element_m <= 0.0 {
        return Err("Sleeper mesh element length must be finite and positive".into());
    }
    let nodes = specs
        .iter()
        .map(|s| {
            (s.length_m.max(0.0) / max_element_m).ceil() + s.seat_positions_m.len() as f64 + 1.0
        })
        .sum::<f64>()
        + extra_stations as f64;
    if !nodes.is_finite() || nodes * 2.0 > 720.0 {
        return Err(
            "Rust soil review exceeds the Workbench mesh budget of 720 sleeper coordinates".into(),
        );
    }
    Ok(())
}

pub fn solve_soil_json(payload: &str) -> Result<String, String> {
    let request: Request = serde_json::from_str(payload).map_err(|error| error.to_string())?;
    let encoded = match request {
        Request::RigidFooting {
            bx_m,
            bz_m,
            ks,
            p_down_kn,
            mx_app_knm,
            mz_app_knm,
            hx_kn,
            hz_kn,
            mu_slide,
        } => serde_json::to_string(&solve_rigid_footing_contact(
            bx_m, bz_m, ks, p_down_kn, mx_app_knm, mz_app_knm, hx_kn, hz_kn, mu_slide,
        )),
        Request::WinklerSleeper {
            spec,
            loads,
            include_self_weight,
            max_elem_len_m,
        } => {
            verify_mesh_budget(std::slice::from_ref(&spec), max_elem_len_m, loads.len())?;
            serde_json::to_string(&solve_standalone_winkler_sleeper(
                &spec,
                &loads,
                include_self_weight,
                max_elem_len_m,
            ))
        }
        Request::CoupledSleeper {
            frame_model,
            sleepers,
            seat_links,
            case_id,
            primary_factors,
            include_sleeper_self_weight,
            coarse_max_elem_m,
            source_binding_stale,
        } => {
            verify_mesh_budget(&sleepers, coarse_max_elem_m / 2.0, seat_links.len())?;
            serde_json::to_string(&solve_coupled_sleeper_study(
                &frame_model,
                &sleepers,
                &seat_links,
                &case_id,
                &primary_factors,
                include_sleeper_self_weight,
                coarse_max_elem_m,
                source_binding_stale,
            ))
        }
    };
    encoded.map_err(|error| error.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::{json, Value};

    #[test]
    fn rigid_footing_transport_reports_pressure_and_checks_operation() {
        let mut request = json!({
            "operation": "rigid_footing",
            "input": {
                "bx_m": 2.0, "bz_m": 2.0, "ks": 30000.0, "p_down_kn": 40.0,
                "mx_app_knm": 0.0, "mz_app_knm": 0.0, "hx_kn": 0.0, "hz_kn": 0.0,
                "mu_slide": 0.4
            }
        });
        let result: Value =
            serde_json::from_str(&solve_soil_json(&request.to_string()).unwrap()).unwrap();
        assert_eq!(result["contact_state"], "FullContact");
        assert_eq!(result["q_max_kpa"], 10.0);

        request["input"]["extra"] = json!(false);
        assert!(solve_soil_json(&request.to_string()).is_err());
        request["operation"] = json!("unsupported");
        assert!(solve_soil_json(&request.to_string()).is_err());
    }

    #[test]
    fn sleeper_transport_caps_refined_mesh_before_allocation() {
        let request = json!({
            "operation": "winkler_sleeper",
            "input": {
                "spec": {
                    "kind": "GroundWinklerRc", "length_m": 5.0, "bearing_width_b_m": 0.4,
                    "concrete_e_kpa": 30_000_000.0, "effective_ei_knm2": 20_000.0,
                    "unit_weight_kn_m3": 24.0, "cross_section_area_m2": 0.2,
                    "subgrade_modulus": 30_000.0, "seat_positions_m": [],
                    "end_restraints": [false, false]
                },
                "loads": [], "include_self_weight": true, "max_elem_len_m": 0.0001
            }
        });
        assert!(solve_soil_json(&request.to_string())
            .unwrap_err()
            .contains("mesh budget"));
    }
}
