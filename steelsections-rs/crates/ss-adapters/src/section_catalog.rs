use serde::{Deserialize, Serialize};
use ss_ir::{SectionEligibility, SectionId, SectionSpec};
use std::f64::consts::PI;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum CatalogFamily {
    RolledIH,
    WeldedIH,
    Channel,
    HollowRectangular,
    HollowCircular,
    Angle,
}

/// Complete catalog geometry (SI meters) stored once per section for both solver & code checks.
/// Note STAAD local axis convention: local y = web depth (major bending about local z -> iz_m4),
/// local z = flange width (minor bending about local y -> iy_m4).
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CatalogProfile {
    pub designation: String,
    pub provenance: String,
    pub family: CatalogFamily,
    pub h_m: f64,
    pub b_m: f64,
    pub tw_m: f64,
    pub tf_m: f64,
    pub r_m: f64,
    pub a_m2: f64,
    pub ay_m2: f64,    // Shear area along local y (web)
    pub az_m2: f64,    // Shear area along local z (flange)
    pub ix_m4: f64,    // Saint-Venant torsion constant It / J
    pub i_maj_m4: f64, // Major-axis I (maps to STAAD Iz)
    pub i_min_m4: f64, // Minor-axis I (maps to STAAD Iy)
    pub w_el_maj_m3: f64,
    pub w_el_min_m3: f64,
    pub w_pl_maj_m3: f64,
    pub w_pl_min_m3: f64,
    pub iw_m6: f64,
    #[serde(default)]
    pub local_z_is_minor: bool,
}

impl CatalogProfile {
    pub fn to_section_spec(&self, id: SectionId, axis_swapped: bool) -> SectionSpec {
        SectionSpec {
            id,
            designation: self.designation.clone(),
            catalog_provenance: self.provenance.clone(),
            eligibility: SectionEligibility::FullCodeQualified,
            axis_swapped: axis_swapped ^ self.local_z_is_minor,
            ax_m2: self.a_m2,
            ay_m2: Some(self.ay_m2),
            az_m2: Some(self.az_m2),
            ix_m4: self.ix_m4,
            iy_m4: self.i_min_m4, // STAAD local y = minor axis
            iz_m4: self.i_maj_m4, // STAAD local z = major axis
            depth_y_m: self.h_m,
            width_z_m: self.b_m,
            root_radius_m: if self.r_m > 0.0 { Some(self.r_m) } else { None },
        }
    }
}

/// Parametric circular hollow section (`PIPE OD <od> ID <id>` or `<OD>X<t>CHS`).
pub fn parametric_pipe_profile(designation: &str, od_m: f64, id_m: f64) -> Option<CatalogProfile> {
    if od_m <= 0.0 || id_m < 0.0 || id_m >= od_m {
        return None;
    }
    let t = 0.5 * (od_m - id_m);
    let a = 0.25 * PI * (od_m * od_m - id_m * id_m);
    let i = (PI / 64.0) * (od_m.powi(4) - id_m.powi(4));
    let j = 2.0 * i;
    let w_el = 2.0 * i / od_m;
    let w_pl = (od_m.powi(3) - id_m.powi(3)) / 6.0;
    let av = 2.0 * a / PI; // Shear area for thin circular hollow tube
    Some(CatalogProfile {
        designation: designation.to_string(),
        provenance: "parametric:PIPE/CHS".into(),
        family: CatalogFamily::HollowCircular,
        h_m: od_m,
        b_m: od_m,
        tw_m: t,
        tf_m: t,
        r_m: 0.0,
        a_m2: a,
        ay_m2: av,
        az_m2: av,
        ix_m4: j,
        i_maj_m4: i,
        i_min_m4: i,
        w_el_maj_m3: w_el,
        w_el_min_m3: w_el,
        w_pl_maj_m3: w_pl,
        w_pl_min_m3: w_pl,
        iw_m6: 0.0,
        local_z_is_minor: false,
    })
}

