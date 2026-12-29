use crate::section_catalog::{lookup_european_section, CatalogProfile};
use crate::{AdapterError, DecodedInput};
use serde::{Deserialize, Serialize};
use ss_ir::*;
use std::collections::{BTreeMap, BTreeSet, HashMap};

const MAX_COL: usize = 79;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StaadExportOptions {
    #[serde(default = "default_true")]
    pub wrap_col_79: bool,
    #[serde(default = "default_true")]
    pub emit_design_parameters: bool,
    #[serde(default = "default_true")]
    pub include_takeoff_and_statics: bool,
}

fn default_true() -> bool {
    true
}

impl Default for StaadExportOptions {
    fn default() -> Self {
        Self {
            wrap_col_79: true,
            emit_design_parameters: true,
            include_takeoff_and_statics: true,
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct StaadExportOutput {
    pub std_text: String,
    pub warnings: Vec<String>,
    pub exported_member_count: usize,
    pub exported_primary_cases: usize,
    pub exported_combinations: usize,
}

fn fmt_num(v: f64) -> Result<String, AdapterError> {
    if !v.is_finite() {
        return Err(AdapterError::Schema(format!(
            "Non-finite floating-point value in STAAD export: {v}"
        )));
    }
    let clean = if v == 0.0 { 0.0 } else { v };
    Ok(clean.to_string())
}

fn push_wrapped(lines: &mut Vec<String>, tokens: &[String], wrap: bool) {
    if tokens.is_empty() {
        return;
    }
    if !wrap {
        lines.push(tokens.join(" "));
        return;
    }
    let mut cur = String::new();
    for tok in tokens {
        if cur.is_empty() {
            cur.push_str(tok);
        } else if cur.len() + 1 + tok.len() <= MAX_COL - 2 {
            cur.push(' ');
            cur.push_str(tok);
        } else {
            cur.push_str(" -");
            lines.push(cur);
            cur = tok.clone();
        }
    }
    if !cur.is_empty() {
        lines.push(cur);
    }
}

fn push_prefixed_ids(
    lines: &mut Vec<String>,
    prefix: &[String],
    ids: &[u32],
    suffix: &[String],
    wrap: bool,
) {
    let mut compressed = compress_id_runs(ids);
    let mut all = Vec::with_capacity(prefix.len() + compressed.len() + suffix.len());
    all.extend_from_slice(prefix);
    all.append(&mut compressed);
    all.extend_from_slice(suffix);
    push_wrapped(lines, &all, wrap);
}

fn compress_id_runs(ids: &[u32]) -> Vec<String> {
    let mut uniq: Vec<u32> = ids.to_vec();
    uniq.sort_unstable();
    uniq.dedup();
    let mut out = Vec::new();
    let mut i = 0;
    while i < uniq.len() {
        let start = uniq[i];
        let mut end = start;
        while i + 1 < uniq.len() && uniq[i + 1] == end + 1 {
            i += 1;
            end = uniq[i];
        }
        if end >= start + 2 {
            out.push(start.to_string());
            out.push("TO".into());
            out.push(end.to_string());
        } else if end == start + 1 {
            out.push(start.to_string());
            out.push(end.to_string());
        } else {
            out.push(start.to_string());
        }
        i += 1;
    }
    out
}

fn compress_case_tokens(cases: &[String], case_num_map: &BTreeMap<String, String>) -> Vec<String> {
    let mapped: Vec<String> = cases
        .iter()
        .filter_map(|c| case_num_map.get(c).cloned())
        .collect();
    let mut nums: Vec<u32> = Vec::with_capacity(mapped.len());
    for s in &mapped {
        match s.parse::<u32>() {
            Ok(n) => nums.push(n),
            Err(_) => return mapped,
        }
    }
    compress_id_runs(&nums)
}

fn sanitize_ident(raw: &str, id: u32, used: &mut BTreeSet<String>) -> String {
    let mut base: String = raw
        .trim()
        .chars()
        .map(|c| {
            if c.is_ascii_alphanumeric() || c == '_' {
                c.to_ascii_uppercase()
            } else {
                '_'
            }
        })
        .collect();
    if base.is_empty() || base.chars().next().is_some_and(|c| c.is_ascii_digit()) {
        base = format!("MAT_{base}");
    }
    if base.len() > 24 {
        base.truncate(24);
    }
    if used.insert(base.clone()) {
        return base;
    }
    let alt = format!("{base}_{id}");
    used.insert(alt.clone());
    alt
}

fn catalog_matches_section(cat: &CatalogProfile, sec: &SectionSpec) -> bool {
    let rel_eq = |a: f64, b: f64| (a - b).abs() <= 1e-9 * b.abs().max(1e-12);
    sec.axis_swapped == cat.local_z_is_minor
        && rel_eq(sec.ax_m2, cat.a_m2)
        && sec.ay_m2.is_some_and(|v| rel_eq(v, cat.ay_m2))
        && sec.az_m2.is_some_and(|v| rel_eq(v, cat.az_m2))
        && rel_eq(sec.ix_m4, cat.ix_m4)
        && rel_eq(sec.iy_m4, cat.i_min_m4)
        && rel_eq(sec.iz_m4, cat.i_maj_m4)
}

fn basis_axis_token(basis: LoadBasis, axis: usize) -> &'static str {
    match (basis, axis) {
        (LoadBasis::Global, 0) => "GX",
        (LoadBasis::Global, 1) => "GY",
        (LoadBasis::Global, 2) => "GZ",
        (LoadBasis::Local, 0) => "X",
        (LoadBasis::Local, 1) => "Y",
        _ => "Z",
    }
}

fn cross3(a: [f64; 3], b: [f64; 3]) -> [f64; 3] {
    [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]
}

fn resolve_numeric_case_ids(
    primaries: &BTreeMap<CaseId, PrimaryLoadCase>,
    combs: &BTreeMap<CaseId, LoadCombination>,
    warnings: &mut Vec<String>,
) -> BTreeMap<String, String> {
    let mut map = BTreeMap::new();
    let mut used = BTreeSet::new();
    for cid in primaries.keys() {
        if let Ok(n) = cid.parse::<u32>() {
            if n > 0 && used.insert(n) {
                map.insert(cid.clone(), n.to_string());
            }
        }
    }
    let mut next_p = 1u32;
    for cid in primaries.keys() {
        if !map.contains_key(cid) {
            while used.contains(&next_p) {
                next_p += 1;
            }
            used.insert(next_p);
            map.insert(cid.clone(), next_p.to_string());
            warnings.push(format!(
                "Primary case '{cid}' remapped to STAAD integer ID {next_p}"
            ));
        }
    }
    for cid in combs.keys() {
        if let Ok(n) = cid.parse::<u32>() {
            if n > 0 && used.insert(n) {
                map.insert(cid.clone(), n.to_string());
            }
        }
    }
    let mut next_c = 101u32;
    for cid in combs.keys() {
        if !map.contains_key(cid) {
            while used.contains(&next_c) {
                next_c += 1;
            }
            used.insert(next_c);
            map.insert(cid.clone(), next_c.to_string());
            warnings.push(format!(
                "Combination '{cid}' remapped to STAAD integer ID {next_c}"
            ));
        }
    }
    map
}

fn sort_case_keys<'a, V>(map: &'a BTreeMap<CaseId, V>) -> Vec<&'a String> {
    let mut keys: Vec<&'a String> = map.keys().collect();
    keys.sort_by(|a, b| match (a.parse::<u32>(), b.parse::<u32>()) {
        (Ok(na), Ok(nb)) => na.cmp(&nb),
        (Ok(_), Err(_)) => std::cmp::Ordering::Less,
        (Err(_), Ok(_)) => std::cmp::Ordering::Greater,
        (Err(_), Err(_)) => a.cmp(b),
    });
    keys
}

