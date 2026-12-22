"""Owner-supplied legacy workbook replay. Original BIFF bytes required.
Use: PYTHONPATH=. python tests/empirical_replay.py ORIGINAL_DIR OUTPUT_JSON
Workbook outputs are historical references, not BS5950 certification.
"""
import hashlib,json,sys
from pathlib import Path
from dataclasses import asdict,replace
import numpy as np
import xlrd
from core.frame_solver import SupportInput,PipeLoad,build_and_solve,build_frame_topology
from core.analysis_settings import AnalysisSettings
from core.bs_sections import BS_SECTIONS as S
from core.bs5950_check import evaluate_member_combos_bs5950

CASES=[("Cantilever","Cantilever"),("L-Type","L frame"),("T-Post","tee post"),("Goalpost","goal post"),("Inverted Goalpost","Trapeze")]
KEYS=("Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm")
def run(directory):
    results=[]
    for typ,prefix in CASES:
        path=next(Path(directory).glob(prefix+"*.xls"))
        sheet=xlrd.open_workbook(path).sheet_by_index(0)
        def v(cell):
            i=0
            while cell[i].isalpha():i+=1
            col=0
            for c in cell[:i]:col=col*26+ord(c)-64
            return sheet.cell_value(int(cell[i:])-1,col-1)
        V,H,X,hydro=map(v,("B15","B16","B17","B14"))
        cfg=AnalysisSettings(gravity_m_s2=1000/102,combinations_json=json.dumps({"ULS":{"Operating":{"D":1,"T":1,"W":1},"Hydro":{"H":1}},"SLS":{"Service":{"D":1,"T":1,"W":1}}}))
        if typ=="Cantilever":
            L=v("C21");a=L;h=1.;beam=post="EA 100x100x10"
        elif typ in ("L-Type","T-Post"):
            L=v("B23");a=v("B26" if typ=="L-Type" else "B19");h=v("E24" if typ=="L-Type" else "E25");beam="UC 152x152x23";post="UC 203x203x46"
        else:
            L=v("C23");a=v("B19" if typ=="Goalpost" else "B25");h=v("E24");beam="SHS 100x100x6.3";post="UC 152x152x23"
        width=2*L if typ=="T-Post" else L
        ratio=(a+L)/width if typ=="T-Post" else a/L
        inp=SupportInput(typ,h,width,post,beam,V,H,X,hydro,load_offset_ratio=ratio,
            pipe_loads=(PipeLoad("Workbook",ratio,V,H,X,hydro),),analysis=cfg)
        r=build_and_solve(inp)
        t=build_frame_topology(inp)
        rows=[]
        def compare(label,cell,actual,basis="comparable",expected=None):
            ref=float(v(cell) if expected is None else expected)
            d=float(abs(actual-ref)/abs(ref)*100) if ref else None
            rows.append(dict(quantity=label,cell=cell,legacy=ref,production=float(actual),error_pct=d,
                             basis=basis,within_10pct=(d<=10 if d is not None else bool(abs(actual-ref)<1e-7)) if basis=="comparable" else None))
        # Independent global equilibrium using physical member centroids and actual catalogue weight.
        balances={}
        for combo,force in [("Operating",np.array([X,-V,H])),("Hydro",np.array([0.,-hydro,0.]))]:
            xyz=np.array(t["nodes"][t["applied_loads"][0][0]])
            load=np.r_[force,np.cross(xyz,force)]
            for m in t["members"].values():
                p,q=map(np.array,(t["nodes"][m["ni"]],t["nodes"][m["nj"]]))
                f=np.array([0.,-S[m["section"]].mass_kg_m*np.linalg.norm(q-p)/102,0.])
                load+=np.r_[f,np.cross((p+q)/2,f)]
            observed=np.zeros(6)
            for n in r["support_nodes"]:
                rr=np.array([r["reactions"][n]["ULS_combos"][combo][k] for k in KEYS])
                observed+=rr;observed[3:]+=np.cross(t["nodes"][n],rr[:3])
            np.testing.assert_allclose(observed,-load,atol=1e-7,rtol=1e-7)
            balances[combo]={"hand":(-load).tolist(),"FEA":observed.tolist(),"residual":(observed+load).tolist()}
        def actions(role,combo,key):
            return max(m["combo_forces"][combo][key] for m in r["members"].values() if m["role"]==role)
        beam_m=lambda k,c="Operating":actions("beam",c,k)
        root=r["reactions"][r["support_nodes"][0]]["ULS_combos"]["Operating"]
        bx,by,bn=beam_m("Mx_knm"),beam_m("My_knm"),beam_m("F_tens_kn")+beam_m("F_comp_kn")
        tip=r["node_displacements_all"]["Service"][r["load_nodes"][0]]
        if typ=="Cantilever":
            for label,cell,val in [("root strong moment","H18",bx),("root weak moment","J18",by),("beam axial magnitude","L18",bn),("hydro root moment","J30",beam_m("Mx_knm","Hydro"))]:
                compare(label,cell,val)
            compare("vertical tip deflection mm","L23",abs(tip[1])*1000,"different principal vs legacy leg axes")
            compare("horizontal tip deflection mm","L26",abs(tip[2])*1000,"different principal vs legacy leg axes")
            # Diagnostic only: match the workbook diagonal inertia, exactly as its equations assume.
            legacy=replace(S[beam],Ixx=v("L13")*1e-8,Iyy=v("N13")*1e-8,mass_kg_m=v("E15")/L)
            ld=build_and_solve(inp,S|{beam:legacy})["node_displacements_all"]["Service"][r["load_nodes"][0]]
            compare("legacy diagonal-inertia vertical deflection mm","L23",abs(ld[1])*1000,"diagnostic only")
            compare("legacy diagonal-inertia horizontal deflection mm","L26",abs(ld[2])*1000,"diagnostic only")
        elif typ in ("L-Type","T-Post"):
            for label,cell,val in [("arm major moment","H18",bx),("arm minor moment","K18",by),("arm axial magnitude","N18",bn),("post major moment","I27",abs(root["Mz_knm"])),("post minor moment","L27",abs(root["Mx_knm"])),("post axial","N27",root["Fy_kn"]),("hydro base moment","L54",abs(r["reactions"][r["support_nodes"][0]]["ULS_combos"]["Hydro"]["Mz_knm"]))]:
                compare(label,cell,val,"extra opposite arm dead weight" if typ=="T-Post" and label in ("post major moment","post axial","hydro base moment") else "comparable")
        else:
            for label,cell,val in [("beam major moment","J18",bx),("beam minor moment","L18",by),("beam axial","N18",bn),("post major moment","J28",actions("post" if typ=="Goalpost" else "hanger","Operating","Mx_knm")),("post minor moment","L28",actions("post" if typ=="Goalpost" else "hanger","Operating","My_knm")),("maximum leg axial magnitude","N28",max(abs(x["ULS_combos"]["Operating"]["Fy_kn"]) for x in r["reactions"].values())),("hydro beam moment","N56",beam_m("Mx_knm","Hydro"))]:
                compare(label,cell,val,"simplified legacy force split vs rigid 3D frame")
            for label,cell,case,pipe in [("legacy left simple-beam operating reaction","B29" if typ=="Goalpost" else "C21","Operating",V),("legacy left simple-beam hydro reaction","B30" if typ=="Goalpost" else "C22","Hydro",hydro)]:
                # Not a production fixed-frame reaction; reproduce worksheet statics separately.
                compare(label,cell,pipe*(L-a)/L+v("E15")/102/2,"diagnostic only")
        steel=[{"member":n,**evaluate_member_combos_bs5950(S[m["section"]],m,"S275")} for n,m in r["members"].items()]
        rec={"type":typ,"source":path.name,"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"input":asdict(inp),"source_geometry":{"arm_or_span_m":L,"offset_m":a,"height_m":h},"source_selected_cells":{c:v(c) for c in ("B14","B15","B16","B17","E15")},"global_equilibrium":balances,"worksheet_comparison":rows,"load_node_displacement_mm":[1000*x for x in tip[:3]],"legacy_checks":{c:v(c) for c in (["M18","L30"] if typ=="Cantilever" else ["P18","P27","P30"] if typ in ("L-Type","T-Post") else ["P18","P28","P31"])},"current_steel_screen_UR":max(m["Gov. UR"] for m in steel),"current_member_checks":steel,"actual_reactions":r["reactions"],"member_actions":r["member_local_end_actions"],"notes":"Unfactored workbook loads; S275 only explicit diagnostic steel grade. Historical allowable checks not same design basis."}
        results.append(rec)
    return results
if __name__=="__main__":
    results=run(sys.argv[1]);Path(sys.argv[2]).write_text(json.dumps(results,indent=2,default=lambda x:x.item()))
    for c in results:
        print(c["type"],"UR",c["current_steel_screen_UR"])
        for x in c["worksheet_comparison"]:print(x["quantity"],x["legacy"],x["production"],x["error_pct"],x["basis"],x["within_10pct"])
