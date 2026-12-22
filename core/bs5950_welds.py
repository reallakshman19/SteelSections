from __future__ import annotations

import math
from core.bs_sections import BSSection

# BS 5950-1:2000 Table 37 design strength of fillet welds pw (MPa = N/mm^2)
WELD_PW_MPA = {
    "E35": 220.0,  # Matching S275 steel
    "E42": 250.0,  # Matching S355 steel
}


def _weld_group_properties_mm(sec: BSSection, throat_mm: float) -> tuple[float, float, float, float]:
    """Approximate all-around perimeter fillet weld properties (Aw, Zwx, Zwy, Jw) in mm units."""
    D = sec.D * 1000.0
    B = sec.B * 1000.0
    st = sec.section_type.upper()

    if st == "CHS":
        L_w = math.pi * D
        Aw = L_w * throat_mm
        # Thin-walled ring properties of unit-throat circular weld
        r = D / 2.0
        I_w = math.pi * (r ** 3) * throat_mm
        Zwx = I_w / r
        Zwy = Zwx
        Jw = 2.0 * I_w
        return Aw, Zwx, Zwy, Jw

    if st in {"SHS", "RHS"}:
        L_w = 2.0 * (D + B)
        Aw = L_w * throat_mm
        Ix = throat_mm * (B * (D ** 2) / 2.0 + (D ** 3) / 6.0)
        Iy = throat_mm * (D * (B ** 2) / 2.0 + (B ** 3) / 6.0)
        Zwx = Ix / (D / 2.0)
        Zwy = Iy / (B / 2.0)
        Jw = Ix + Iy
        return Aw, Zwx, Zwy, Jw

    if st in {"UC", "UB"}:
        # All-around weld on both flanges + both sides of web
        h_web = max(D - 2.0 * (sec.T * 1000.0), 20.0)
        t, T = sec.t*1000.0, sec.T*1000.0
        L_w = 4.0*B - 2*t + 4*T + 2*h_web
        Aw = L_w * throat_mm
        # Direct line integration of outer/inner flange and web edges (sharp corners).
        Ix = throat_mm * (2*B*(D/2)**2 + 2*(B-t)*(h_web/2)**2 + h_web**3/6 + 4*((D/2)**3-(h_web/2)**3)/3)
        Iy = throat_mm * (B**3/6 + (B**3-t**3)/6 + 4*T*(B/2)**2 + 2*h_web*(t/2)**2)
        Zwx = Ix / (D / 2.0)
        Zwy = Iy / (B / 2.0)
        Jw = Ix + Iy
        return Aw, Zwx, Zwy, Jw

    from core.weld_geometry import line_properties,open_profile
    points = open_profile(sec)
    if st == "EA":
        # Major principal axis lies along the leg-to-leg diagonal.
        root2 = math.sqrt(2)
        points = [((x-y)/root2,(x+y)/root2) for x,y in points]
    return line_properties(points,throat_mm)[:4]


def check_fillet_weld_bs5950(
    sec: BSSection,
    axial_kn: float,
    shear_y_kn: float,
    shear_z_kn: float,
    moment_x_knm: float,
    moment_y_knm: float,
    torque_knm: float = 0.0,
    leg_mm: float = 8.0,
    electrode: str = "E35",
    joint_label: str = "All-Around Joint Weld",
) -> dict:
    """BS 5950-1:2000 Section 6.8 (Table 37) vector-stress fillet weld check."""
    pw = WELD_PW_MPA[electrode.upper()]
    if not math.isfinite(leg_mm) or leg_mm<=0: raise ValueError("Invalid weld leg")
    throat_mm = 0.7 * leg_mm  # BS 5950 Cl. 6.8.7.2 effective throat a = 0.7 * s
    Aw, Zwx, Zwy, Jw = _weld_group_properties_mm(sec, throat_mm)

    # Normal-to-plane resultant stress from axial + biaxial bending (MPa = N/mm^2)
    f_direct = (
        (abs(axial_kn) * 1000.0) / Aw
        + (abs(moment_x_knm) * 1e6) / Zwx
        + (abs(moment_y_knm) * 1e6) / Zwy
    )

    # In-plane shear stress from biaxial shear + torsion
    r_max_mm = sec.D * 500.0 if sec.section_type == "CHS" else math.hypot(sec.D * 500.0, sec.B * 500.0)
    if sec.section_type in {"PFC","EA"}:
        from core.weld_geometry import line_properties,open_profile
        r_max_mm=line_properties(open_profile(sec),throat_mm)[4]
    f_shear_direct = (math.hypot(shear_y_kn, shear_z_kn) * 1000.0) / Aw
    f_shear_torsion = (abs(torque_knm) * 1e6 * r_max_mm) / max(Jw, 1.0)
    f_shear = f_shear_direct + f_shear_torsion

    # Vector sum per BS 5950 Cl. 6.8.7.3 (simplified method: resultant <= pw)
    f_res = math.hypot(f_direct, f_shear)
    ur = f_res / pw

    calc_steps = [
        f"BS 5950 Table 37 ({joint_label}): Electrode {electrode} -> pw = {pw:.0f} MPa; leg s={leg_mm:.0f} mm -> throat a={throat_mm:.2f} mm",
        f"Weld group ({sec.name}): Aw = {Aw:.0f} mm², Zwx = {Zwx/1e3:.1f} cm³, Zwy = {Zwy/1e3:.1f} cm³",
        f"Normal stress f_n = {f_direct:.1f} MPa; Shear+Torsion stress f_v = {f_shear:.1f} MPa",
        f"Cl. 6.8.7.3 Vector resultant f_res = sqrt(f_n² + f_v²) = {f_res:.1f} MPa <= {pw:.0f} MPa -> UR = {ur:.3f}",
    ]

    return {
        "Joint": joint_label,
        "Weld Spec": f"{int(leg_mm)} mm CFW ({electrode})",
        "Throat a (mm)": round(throat_mm, 2),
        "f_normal (MPa)": round(f_direct, 1),
        "f_shear (MPa)": round(f_shear, 1),
        "f_res (MPa)": round(f_res, 1),
        "Allow pw (MPa)": pw,
        "Weld UR": ur,
        "Status": "FAIL" if ur > 1 else ("REVIEW" if sec.section_type in {"EA","PFC"} else "PASS"),
        "calc_steps": calc_steps,
    }

def evaluate_joint_welds(members, sections, leg_mm, electrode):
    """Screen every actual member end and named ULS action, not a display envelope.
    A full-perimeter geometry is assumed, not verified against shop connection details.
    """
    results=[]
    for name,meta in members.items():
        for combo,forces in meta["combo_forces"].items():
            for station in (forces["signed_station_actions"][0],forces["signed_station_actions"][-1]):
                v=station["section"]
                res=check_fillet_weld_bs5950(sections[meta["section"]],v["N_compression_kn"],
                    v["Vy_kn"],v["Vz_kn"],v["M_major_knm"],v["M_minor_knm"],v["T_knm"],
                    leg_mm,electrode,joint_label=f"{name} end {station['fraction']:.0f}")
                res.update({"Member":name,"Combo":combo,"End":station["fraction"]})
                results.append(res)
    best=max(results,key=lambda v:v["Weld UR"])
    return {**best,"Status":"FAIL" if best["Weld UR"]>1 else "REVIEW",
            "Review warnings":"Full-perimeter end screen; verify actual welded geometry, accessible lines, connection eccentricity and local failure.",
            "End checks":results}