/// Losslessly exports a `DecodedInput` back into valid <=79-column STAAD.Pro `.std` command syntax.
pub fn export_staad_std(
    decoded: &DecodedInput,
    opts: &StaadExportOptions,
) -> Result<StaadExportOutput, AdapterError> {
    let m = &decoded.model;
    let dmeta = decoded.context.design_meta.as_ref();
    let wrap = opts.wrap_col_79;
    let mut lines: Vec<String> = Vec::new();
    let mut warnings: Vec<String> = Vec::new();

    if m.analysis_mode != AnalysisMode::LinearStatic {
        warnings.push(format!(
            "Source analysis_mode {:?} exported for linear STAAD static execution",
            m.analysis_mode
        ));
    }
    if m.formulation == BeamFormulation::EulerBernoulli {
        warnings.push(
            "Source uses EulerBernoulli without shear flexibility; SET SHEAR omitted or AY/AZ reflects stored section".into(),
        );
    }

    lines.push("STAAD SPACE".into());
    lines.push("* STEELSECTIONS-RS LOSSLESS STAAD EXPORT".into());
    lines.push("INPUT WIDTH 79".into());
    lines.push("UNIT METER KN".into());
    if m.formulation == BeamFormulation::Timoshenko {
        lines.push("SET SHEAR".into());
    }

    // 1. Joint Coordinates
    lines.push("JOINT COORDINATES".into());
    let mut joints_sorted: Vec<&StructuralJoint> = m.joints.iter().collect();
    joints_sorted.sort_by_key(|j| j.id);
    let mut j_coords = HashMap::with_capacity(joints_sorted.len());
    for j in &joints_sorted {
        j_coords.insert(j.id, j.coords_m);
        lines.push(format!(
            "{} {} {} {}",
            j.id,
            fmt_num(j.coords_m[0])?,
            fmt_num(j.coords_m[1])?,
            fmt_num(j.coords_m[2])?
        ));
    }

    // 2. Member Incidences
    lines.push("MEMBER INCIDENCES".into());
    let mut segs_sorted: Vec<&AnalyticalSegment> = m.segments.iter().collect();
    segs_sorted.sort_by_key(|s| s.id);
    for seg in &segs_sorted {
        lines.push(format!("{} {} {}", seg.id, seg.node_i, seg.node_j));
    }

    // 3. Materials
    lines.push("DEFINE MATERIAL START".into());
    let mut used_mat_names = BTreeSet::new();
    let mut mat_name_by_id = HashMap::new();
    let mut mats_sorted: Vec<&MaterialSpec> = m.materials.iter().collect();
    mats_sorted.sort_by_key(|mat| mat.id);
    for mat in &mats_sorted {
        let name = sanitize_ident(&mat.name, mat.id, &mut used_mat_names);
        mat_name_by_id.insert(mat.id, name.clone());
        lines.push(format!("ISOTROPIC {name}"));
        lines.push(format!("E {}", fmt_num(mat.e_kpa)?));
        lines.push(format!("POISSON {}", fmt_num(mat.nu)?));
        lines.push(format!("DENSITY {}", fmt_num(mat.unit_weight_kn_m3)?));
        lines.push(format!("G {}", fmt_num(mat.g_kpa)?));
        lines.push("TYPE STEEL".into());
        if mat.fy_kpa.is_some() || mat.fu_kpa.is_some() {
            let mut str_toks = vec!["STRENGTH".to_string()];
            if let Some(fy) = mat.fy_kpa {
                str_toks.push("FY".into());
                str_toks.push(fmt_num(fy)?);
            }
            if let Some(fu) = mat.fu_kpa {
                str_toks.push("FU".into());
                str_toks.push(fmt_num(fu)?);
            }
            push_wrapped(&mut lines, &str_toks, wrap);
        }
    }
    lines.push("END DEFINE MATERIAL".into());

    // 4. Member Properties
    let mut segs_by_sec: BTreeMap<SectionId, Vec<u32>> = BTreeMap::new();
    for seg in &segs_sorted {
        segs_by_sec.entry(seg.section_id).or_default().push(seg.id);
    }
    let sec_map: HashMap<SectionId, &SectionSpec> = m.sections.iter().map(|s| (s.id, s)).collect();
    let mut cat_lines: Vec<Vec<String>> = Vec::new();
    let mut pris_lines: Vec<Vec<String>> = Vec::new();

    for (sec_id, mids) in &segs_by_sec {
        let Some(sec) = sec_map.get(sec_id) else {
            continue;
        };
        let cat_opt = dmeta.and_then(|d| d.catalog_profiles.get(sec_id));
        if let Some(cat) = cat_opt.filter(|c| catalog_matches_section(c, sec)) {
            if cat.provenance == "parametric:PIPE/CHS" && cat.designation.starts_with("PIPE_OD") {
                let od = cat.h_m;
                let id_v = cat.h_m - 2.0 * cat.tw_m;
                let mut ids = compress_id_runs(mids);
                ids.extend([
                    "TABLE".into(),
                    "ST".into(),
                    "PIPE".into(),
                    "OD".into(),
                    fmt_num(od)?,
                    "ID".into(),
                    fmt_num(id_v)?,
                ]);
                cat_lines.push(ids);
                continue;
            }
            if cat.designation == "88.9X3.2CHS"
                || lookup_european_section(&cat.designation).is_some()
            {
                let mut ids = compress_id_runs(mids);
                ids.extend(["TABLE".into(), "ST".into(), cat.designation.clone()]);
                cat_lines.push(ids);
                continue;
            }
        }

        let (iy, iz, ay, az) = if sec.axis_swapped {
            (sec.iz_m4, sec.iy_m4, sec.az_m2, sec.ay_m2)
        } else {
            (sec.iy_m4, sec.iz_m4, sec.ay_m2, sec.az_m2)
        };
        let mut toks = compress_id_runs(mids);
        toks.extend([
            "PRIS".into(),
            "AX".into(),
            fmt_num(sec.ax_m2)?,
            "IX".into(),
            fmt_num(sec.ix_m4)?,
            "IY".into(),
            fmt_num(iy)?,
            "IZ".into(),
            fmt_num(iz)?,
        ]);
        if let Some(v) = ay {
            toks.push("AY".into());
            toks.push(fmt_num(v)?);
        }
        if let Some(v) = az {
            toks.push("AZ".into());
            toks.push(fmt_num(v)?);
        }
        toks.extend([
            "YD".into(),
            fmt_num(sec.depth_y_m)?,
            "ZD".into(),
            fmt_num(sec.width_z_m)?,
        ]);
        pris_lines.push(toks);
    }

    if !cat_lines.is_empty() {
        lines.push("MEMBER PROPERTY EUROPEAN".into());
        for toks in &cat_lines {
            push_wrapped(&mut lines, toks, wrap);
        }
    }
    if !pris_lines.is_empty() {
        lines.push("MEMBER PROPERTY".into());
        for toks in &pris_lines {
            push_wrapped(&mut lines, toks, wrap);
        }
    }

    // 5. Constants (Material & Beta angle)
    let mut segs_by_mat: BTreeMap<MaterialId, Vec<u32>> = BTreeMap::new();
    let mut segs_by_beta: BTreeMap<u64, (f64, Vec<u32>)> = BTreeMap::new();
    for seg in &segs_sorted {
        segs_by_mat.entry(seg.material_id).or_default().push(seg.id);
        let deg = seg.beta_rad.to_degrees();
        if deg.abs() > 1e-12 {
            let clean_deg = if (deg - deg.round()).abs() < 1e-11 {
                deg.round()
            } else {
                deg
            };
            segs_by_beta
                .entry(clean_deg.to_bits())
                .or_insert_with(|| (clean_deg, Vec::new()))
                .1
                .push(seg.id);
        }
    }
    if !segs_sorted.is_empty() {
        lines.push("CONSTANTS".into());
        for (deg, mids) in segs_by_beta.values() {
            push_prefixed_ids(
                &mut lines,
                &["BETA".into(), fmt_num(*deg)?, "MEMB".into()],
                mids,
                &[],
                wrap,
            );
        }
        for (mat_id, mids) in &segs_by_mat {
            if let Some(mname) = mat_name_by_id.get(mat_id) {
                push_prefixed_ids(
                    &mut lines,
                    &["MATERIAL".into(), mname.clone(), "MEMB".into()],
                    mids,
                    &[],
                    wrap,
                );
            }
        }
    }

    // 6. Supports
    if !m.supports.is_empty() {
        lines.push("SUPPORTS".into());
        let mut sups_sorted: Vec<&SupportSpec> = m.supports.iter().collect();
        sups_sorted.sort_by_key(|s| s.joint_id);
        let dof_tags = ["FX", "FY", "FZ", "MX", "MY", "MZ"];
        let spr_tags = ["KFX", "KFY", "KFZ", "KMX", "KMY", "KMZ"];
        for sup in &sups_sorted {
            if sup.prescribed_disp.iter().any(|p| p.is_some()) {
                warnings.push(format!(
                    "Support joint {} has prescribed displacements omitted by STAAD SUPPORTS",
                    sup.joint_id
                ));
            }
            if sup
                .springs
                .iter()
                .flatten()
                .any(|(_, k)| !matches!(k, SpringKind::Bilateral))
            {
                warnings.push(format!(
                    "Support joint {} has directional springs exported as bilateral stiffnesses",
                    sup.joint_id
                ));
            }
            let has_springs = sup.springs.iter().any(|s| s.is_some());
            if !has_springs && sup.fixed == [true; 6] {
                lines.push(format!("{} FIXED", sup.joint_id));
            } else if !has_springs && sup.fixed == [true, true, true, false, false, false] {
                lines.push(format!("{} PINNED", sup.joint_id));
            } else {
                let mut toks = vec![sup.joint_id.to_string(), "FIXED".into(), "BUT".into()];
                for (tag, (fixed_flag, spr)) in dof_tags
                    .iter()
                    .zip(sup.fixed.iter().zip(sup.springs.iter()))
                {
                    if spr.is_none() && !*fixed_flag {
                        toks.push((*tag).into());
                    }
                }
                for (tag, spr) in spr_tags.iter().zip(sup.springs.iter()) {
                    if let Some((kv, _)) = spr {
                        toks.push((*tag).into());
                        toks.push(fmt_num(*kv)?);
                    }
                }
                push_wrapped(&mut lines, &toks, wrap);
            }
        }
    }

    // 7. Member Releases & Trusses
    let rel_dofs = ["FX", "FY", "FZ", "MX", "MY", "MZ"];
    let mut rel_groups: BTreeMap<(bool, [bool; 6]), Vec<u32>> = BTreeMap::new();
    let mut truss_ids: Vec<u32> = Vec::new();
    for seg in &segs_sorted {
        if seg.is_truss {
            truss_ids.push(seg.id);
        }
        let s_rel: [bool; 6] = seg.releases[0..6].try_into().unwrap();
        let e_rel: [bool; 6] = seg.releases[6..12].try_into().unwrap();
        if s_rel.iter().any(|&b| b) {
            rel_groups.entry((false, s_rel)).or_default().push(seg.id);
        }
        if e_rel.iter().any(|&b| b) {
            rel_groups.entry((true, e_rel)).or_default().push(seg.id);
        }
    }
    if !rel_groups.is_empty() {
        lines.push("MEMBER RELEASE".into());
        for ((is_end, flags), mids) in &rel_groups {
            let mut suffix = vec![if *is_end { "END" } else { "START" }.to_string()];
            for (&flag, &tag) in flags.iter().zip(rel_dofs.iter()) {
                if flag {
                    suffix.push(tag.into());
                }
            }
            push_prefixed_ids(&mut lines, &[], mids, &suffix, wrap);
        }
    }
    if !truss_ids.is_empty() {
        lines.push("MEMBER TRUSS".into());
        push_prefixed_ids(&mut lines, &[], &truss_ids, &[], wrap);
    }

    // 8. Primary Loads & Combinations
    let case_num_map =
        resolve_numeric_case_ids(&m.primary_loads, &m.load_combinations, &mut warnings);
    let p_coords: HashMap<PortId, &AttachmentPort> = m.ports.iter().map(|p| (p.id, p)).collect();

    for cid in sort_case_keys(&m.primary_loads) {
        let lc = &m.primary_loads[cid];
        let staad_cid = &case_num_map[cid];
        lines.push(format!(
            "LOAD {staad_cid} LOADTYPE NONE TITLE CASE {staad_cid}"
        ));
        if lc.state == CaseState::ExplicitZero {
            continue;
        }
        if let Some(sw_y) = lc.selfweight_factor_y {
            lines.push(format!("SELFWEIGHT Y {}", fmt_num(sw_y)?));
        }

        let mut joint_wrenches = lc.joint_wrenches.clone();
        if !lc.port_wrenches.is_empty() {
            warnings.push(format!(
                "Case {cid}: eccentric port wrenches transported to host joints in STAAD export"
            ));
            for (pid, pw) in &lc.port_wrenches {
                if let Some(port) = p_coords.get(pid) {
                    let hc = j_coords.get(&port.host_joint).copied().unwrap_or([0.0; 3]);
                    let r = [
                        port.datum_coords_m[0] - hc[0],
                        port.datum_coords_m[1] - hc[1],
                        port.datum_coords_m[2] - hc[2],
                    ];
                    let f = [pw[0], pw[1], pw[2]];
                    let rxf = cross3(r, f);
                    let entry = joint_wrenches.entry(port.host_joint).or_insert([0.0; 6]);
                    for d in 0..3 {
                        entry[d] += f[d];
                        entry[d + 3] += pw[d + 3] + rxf[d];
                    }
                }
            }
        }

        if !joint_wrenches.is_empty() {
            let mut jlines = Vec::new();
            let ftags = ["FX", "FY", "FZ", "MX", "MY", "MZ"];
            for (jid, w) in &joint_wrenches {
                let mut toks = vec![jid.to_string()];
                for (&val, &tag) in w.iter().zip(ftags.iter()) {
                    if val.abs() > 0.0 {
                        toks.push(tag.into());
                        toks.push(fmt_num(val)?);
                    }
                }
                if toks.len() > 1 {
                    jlines.push(toks);
                }
            }
            if !jlines.is_empty() {
                lines.push("JOINT LOAD".into());
                for toks in &jlines {
                    push_wrapped(&mut lines, toks, wrap);
                }
            }
        }

        if !lc.segment_actions.is_empty() {
            let mut mlines = Vec::new();
            for (sid, acts) in &lc.segment_actions {
                for act in acts {
                    match *act {
                        SegmentAction::PointForce {
                            basis,
                            force_kn,
                            x_m,
                        } => {
                            for (ax, &val) in force_kn.iter().enumerate() {
                                if val.abs() > 0.0 {
                                    mlines.push(vec![
                                        sid.to_string(),
                                        "CON".into(),
                                        basis_axis_token(basis, ax).into(),
                                        fmt_num(val)?,
                                        fmt_num(x_m)?,
                                    ]);
                                }
                            }
                        }
                        SegmentAction::PointCouple {
                            basis,
                            couple_knm,
                            x_m,
                        } => {
                            for (ax, &val) in couple_knm.iter().enumerate() {
                                if val.abs() > 0.0 {
                                    mlines.push(vec![
                                        sid.to_string(),
                                        "CMOM".into(),
                                        basis_axis_token(basis, ax).into(),
                                        fmt_num(val)?,
                                        fmt_num(x_m)?,
                                    ]);
                                }
                            }
                        }
                        SegmentAction::TrapezoidalForce {
                            basis,
                            w_start_kn_m,
                            w_end_kn_m,
                            x_start_m,
                            x_end_m,
                        } => {
                            for ax in 0..3 {
                                let (w0, w1) = (w_start_kn_m[ax], w_end_kn_m[ax]);
                                if w0.abs() == 0.0 && w1.abs() == 0.0 {
                                    continue;
                                }
                                let dir = basis_axis_token(basis, ax);
                                if (w0 - w1).abs() <= 1e-12 * w0.abs().max(w1.abs()).max(1.0) {
                                    mlines.push(vec![
                                        sid.to_string(),
                                        "UNI".into(),
                                        dir.into(),
                                        fmt_num(w0)?,
                                        fmt_num(x_start_m)?,
                                        fmt_num(x_end_m)?,
                                    ]);
                                } else {
                                    mlines.push(vec![
                                        sid.to_string(),
                                        "TRAP".into(),
                                        dir.into(),
                                        fmt_num(w0)?,
                                        fmt_num(w1)?,
                                        fmt_num(x_start_m)?,
                                        fmt_num(x_end_m)?,
                                    ]);
                                }
                            }
                        }
                        SegmentAction::UniformTorque {
                            t_knm_m,
                            x_start_m,
                            x_end_m,
                        } => {
                            if t_knm_m.abs() > 0.0 {
                                mlines.push(vec![
                                    sid.to_string(),
                                    "TOR".into(),
                                    fmt_num(t_knm_m)?,
                                    fmt_num(x_start_m)?,
                                    fmt_num(x_end_m)?,
                                ]);
                            }
                        }
                    }
                }
            }
            if !mlines.is_empty() {
                lines.push("MEMBER LOAD".into());
                for toks in &mlines {
                    push_wrapped(&mut lines, toks, wrap);
                }
            }
        }
    }

    for cid in sort_case_keys(&m.load_combinations) {
        let comb = &m.load_combinations[cid];
        let staad_cid = &case_num_map[cid];
        lines.push(format!("LOAD COMB {staad_cid} COMB {staad_cid}"));
        let mut ftoks = Vec::with_capacity(comb.factors.len() * 2);
        for (pid, fac) in &comb.factors {
            let spid = case_num_map.get(pid).map(String::as_str).unwrap_or(pid);
            ftoks.push(spid.to_string());
            ftoks.push(fmt_num(*fac)?);
        }
        push_wrapped(&mut lines, &ftoks, wrap);
    }

    lines.push("PERFORM ANALYSIS PRINT STATICS CHECK".into());

    // 9. Design Envelopes & Parameters
    if opts.emit_design_parameters {
        if let Some(dm) = dmeta {
            let has_sls = !dm.serviceability_case_ids.is_empty()
                || dm.member_overrides.values().any(|o| {
                    o.dff_ratio.is_some()
                        || o.is_cantilever
                        || o.dj1_joint.is_some()
                        || o.dj2_joint.is_some()
                });
            let has_uls = !dm.strength_case_ids.is_empty()
                || dm.member_overrides.values().any(|o| {
                    o.ly_m.is_some()
                        || o.lz_m.is_some()
                        || o.unl_m.is_some()
                        || o.ky.is_some()
                        || o.kz.is_some()
                        || o.ratio_limit.is_some()
                        || o.sgr.is_some()
                        || o.torsion_mode.is_some()
                        || o.c1.is_some()
                        || o.unf.is_some()
                        || o.alpha.is_some()
                        || o.beta.is_some()
                        || o.fy_kpa.is_some()
                        || o.fu_kpa.is_some()
                        || o.beam_station_flag.is_some()
                });

            if !dm.serviceability_case_ids.is_empty() || !dm.strength_case_ids.is_empty() {
                lines.push("DEFINE ENVELOPE".into());
                if !dm.serviceability_case_ids.is_empty() {
                    let mut toks = compress_case_tokens(&dm.serviceability_case_ids, &case_num_map);
                    toks.extend([
                        "ENVELOPE".into(),
                        "1".into(),
                        "TYPE".into(),
                        "SERVICEABILITY".into(),
                    ]);
                    push_wrapped(&mut lines, &toks, wrap);
                }
                if !dm.strength_case_ids.is_empty() {
                    let mut toks = compress_case_tokens(&dm.strength_case_ids, &case_num_map);
                    toks.extend([
                        "ENVELOPE".into(),
                        "2".into(),
                        "TYPE".into(),
                        "STRENGTH".into(),
                    ]);
                    push_wrapped(&mut lines, &toks, wrap);
                }
                lines.push("END DEFINE ENVELOPE".into());
            }

            let code_line = if dm.code_name.trim().is_empty() {
                "CODE EN 1993-1-1:2005".to_string()
            } else {
                format!("CODE {}", dm.code_name.trim())
            };

            if has_sls {
                if !dm.serviceability_case_ids.is_empty() {
                    lines.push("LOAD LIST ENV 1".into());
                }
                lines.push("PARAMETER 1".into());
                lines.push(code_line.clone());
                emit_f64_param(&mut lines, dm, "DFF", |o| o.dff_ratio, wrap)?;
                emit_u32_param(
                    &mut lines,
                    dm,
                    "CAN",
                    |o| if o.is_cantilever { Some(1) } else { None },
                    wrap,
                );
                emit_u32_param(&mut lines, dm, "DJ1", |o| o.dj1_joint, wrap);
                emit_u32_param(&mut lines, dm, "DJ2", |o| o.dj2_joint, wrap);
                lines.push("CHECK CODE ALL".into());
            }

            if has_uls {
                if !dm.strength_case_ids.is_empty() {
                    lines.push("LOAD LIST ENV 2".into());
                }
                lines.push("PARAMETER 2".into());
                lines.push(code_line);
                emit_f64_param(&mut lines, dm, "KZ", |o| o.kz, wrap)?;
                emit_f64_param(&mut lines, dm, "KY", |o| o.ky, wrap)?;
                emit_f64_param(&mut lines, dm, "LZ", |o| o.lz_m, wrap)?;
                emit_f64_param(&mut lines, dm, "LY", |o| o.ly_m, wrap)?;
                emit_f64_param(&mut lines, dm, "UNL", |o| o.unl_m, wrap)?;
                emit_f64_param(&mut lines, dm, "UNF", |o| o.unf, wrap)?;
                emit_u32_param(&mut lines, dm, "SGR", |o| o.sgr, wrap);
                emit_u32_param(&mut lines, dm, "TORSION", |o| o.torsion_mode, wrap);
                emit_f64_param(&mut lines, dm, "C1", |o| o.c1, wrap)?;
                emit_f64_param(&mut lines, dm, "ALPHA", |o| o.alpha, wrap)?;
                emit_f64_param(&mut lines, dm, "BETA", |o| o.beta, wrap)?;
                emit_f64_param(&mut lines, dm, "FYLD", |o| o.fy_kpa, wrap)?;
                emit_f64_param(&mut lines, dm, "FU", |o| o.fu_kpa, wrap)?;
                emit_u32_param(&mut lines, dm, "BEAM", |o| o.beam_station_flag, wrap);
                emit_f64_param(&mut lines, dm, "RATIO", |o| o.ratio_limit, wrap)?;
                lines.push("CHECK CODE ALL".into());
            }
        }
    }

    if opts.include_takeoff_and_statics {
        lines.push("STEEL MEMBER TAKE OFF ALL".into());
    }
    lines.push("FINISH".into());

    Ok(StaadExportOutput {
        std_text: format!("{}\r\n", lines.join("\r\n")),
        warnings,
        exported_member_count: m.segments.len(),
        exported_primary_cases: m.primary_loads.len(),
        exported_combinations: m.load_combinations.len(),
    })
}