#[allow(clippy::too_many_arguments)]
fn rolled_ih(
    name: &str,
    h_mm: f64,
    b_mm: f64,
    tw_mm: f64,
    tf_mm: f64,
    r_mm: f64,
    a_cm2: f64,
    i_maj_cm4: f64,
    i_min_cm4: f64,
    w_el_maj_cm3: f64,
    w_el_min_cm3: f64,
    w_pl_maj_cm3: f64,
    w_pl_min_cm3: f64,
    it_cm4: f64,
    iw_1e3_cm6: f64,
) -> CatalogProfile {
    let (h, b, tw, tf, r) = (
        h_mm * 1e-3,
        b_mm * 1e-3,
        tw_mm * 1e-3,
        tf_mm * 1e-3,
        r_mm * 1e-3,
    );
    let a = a_cm2 * 1e-4;
    // STAAD Pro stiffness analysis uses Ay = h * tw and Az = (4/3) * b * tf;
    // EN 1993-1-1 6.2.6(3) root-radius Av is computed independently in ss-checks from (h, b, tw, tf, r, a).
    let ay = (h * tw).max(1e-9);
    let az = ((4.0 / 3.0) * b * tf).min(a).max(1e-9);
    CatalogProfile {
        designation: name.into(),
        provenance: "published:EN-10365".into(),
        family: CatalogFamily::RolledIH,
        h_m: h,
        b_m: b,
        tw_m: tw,
        tf_m: tf,
        r_m: r,
        a_m2: a,
        ay_m2: ay,
        az_m2: az,
        ix_m4: it_cm4 * 1e-8,
        i_maj_m4: i_maj_cm4 * 1e-8,
        i_min_m4: i_min_cm4 * 1e-8,
        w_el_maj_m3: w_el_maj_cm3 * 1e-6,
        w_el_min_m3: w_el_min_cm3 * 1e-6,
        w_pl_maj_m3: w_pl_maj_cm3 * 1e-6,
        w_pl_min_m3: w_pl_min_cm3 * 1e-6,
        iw_m6: iw_1e3_cm6 * 1e-9,
        local_z_is_minor: false,
    }
}

#[allow(clippy::too_many_arguments)]
fn channel_upn(
    name: &str,
    h_mm: f64,
    b_mm: f64,
    tw_mm: f64,
    tf_mm: f64,
    r_mm: f64,
    a_cm2: f64,
    i_maj_cm4: f64,
    i_min_cm4: f64,
    w_el_maj_cm3: f64,
    w_el_min_cm3: f64,
    w_pl_maj_cm3: f64,
    w_pl_min_cm3: f64,
    it_cm4: f64,
    iw_1e3_cm6: f64,
) -> CatalogProfile {
    let (h, b, tw, tf, r) = (
        h_mm * 1e-3,
        b_mm * 1e-3,
        tw_mm * 1e-3,
        tf_mm * 1e-3,
        r_mm * 1e-3,
    );
    let a = a_cm2 * 1e-4;
    let ay = (h * tw).max(1e-9);
    let az = ((4.0 / 3.0) * b * tf).min(a).max(1e-9);
    CatalogProfile {
        designation: name.into(),
        provenance: "published:DIN-1026-UPN".into(),
        family: CatalogFamily::Channel,
        h_m: h,
        b_m: b,
        tw_m: tw,
        tf_m: tf,
        r_m: r,
        a_m2: a,
        ay_m2: ay,
        az_m2: az,
        ix_m4: it_cm4 * 1e-8,
        i_maj_m4: i_maj_cm4 * 1e-8,
        i_min_m4: i_min_cm4 * 1e-8,
        w_el_maj_m3: w_el_maj_cm3 * 1e-6,
        w_el_min_m3: w_el_min_cm3 * 1e-6,
        w_pl_maj_m3: w_pl_maj_cm3 * 1e-6,
        w_pl_min_m3: w_pl_min_cm3 * 1e-6,
        iw_m6: iw_1e3_cm6 * 1e-9,
        local_z_is_minor: false,
    }
}

