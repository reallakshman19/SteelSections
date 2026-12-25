"""Independent synthetic fixture from public Bentley benchmark.
No user project/model/catalogue data. Non-governing sectional values are
illustrative, not qualified W-shape geometry; no design checks are claimed.
https://docs.bentley.com/LiveContent/web/STAAD.Pro%20Help-v19/en/GUID-4E631D44-D7D9-497E-85C5-ABFA4E11CF76.html
"""
from pathlib import Path
import json, math

def public_b5_model():
    # Start from the repository's existing synthetic cantilever fixture.
    m=json.loads((Path(__file__).parent/"fixtures/shear-frame-cantilever.json").read_text())["model"]
    L=25*.3048
    i=61.9*.0254**4
    # Approximate axial area from nominal 18 lb/ft and public 0.283 lb/in^3
    # density; minor axis and torsion are synthetic and not loaded.
    a=18/(12*.283)*.0254**2
    d,b,t,T=.2,.13,.006,.009
    iy=3e-6
    sec={"name":"SYNTHETIC-BENTLEY-EB","section_type":"UB","mass_kg_m":18*0.45359237/.3048,
         "D":d,"B":b,"t":t,"T":T,"A":a,"Ixx":i,"Iyy":iy,"Zxx":i/(d/2),"Zyy":iy/(b/2),
         "Sxx":1.12*i/(d/2),"Syy":1.12*iy/(b/2),"rxx":math.sqrt(i/a),"ryy":math.sqrt(iy/a),
         "J":1.0e-7,"u":.85,"x":15,"source_line":"Synthetic benchmark only; Bentley public major inertia and nominal mass, approximate axial area, illustrative other dimensions"}
    m.update(project_id="PUBLIC-B5-SYNTHETIC",custom_sections=[sec],grade="S275")
    m["analysis"]["elastic_modulus_mpa"]=29000*6.894757293168361
    m["metadata"]["analysis_method"]="p_delta"
    m["joint_ports"][0].update(id="P1",xyz_m=[0,0,0])
    m["joint_ports"][1].update(id="P2",xyz_m=[0,L,0])
    m["members"][0].update(id="M1",ni_port="P1",nj_port="P2",xj_m=0.,yj_m=L,section=sec["name"],role="column",is_cantilever=True)
    m["supports"][0].update(id="SUP1",port_id="P1")
    m["supports"].append({**m["supports"][0],"id":"SUP-Z","port_id":"P2","xyz_m":[0,L,0],"restraint_6dof":[False,False,True,False,False,False]})
    m["interface_loads"][0].update(target_type="member",target_id="M1",station_ratio=1.,xyz_m=[0,L,0],
        actions_by_case={"D":{"FX":.09*4.4482216152605,"FY":-30*4.4482216152605}})
    m["load_combinations"]={"ULS":{"B5-01":{"D":1.}},"SLS":{"B5-01-S":{"D":1.}}}
    return m
