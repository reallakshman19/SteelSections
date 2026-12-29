use crate::section_catalog::{
    lookup_european_section, parametric_pipe_profile, CatalogFamily, CatalogProfile,
};
use crate::{
    AdapterError, CompatibilityContext, DecodedInput, DesignMetadata, EngineMode,
    MemberDesignOverride,
};
use ss_ir::*;
use std::collections::{BTreeMap, HashMap};

#[derive(Debug, Clone, Default)]
struct WindProfile {
    heights_m: Vec<f64>,
    intensities_kpa: Vec<f64>,
}

impl WindProfile {
    /// Returns fractional `(a, b, pressure_kpa)` bands splitting a member at STAAD height thresholds
    /// matching STAAD's step-band open wind evaluation (`y_mid <= h[k]` selects `p[k]`).
    fn height_band_intervals(&self, y_start: f64, y_end: f64) -> Vec<(f64, f64, f64)> {
        let h = &self.heights_m;
        let p = &self.intensities_kpa;
        let n = h.len().min(p.len());
        if n == 0 {
            return Vec::new();
        }
        let rise = y_end - y_start;
        let (y_lo, y_hi) = (y_start.min(y_end), y_start.max(y_end));
        let mut stations = vec![0.0_f64, 1.0_f64];
        if rise.abs() > 1e-7 {
            for &ht in &h[..n] {
                if ht > y_lo + 1e-9 && ht < y_hi - 1e-9 {
                    stations.push((ht - y_start) / rise);
                }
            }
        }
        stations.sort_by(|a, b| a.total_cmp(b));
        stations.dedup_by(|a, b| (*a - *b).abs() < 1e-9);
        let mut out = Vec::with_capacity(stations.len().saturating_sub(1));
        for w in stations.windows(2) {
            let (a, b) = (w[0], w[1]);
            if b - a <= 1e-9 {
                continue;
            }
            let y_mid = y_start + 0.5 * (a + b) * rise;
            let band = h[..n].partition_point(|&ht| ht < y_mid).min(n - 1);
            out.push((a, b, p[band]));
        }
        out
    }
}

#[derive(Debug, Clone)]
struct OpenWindCmd {
    profile_id: u32,
    dir_axis: usize, // 0 = X, 2 = Z
    factor: f64,
    x_range: Option<(f64, f64)>,
    y_range: Option<(f64, f64)>,
    z_range: Option<(f64, f64)>,
}

#[derive(Debug, Clone)]
struct OnewayLoadCmd {
    group_name: String,
    pressure_kpa: f64,
    towards_member_id: u32,
}

#[derive(Debug, Clone, Copy)]
struct UnitScale {
    len_to_m: f64,
    force_to_kn: f64,
}

impl Default for UnitScale {
    fn default() -> Self {
        Self {
            len_to_m: 1.0,
            force_to_kn: 1.0,
        }
    }
}

impl UnitScale {
    fn stress_to_kpa(self) -> f64 {
        self.force_to_kn / (self.len_to_m * self.len_to_m)
    }
    fn density_to_kn_m3(self) -> f64 {
        self.force_to_kn / self.len_to_m.powi(3)
    }
    fn moment_to_knm(self) -> f64 {
        self.force_to_kn * self.len_to_m
    }
    fn line_to_kn_m(self) -> f64 {
        self.force_to_kn / self.len_to_m
    }
}

/// Preprocess STAAD text: strip `*` comments, join trailing `-` continuation lines, split `;` into logical lines.
fn preprocess_staad_lines(text: &str) -> Vec<String> {
    let mut joined: Vec<String> = Vec::new();
    let mut acc = String::new();

    for raw in text.lines() {
        let trimmed = raw.trim();
        if trimmed.is_empty() || trimmed.starts_with('*') {
            continue;
        }
        // Strip inline `*` comments if present
        let clean = match trimmed.find('*') {
            Some(pos) => trimmed[..pos].trim(),
            None => trimmed,
        };
        if clean.is_empty() {
            continue;
        }

        if let Some(without_dash) = clean.strip_suffix('-') {
            acc.push_str(without_dash.trim_end());
            acc.push(' ');
        } else {
            acc.push_str(clean);
            joined.push(std::mem::take(&mut acc));
        }
    }
    if !acc.trim().is_empty() {
        joined.push(acc);
    }

    let mut out = Vec::with_capacity(joined.len() * 2);
    for line in joined {
        for part in line.split(';') {
            let p = part.trim();
            if !p.is_empty() {
                out.push(p.to_string());
            }
        }
    }
    out
}

/// Expands STAAD ID lists like `1 TO 4 6 TO 10 15` or `ALL` into concrete u32 IDs.
fn expand_id_list(tokens: &[&str], all_ids: &[u32]) -> (Vec<u32>, usize) {
    let mut out = Vec::new();
    let mut i = 0;
    while i < tokens.len() {
        let up = tokens[i].to_ascii_uppercase();
        if up == "ALL" {
            out.extend_from_slice(all_ids);
            i += 1;
            continue;
        }
        if up == "MEMB" || up == "MEMBER" || up == "LIST" {
            i += 1;
            continue;
        }
        if let Ok(start) = tokens[i].parse::<u32>() {
            if i + 2 < tokens.len() && tokens[i + 1].eq_ignore_ascii_case("TO") {
                if let Ok(end) = tokens[i + 2].parse::<u32>() {
                    let mut step = 1u32;
                    let mut adv = 3;
                    if i + 4 < tokens.len() && tokens[i + 3].eq_ignore_ascii_case("BY") {
                        if let Ok(st) = tokens[i + 4].parse::<u32>() {
                            step = st.max(1);
                            adv = 5;
                        }
                    }
                    let (lo, hi) = if start <= end {
                        (start, end)
                    } else {
                        (end, start)
                    };
                    let mut v = lo;
                    while v <= hi {
                        out.push(v);
                        match v.checked_add(step) {
                            Some(n) => v = n,
                            None => break,
                        }
                    }
                    i += adv;
                    continue;
                }
            }
            out.push(start);
            i += 1;
            continue;
        }
        break;
    }
    (out, i)
}