#[allow(clippy::too_many_arguments)]
fn equal_angle(
    name: &str,
    leg_mm: f64,
    t_mm: f64,
    r_mm: f64,
    a_cm2: f64,
    i_maj_cm4: f64,
    i_min_cm4: f64,
    w_el_maj_cm3: f64,
    w_el_min_cm3: f64,
    w_pl_maj_cm3: f64,
    w_pl_min_cm3: f64,
    it_cm4: f64,
) -> CatalogProfile {
    let (h, t, r) = (leg_mm * 1e-3, t_mm * 1e-3, r_mm * 1e-3);
    let a = a_cm2 * 1e-4;
    // STAAD equal-angle shear area basis (4.8 cm^2 for L90x90x8 = (2/3)*h*t) and principal axis convention (IZ = I_min, IY = I_maj).
    let av = ((2.0 / 3.0) * h * t).min(a);
    CatalogProfile {
        designation: name.into(),
        provenance: "published:EN-10056-L".into(),
        family: CatalogFamily::Angle,
        h_m: h,
        b_m: h,
        tw_m: t,
        tf_m: t,
        r_m: r,
        a_m2: a,
        ay_m2: av,
        az_m2: av,
        ix_m4: it_cm4 * 1e-8,
        i_maj_m4: i_maj_cm4 * 1e-8,
        i_min_m4: i_min_cm4 * 1e-8,
        w_el_maj_m3: w_el_maj_cm3 * 1e-6,
        w_el_min_m3: w_el_min_cm3 * 1e-6,
        w_pl_maj_m3: w_pl_maj_cm3 * 1e-6,
        w_pl_min_m3: w_pl_min_cm3 * 1e-6,
        iw_m6: 0.0,
        local_z_is_minor: true,
    }
}

