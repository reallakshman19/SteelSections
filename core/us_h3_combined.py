"""AISC 360-22 H3.2 point-wise source-declared HSS interaction.

The action interface is solver-neutral. Available member strengths are
explicit, method-matched project declarations; H3.1 round-HSS torsional
resistance is computed separately from source wall geometry. The low-torque
branch retains H1 and the independent shear/torsion limit indicators; no
whole-member or Chapter C qualification is implied.
"""
import math
from core.us_interaction import h1_interaction

CAPACITY_KEYS=("axial_compression_kn","axial_tension_kn","major_available_knm","minor_available_knm","major_shear_available_kn","minor_shear_available_kn","torsion_available_knm")
ACTION_KEYS=("N_compression_kn","M_major_knm","M_minor_knm","Vy_kn","Vz_kn","T_knm")
def point_h3(action,capacity,*,confirmed):
    if confirmed is not True or any(type(capacity.get(k)) not in (int,float) or not math.isfinite(capacity[k]) or capacity[k]<=0 for k in CAPACITY_KEYS):
        raise ValueError("All explicit method-matched positive available strengths required")
    if any(type(action.get(k)) not in (int,float) or not math.isfinite(action[k]) for k in ACTION_KEYS):
        raise ValueError("Exact concurrent signed six-component action required")
    n=action["N_compression_kn"];kind="compression" if n>=0 else "tension";pc=capacity["axial_"+kind+"_kn"]
    p=abs(n)/pc;mx=abs(action["M_major_knm"])/capacity["major_available_knm"];my=abs(action["M_minor_knm"])/capacity["minor_available_knm"]
    vy=abs(action["Vy_kn"])/capacity["major_shear_available_kn"];vz=abs(action["Vz_kn"])/capacity["minor_shear_available_kn"]
    t=abs(action["T_knm"])/capacity["torsion_available_knm"];v=max(vy,vz)
    if t<=.2:
        h=h1_interaction(axial_kn=abs(n),m_major_knm=action["M_major_knm"],m_minor_knm=action["M_minor_knm"],axial_available_kn=pc,major_available_knm=capacity["major_available_knm"],minor_available_knm=capacity["minor_available_knm"],axial_kind=kind,method="LRFD",confirmed=True)
        u=max(h["ur"],v,t);clause="H3.2 low torsion / "+h["clause"]+" / individual shear";interaction=h["ur"]
    else:
        interaction=p+mx+my+(v+t)**2;u=interaction;clause="H3-6"
    return {"code":"AISC 360-22","method":"LRFD","clause":clause,"branch":"H1_LOW_TORSION" if t<=.2 else "H3-6","axial_kind":kind,"axial_ratio":p,"major_ratio":mx,"minor_ratio":my,"major_shear_ratio":vy,"minor_shear_ratio":vz,"shear_ratio":v,"torsion_ratio":t,"interaction_ur":interaction,"ur":u,"status":"FAIL" if u>1 else "REVIEW",
        "signed_action":{k:action[k] for k in ACTION_KEYS},"capacity":{k:capacity[k] for k in CAPACITY_KEYS},"engineering_qualified":False,
        "scope":"H3.2 point-wise interaction of actual concurrent signed actions with explicit declared LRFD capacities; torsion from H3.1 source geometry. No verification of project Chapter C, HSS product, installed restraints, individual non-torsion capacity or connections."}