fn parse_unit_line(tokens: &[&str], u: &mut UnitScale) {
    for &tok in &tokens[1..] {
        match tok.to_ascii_uppercase().as_str() {
            "METER" | "METRE" | "M" => u.len_to_m = 1.0,
            "MMS" | "MM" => u.len_to_m = 1e-3,
            "CM" | "CMS" => u.len_to_m = 1e-2,
            "FEET" | "FT" => u.len_to_m = 0.3048,
            "INCHES" | "IN" | "INCH" => u.len_to_m = 0.0254,
            "KN" | "KNS" => u.force_to_kn = 1.0,
            "NEWTON" | "N" | "NEW" => u.force_to_kn = 1e-3,
            "MN" | "MNS" => u.force_to_kn = 1e3,
            "KIP" | "KIPS" => u.force_to_kn = 4.448221615,
            "POUND" | "LB" | "LBS" => u.force_to_kn = 4.448221615e-3,
            "MTON" | "TON" => u.force_to_kn = 9.80665,
            _ => {}
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum SectionBlock {
    Top,
    JobInfo,
    JointCoords,
    MemberIncidences,
    GroupDef,
    DefineMaterial,
    MemberProp,
    Constants,
    Supports,
    MemberRelease,
    MemberTruss,
    DefineWind,
    DefineUbc,
    LoadCase,
    LoadComb,
    DefineEnvelope,
    Parameter,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum LoadSubBlock {
    None,
    JointLoad,
    MemberLoad,
    OnewayLoad,
    RepeatLoad,
}

/// Parses a real STAAD.Pro `.std` file into canonical `DecodedInput` (SI kN-m-rad)
/// including OPEN wind expansion, ONEWAY floor load distribution, and EC3 design metadata.
pub fn parse_staad_std(
    text: &str,
    formulation: BeamFormulation,
    mode: EngineMode,
) -> Result<DecodedInput, AdapterError> {
    let lines = preprocess_staad_lines(text);
    let mut unit = UnitScale::default();
    let mut block = SectionBlock::Top;
    let mut load_sub = LoadSubBlock::None;

    let mut joints: Vec<StructuralJoint> = Vec::new();
    let mut joint_coords_by_id: HashMap<u32, [f64; 3]> = HashMap::new();
    let mut joint_name_by_id: BTreeMap<u32, String> = BTreeMap::new();

    let mut raw_members: Vec<(u32, u32, u32)> = Vec::new(); // (id, ni, nj)
    let mut member_ids_ordered: Vec<u32> = Vec::new();
    let mut segment_name_by_id: BTreeMap<u32, String> = BTreeMap::new();

    let mut floor_groups: HashMap<String, Vec<u32>> = HashMap::new();
    let mut member_groups: HashMap<String, Vec<u32>> = HashMap::new();
    let mut group_is_floor = false;

    let mut materials: Vec<MaterialSpec> = Vec::new();
    let mut mat_id_by_name: HashMap<String, u32> = HashMap::new();
    let mut cur_mat_idx: Option<usize> = None;

    let mut sections: Vec<SectionSpec> = Vec::new();
    let mut catalog_by_sec_id: BTreeMap<u32, CatalogProfile> = BTreeMap::new();
    let mut sec_id_by_key: HashMap<String, u32> = HashMap::new();
    let mut member_sec_id: HashMap<u32, u32> = HashMap::new();
    let mut member_mat_id: HashMap<u32, u32> = HashMap::new();
    let mut member_beta_deg: HashMap<u32, f64> = HashMap::new();
    let mut member_releases: HashMap<u32, [bool; 12]> = HashMap::new();
    let mut member_is_truss: HashMap<u32, bool> = HashMap::new();

    let mut supports_map: BTreeMap<u32, SupportSpec> = BTreeMap::new();

    let mut wind_profiles: HashMap<u32, WindProfile> = HashMap::new();
    let mut cur_wind_id: u32 = 1;
    let mut ubc_importance = None;

    let mut primary_loads: BTreeMap<CaseId, PrimaryLoadCase> = BTreeMap::new();
    let mut open_winds_by_case: HashMap<CaseId, Vec<OpenWindCmd>> = HashMap::new();
    let mut oneways_by_case: HashMap<CaseId, Vec<OnewayLoadCmd>> = HashMap::new();
    let mut repeat_loads_by_case: Vec<(CaseId, Vec<(String, f64)>)> = Vec::new();
    let mut cur_load_id: Option<String> = None;

    let mut load_combinations: BTreeMap<CaseId, LoadCombination> = BTreeMap::new();
    let mut cur_comb_id: Option<String> = None;

    let mut design_meta = DesignMetadata::default();
    let mut active_load_list_cases: Vec<String> = Vec::new();
    let mut envelopes: HashMap<u32, (String, Vec<String>)> = HashMap::new();
    let mut cur_param_block: u32 = 0;

    for line in &lines {
        let tokens: Vec<&str> = line.split_whitespace().collect();
        if tokens.is_empty() {
            continue;
        }
        let t0 = tokens[0].to_ascii_uppercase();
        let t1 = tokens
            .get(1)
            .map(|s| s.to_ascii_uppercase())
            .unwrap_or_default();
        let t2 = tokens
            .get(2)
            .map(|s| s.to_ascii_uppercase())
            .unwrap_or_default();

        // Global commands valid anywhere in .std
        if t0 == "FINISH" {
            break;
        }
        if matches!(t0.as_str(), "PDELTA" | "P-DELTA" | "BUCKLING" | "NONLINEAR")
            || (t0 == "PERFORM" && t1 != "ANALYSIS")
            || (t0 == "MEMBER" && matches!(t1.as_str(), "TENSION" | "COMPRESSION" | "CABLE"))
        {
            return Err(AdapterError::Staad(format!("analysis command '{line}'")));
        }
        if t0 == "UNIT" {
            parse_unit_line(&tokens, &mut unit);
            continue;
        }
        if t0 == "STAAD"
            || t0 == "INPUT"
            || t0 == "PERFORM"
            || t0 == "CHANGE"
            || t0 == "CHECK"
            || t0 == "STEEL"
            || t0 == "PRINT"
        {
            continue;
        }
        if t0 == "START" && t1 == "JOB" {
            block = SectionBlock::JobInfo;
            continue;
        }
        if t0 == "END" && t1 == "JOB" {
            block = SectionBlock::Top;
            continue;
        }
        if block == SectionBlock::JobInfo {
            continue;
        }

        if t0 == "JOINT" && t1 == "COORDINATES" {
            block = SectionBlock::JointCoords;
            continue;
        }
        if t0 == "MEMBER" && t1 == "INCIDENCES" {
            block = SectionBlock::MemberIncidences;
            continue;
        }
        if t0 == "START" && t1 == "GROUP" {
            block = SectionBlock::GroupDef;
            continue;
        }
        if t0 == "END" && t1 == "GROUP" {
            block = SectionBlock::Top;
            continue;
        }
        if t0 == "DEFINE" && t1 == "MATERIAL" {
            block = SectionBlock::DefineMaterial;
            cur_mat_idx = None;
            continue;
        }
        if t0 == "END" && t1 == "DEFINE" {
            // Finalize implicit G on any material that omitted G
            for m in &mut materials {
                if m.g_kpa <= 0.0 {
                    m.g_kpa = m.e_kpa / (2.0 * (1.0 + m.nu));
                }
            }
            block = SectionBlock::Top;
            continue;
        }
        if t0 == "MEMBER" && (t1 == "PROPERTY" || t1 == "PROPERTIES") {
            block = SectionBlock::MemberProp;
            continue;
        }
        if t0 == "CONSTANTS" {
            block = SectionBlock::Constants;
            continue;
        }
        if t0 == "SUPPORTS" || t0 == "SUPPORT" {
            block = SectionBlock::Supports;
            continue;
        }
        if t0 == "MEMBER" && t1 == "RELEASE" {
            block = SectionBlock::MemberRelease;
            continue;
        }
        if t0 == "MEMBER" && t1 == "TRUSS" {
            block = SectionBlock::MemberTruss;
            continue;
        }
        if t0 == "DEFINE" && t1 == "WIND" {
            block = SectionBlock::DefineWind;
            continue;
        }
        if t0 == "DEFINE" && t1 == "UBC" {
            block = SectionBlock::DefineUbc;
            continue;
        }
        if t0 == "DEFINE" && t1 == "ENVELOPE" {
            block = SectionBlock::DefineEnvelope;
            continue;
        }
        if t0 == "LOAD" && t1 == "COMB" {
            if let Some(cid) = tokens.get(2) {
                let cid_s = cid.to_string();
                let group = if cid.parse::<u32>().unwrap_or(0) >= 200 {
                    "ULS"
                } else {
                    "SLS"
                };
                load_combinations
                    .entry(cid_s.clone())
                    .or_insert_with(|| LoadCombination {
                        id: cid_s.clone(),
                        group: group.into(),
                        factors: Vec::new(),
                    });
                cur_comb_id = Some(cid_s);
                block = SectionBlock::LoadComb;
            }
            continue;
        }
        if t0 == "LOAD" && t1 == "LIST" {
            active_load_list_cases.clear();
            if t2 == "ENV" || t2 == "ENVELOPE" {
                if let Some(eid) = tokens.get(3).and_then(|s| s.parse::<u32>().ok()) {
                    if let Some((_etype, cases)) = envelopes.get(&eid) {
                        active_load_list_cases = cases.clone();
                    }
                }
            } else {
                let (ids, _) = expand_id_list(&tokens[2..], &[]);
                active_load_list_cases = ids.into_iter().map(|n| n.to_string()).collect();
            }
            continue;
        }
        if t0 == "LOAD" {
            if let Some(cid) = tokens.get(1) {
                let cid_s = cid.to_string();
                primary_loads
                    .entry(cid_s.clone())
                    .or_insert_with(|| PrimaryLoadCase {
                        id: cid_s.clone(),
                        state: CaseState::Active,
                        selfweight_factor_y: None,
                        joint_wrenches: BTreeMap::new(),
                        port_wrenches: BTreeMap::new(),
                        segment_actions: BTreeMap::new(),
                    });
                cur_load_id = Some(cid_s);
                load_sub = LoadSubBlock::None;
                block = SectionBlock::LoadCase;
            }
            continue;
        }
        if t0 == "PARAMETER" {
            cur_param_block = tokens
                .get(1)
                .and_then(|s| s.parse::<u32>().ok())
                .unwrap_or(cur_param_block + 1);
            if cur_param_block == 1 && !active_load_list_cases.is_empty() {
                design_meta.serviceability_case_ids = active_load_list_cases.clone();
            } else if cur_param_block >= 2 && !active_load_list_cases.is_empty() {
                design_meta.strength_case_ids = active_load_list_cases.clone();
            }
            block = SectionBlock::Parameter;
            continue;
        }

        // Dispatch section-specific content
        match block {
            SectionBlock::JointCoords => {
                if tokens.len() >= 4 {
                    if let (Ok(id), Ok(x), Ok(y), Ok(z)) = (
                        tokens[0].parse::<u32>(),
                        tokens[1].parse::<f64>(),
                        tokens[2].parse::<f64>(),
                        tokens[3].parse::<f64>(),
                    ) {
                        let coords = [x * unit.len_to_m, y * unit.len_to_m, z * unit.len_to_m];
                        joint_coords_by_id.insert(id, coords);
                        joint_name_by_id.insert(id, id.to_string());
                        joints.push(StructuralJoint {
                            id,
                            coords_m: coords,
                            source_ref: Some(id.to_string()),
                        });
                    }
                }
            }
            SectionBlock::MemberIncidences => {
                if tokens.len() >= 3 {
                    if let (Ok(id), Ok(ni), Ok(nj)) = (
                        tokens[0].parse::<u32>(),
                        tokens[1].parse::<u32>(),
                        tokens[2].parse::<u32>(),
                    ) {
                        raw_members.push((id, ni, nj));
                        member_ids_ordered.push(id);
                        segment_name_by_id.insert(id, id.to_string());
                    }
                }
            }
            SectionBlock::GroupDef => {
                if t0 == "FLOOR" {
                    group_is_floor = true;
                    continue;
                }
                if t0 == "MEMBER" || t0 == "BEAM" {
                    group_is_floor = false;
                    continue;
                }
                if tokens[0].starts_with('_') {
                    let gname = tokens[0].to_ascii_uppercase();
                    let (ids, _) = expand_id_list(&tokens[1..], &member_ids_ordered);
                    if group_is_floor {
                        floor_groups.entry(gname).or_default().extend(ids);
                    } else {
                        member_groups.entry(gname).or_default().extend(ids);
                    }
                }
            }
            SectionBlock::DefineMaterial => {
                if t0 == "ISOTROPIC" {
                    let name = tokens.get(1).unwrap_or(&"STEEL").to_ascii_uppercase();
                    let id = (materials.len() + 1) as u32;
                    mat_id_by_name.insert(name.clone(), id);
                    materials.push(MaterialSpec {
                        id,
                        name,
                        e_kpa: 2.05e8,
                        nu: 0.3,
                        g_kpa: 0.0,
                        unit_weight_kn_m3: 78.5,
                        fy_kpa: Some(275_000.0),
                        fu_kpa: Some(410_000.0),
                        provenance: "staad:DEFINE_MATERIAL".into(),
                    });
                    cur_mat_idx = Some(materials.len() - 1);
                } else if let Some(idx) = cur_mat_idx {
                    let m = &mut materials[idx];
                    match t0.as_str() {
                        "E" => {
                            if let Some(v) = tokens.get(1).and_then(|s| s.parse::<f64>().ok()) {
                                m.e_kpa = v * unit.stress_to_kpa();
                            }
                        }
                        "POISSON" => {
                            if let Some(v) = tokens.get(1).and_then(|s| s.parse::<f64>().ok()) {
                                m.nu = v;
                            }
                        }
                        "G" => {
                            if let Some(v) = tokens.get(1).and_then(|s| s.parse::<f64>().ok()) {
                                m.g_kpa = v * unit.stress_to_kpa();
                            }
                        }
                        "DENSITY" => {
                            if let Some(v) = tokens.get(1).and_then(|s| s.parse::<f64>().ok()) {
                                m.unit_weight_kn_m3 = v * unit.density_to_kn_m3();
                            }
                        }
                        "STRENGTH" => {
                            let mut k = 1;
                            while k + 1 < tokens.len() {
                                if let Ok(v) = tokens[k + 1].parse::<f64>() {
                                    match tokens[k].to_ascii_uppercase().as_str() {
                                        "FY" => m.fy_kpa = Some(v * unit.stress_to_kpa()),
                                        "FU" => m.fu_kpa = Some(v * unit.stress_to_kpa()),
                                        _ => {}
                                    }
                                }
                                k += 2;
                            }
                        }
                        _ => {}
                    }
                }
            }
            SectionBlock::MemberProp => {
                let (mids, consumed) = expand_id_list(&tokens, &member_ids_ordered);
                if mids.is_empty() || consumed >= tokens.len() {
                    continue;
                }
                let rest = &tokens[consumed..];
                let mut profile_opt: Option<CatalogProfile> = None;

                if rest.len() >= 3
                    && rest[0].eq_ignore_ascii_case("TABLE")
                    && rest[1].eq_ignore_ascii_case("ST")
                {
                    if rest[2].eq_ignore_ascii_case("PIPE") {
                        // TABLE ST PIPE OD 0.08 ID 0.074
                        let (mut od, mut id_v) = (0.0, 0.0);
                        let mut k = 3;
                        while k + 1 < rest.len() {
                            if let Ok(v) = rest[k + 1].parse::<f64>() {
                                if rest[k].eq_ignore_ascii_case("OD") {
                                    od = v * unit.len_to_m;
                                } else if rest[k].eq_ignore_ascii_case("ID") {
                                    id_v = v * unit.len_to_m;
                                }
                            }
                            k += 2;
                        }
                        let label = if ((od * 1e4).round() - od * 1e4).abs() < 1e-6
                            && ((id_v * 1e4).round() - id_v * 1e4).abs() < 1e-6
                        {
                            format!("PIPE_OD{od:.4}_ID{id_v:.4}")
                        } else {
                            format!("PIPE_OD{od:.8}_ID{id_v:.8}")
                        };
                        profile_opt = parametric_pipe_profile(&label, od, id_v);
                    } else {
                        profile_opt = lookup_european_section(rest[2]);
                    }
                }

                if let Some(prof) = profile_opt {
                    let key = prof.designation.clone();
                    let sid = *sec_id_by_key.entry(key).or_insert_with(|| {
                        let new_id = (sections.len() + 1) as u32;
                        sections.push(prof.to_section_spec(new_id, false));
                        catalog_by_sec_id.insert(new_id, prof.clone());
                        new_id
                    });
                    for mid in mids {
                        member_sec_id.insert(mid, sid);
                    }
                } else if rest[0].eq_ignore_ascii_case("PRIS")
                    || rest[0].eq_ignore_ascii_case("PRISMATIC")
                {
                    let (mut ax, mut ay, mut az) = (None, None, None);
                    let (mut ix, mut iy, mut iz) = (None, None, None);
                    let (mut yd, mut zd) = (None, None);
                    let mut k = 1;
                    while k + 1 < rest.len() {
                        if let Ok(v) = rest[k + 1].parse::<f64>() {
                            match rest[k].to_ascii_uppercase().as_str() {
                                "AX" => ax = Some(v * unit.len_to_m.powi(2)),
                                "AY" => ay = Some(v * unit.len_to_m.powi(2)),
                                "AZ" => az = Some(v * unit.len_to_m.powi(2)),
                                "IX" => ix = Some(v * unit.len_to_m.powi(4)),
                                "IY" => iy = Some(v * unit.len_to_m.powi(4)),
                                "IZ" => iz = Some(v * unit.len_to_m.powi(4)),
                                "YD" => yd = Some(v * unit.len_to_m),
                                "ZD" => zd = Some(v * unit.len_to_m),
                                _ => {}
                            }
                            k += 2;
                        } else {
                            k += 1;
                        }
                    }
                    if let Some(ax_m2) = ax {
                        let (ix_m4, iy_m4, iz_m4) =
                            (ix.unwrap_or(1e-8), iy.unwrap_or(1e-6), iz.unwrap_or(1e-6));
                        let (depth_y_m, width_z_m) = (yd.unwrap_or(0.2), zd.unwrap_or(0.2));
                        let key = format!(
                            "PRIS:{ax_m2:.12e}:{ay:?}:{az:?}:{ix_m4:.12e}:{iy_m4:.12e}:{iz_m4:.12e}:{depth_y_m:.9e}:{width_z_m:.9e}"
                        );
                        let sid = *sec_id_by_key.entry(key).or_insert_with(|| {
                            let new_id = (sections.len() + 1) as u32;
                            sections.push(SectionSpec {
                                id: new_id,
                                designation: format!("PRIS_{new_id}"),
                                catalog_provenance: "staad:PRIS".into(),
                                eligibility: SectionEligibility::ElasticReferenceOnly,
                                axis_swapped: false,
                                ax_m2,
                                ay_m2: ay,
                                az_m2: az,
                                ix_m4,
                                iy_m4,
                                iz_m4,
                                depth_y_m,
                                width_z_m,
                                root_radius_m: None,
                            });
                            new_id
                        });
                        for mid in mids {
                            member_sec_id.insert(mid, sid);
                        }
                    }
                }
            }
            SectionBlock::Constants => {
                if t0 == "BETA" {
                    if let Some(deg) = tokens.get(1).and_then(|s| s.parse::<f64>().ok()) {
                        let (mids, _) = expand_id_list(&tokens[2..], &member_ids_ordered);
                        for mid in mids {
                            member_beta_deg.insert(mid, deg);
                        }
                    }
                } else if t0 == "MATERIAL" {
                    if let Some(mname) = tokens.get(1) {
                        let up = mname.to_ascii_uppercase();
                        if let Some(&mat_id) = mat_id_by_name.get(&up) {
                            let (mids, _) = expand_id_list(&tokens[2..], &member_ids_ordered);
                            for mid in mids {
                                member_mat_id.insert(mid, mat_id);
                            }
                        }
                    }
                }
            }
            SectionBlock::Supports => {
                let all_j: Vec<u32> = joints.iter().map(|j| j.id).collect();
                let (jids, consumed) = expand_id_list(&tokens, &all_j);
                let rest = &tokens[consumed..];
                if jids.is_empty() || rest.is_empty() {
                    continue;
                }
                let sup_kw = rest[0].to_ascii_uppercase();
                for jid in jids {
                    let entry = supports_map.entry(jid).or_insert_with(|| SupportSpec {
                        joint_id: jid,
                        fixed: [false; 6],
                        prescribed_disp: [None; 6],
                        springs: [None; 6],
                    });
                    if sup_kw == "FIXED" {
                        if rest
                            .get(1)
                            .map(|s| s.eq_ignore_ascii_case("BUT"))
                            .unwrap_or(false)
                        {
                            entry.fixed = [true; 6];
                            let mut k = 2;
                            while k < rest.len() {
                                match rest[k].to_ascii_uppercase().as_str() {
                                    "FX" => entry.fixed[0] = false,
                                    "FY" => entry.fixed[1] = false,
                                    "FZ" => entry.fixed[2] = false,
                                    "MX" => entry.fixed[3] = false,
                                    "MY" => entry.fixed[4] = false,
                                    "MZ" => entry.fixed[5] = false,
                                    "KFX" => {
                                        if let Some(v) =
                                            rest.get(k + 1).and_then(|s| s.parse::<f64>().ok())
                                        {
                                            entry.fixed[0] = false;
                                            entry.springs[0] = Some((
                                                v * unit.line_to_kn_m(),
                                                SpringKind::Bilateral,
                                            ));
                                            k += 1;
                                        }
                                    }
                                    "KFY" => {
                                        if let Some(v) =
                                            rest.get(k + 1).and_then(|s| s.parse::<f64>().ok())
                                        {
                                            entry.fixed[1] = false;
                                            entry.springs[1] = Some((
                                                v * unit.line_to_kn_m(),
                                                SpringKind::Bilateral,
                                            ));
                                            k += 1;
                                        }
                                    }
                                    "KFZ" => {
                                        if let Some(v) =
                                            rest.get(k + 1).and_then(|s| s.parse::<f64>().ok())
                                        {
                                            entry.fixed[2] = false;
                                            entry.springs[2] = Some((
                                                v * unit.line_to_kn_m(),
                                                SpringKind::Bilateral,
                                            ));
                                            k += 1;
                                        }
                                    }
                                    "KMX" => {
                                        if let Some(v) =
                                            rest.get(k + 1).and_then(|s| s.parse::<f64>().ok())
                                        {
                                            entry.fixed[3] = false;
                                            entry.springs[3] = Some((
                                                v * unit.moment_to_knm(),
                                                SpringKind::Bilateral,
                                            ));
                                            k += 1;
                                        }
                                    }
                                    "KMY" => {
                                        if let Some(v) =
                                            rest.get(k + 1).and_then(|s| s.parse::<f64>().ok())
                                        {
                                            entry.fixed[4] = false;
                                            entry.springs[4] = Some((
                                                v * unit.moment_to_knm(),
                                                SpringKind::Bilateral,
                                            ));
                                            k += 1;
                                        }
                                    }
                                    "KMZ" => {
                                        if let Some(v) =
                                            rest.get(k + 1).and_then(|s| s.parse::<f64>().ok())
                                        {
                                            entry.fixed[5] = false;
                                            entry.springs[5] = Some((
                                                v * unit.moment_to_knm(),
                                                SpringKind::Bilateral,
                                            ));
                                            k += 1;
                                        }
                                    }
                                    _ => {}
                                }
                                k += 1;
                            }
                        } else {
                            entry.fixed = [true; 6];
                        }
                    } else if sup_kw == "PINNED" {
                        entry.fixed = [true, true, true, false, false, false];
                    }
                }
            }
            SectionBlock::MemberRelease => {
                let (mids, consumed) = expand_id_list(&tokens, &member_ids_ordered);
                let rest = &tokens[consumed..];
                if mids.is_empty() || rest.is_empty() {
                    continue;
                }
                let offset = if rest[0].eq_ignore_ascii_case("END") {
                    6
                } else {
                    0
                };
                for mid in mids {
                    let rel = member_releases.entry(mid).or_insert([false; 12]);
                    for &kw in &rest[1..] {
                        match kw.to_ascii_uppercase().as_str() {
                            "FX" => rel[offset] = true,
                            "FY" => rel[offset + 1] = true,
                            "FZ" => rel[offset + 2] = true,
                            "MX" => rel[offset + 3] = true,
                            "MY" => rel[offset + 4] = true,
                            "MZ" => rel[offset + 5] = true,
                            _ => {}
                        }
                    }
                }
            }
            SectionBlock::MemberTruss => {
                let (mids, _) = expand_id_list(&tokens, &member_ids_ordered);
                for mid in mids {
                    member_is_truss.insert(mid, true);
                }
            }
            SectionBlock::DefineWind => {
                if t0 == "TYPE" {
                    if let Some(id) = tokens.get(1).and_then(|s| s.parse::<u32>().ok()) {
                        cur_wind_id = id;
                        wind_profiles.entry(id).or_default();
                    }
                } else if t0 == "INT" || t0 == "INTENSITY" {
                    let wp = wind_profiles.entry(cur_wind_id).or_default();
                    let mut in_heig = false;
                    for &tok in &tokens[1..] {
                        if tok.eq_ignore_ascii_case("HEIG") || tok.eq_ignore_ascii_case("HEIGHT") {
                            in_heig = true;
                            continue;
                        }
                        if let Ok(v) = tok.parse::<f64>() {
                            if in_heig {
                                wp.heights_m.push(v * unit.len_to_m);
                            } else {
                                wp.intensities_kpa.push(v * unit.stress_to_kpa());
                            }
                        }
                    }
                }
            }
            SectionBlock::DefineUbc => {
                if let Some(index) = tokens
                    .iter()
                    .position(|token| token.eq_ignore_ascii_case("I"))
                {
                    ubc_importance = tokens
                        .get(index + 1)
                        .and_then(|token| token.parse::<f64>().ok());
                }
            }
            SectionBlock::LoadCase => {
                let Some(ref cid) = cur_load_id else { continue };
                if t0 == "SELFWEIGHT" {
                    let factor = tokens.get(2).and_then(|s| s.parse::<f64>().ok());
                    let Some(factor) =
                        factor.filter(|f| f.is_finite() && t1 == "Y" && tokens.len() == 3)
                    else {
                        return Err(AdapterError::Staad(format!(
                            "self-weight command '{line}' in case {cid}"
                        )));
                    };
                    if let Some(lc) = primary_loads.get_mut(cid) {
                        lc.selfweight_factor_y = Some(factor);
                    }
                    load_sub = LoadSubBlock::None;
                } else if t0 == "JOINT" && t1 == "LOAD" {
                    load_sub = LoadSubBlock::JointLoad;
                } else if t0 == "MEMBER" && t1 == "LOAD" {
                    load_sub = LoadSubBlock::MemberLoad;
                } else if t0 == "ONEWAY" && t1 == "LOAD" {
                    load_sub = LoadSubBlock::OnewayLoad;
                } else if t0 == "REPEAT" && t1 == "LOAD" {
                    load_sub = LoadSubBlock::RepeatLoad;
                } else if t0 == "WIND" && t1 == "LOAD" {
                    load_sub = LoadSubBlock::None;
                    let cmd = parse_open_wind_cmd(&tokens, unit).ok_or_else(|| {
                        AdapterError::Staad(format!("wind command '{line}' in case {cid}"))
                    })?;
                    open_winds_by_case.entry(cid.clone()).or_default().push(cmd);
                } else if t0 == "UBC" && t1 == "LOAD" {
                    if ubc_importance != Some(0.0) {
                        return Err(AdapterError::Staad(format!(
                            "UBC load requires a verified zero importance factor in case {cid}"
                        )));
                    }
                    load_sub = LoadSubBlock::None;
                } else if matches!(t0.as_str(), "TEMPERATURE" | "TEMP")
                    || matches!(
                        (t0.as_str(), t1.as_str()),
                        ("FLOOR", "LOAD") | ("SUPPORT", "DISPLACEMENT")
                    )
                {
                    return Err(AdapterError::Staad(format!(
                        "load command '{line}' in case {cid}"
                    )));
                } else {
                    match load_sub {
                        LoadSubBlock::JointLoad => {
                            let all_j: Vec<u32> = joints.iter().map(|j| j.id).collect();
                            let (jids, consumed) = expand_id_list(&tokens, &all_j);
                            let mut wrench = [0.0; 6];
                            let mut k = consumed;
                            while k + 1 < tokens.len() {
                                if let Ok(v) = tokens[k + 1].parse::<f64>() {
                                    match tokens[k].to_ascii_uppercase().as_str() {
                                        "FX" => wrench[0] += v * unit.force_to_kn,
                                        "FY" => wrench[1] += v * unit.force_to_kn,
                                        "FZ" => wrench[2] += v * unit.force_to_kn,
                                        "MX" => wrench[3] += v * unit.moment_to_knm(),
                                        "MY" => wrench[4] += v * unit.moment_to_knm(),
                                        "MZ" => wrench[5] += v * unit.moment_to_knm(),
                                        _ => {}
                                    }
                                    k += 2;
                                } else {
                                    k += 1;
                                }
                            }
                            if let Some(lc) = primary_loads.get_mut(cid) {
                                for jid in jids {
                                    let e = lc.joint_wrenches.entry(jid).or_insert([0.0; 6]);
                                    for d in 0..6 {
                                        e[d] += wrench[d];
                                    }
                                }
                            }
                        }
                        LoadSubBlock::MemberLoad => {
                            let (mids, consumed) = expand_id_list(&tokens, &member_ids_ordered);
                            let rest = &tokens[consumed..];
                            if mids.is_empty() || rest.len() < 2 {
                                continue;
                            }
                            let kind = rest[0].to_ascii_uppercase();
                            if kind == "TOR" {
                                if let Some(val) = rest.get(1).and_then(|s| s.parse::<f64>().ok()) {
                                    if let Some(lc) = primary_loads.get_mut(cid) {
                                        for mid in mids {
                                            let len = member_length_lookup(
                                                &raw_members,
                                                &joint_coords_by_id,
                                                mid,
                                            )
                                            .unwrap_or(1.0);
                                            let d1 = rest
                                                .get(2)
                                                .and_then(|s| s.parse::<f64>().ok())
                                                .map_or(0.0, |v| v * unit.len_to_m);
                                            let d2 = rest
                                                .get(3)
                                                .and_then(|s| s.parse::<f64>().ok())
                                                .map_or(len, |v| v * unit.len_to_m);
                                            lc.segment_actions.entry(mid).or_default().push(
                                                SegmentAction::UniformTorque {
                                                    t_knm_m: val * unit.force_to_kn,
                                                    x_start_m: d1,
                                                    x_end_m: d2,
                                                },
                                            );
                                        }
                                    }
                                }
                                continue;
                            }
                            if rest.len() < 3 {
                                continue;
                            }
                            let dir = rest[1].to_ascii_uppercase();
                            let Ok(val) = rest[2].parse::<f64>() else {
                                continue;
                            };
                            let (basis, axis_idx) = match dir.as_str() {
                                "GX" => (LoadBasis::Global, 0),
                                "GY" => (LoadBasis::Global, 1),
                                "GZ" => (LoadBasis::Global, 2),
                                "X" => (LoadBasis::Local, 0),
                                "Y" => (LoadBasis::Local, 1),
                                "Z" => (LoadBasis::Local, 2),
                                _ => continue,
                            };
                            if let Some(lc) = primary_loads.get_mut(cid) {
                                for mid in mids {
                                    let len = member_length_lookup(
                                        &raw_members,
                                        &joint_coords_by_id,
                                        mid,
                                    )
                                    .unwrap_or(1.0);
                                    let mut vec3 = [0.0; 3];
                                    if kind == "CON" {
                                        let d1_opt = rest
                                            .get(3)
                                            .and_then(|s| s.parse::<f64>().ok())
                                            .map(|v| v * unit.len_to_m);
                                        vec3[axis_idx] = val * unit.force_to_kn;
                                        let x_m = d1_opt.unwrap_or(0.5 * len);
                                        lc.segment_actions.entry(mid).or_default().push(
                                            SegmentAction::PointForce {
                                                basis,
                                                force_kn: vec3,
                                                x_m,
                                            },
                                        );
                                    } else if kind == "UNI" {
                                        let d1_opt = rest
                                            .get(3)
                                            .and_then(|s| s.parse::<f64>().ok())
                                            .map(|v| v * unit.len_to_m);
                                        let d2_opt = rest
                                            .get(4)
                                            .and_then(|s| s.parse::<f64>().ok())
                                            .map(|v| v * unit.len_to_m);
                                        vec3[axis_idx] = val * unit.line_to_kn_m();
                                        let x0 = d1_opt.unwrap_or(0.0);
                                        let x1 = d2_opt.unwrap_or(len);
                                        lc.segment_actions.entry(mid).or_default().push(
                                            SegmentAction::TrapezoidalForce {
                                                basis,
                                                w_start_kn_m: vec3,
                                                w_end_kn_m: vec3,
                                                x_start_m: x0,
                                                x_end_m: x1,
                                            },
                                        );
                                    } else if kind == "TRAP" {
                                        let w2 = rest
                                            .get(3)
                                            .and_then(|s| s.parse::<f64>().ok())
                                            .unwrap_or(val);
                                        let d1 = rest
                                            .get(4)
                                            .and_then(|s| s.parse::<f64>().ok())
                                            .map_or(0.0, |v| v * unit.len_to_m);
                                        let d2 = rest
                                            .get(5)
                                            .and_then(|s| s.parse::<f64>().ok())
                                            .map_or(len, |v| v * unit.len_to_m);
                                        let mut vec_end = [0.0; 3];
                                        vec3[axis_idx] = val * unit.line_to_kn_m();
                                        vec_end[axis_idx] = w2 * unit.line_to_kn_m();
                                        lc.segment_actions.entry(mid).or_default().push(
                                            SegmentAction::TrapezoidalForce {
                                                basis,
                                                w_start_kn_m: vec3,
                                                w_end_kn_m: vec_end,
                                                x_start_m: d1,
                                                x_end_m: d2,
                                            },
                                        );
                                    } else if kind == "CMOM" {
                                        let d1 = rest
                                            .get(3)
                                            .and_then(|s| s.parse::<f64>().ok())
                                            .map_or(0.5 * len, |v| v * unit.len_to_m);
                                        vec3[axis_idx] = val * unit.moment_to_knm();
                                        lc.segment_actions.entry(mid).or_default().push(
                                            SegmentAction::PointCouple {
                                                basis,
                                                couple_knm: vec3,
                                                x_m: d1,
                                            },
                                        );
                                    }
                                }
                            }
                        }
                        LoadSubBlock::OnewayLoad => {
                            // `_PLTF-11 ONE -1 GY TOWARDS 867`
                            if tokens.len() >= 6 && tokens[1].eq_ignore_ascii_case("ONE") {
                                if let (Ok(press), Ok(twd)) =
                                    (tokens[2].parse::<f64>(), tokens[5].parse::<u32>())
                                {
                                    oneways_by_case.entry(cid.clone()).or_default().push(
                                        OnewayLoadCmd {
                                            group_name: tokens[0].to_ascii_uppercase(),
                                            pressure_kpa: press * unit.stress_to_kpa(),
                                            towards_member_id: twd,
                                        },
                                    );
                                }
                            }
                        }
                        LoadSubBlock::RepeatLoad => {
                            let mut refs = Vec::new();
                            let mut k = 0;
                            while k + 1 < tokens.len() {
                                if let (Ok(lid), Ok(fac)) =
                                    (tokens[k].parse::<u32>(), tokens[k + 1].parse::<f64>())
                                {
                                    refs.push((lid.to_string(), fac));
                                    k += 2;
                                } else {
                                    k += 1;
                                }
                            }
                            if !refs.is_empty() {
                                repeat_loads_by_case.push((cid.clone(), refs));
                            }
                        }
                        LoadSubBlock::None => {}
                    }
                }
            }
            SectionBlock::LoadComb => {
                if let Some(ref cid) = cur_comb_id {
                    if let Some(comb) = load_combinations.get_mut(cid) {
                        let mut k = 0;
                        while k + 1 < tokens.len() {
                            if let (Ok(lid), Ok(fac)) =
                                (tokens[k].parse::<u32>(), tokens[k + 1].parse::<f64>())
                            {
                                comb.factors.push((lid.to_string(), fac));
                            }
                            k += 2;
                        }
                    }
                }
            }
            SectionBlock::DefineEnvelope => {
                // `100 TO 239 ENVELOPE 1 TYPE SERVICEABILITY`
                let (ids, consumed) = expand_id_list(&tokens, &[]);
                let rest = &tokens[consumed..];
                if rest.len() >= 2 && rest[0].eq_ignore_ascii_case("ENVELOPE") {
                    if let Ok(eid) = rest[1].parse::<u32>() {
                        let etype = rest
                            .get(3)
                            .map(|s| s.to_ascii_uppercase())
                            .unwrap_or_default();
                        let cases: Vec<String> = ids.into_iter().map(|n| n.to_string()).collect();
                        if etype == "SERVICEABILITY"
                            && design_meta.serviceability_case_ids.is_empty()
                        {
                            design_meta.serviceability_case_ids = cases.clone();
                        } else if (etype == "STRENGTH" || etype == "STRESS")
                            && design_meta.strength_case_ids.is_empty()
                        {
                            design_meta.strength_case_ids = cases.clone();
                        }
                        envelopes.insert(eid, (etype, cases));
                    }
                }
            }
            SectionBlock::Parameter => {
                if t0 == "CODE" {
                    design_meta.code_name = tokens[1..].join(" ");
                    continue;
                }
                if tokens.len() >= 3 {
                    let val_f = tokens[1].parse::<f64>().ok();
                    let val_u = tokens[1].parse::<u32>().ok();
                    let (mids, _) = expand_id_list(&tokens[2..], &member_ids_ordered);
                    for mid in mids {
                        let ov = design_meta
                            .member_overrides
                            .entry(mid)
                            .or_insert_with(MemberDesignOverride::default);
                        match t0.as_str() {
                            "LY" => {
                                if let Some(v) = val_f {
                                    ov.ly_m = Some(v * unit.len_to_m);
                                }
                            }
                            "LZ" => {
                                if let Some(v) = val_f {
                                    ov.lz_m = Some(v * unit.len_to_m);
                                }
                            }
                            "UNL" => {
                                if let Some(v) = val_f {
                                    ov.unl_m = Some(v * unit.len_to_m);
                                }
                            }
                            "KY" => {
                                if let Some(v) = val_f {
                                    ov.ky = Some(v);
                                }
                            }
                            "KZ" => {
                                if let Some(v) = val_f {
                                    ov.kz = Some(v);
                                }
                            }
                            "DFF" => {
                                if let Some(v) = val_f {
                                    ov.dff_ratio = Some(v);
                                }
                            }
                            "RATIO" => {
                                if let Some(v) = val_f {
                                    ov.ratio_limit = Some(v);
                                }
                            }
                            "CAN" => {
                                if let Some(v) = val_u {
                                    ov.is_cantilever = v != 0;
                                }
                            }
                            "DJ1" => {
                                if let Some(v) = val_u {
                                    ov.dj1_joint = Some(v);
                                }
                            }
                            "DJ2" => {
                                if let Some(v) = val_u {
                                    ov.dj2_joint = Some(v);
                                }
                            }
                            "SGR" => {
                                if let Some(v) = val_u {
                                    ov.sgr = Some(v);
                                }
                            }
                            "TORSION" => {
                                if let Some(v) = val_u {
                                    ov.torsion_mode = Some(v);
                                }
                            }
                            "C1" => {
                                if let Some(v) = val_f {
                                    ov.c1 = Some(v);
                                }
                            }
                            "UNF" => {
                                if let Some(v) = val_f {
                                    ov.unf = Some(v);
                                }
                            }
                            "ALPHA" => {
                                if let Some(v) = val_f {
                                    ov.alpha = Some(v);
                                }
                            }
                            "BETA" => {
                                if let Some(v) = val_f {
                                    ov.beta = Some(v);
                                }
                            }
                            "PY" | "FYLD" => {
                                if let Some(v) = val_f {
                                    ov.fy_kpa = Some(v * unit.stress_to_kpa());
                                }
                            }
                            "FU" => {
                                if let Some(v) = val_f {
                                    ov.fu_kpa = Some(v * unit.stress_to_kpa());
                                }
                            }
                            "BEAM" => {
                                if let Some(v) = val_u {
                                    ov.beam_station_flag = Some(v);
                                }
                            }
                            _ => {}
                        }
                    }
                }
            }
            SectionBlock::Top | SectionBlock::JobInfo => {}
        }
    }

    // Ensure at least one default material if none defined
    if materials.is_empty() {
        materials.push(MaterialSpec {
            id: 1,
            name: "STEEL".into(),
            e_kpa: 2.05e8,
            nu: 0.3,
            g_kpa: 2.05e8 / 2.6,
            unit_weight_kn_m3: 78.5,
            fy_kpa: Some(275_000.0),
            fu_kpa: Some(410_000.0),
            provenance: "default".into(),
        });
    }
    let default_mat_id = materials[0].id;

    let mut segments = Vec::with_capacity(raw_members.len());
    let mut physical_members = Vec::with_capacity(raw_members.len());
    for &(id, ni, nj) in &raw_members {
        let mat_id = *member_mat_id.get(&id).unwrap_or(&default_mat_id);
        let sec_id = *member_sec_id.get(&id).ok_or_else(|| {
            AdapterError::Staad(format!("member {id} has no supported section assignment"))
        })?;
        let beta_rad = member_beta_deg
            .get(&id)
            .copied()
            .unwrap_or(0.0)
            .to_radians();
        let is_truss = member_is_truss.get(&id).copied().unwrap_or(false);
        let releases = member_releases.get(&id).copied().unwrap_or([false; 12]);
        let ci = joint_coords_by_id.get(&ni).copied().unwrap_or([0.0; 3]);
        let cj = joint_coords_by_id.get(&nj).copied().unwrap_or([0.0; 3]);
        let len =
            ((cj[0] - ci[0]).powi(2) + (cj[1] - ci[1]).powi(2) + (cj[2] - ci[2]).powi(2)).sqrt();

        segments.push(AnalyticalSegment {
            id,
            physical_member_id: id,
            span_fraction_start: 0.0,
            span_fraction_end: 1.0,
            node_i: ni,
            node_j: nj,
            material_id: mat_id,
            section_id: sec_id,
            beta_rad,
            is_truss,
            releases,
        });

        let ov = design_meta.member_overrides.get(&id);
        physical_members.push(PhysicalMember {
            id,
            role: if is_truss { "truss" } else { "frame" }.into(),
            start_joint: ni,
            end_joint: nj,
            physical_span_m: len,
            segment_ids: vec![id],
            ly_m: ov.and_then(|o| o.ly_m),
            lz_m: ov.and_then(|o| o.lz_m),
            lltb_m: ov.and_then(|o| o.unl_m),
            dj1_joint: ov.and_then(|o| o.dj1_joint),
            dj2_joint: ov.and_then(|o| o.dj2_joint),
            deflection_limit_ratio: ov.and_then(|o| o.dff_ratio),
            is_cantilever: ov.is_some_and(|o| o.is_cantilever),
        });
    }

    // Expand OPEN structure wind loads into STAAD stepped height-band distributed loads
    for (cid, cmds) in &open_winds_by_case {
        if let Some(lc) = primary_loads.get_mut(cid) {
            for cmd in cmds {
                let profile = wind_profiles.get(&cmd.profile_id).ok_or_else(|| {
                    AdapterError::Staad(format!(
                        "case {cid} uses undefined wind profile {}",
                        cmd.profile_id
                    ))
                })?;
                let mut w_dir = [0.0; 3];
                w_dir[cmd.dir_axis] = 1.0;

                for seg in &segments {
                    let ci = joint_coords_by_id[&seg.node_i];
                    let cj = joint_coords_by_id[&seg.node_j];
                    let in_rng = |r: Option<(f64, f64)>, a: f64, b: f64| match r {
                        Some((lo, hi)) => a.min(b) >= lo - 1e-6 && a.max(b) <= hi + 1e-6,
                        None => true,
                    };
                    if !in_rng(cmd.x_range, ci[0], cj[0])
                        || !in_rng(cmd.y_range, ci[1], cj[1])
                        || !in_rng(cmd.z_range, ci[2], cj[2])
                    {
                        continue;
                    }
                    let (len, rot) = staad_triad(ci, cj, seg.beta_rad);
                    let (ex, ey, ez) = (rot[0], rot[1], rot[2]);
                    let proj = [
                        ex[1] * w_dir[2] - ex[2] * w_dir[1],
                        ex[2] * w_dir[0] - ex[0] * w_dir[2],
                        ex[0] * w_dir[1] - ex[1] * w_dir[0],
                    ];
                    let sin_t = (proj[0] * proj[0] + proj[1] * proj[1] + proj[2] * proj[2]).sqrt();
                    if sin_t <= 1e-6 {
                        continue;
                    }
                    let across = [proj[0] / sin_t, proj[1] / sin_t, proj[2] / sin_t];

                    let sec = sections.iter().find(|s| s.id == seg.section_id).unwrap();
                    let prof_opt = catalog_by_sec_id.get(&seg.section_id);
                    let exposed_w = match prof_opt.map(|p| p.family) {
                        Some(CatalogFamily::HollowCircular) => sec.depth_y_m,
                        Some(CatalogFamily::Angle) => {
                            let (depth, width, thk) = (
                                sec.depth_y_m,
                                sec.width_z_m,
                                prof_opt.map_or(0.008, |p| p.tw_m),
                            );
                            let (a, b) = (
                                across[0] * ey[0] + across[1] * ey[1] + across[2] * ey[2],
                                across[0] * ez[0] + across[1] * ez[1] + across[2] * ez[2],
                            );
                            let inv_sqrt2 = std::f64::consts::FRAC_1_SQRT_2;
                            let polygon = [
                                (0.0, 0.0),
                                (depth, 0.0),
                                (depth, thk),
                                (thk, thk),
                                (thk, width),
                                (0.0, width),
                            ];
                            let (mut lo, mut hi) = (f64::INFINITY, f64::NEG_INFINITY);
                            for (py, pz) in polygon {
                                let off = (a * (py + pz) + b * (pz - py)) * inv_sqrt2;
                                lo = lo.min(off);
                                hi = hi.max(off);
                            }
                            hi - lo
                        }
                        _ => {
                            let a =
                                (across[0] * ey[0] + across[1] * ey[1] + across[2] * ey[2]).abs();
                            let b =
                                (across[0] * ez[0] + across[1] * ez[1] + across[2] * ez[2]).abs();
                            a * sec.depth_y_m + b * sec.width_z_m
                        }
                    };

                    for (a_frac, b_frac, pressure) in profile.height_band_intervals(ci[1], cj[1]) {
                        let mut w_vec = [0.0; 3];
                        w_vec[cmd.dir_axis] = pressure * cmd.factor * exposed_w * sin_t;
                        lc.segment_actions.entry(seg.id).or_default().push(
                            SegmentAction::TrapezoidalForce {
                                basis: LoadBasis::Global,
                                w_start_kn_m: w_vec,
                                w_end_kn_m: w_vec,
                                x_start_m: a_frac * len,
                                x_end_m: b_frac * len,
                            },
                        );
                    }
                }
            }
        }
    }

    // Expand ONEWAY FLOOR loads onto supporting beams parallel to `towards_member_id`
    for (cid, cmds) in &oneways_by_case {
        if let Some(lc) = primary_loads.get_mut(cid) {
            for cmd in cmds {
                let Some(grp_mids) = floor_groups.get(&cmd.group_name) else {
                    continue;
                };
                let Some(ref_seg) = segments.iter().find(|s| s.id == cmd.towards_member_id) else {
                    continue;
                };
                let r_ci = joint_coords_by_id[&ref_seg.node_i];
                let r_cj = joint_coords_by_id[&ref_seg.node_j];
                let (r_len, _) = staad_triad(r_ci, r_cj, 0.0);
                // Unit vector along supporting beams (horizontal plane X-Z)
                let beam_dir = [
                    (r_cj[0] - r_ci[0]) / r_len,
                    0.0,
                    (r_cj[2] - r_ci[2]) / r_len,
                ];
                // Span direction perpendicular to supporting beams in X-Z plane
                let span_dir = [-beam_dir[2], 0.0, beam_dir[0]];

                // Collect parallel supporting beams grouped by their perpendicular coordinate along `span_dir`
                let mut rows: Vec<(f64, u32, f64)> = Vec::new(); // (perp_coord, seg_id, len)
                for &mid in grp_mids {
                    let Some(seg) = segments.iter().find(|s| s.id == mid) else {
                        continue;
                    };
                    let ci = joint_coords_by_id[&seg.node_i];
                    let cj = joint_coords_by_id[&seg.node_j];
                    let (slen, _) = staad_triad(ci, cj, 0.0);
                    let dx = [(cj[0] - ci[0]) / slen, 0.0, (cj[2] - ci[2]) / slen];
                    let dot_par = (dx[0] * beam_dir[0] + dx[2] * beam_dir[2]).abs();
                    if dot_par > 0.99 {
                        let mid_pt = [
                            0.5 * (ci[0] + cj[0]),
                            0.5 * (ci[1] + cj[1]),
                            0.5 * (ci[2] + cj[2]),
                        ];
                        let s_coord = mid_pt[0] * span_dir[0] + mid_pt[2] * span_dir[2];
                        rows.push((s_coord, mid, slen));
                    }
                }
                // Distinct sorted gridlines along span_dir
                let mut grid_coords: Vec<f64> = rows.iter().map(|r| r.0).collect();
                grid_coords.sort_by(|a, b| a.total_cmp(b));
                grid_coords.dedup_by(|a, b| (*a - *b).abs() < 1e-3);
                if grid_coords.len() < 2 {
                    continue;
                }

                for &(s_coord, mid, slen) in &rows {
                    let Some(pos) = grid_coords.iter().position(|&g| (g - s_coord).abs() < 1e-3)
                    else {
                        continue;
                    };
                    let left_w = if pos > 0 {
                        0.5 * (grid_coords[pos] - grid_coords[pos - 1])
                    } else {
                        0.0
                    };
                    let right_w = if pos + 1 < grid_coords.len() {
                        0.5 * (grid_coords[pos + 1] - grid_coords[pos])
                    } else {
                        0.0
                    };
                    let trib_w = left_w + right_w;
                    let wy = cmd.pressure_kpa * trib_w;
                    lc.segment_actions.entry(mid).or_default().push(
                        SegmentAction::TrapezoidalForce {
                            basis: LoadBasis::Global,
                            w_start_kn_m: [0.0, wy, 0.0],
                            w_end_kn_m: [0.0, wy, 0.0],
                            x_start_m: 0.0,
                            x_end_m: slen,
                        },
                    );
                }
            }
        }
    }

    // Expand REPEAT LOAD references after primary load generation is complete
    for (target_cid, refs) in repeat_loads_by_case {
        let snapshots: Vec<(PrimaryLoadCase, f64)> = refs
            .iter()
            .filter_map(|(src_id, fac)| primary_loads.get(src_id).map(|lc| (lc.clone(), *fac)))
            .collect();
        if let Some(target) = primary_loads.get_mut(&target_cid) {
            for (src, fac) in snapshots {
                if fac == 0.0 {
                    continue;
                }
                if let Some(sw) = src.selfweight_factor_y {
                    *target.selfweight_factor_y.get_or_insert(0.0) += fac * sw;
                }
                for (jid, w) in src.joint_wrenches {
                    let dst = target.joint_wrenches.entry(jid).or_insert([0.0; 6]);
                    for d in 0..6 {
                        dst[d] += fac * w[d];
                    }
                }
                for (&mid, acts) in &src.segment_actions {
                    let dst = target.segment_actions.entry(mid).or_default();
                    for act in acts {
                        let scaled = match *act {
                            SegmentAction::PointForce {
                                basis,
                                force_kn,
                                x_m,
                            } => SegmentAction::PointForce {
                                basis,
                                force_kn: [force_kn[0] * fac, force_kn[1] * fac, force_kn[2] * fac],
                                x_m,
                            },
                            SegmentAction::PointCouple {
                                basis,
                                couple_knm,
                                x_m,
                            } => SegmentAction::PointCouple {
                                basis,
                                couple_knm: [
                                    couple_knm[0] * fac,
                                    couple_knm[1] * fac,
                                    couple_knm[2] * fac,
                                ],
                                x_m,
                            },
                            SegmentAction::TrapezoidalForce {
                                basis,
                                w_start_kn_m,
                                w_end_kn_m,
                                x_start_m,
                                x_end_m,
                            } => SegmentAction::TrapezoidalForce {
                                basis,
                                w_start_kn_m: [
                                    w_start_kn_m[0] * fac,
                                    w_start_kn_m[1] * fac,
                                    w_start_kn_m[2] * fac,
                                ],
                                w_end_kn_m: [
                                    w_end_kn_m[0] * fac,
                                    w_end_kn_m[1] * fac,
                                    w_end_kn_m[2] * fac,
                                ],
                                x_start_m,
                                x_end_m,
                            },
                            SegmentAction::UniformTorque {
                                t_knm_m,
                                x_start_m,
                                x_end_m,
                            } => SegmentAction::UniformTorque {
                                t_knm_m: t_knm_m * fac,
                                x_start_m,
                                x_end_m,
                            },
                        };
                        dst.push(scaled);
                    }
                }
            }
        }
    }

    design_meta.catalog_profiles = catalog_by_sec_id;
    let supports: Vec<SupportSpec> = supports_map.into_values().collect();

    Ok(DecodedInput {
        model: StructuralModel {
            formulation,
            analysis_mode: AnalysisMode::LinearStatic,
            gravity_m_s2: 9.80665,
            joints,
            ports: Vec::new(),
            materials,
            sections,
            physical_members,
            segments,
            supports,
            primary_loads,
            load_combinations,
        },
        context: CompatibilityContext {
            mode,
            schema_version: "staad-std".into(),
            source_binding_hash: None,
            joint_name_by_id,
            segment_name_by_id,
            inherited_holds: Vec::new(),
            design_meta: Some(design_meta),
            workbench_p_delta_max_iter: None,
        },
    })
}

fn parse_open_wind_cmd(tokens: &[&str], unit: UnitScale) -> Option<OpenWindCmd> {
    if tokens.len() < 6 {
        return None;
    }
    let dir_axis = match tokens[2].to_ascii_uppercase().as_str() {
        "X" => 0,
        "Z" => 2,
        _ => return None,
    };
    let factor = tokens[3].parse::<f64>().ok()?;
    let mut profile_id = 1u32;
    let (mut xr, mut yr, mut zr) = (None, None, None);
    let mut k = 4;
    while k < tokens.len() {
        match tokens[k].to_ascii_uppercase().as_str() {
            "TYPE" => {
                if let Some(id) = tokens.get(k + 1).and_then(|s| s.parse::<u32>().ok()) {
                    profile_id = id;
                    k += 2;
                    continue;
                }
            }
            "XR" => {
                if let (Some(a), Some(b)) = (
                    tokens.get(k + 1).and_then(|s| s.parse::<f64>().ok()),
                    tokens.get(k + 2).and_then(|s| s.parse::<f64>().ok()),
                ) {
                    xr = Some((a.min(b) * unit.len_to_m, a.max(b) * unit.len_to_m));
                    k += 3;
                    continue;
                }
            }
            "YR" => {
                if let (Some(a), Some(b)) = (
                    tokens.get(k + 1).and_then(|s| s.parse::<f64>().ok()),
                    tokens.get(k + 2).and_then(|s| s.parse::<f64>().ok()),
                ) {
                    yr = Some((a.min(b) * unit.len_to_m, a.max(b) * unit.len_to_m));
                    k += 3;
                    continue;
                }
            }
            "ZR" => {
                if let (Some(a), Some(b)) = (
                    tokens.get(k + 1).and_then(|s| s.parse::<f64>().ok()),
                    tokens.get(k + 2).and_then(|s| s.parse::<f64>().ok()),
                ) {
                    zr = Some((a.min(b) * unit.len_to_m, a.max(b) * unit.len_to_m));
                    k += 3;
                    continue;
                }
            }
            _ => {}
        }
        k += 1;
    }
    Some(OpenWindCmd {
        profile_id,
        dir_axis,
        factor,
        x_range: xr,
        y_range: yr,
        z_range: zr,
    })
}

fn member_length_lookup(
    raw: &[(u32, u32, u32)],
    coords: &HashMap<u32, [f64; 3]>,
    mid: u32,
) -> Option<f64> {
    let &(_, ni, nj) = raw.iter().find(|&&(id, _, _)| id == mid)?;
    let (ci, cj) = (coords.get(&ni)?, coords.get(&nj)?);
    Some(((cj[0] - ci[0]).powi(2) + (cj[1] - ci[1]).powi(2) + (cj[2] - ci[2]).powi(2)).sqrt())
}

fn staad_triad(ci: [f64; 3], cj: [f64; 3], beta_rad: f64) -> (f64, [[f64; 3]; 3]) {
    let (dx, dy, dz) = (cj[0] - ci[0], cj[1] - ci[1], cj[2] - ci[2]);
    let len = (dx * dx + dy * dy + dz * dz).sqrt().max(1e-12);
    let ex = [dx / len, dy / len, dz / len];
    let horiz = (dx * dx + dz * dz).sqrt();
    let (ey0, ez0) = if horiz > 1e-6 * len {
        let ez = [-ex[2] / (horiz / len), 0.0, ex[0] / (horiz / len)];
        let ey = [
            ez[1] * ex[2] - ez[2] * ex[1],
            ez[2] * ex[0] - ez[0] * ex[2],
            ez[0] * ex[1] - ez[1] * ex[0],
        ];
        (ey, ez)
    } else {
        let s = if dy >= 0.0 { 1.0 } else { -1.0 };
        ([-s, 0.0, 0.0], [0.0, 0.0, 1.0])
    };
    let (sb, cb) = beta_rad.sin_cos();
    let ey = [
        cb * ey0[0] + sb * ez0[0],
        cb * ey0[1] + sb * ez0[1],
        cb * ey0[2] + sb * ez0[2],
    ];
    let ez = [
        -sb * ey0[0] + cb * ez0[0],
        -sb * ey0[1] + cb * ez0[1],
        -sb * ey0[2] + cb * ez0[2],
    ];
    (len, [ex, ey, ez])
}

/// Extracted ground-truth STATICS CHECK reaction sums from a STAAD `.anl` file for automated parity auditing.
#[derive(Debug, Clone, Default)]
pub struct StaadAnlStaticsCheck {
    pub reaction_sums_by_case: BTreeMap<String, [f64; 3]>, // case_id -> [Sum_Rx, Sum_Ry, Sum_Rz] in kN
}

#[derive(Debug, Clone, serde::Serialize, serde::Deserialize)]
pub struct AnlDeflectionCheckRow {
    pub member_id: u32,
    pub profile: String,
    pub status: String,
    pub actual_defl_m: f64,
    pub limit_m: f64,
    pub defl_len_m: f64,
    pub dff_ratio: f64,
    pub case_id: String,
    pub location_m: f64,
}

#[derive(Debug, Clone, serde::Serialize, serde::Deserialize)]
pub struct AnlDesignCheckRow {
    pub member_id: u32,
    pub profile: String,
    pub status: String,
    pub clause: String,
    pub ratio: f64,
    pub case_id: String,
    pub fx_kn_signed: f64,
    pub my_knm: f64,
    pub mz_knm: f64,
    pub location_m: f64,
}

#[derive(Debug, Clone, Default, serde::Serialize, serde::Deserialize)]
pub struct StaadAnlReport {
    pub applied_wrenches_by_case: BTreeMap<String, [f64; 6]>,
    pub reaction_wrenches_by_case: BTreeMap<String, [f64; 6]>,
    pub steel_takeoff_total_kn: Option<f64>,
    pub steel_takeoff_by_member_kn: BTreeMap<u32, (String, f64, f64)>,
    pub deflection_checks: Vec<AnlDeflectionCheckRow>,
    pub design_checks: Vec<AnlDesignCheckRow>,
}

#[derive(Debug, Clone, Default, serde::Serialize, serde::Deserialize)]
pub struct Ec3OverrideCoverage {
    pub dff_members: usize,
    pub ly_members: usize,
    pub lz_members: usize,
    pub unl_members: usize,
    pub ky_members: usize,
    pub kz_members: usize,
    pub torsion_mode_members: usize,
    pub sgr_members: usize,
    pub ratio_limit_members: usize,
}

#[derive(Debug, Clone, Default, serde::Serialize, serde::Deserialize)]
pub struct ModelInputMetrics {
    pub joint_count: usize,
    pub segment_count: usize,
    pub truss_count: usize,
    pub released_segment_count: usize,
    pub section_count: usize,
    pub catalog_section_count: usize,
    pub material_count: usize,
    pub support_count: usize,
    pub spring_dof_count: usize,
    pub primary_case_count: usize,
    pub explicit_zero_case_count: usize,
    pub combination_count: usize,
    pub steel_takeoff_total_kn: f64,
    pub steel_takeoff_by_member_kn: BTreeMap<u32, f64>,
    pub applied_wrenches_by_case: BTreeMap<String, [f64; 6]>,
    pub ec3_override_coverage: Ec3OverrideCoverage,
}

fn cross3(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]
}

fn add_wrench_at(acc: &mut [f64; 6], pos: [f64; 3], f: [f64; 3], m: [f64; 3]) {
    let rxf = cross3(pos, f);
    for d in 0..3 {
        acc[d] += f[d];
        acc[d + 3] += m[d] + rxf[d];
    }
}

/// Computes input counts, steel take-off weight, and exact global applied load wrenches per primary case.
pub fn compute_model_input_metrics(decoded: &DecodedInput) -> ModelInputMetrics {
    let m = &decoded.model;
    let dmeta = decoded.context.design_meta.as_ref();
    let j_coords: HashMap<u32, [f64; 3]> = m.joints.iter().map(|j| (j.id, j.coords_m)).collect();
    let p_coords: HashMap<u32, [f64; 3]> =
        m.ports.iter().map(|p| (p.id, p.datum_coords_m)).collect();
    let mat_map: HashMap<u32, &MaterialSpec> = m.materials.iter().map(|x| (x.id, x)).collect();
    let sec_map: HashMap<u32, &SectionSpec> = m.sections.iter().map(|x| (x.id, x)).collect();

    type SegGeom = ([f64; 3], [f64; 3], f64, [[f64; 3]; 3]);
    let mut steel_takeoff_total_kn = 0.0_f64;
    let mut steel_takeoff_by_member_kn = BTreeMap::new();
    let mut seg_geom: HashMap<u32, SegGeom> = HashMap::with_capacity(m.segments.len());

    for seg in &m.segments {
        let ci = j_coords.get(&seg.node_i).copied().unwrap_or([0.0; 3]);
        let cj = j_coords.get(&seg.node_j).copied().unwrap_or([0.0; 3]);
        let (len, rot) = staad_triad(ci, cj, seg.beta_rad);
        seg_geom.insert(seg.id, (ci, cj, len, rot));
        if let (Some(mat), Some(sec)) =
            (mat_map.get(&seg.material_id), sec_map.get(&seg.section_id))
        {
            let wt = len * sec.ax_m2 * mat.unit_weight_kn_m3;
            steel_takeoff_total_kn += wt;
            steel_takeoff_by_member_kn.insert(seg.id, wt);
        }
    }

    let mut applied_wrenches_by_case = BTreeMap::new();
    for (cid, lc) in &m.primary_loads {
        let mut tot = [0.0_f64; 6];
        if lc.state != CaseState::ExplicitZero {
            for (&jid, &w) in &lc.joint_wrenches {
                if let Some(&pos) = j_coords.get(&jid) {
                    add_wrench_at(&mut tot, pos, [w[0], w[1], w[2]], [w[3], w[4], w[5]]);
                }
            }
            for (&pid, &w) in &lc.port_wrenches {
                if let Some(&pos) = p_coords.get(&pid) {
                    add_wrench_at(&mut tot, pos, [w[0], w[1], w[2]], [w[3], w[4], w[5]]);
                }
            }
            if let Some(sw_y) = lc.selfweight_factor_y {
                for seg in &m.segments {
                    if let (Some(&(ci, cj, _, _)), Some(&wt)) = (
                        seg_geom.get(&seg.id),
                        steel_takeoff_by_member_kn.get(&seg.id),
                    ) {
                        let mid = [
                            0.5 * (ci[0] + cj[0]),
                            0.5 * (ci[1] + cj[1]),
                            0.5 * (ci[2] + cj[2]),
                        ];
                        add_wrench_at(&mut tot, mid, [0.0, sw_y * wt, 0.0], [0.0; 3]);
                    }
                }
            }
            for (&sid, acts) in &lc.segment_actions {
                let Some(&(ci, _cj, len, rot)) = seg_geom.get(&sid) else {
                    continue;
                };
                let to_glob = |basis: LoadBasis, v: [f64; 3]| -> [f64; 3] {
                    match basis {
                        LoadBasis::Global => v,
                        LoadBasis::Local => [
                            rot[0][0] * v[0] + rot[1][0] * v[1] + rot[2][0] * v[2],
                            rot[0][1] * v[0] + rot[1][1] * v[1] + rot[2][1] * v[2],
                            rot[0][2] * v[0] + rot[1][2] * v[1] + rot[2][2] * v[2],
                        ],
                    }
                };
                let ex = rot[0];
                for act in acts {
                    match *act {
                        SegmentAction::PointForce {
                            basis,
                            force_kn,
                            x_m,
                        } => {
                            let fg = to_glob(basis, force_kn);
                            let x = x_m.clamp(0.0, len);
                            let pos = [ci[0] + ex[0] * x, ci[1] + ex[1] * x, ci[2] + ex[2] * x];
                            add_wrench_at(&mut tot, pos, fg, [0.0; 3]);
                        }
                        SegmentAction::PointCouple {
                            basis, couple_knm, ..
                        } => {
                            let cg = to_glob(basis, couple_knm);
                            add_wrench_at(&mut tot, ci, [0.0; 3], cg);
                        }
                        SegmentAction::TrapezoidalForce {
                            basis,
                            w_start_kn_m,
                            w_end_kn_m,
                            x_start_m,
                            x_end_m,
                        } => {
                            let a = x_start_m.clamp(0.0, len);
                            let b = x_end_m.clamp(a, len);
                            let span = b - a;
                            if span <= 1e-12 {
                                continue;
                            }
                            let w0 = to_glob(basis, w_start_kn_m);
                            let w1 = to_glob(basis, w_end_kn_m);
                            let f_tot = [
                                0.5 * (w0[0] + w1[0]) * span,
                                0.5 * (w0[1] + w1[1]) * span,
                                0.5 * (w0[2] + w1[2]) * span,
                            ];
                            let x_w = [
                                span * (0.5 * a * (w0[0] + w1[0])
                                    + span * (w0[0] + 2.0 * w1[0]) / 6.0),
                                span * (0.5 * a * (w0[1] + w1[1])
                                    + span * (w0[1] + 2.0 * w1[1]) / 6.0),
                                span * (0.5 * a * (w0[2] + w1[2])
                                    + span * (w0[2] + 2.0 * w1[2]) / 6.0),
                            ];
                            let m_span = cross3(ex, x_w);
                            add_wrench_at(&mut tot, ci, f_tot, m_span);
                        }
                        SegmentAction::UniformTorque {
                            t_knm_m,
                            x_start_m,
                            x_end_m,
                        } => {
                            let a = x_start_m.clamp(0.0, len);
                            let b = x_end_m.clamp(a, len);
                            let t_tot = t_knm_m * (b - a);
                            add_wrench_at(
                                &mut tot,
                                ci,
                                [0.0; 3],
                                [ex[0] * t_tot, ex[1] * t_tot, ex[2] * t_tot],
                            );
                        }
                    }
                }
            }
        }
        applied_wrenches_by_case.insert(cid.clone(), tot);
    }

    let mut ov_cov = Ec3OverrideCoverage::default();
    if let Some(dm) = dmeta {
        for ov in dm.member_overrides.values() {
            if ov.dff_ratio.is_some() {
                ov_cov.dff_members += 1;
            }
            if ov.ly_m.is_some() {
                ov_cov.ly_members += 1;
            }
            if ov.lz_m.is_some() {
                ov_cov.lz_members += 1;
            }
            if ov.unl_m.is_some() {
                ov_cov.unl_members += 1;
            }
            if ov.ky.is_some() {
                ov_cov.ky_members += 1;
            }
            if ov.kz.is_some() {
                ov_cov.kz_members += 1;
            }
            if ov.torsion_mode.is_some() {
                ov_cov.torsion_mode_members += 1;
            }
            if ov.sgr.is_some() {
                ov_cov.sgr_members += 1;
            }
            if ov.ratio_limit.is_some() {
                ov_cov.ratio_limit_members += 1;
            }
        }
    }

    ModelInputMetrics {
        joint_count: m.joints.len(),
        segment_count: m.segments.len(),
        truss_count: m.segments.iter().filter(|s| s.is_truss).count(),
        released_segment_count: m
            .segments
            .iter()
            .filter(|s| s.releases.iter().any(|&r| r))
            .count(),
        section_count: m.sections.len(),
        catalog_section_count: dmeta.map_or(0, |d| d.catalog_profiles.len()),
        material_count: m.materials.len(),
        support_count: m.supports.len(),
        spring_dof_count: m
            .supports
            .iter()
            .flat_map(|s| s.springs.iter())
            .filter(|s| s.is_some())
            .count(),
        primary_case_count: m.primary_loads.len(),
        explicit_zero_case_count: m
            .primary_loads
            .values()
            .filter(|c| c.state == CaseState::ExplicitZero)
            .count(),
        combination_count: m.load_combinations.len(),
        steel_takeoff_total_kn,
        steel_takeoff_by_member_kn,
        applied_wrenches_by_case,
        ec3_override_coverage: ov_cov,
    }
}

/// Parses `STATICS CHECK` and `TOTAL REACTION LOAD ... SUMMARY (LOADING N )` reaction sums from a STAAD `.anl` report.
pub fn parse_staad_anl_statics(anl_text: &str) -> StaadAnlStaticsCheck {
    let report = parse_staad_anl_report(anl_text);
    let reaction_sums_by_case = report
        .reaction_wrenches_by_case
        .into_iter()
        .map(|(k, v)| (k, [v[0], v[1], v[2]]))
        .collect();
    StaadAnlStaticsCheck {
        reaction_sums_by_case,
    }
}

fn parse_anl_loading_id(up: &str) -> Option<String> {
    let pos = up.find("(LOADING")?;
    let digits: String = up[pos + 8..]
        .chars()
        .skip_while(|c| !c.is_ascii_digit())
        .take_while(|c| c.is_ascii_digit())
        .collect();
    if digits.is_empty() {
        None
    } else {
        Some(digits)
    }
}

fn parse_anl_moment_line(trimmed: &str, out: &mut [f64; 6]) -> bool {
    let cleaned = trimmed.replace('=', " ");
    let toks: Vec<&str> = cleaned.split_whitespace().collect();
    let mut found = false;
    let mut i = 0;
    while i + 1 < toks.len() {
        let k = toks[i].to_ascii_uppercase();
        if let Ok(v) = toks[i + 1].parse::<f64>() {
            match k.as_str() {
                "MX" => {
                    out[3] = v;
                    found = true;
                }
                "MY" => {
                    out[4] = v;
                    found = true;
                }
                "MZ" => {
                    out[5] = v;
                    found = true;
                }
                _ => {}
            }
            i += 2;
        } else {
            i += 1;
        }
    }
    found
}

/// Parses applied loads, reaction sums/moments, steel take-off, deflection checks, and EC3 design results from `.anl`.
pub fn parse_staad_anl_report(anl_text: &str) -> StaadAnlReport {
    #[derive(Clone, Copy, PartialEq, Eq)]
    enum SumKind {
        Applied,
        Reaction,
    }
    #[derive(Clone, Copy, PartialEq, Eq)]
    enum TableKind {
        None,
        TakeoffProfile,
        TakeoffMember,
        DeflectionChecks,
        DesignChecks,
    }

    struct PendingDefl {
        member_id: u32,
        profile: String,
        status: String,
        actual_defl_m: f64,
        limit_m: f64,
        defl_len_m: f64,
        case_id: String,
    }
    struct PendingDesign {
        member_id: u32,
        profile: String,
        status: String,
        clause: String,
        ratio: f64,
        case_id: String,
    }

    let mut out = StaadAnlReport::default();
    let mut cur_case: Option<String> = None;
    let mut sum_kind: Option<SumKind> = None;
    let mut cur_wrench = [0.0_f64; 6];
    let mut saw_forces = [false; 3];
    let mut table = TableKind::None;
    let mut pending_member: Option<(u32, String)> = None;
    let mut pending_defl: Option<PendingDefl> = None;
    let mut pending_design: Option<PendingDesign> = None;

    for line in anl_text.lines() {
        let trimmed = line.trim();
        let up = trimmed.to_ascii_uppercase();

        if up.contains("END OF TABULATED RESULT OF DESIGN") {
            sum_kind = None;
            table = TableKind::None;
            pending_member = None;
            pending_defl = None;
            pending_design = None;
            continue;
        }
        if up.starts_with("STEEL TAKE-OFF") {
            sum_kind = None;
            table = TableKind::TakeoffProfile;
            continue;
        }
        if table == TableKind::TakeoffProfile && up.starts_with("MEMBER") && up.contains("WEIGHT") {
            table = TableKind::TakeoffMember;
            continue;
        }
        if up.starts_with("DEFLECTION CHECKS") {
            sum_kind = None;
            table = TableKind::DeflectionChecks;
            pending_member = None;
            pending_defl = None;
            continue;
        }
        if up.contains("CRITICAL COND/") && up.contains("RATIO/") && up.contains("LOADING/") {
            sum_kind = None;
            table = TableKind::DesignChecks;
            pending_member = None;
            pending_design = None;
            continue;
        }

        if let Some(cid) = parse_anl_loading_id(&up) {
            if up.contains("TOTAL APPLIED LOAD") {
                cur_case = Some(cid);
                sum_kind = Some(SumKind::Applied);
                cur_wrench = [0.0; 6];
                saw_forces = [false; 3];
                continue;
            }
            if up.contains("TOTAL REACTION LOAD") {
                cur_case = Some(cid);
                sum_kind = Some(SumKind::Reaction);
                cur_wrench = [0.0; 6];
                saw_forces = [false; 3];
                continue;
            }
        }

        if let Some(kind) = sum_kind {
            if up.starts_with("LOAD CASE")
                || up.starts_with("MAXIMUM")
                || up.starts_with("STATICS")
                || up.starts_with("FINISH")
                || up.starts_with("REACTIONS")
                || up.starts_with("TOTAL REACTIONS")
            {
                sum_kind = None;
            } else if let Some(cid) = cur_case.as_ref() {
                for (axis_idx, tag) in [
                    (0usize, "SUMMATION FORCE-X"),
                    (1, "SUMMATION FORCE-Y"),
                    (2, "SUMMATION FORCE-Z"),
                ] {
                    if let Some(idx) = up.find(tag) {
                        if let Some(val) = trimmed[idx + tag.len()..]
                            .replace('=', " ")
                            .split_whitespace()
                            .find_map(|t| t.parse::<f64>().ok())
                        {
                            cur_wrench[axis_idx] = val;
                            saw_forces[axis_idx] = true;
                        }
                    }
                }
                if saw_forces == [true, true, true] {
                    let got_moments = parse_anl_moment_line(trimmed, &mut cur_wrench);
                    match kind {
                        SumKind::Applied => {
                            out.applied_wrenches_by_case.insert(cid.clone(), cur_wrench);
                        }
                        SumKind::Reaction => {
                            out.reaction_wrenches_by_case
                                .insert(cid.clone(), cur_wrench);
                        }
                    }
                    if got_moments {
                        sum_kind = None;
                    }
                }
                continue;
            }
        }

        match table {
            TableKind::TakeoffProfile | TableKind::TakeoffMember => {
                if up.starts_with("TOTAL") {
                    if let Some(val) = trimmed
                        .replace('=', " ")
                        .split_whitespace()
                        .find_map(|t| t.parse::<f64>().ok())
                    {
                        out.steel_takeoff_total_kn = Some(val);
                    }
                    if table == TableKind::TakeoffMember {
                        table = TableKind::None;
                    }
                } else if table == TableKind::TakeoffMember {
                    let toks: Vec<&str> = trimmed.split_whitespace().collect();
                    if toks.len() >= 5 && toks[1].eq_ignore_ascii_case("ST") {
                        if let (Ok(mid), Ok(len_m), Ok(wt_kn)) = (
                            toks[0].parse::<u32>(),
                            toks[toks.len() - 2].parse::<f64>(),
                            toks[toks.len() - 1].parse::<f64>(),
                        ) {
                            let prof = toks[2..toks.len() - 2].join(" ");
                            out.steel_takeoff_by_member_kn
                                .insert(mid, (prof, len_m, wt_kn));
                        }
                    }
                }
            }
            TableKind::DeflectionChecks => {
                let toks: Vec<&str> = trimmed.split_whitespace().collect();
                if let Some(pd) = pending_defl.take() {
                    if toks.len() >= 2 {
                        if let (Ok(dff), Ok(loc)) = (toks[0].parse::<f64>(), toks[1].parse::<f64>())
                        {
                            out.deflection_checks.push(AnlDeflectionCheckRow {
                                member_id: pd.member_id,
                                profile: pd.profile,
                                status: pd.status,
                                actual_defl_m: pd.actual_defl_m,
                                limit_m: pd.limit_m,
                                defl_len_m: pd.defl_len_m,
                                dff_ratio: dff,
                                case_id: pd.case_id,
                                location_m: loc,
                            });
                            continue;
                        }
                    }
                }
                if let Some((mid, prof)) = pending_member.take() {
                    if toks.len() >= 5 && (toks[0] == "PASS" || toks[0] == "FAIL") {
                        if let (Ok(act), Ok(lim), Ok(dlen)) = (
                            toks[1].parse::<f64>(),
                            toks[2].parse::<f64>(),
                            toks[3].parse::<f64>(),
                        ) {
                            pending_defl = Some(PendingDefl {
                                member_id: mid,
                                profile: prof,
                                status: toks[0].to_string(),
                                actual_defl_m: act,
                                limit_m: lim,
                                defl_len_m: dlen,
                                case_id: toks[4].to_string(),
                            });
                            continue;
                        }
                    }
                }
                if toks.len() >= 3 && toks[1] == "ST" && up.contains("(EUROPEAN SECTIONS)") {
                    if let Ok(mid) = toks[0].parse::<u32>() {
                        let end_idx = toks
                            .iter()
                            .position(|t| t.starts_with('('))
                            .unwrap_or(toks.len());
                        if end_idx > 2 {
                            pending_member = Some((mid, toks[2..end_idx].join(" ")));
                        }
                    }
                }
            }
            TableKind::DesignChecks => {
                let toks: Vec<&str> = trimmed.split_whitespace().collect();
                if let Some(pd) = pending_design.take() {
                    let parsed = if toks.len() >= 5
                        && (toks[1].eq_ignore_ascii_case("C") || toks[1].eq_ignore_ascii_case("T"))
                    {
                        if let (Ok(fx), Ok(my), Ok(mz), Ok(loc)) = (
                            toks[0].parse::<f64>(),
                            toks[2].parse::<f64>(),
                            toks[3].parse::<f64>(),
                            toks[4].parse::<f64>(),
                        ) {
                            let s_fx = if toks[1].eq_ignore_ascii_case("C") {
                                -fx.abs()
                            } else {
                                fx.abs()
                            };
                            Some((s_fx, my, mz, loc))
                        } else {
                            None
                        }
                    } else if toks.len() >= 4 {
                        if let (Ok(fx), Ok(my), Ok(mz), Ok(loc)) = (
                            toks[0].parse::<f64>(),
                            toks[1].parse::<f64>(),
                            toks[2].parse::<f64>(),
                            toks[3].parse::<f64>(),
                        ) {
                            Some((fx, my, mz, loc))
                        } else {
                            None
                        }
                    } else {
                        None
                    };
                    if let Some((fx_kn_signed, my_knm, mz_knm, location_m)) = parsed {
                        out.design_checks.push(AnlDesignCheckRow {
                            member_id: pd.member_id,
                            profile: pd.profile,
                            status: pd.status,
                            clause: pd.clause,
                            ratio: pd.ratio,
                            case_id: pd.case_id,
                            fx_kn_signed,
                            my_knm,
                            mz_knm,
                            location_m,
                        });
                        continue;
                    }
                }
                if let Some((mid, prof)) = pending_member.take() {
                    if toks.len() >= 4 && (toks[0] == "PASS" || toks[0] == "FAIL") {
                        if let Ok(ratio) = toks[toks.len() - 2].parse::<f64>() {
                            let clause = toks[1..toks.len() - 2].join(" ");
                            pending_design = Some(PendingDesign {
                                member_id: mid,
                                profile: prof,
                                status: toks[0].to_string(),
                                clause,
                                ratio,
                                case_id: toks[toks.len() - 1].to_string(),
                            });
                            continue;
                        }
                    }
                }
                if toks.len() >= 3 && toks[1] == "ST" && up.contains("(EUROPEAN SECTIONS)") {
                    if let Ok(mid) = toks[0].parse::<u32>() {
                        let end_idx = toks
                            .iter()
                            .position(|t| t.starts_with('('))
                            .unwrap_or(toks.len());
                        if end_idx > 2 {
                            pending_member = Some((mid, toks[2..end_idx].join(" ")));
                        }
                    }
                }
            }
            TableKind::None => {
                let toks: Vec<&str> = trimmed.split_whitespace().collect();
                if toks.len() >= 3
                    && toks[0].eq_ignore_ascii_case("LOAD")
                    && toks[1].eq_ignore_ascii_case("CASE")
                {
                    cur_case = Some(toks[2].trim_end_matches(':').to_string());
                } else if (trimmed.starts_with("REACTIONS")
                    || (toks.len() >= 5
                        && toks[0].eq_ignore_ascii_case("TOTAL")
                        && toks[1].eq_ignore_ascii_case("REACTIONS")))
                    && cur_case.is_some()
                {
                    let nums: Vec<f64> =
                        toks.iter().filter_map(|t| t.parse::<f64>().ok()).collect();
                    if nums.len() >= 3 {
                        if let Some(ref cid) = cur_case {
                            out.reaction_wrenches_by_case
                                .insert(cid.clone(), [nums[0], nums[1], nums[2], 0.0, 0.0, 0.0]);
                        }
                    }
                }
            }
        }
    }
    out
}
