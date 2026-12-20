"""Signed cut forces: PyNite local +x i->j, axial positive compression.

Keep raw local and section axes. For +90° about member +x, section y'=-z,
z'=y; engineering major M is Mz' and minor M is My'. Existing magnitude
envelopes remain compatibility fields, never a concurrent six-vector.
"""
def signed_station_actions(member, combo, rotated):
    length=member.L()
    result=[]
    for frac in (0,.25,.5,.75,1):
        x=frac*length
        n=float(member.axial(x,combo))
        fy=float(member.shear("Fy",x,combo)); fz=float(member.shear("Fz",x,combo))
        my=float(member.moment("My",x,combo)); mz=float(member.moment("Mz",x,combo))
        t=float(member.torque(x,combo))
        result.append({"x_m":x,"fraction":frac,"local":{"N_compression_kn":n,"Fy_kn":fy,"Fz_kn":fz,
                      "Mx_torsion_knm":t,"My_knm":my,"Mz_knm":mz},
                      "section":{"N_compression_kn":n,"Vy_kn":-fz if rotated else fy,
                      "Vz_kn":fy if rotated else fz,"T_knm":t,
                      "M_major_knm":my if rotated else mz,"M_minor_knm":-mz if rotated else my}})
    return result

def global_reaction(node,combo):
    return {key:float(getattr(node,attr)[combo]) for key,attr in (
        ("Fx_kn","RxnFX"),("Fy_kn","RxnFY"),("Fz_kn","RxnFZ"),
        ("Mx_knm","RxnMX"),("My_knm","RxnMY"),("Mz_knm","RxnMZ"))}

def reaction_envelope(cases):
    return {k:max((r[k] for r in cases.values()),key=abs) for k in next(iter(cases.values()))}
