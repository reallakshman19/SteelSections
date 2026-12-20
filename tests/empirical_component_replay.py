"""PyNite component models on the exact historical assumptions (not one frame).
Each case recovers workbook moments/deflections using independent beam FEA.
"""
import json,sys
from pathlib import Path
from Pynite import FEModel3D
from core.empirical_reference import from_dict

def beam(x,s,L,points=(),udl=0,ends="cantilever"):
    # historical diagonal leg/section inertias, not the physical EA principal axes
    m=FEModel3D();m.add_material("steel",x.elastic_modulus_mpa*1000,x.elastic_modulus_mpa*1000/2.6,.3,77)
    m.add_section("historical",1e-2,s.iy_cm4*1e-8,s.ix_cm4*1e-8,1e-5)
    m.add_node("A",0,0,0);m.add_node("B",L,0,0);m.add_member("m","A","B","steel","historical")
    m.def_support("A",True,True,True,True,ends!="simple",ends!="simple")
    if ends!="cantilever":m.def_support("B",False,True,True,False,ends=="fixed",ends=="fixed")
    for direction,force,station in points:m.add_member_pt_load("m",direction,force,station,case="D")
    if udl:m.add_member_dist_load("m","Fy",-udl,-udl,case="D")
    m.add_load_combo("unit",{"D":1});m.analyze_linear()
    return m.nodes["A"],m.members["m"]
def comp(c):
    x=from_dict(c["input"]);V,H,T,Hy=x.vertical_kn,x.horizontal_kn,x.transverse_kn,x.hydro_kn
    L,a,h=x.span_m,x.offset_m,x.height_m;b,p=x.beam,x.post;wb=b.mass_kg_m*L/x.kg_per_kn
    rv=lambda n,k:abs(getattr(n,k)["unit"])
    dv=lambda m,d,s:abs(m.deflection(d,s,"unit"))*1000
    out={}
    def point(sec,L,F,s,axis="Fy",ends="cantilever"):
        return beam(x,sec,L,[(axis,-F,s)],ends=ends)
    if x.support_type=="Cantilever":
        root,_=beam(x,b,L,[("Fy",-V,L)],wb/L);out["H18"]=rv(root,"RxnMZ")
        root,_=beam(x,b,L,[("Fy",-Hy,L)],wb/L);out["J30"]=rv(root,"RxnMZ")
        root,m=point(b,L,V+wb/4,L);out["L23"]=dv(m,"dy",L)
        root,m=point(b,L,H,L,"Fz");out["J18"]=rv(root,"RxnMY");out["L26"]=dv(m,"dz",L)
        _,m=point(b,L,(V+wb/4)*(1+x.seismic_vertical_ratio),L);out["L43"]=dv(m,"dy",L)
        _,m=point(b,L,V*x.seismic_horizontal_ratio,L,"Fz");out["L46"]=dv(m,"dz",L)
    elif x.support_type in ("T-Post","L-Type"):
        root,_=beam(x,b,L,[("Fy",-V,a)],wb/L);out["H18"]=rv(root,"RxnMZ")
        root,_=beam(x,b,L,[("Fy",-Hy,a)],wb/L);out["L54"]=rv(root,"RxnMZ")
        root,m=point(b,L,V+wb,a);out["N34"]=dv(m,"dy",a)
        root,m=point(b,L,H,a,"Fz");out["K18"]=rv(root,"RxnMY");out["N37"]=dv(m,"dz",a)
        root,m=beam(x,p,h,[("Fy",-T,h),("Mz",-(V+wb)*a,h)]);out["P43"]=dv(m,"dy",h)
        root,m=point(p,h,H,h,"Fz");out["L27"]=rv(root,"RxnMY");out["P40"]=dv(m,"dz",h)
        root,_=beam(x,p,h,[("Fy",-T,h),("Mz",-out["H18"],h)]);out["I27"]=rv(root,"RxnMZ")
    else:
        root,_=beam(x,b,L,[("Fy",-V,a)],wb/L,"simple");r=rv(root,"RxnFY")
        root,_=beam(x,b,L,[("Fy",-Hy,a)],wb/L,"simple");rh=rv(root,"RxnFY")
        names=("B29","B30") if x.support_type=="Goalpost" else ("C21","C22")
        out[names[0]]=r;out[names[1]]=rh;out["N56"]=rh*a
        _,m=point(b,L,H,L/2,"Fz","simple");out["L18"]=abs(m.moment("My",L/2,"unit"));out["N38"]=dv(m,"dz",L/2)
        _,m=point(b,L,V+wb,L/2,ends="simple");out["N35"]=dv(m,"dy",L/2)
        root,_=point(b,L,V,a,ends="fixed");fixed=rv(root,"RxnMZ")
        root,m=point(p,h,T/2,h);half=rv(root,"RxnMZ");out["N44"]=dv(m,"dy",h)
        out["J18"]=r*a+half;out["J28"]=fixed+half
        root,m=point(p,h,H*(L-a)/L,h,"Fz");out["L28"]=rv(root,"RxnMY");out["N41"]=dv(m,"dz",h)
    rows={r["cell"]:r["original"] for r in c["rows"]}
    result=[]
    for cell,v in out.items():
        target=rows[cell];pct=abs(v-target)/max(abs(target),1e-9)*100
        result.append(dict(cell=cell,workbook=target,FEA=v,error_pct=pct))
        assert pct<.0001,(c["type"],cell,v,target)
    return dict(type=c["type"],components=result,max_error_pct=max(r["error_pct"] for r in result))
if __name__=="__main__":
    cases=json.loads(Path(sys.argv[1]).read_text());r=[comp(c) for c in cases]
    Path(sys.argv[2]).write_text(json.dumps(r,indent=2))
    for v in r:print(v["type"],len(v["components"]),v["max_error_pct"])