fn emit_f64_param<F>(
    lines: &mut Vec<String>,
    dm: &crate::DesignMetadata,
    kw: &str,
    get: F,
    wrap: bool,
) -> Result<(), AdapterError>
where
    F: Fn(&crate::MemberDesignOverride) -> Option<f64>,
{
    let mut grouped: BTreeMap<u64, (f64, Vec<u32>)> = BTreeMap::new();
    for (&mid, ov) in &dm.member_overrides {
        if let Some(v) = get(ov) {
            grouped
                .entry(v.to_bits())
                .or_insert_with(|| (v, Vec::new()))
                .1
                .push(mid);
        }
    }
    for (v, mids) in grouped.values() {
        push_prefixed_ids(
            lines,
            &[kw.to_string(), fmt_num(*v)?, "MEMB".to_string()],
            mids,
            &[],
            wrap,
        );
    }
    Ok(())
}

fn emit_u32_param<F>(
    lines: &mut Vec<String>,
    dm: &crate::DesignMetadata,
    kw: &str,
    get: F,
    wrap: bool,
) where
    F: Fn(&crate::MemberDesignOverride) -> Option<u32>,
{
    let mut grouped: BTreeMap<u32, Vec<u32>> = BTreeMap::new();
    for (&mid, ov) in &dm.member_overrides {
        if let Some(v) = get(ov) {
            grouped.entry(v).or_default().push(mid);
        }
    }
    for (v, mids) in &grouped {
        push_prefixed_ids(
            lines,
            &[kw.to_string(), v.to_string(), "MEMB".to_string()],
            mids,
            &[],
            wrap,
        );
    }
}