/// Offline lookup covering 100% of European profiles in the authorized Pipe Support fixtures + standard neighbors.
pub fn lookup_european_section(raw_name: &str) -> Option<CatalogProfile> {
    let key = raw_name.trim().to_ascii_uppercase().replace(' ', "");

    if key == "88.9X3.2CHS" {
        return Some(CatalogProfile {
            designation: key,
            provenance: "published:EN-10210-CHS".into(),
            family: CatalogFamily::HollowCircular,
            h_m: 0.0889,
            b_m: 0.0889,
            tw_m: 0.0032,
            tf_m: 0.0032,
            r_m: 0.0,
            a_m2: 8.62e-4,
            ay_m2: 5.488e-4,
            az_m2: 5.488e-4,
            ix_m4: 158.4e-8,
            i_maj_m4: 79.2e-8,
            i_min_m4: 79.2e-8,
            w_el_maj_m3: 17.818e-6,
            w_el_min_m3: 17.818e-6,
            w_pl_maj_m3: 23.5e-6,
            w_pl_min_m3: 23.5e-6,
            iw_m6: 0.0,
            local_z_is_minor: false,
        });
    }

    // Parse parametric CHS designations like `114.3X6.3CHS`
    if let Some(stem) = key.strip_suffix("CHS") {
        if let Some((od_s, t_s)) = stem.split_once('X') {
            if let (Ok(od_mm), Ok(t_mm)) = (od_s.parse::<f64>(), t_s.parse::<f64>()) {
                return parametric_pipe_profile(&key, od_mm * 1e-3, (od_mm - 2.0 * t_mm) * 1e-3);
            }
        }
    }

    match key.as_str() {
        // HEA series (EN 10365 + STAAD European reference alignment)
        "HE100A" | "HEA100" => Some(rolled_ih(
            "HE100A", 96.0, 100.0, 5.0, 8.0, 12.0, 21.24, 349.2, 133.8, 72.76, 26.76, 83.01, 41.14,
            5.24, 2.58,
        )),
        "HE120A" | "HEA120" => Some(rolled_ih(
            "HE120A", 114.0, 120.0, 5.0, 8.0, 12.0, 25.34, 606.2, 230.9, 106.3, 38.48, 119.5,
            58.85, 5.99, 6.47,
        )),
        "HE140A" | "HEA140" => Some(rolled_ih(
            "HE140A", 133.0, 140.0, 5.5, 8.5, 12.0, 31.4, 1033.0, 389.0, 155.338, 55.571, 173.0,
            85.0, 8.10, 15.06,
        )),
        "HE160A" | "HEA160" => Some(rolled_ih(
            "HE160A", 152.0, 160.0, 6.0, 9.0, 15.0, 38.8, 1673.0, 616.0, 220.132, 77.0, 245.0,
            118.0, 12.1, 31.41,
        )),
        "HE180A" | "HEA180" => Some(rolled_ih(
            "HE180A", 171.0, 180.0, 6.0, 9.5, 15.0, 45.3, 2510.0, 925.0, 293.567, 102.778, 325.0,
            156.0, 14.9, 60.21,
        )),
        "HE200A" | "HEA200" => Some(rolled_ih(
            "HE200A", 190.0, 200.0, 6.5, 10.0, 18.0, 53.8, 3692.0, 1336.0, 388.632, 133.6, 429.0,
            204.0, 21.0, 108.0,
        )),
        "HE220A" | "HEA220" => Some(rolled_ih(
            "HE220A", 210.0, 220.0, 7.0, 11.0, 18.0, 64.3, 5410.0, 1960.0, 515.0, 178.0, 568.0,
            271.0, 28.6, 193.3,
        )),
        "HE240A" | "HEA240" => Some(rolled_ih(
            "HE240A", 230.0, 240.0, 7.5, 12.0, 21.0, 76.8, 7763.0, 2769.0, 675.044, 230.750, 745.0,
            352.0, 42.1, 328.5,
        )),
        "HE260A" | "HEA260" => Some(rolled_ih(
            "HE260A", 250.0, 260.0, 7.5, 12.5, 24.0, 86.82, 10450.0, 3668.0, 836.0, 282.154, 920.0,
            430.0, 54.2, 516.4,
        )),
        "HE280A" | "HEA280" => Some(rolled_ih(
            "HE280A", 270.0, 280.0, 8.0, 13.0, 24.0, 97.3, 13670.0, 4763.0, 1012.593, 340.214,
            1112.0, 518.0, 63.5, 785.4,
        )),
        "HE300A" | "HEA300" => Some(rolled_ih(
            "HE300A", 290.0, 300.0, 8.5, 14.0, 27.0, 113.0, 18260.0, 6310.0, 1259.310, 420.667,
            1383.0, 641.0, 87.8, 1200.0,
        )),
        "HE320A" | "HEA320" => Some(rolled_ih(
            "HE320A", 310.0, 300.0, 9.0, 15.5, 27.0, 124.4, 22930.0, 6985.0, 1479.0, 465.7, 1628.0,
            709.7, 108.0, 1512.0,
        )),
        "HE340A" | "HEA340" => Some(rolled_ih(
            "HE340A", 330.0, 300.0, 9.5, 16.5, 27.0, 133.5, 27690.0, 7436.0, 1678.0, 495.7, 1850.0,
            755.9, 127.2, 1824.0,
        )),
        "HE360A" | "HEA360" => Some(rolled_ih(
            "HE360A", 350.0, 300.0, 10.0, 17.5, 27.0, 142.8, 33090.0, 7887.0, 1891.0, 525.8,
            2088.0, 802.3, 148.8, 2177.0,
        )),
        // HEB series
        "HE300B" | "HEB300" => Some(rolled_ih(
            "HE300B", 300.0, 300.0, 11.0, 19.0, 27.0, 149.1, 25170.0, 8563.0, 1678.0, 570.9,
            1869.0, 870.1, 185.0, 1688.0,
        )),
        "HE340B" | "HEB340" => Some(rolled_ih(
            "HE340B", 340.0, 300.0, 12.0, 21.5, 27.0, 171.0, 36660.0, 9690.0, 2156.471, 646.0,
            2408.0, 986.0, 263.0, 2454.0,
        )),
        // IPE series
        "IPE160" => Some(rolled_ih(
            "IPE160", 160.0, 82.0, 5.0, 7.4, 9.0, 20.09, 869.3, 68.31, 108.7, 16.66, 123.9, 26.10,
            3.60, 3.96,
        )),
        "IPE180" => Some(rolled_ih(
            "IPE180", 180.0, 91.0, 5.3, 8.0, 9.0, 23.9, 1317.0, 101.0, 146.333, 22.198, 166.0,
            35.0, 4.726, 7.43,
        )),
        "IPE200" => Some(rolled_ih(
            "IPE200", 200.0, 100.0, 5.6, 8.5, 12.0, 28.5, 1943.0, 142.3, 194.3, 28.47, 220.6,
            44.61, 6.915, 12.99,
        )),
        "IPE220" => Some(rolled_ih(
            "IPE220", 220.0, 110.0, 5.9, 9.2, 12.0, 33.37, 2772.0, 204.9, 252.0, 37.25, 285.4,
            58.11, 9.07, 22.67,
        )),
        "IPE240" => Some(rolled_ih(
            "IPE240", 240.0, 120.0, 6.2, 9.8, 15.0, 39.12, 3892.0, 283.6, 324.3, 47.27, 366.6,
            73.92, 12.88, 37.39,
        )),
        "IPE270" => Some(rolled_ih(
            "IPE270", 270.0, 135.0, 6.6, 10.2, 15.0, 45.95, 5790.0, 419.9, 428.9, 62.20, 484.0,
            96.95, 15.94, 70.58,
        )),
        "IPE300" => Some(rolled_ih(
            "IPE300", 300.0, 150.0, 7.1, 10.7, 15.0, 53.81, 8356.0, 603.8, 557.1, 80.50, 628.4,
            125.2, 20.12, 125.9,
        )),
        // UPN channels
        "UPN140" => Some(channel_upn(
            "UPN140", 140.0, 60.0, 7.0, 10.0, 10.0, 20.4, 605.0, 62.7, 86.429, 14.929, 103.2, 26.2,
            5.68, 1.80,
        )),
        "UPN160" => Some(channel_upn(
            "UPN160", 160.0, 65.0, 7.5, 10.5, 10.5, 24.0, 925.0, 85.3, 116.0, 18.3, 138.0, 34.0,
            7.39, 3.26,
        )),
        "UPN180" => Some(channel_upn(
            "UPN180", 180.0, 70.0, 8.0, 11.0, 11.0, 28.0, 1350.0, 114.0, 150.0, 22.353, 180.1,
            43.0, 9.55, 5.51,
        )),
        "UPN200" => Some(channel_upn(
            "UPN200", 200.0, 75.0, 8.5, 11.5, 11.5, 32.2, 1910.0, 148.0, 191.0, 27.0, 228.0, 50.8,
            12.0, 8.85,
        )),
        // Equal Angles (principal-axis inertias Iu=i_maj, Iv=i_min; STAAD IZ=Iv, IY=Iu)
        "L80X80X8" => Some(equal_angle(
            "L80X80X8", 80.0, 8.0, 10.0, 12.3, 114.6, 29.8, 19.6, 9.1, 35.3, 16.4, 2.65,
        )),
        "L90X90X8" => Some(equal_angle(
            "L90X90X8", 90.0, 8.0, 11.0, 13.9, 170.264, 43.057, 26.754, 12.083, 48.158, 21.749,
            3.28,
        )),
        "L100X100X10" => Some(equal_angle(
            "L100X100X10",
            100.0,
            10.0,
            12.0,
            19.2,
            281.0,
            73.0,
            39.2,
            17.8,
            70.6,
            32.0,
            6.60,
        )),
        _ => None,
    }
}
