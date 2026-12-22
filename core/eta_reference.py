"""Bounded product-specific steel/pullout reference; NOT complete anchor design.

DIBt ETA-98/0001, 20 July 2023, tables C2 and C4, HST3 carbon steel only.
C20/25 normal concrete, static/quasi-static, shear without lever arm, no filling
set. Use explicitly requested product and verify latest ETA and installation.
"""
import math

HST3_2023={
    "M16":(85,160,76.,1.40,55.3,1.25,27.,38.6),
    "M20":(101,180,124.2,1.40,83.9,1.25,35.,49.9),
    "M24":(125,125,127.,1.41,94.,1.50,40.,60.),
}
REFERENCE="DIBt ETA-98/0001 (20 July 2023), Tables C2/C4: HST3; https://www.dibt.de/pdf_storage/2023/ETA-98%210001%288.06.01-56%2123%29e.pdf"

def hst3_reference(size,hef,fcu,condition,gamma_concrete,tension,shear):
    if condition not in {"cracked","uncracked"}:raise ValueError("Select explicit cracked or uncracked concrete")
    if size not in HST3_2023 or fcu!=25:raise ValueError("HST3 reference is limited to M16/M20/M24 and C20/25")
    lo,hi,N,gN,V,gV,Npc,Npu=HST3_2023[size]
    if not lo<=hef<=hi:raise ValueError("Embedment outside HST3 hef,2 table range")
    if not math.isfinite(gamma_concrete) or gamma_concrete<1:raise ValueError("Supply applicable concrete partial factor >=1")
    if min(tension,shear)<0 or not all(math.isfinite(v) for v in (tension,shear)):raise ValueError("Invalid anchor actions")
    n_rd=N/gN;v_rd=V/gV;p_rd=(Npc if condition=="cracked" else Npu)/gamma_concrete
    n=tension/n_rd;v=shear/v_rd;p=tension/p_rd
    return {"reference":REFERENCE,"concrete":condition,"hef_mm":hef,"steel_N_Rd_kn":n_rd,
            "steel_V_Rd_kn":v_rd,"pullout_N_Rd_kn":p_rd,"steel_N_UR":n,"steel_V_UR":v,
            "pullout_UR":p,"steel_linear_interaction_screen":n+v,
            "governing_screen":max(n,v,p,n+v),
            "limitations":"Individual steel and pullout only; no group cone/edge/splitting/interaction or current ETA installation qualification."}
