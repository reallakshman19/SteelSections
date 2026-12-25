"""Independent EB mass/stiffness assembly for source-frame modal sensitivity.

No production matrix, release condensation, gauge or modal routines used in
the reference. Section properties and source geometry are the same inputs.
The source D loads are explicitly gravity-equivalent sensitivity masses,
not actual mass schedules. Flat spectra are analytical test curves only.
"""
import argparse,json,math
from pathlib import Path
import numpy as np
from scipy.linalg import eigh
from core.bs_sections import BS_SECTIONS
from core.workbench_modal_3d import solve_modal_3d
from shear_3d_external_reference import axes_independent
from industrial_source_preflight import SOURCES,ROOT,projection
from test_modal_station_mass import source_station_rows,eb_options

def independent_eb(L,E,G,A,J,Iy,Iz):
    k=np.zeros((12,12))
    for ids,v in (([0,6],E*A/L),([3,9],G*J/L)):
        k[np.ix_(ids,ids)]=v*np.array([[1,-1],[-1,1]])
    base=np.array([[12,6*L,-12,6*L],[6*L,4*L*L,-6*L,2*L*L],
                   [-12,-6*L,12,-6*L],[6*L,2*L*L,-6*L,4*L*L]])
    k[np.ix_([1,5,7,11],[1,5,7,11])]=E*Iz/L**3*base
    signs=np.diag([1,-1,1,-1])
    k[np.ix_([2,4,8,10],[2,4,8,10])]=E*Iy/L**3*(signs@base@signs)
    return k

def oracle(model,options):
    cfg=options["modal"];n=options["subdivisions"]
    pts=[np.asarray(p["xyz_m"],float) for p in model["joint_ports"]]
    ids={p["id"]:i for i,p in enumerate(model["joint_ports"])}
    masses=[cfg["additional_masses"].get(k,0.) for k in ids];elements=[]
    E=model["analysis"]["elastic_modulus_mpa"]*1000;G=E/(2*(1+model["analysis"]["poisson_ratio"]))
    for m in model["members"]:
        a,b=ids[m["ni_port"]],ids[m["nj_port"]];x,y=pts[a],pts[b]
        L=float(np.linalg.norm(y-x));sec=BS_SECTIONS[m["section"]];iy,iz=sec.Iyy,sec.Ixx
        if m.get("rotated_90"):iy,iz=iz,iy
        T=np.kron(np.eye(4),axes_independent(x,y,m["rotation_deg"]))
        rows=[r for r in cfg.get("member_station_masses",[]) if r["member_id"]==m["id"]]
        ts=sorted(set([i/n for i in range(n+1)]+[float(r["station_ratio"]) for r in rows]));idx={0.:a,1.:b}
        for t in ts[1:-1]:idx[t]=len(pts);pts.append((1-t)*x+t*y);masses.append(0.)
        for r in rows:masses[idx[r["station_ratio"]]]+=r["mass_kg"]
        rel_i,rel_j=([False]*3+[True]*3,[False]*4+[True]*2) if m["pinned"] else (m["releases_i"],m["releases_j"])
        for i,(t,v) in enumerate(zip(ts,ts[1:])):
            ell=L*(v-t);k=independent_eb(ell,E,G,sec.A,sec.J,iy,iz)
            rel=np.array((list(rel_i) if i==0 else [False]*6)+(list(rel_j) if i==len(ts)-2 else [False]*6))
            q=np.flatnonzero(rel);p=np.flatnonzero(~rel)
            if len(q):
                reduced=np.zeros_like(k)
                reduced[np.ix_(p,p)]=k[np.ix_(p,p)]-k[np.ix_(p,q)]@np.linalg.solve(k[np.ix_(q,q)],k[np.ix_(q,p)])
                k=reduced
            ii,jj=idx[t],idx[v];elements.append((np.r_[6*ii+np.arange(6),6*jj+np.arange(6)],T.T@k@T))
            if cfg["include_steel_mass"]:masses[ii]+=sec.mass_kg_m*ell/2;masses[jj]+=sec.mass_kg_m*ell/2
    K=np.zeros((6*len(pts),)*2)
    for idx,k in elements:K[np.ix_(idx,idx)]+=k
    fixed=set()
    for s in model["supports"]:
        i=ids[s["port_id"]]
        fixed.update(6*i+j for j,v in enumerate(s["restraint_6dof"]) if v)
        for key,v in (s.get("spring_stiffness_6dof") or {}).items():K[6*i+("DX","DY","DZ","RX","RY","RZ").index(key),6*i+("DX","DY","DZ","RX","RY","RZ").index(key)]+=v
    M=np.zeros(6*len(pts))
    for i,w in enumerate(masses):M[6*i:6*i+3]=w/1000
    active=np.array(sorted(set(range(len(M)))-fixed));a=active[M[active]>0];b=active[M[active]==0]
    Ka=K[np.ix_(a,a)]
    if len(b):
        Bb=K[np.ix_(b,b)];Ba=K[np.ix_(b,a)]
        vals,vecs=np.linalg.eigh((Bb+Bb.T)/2);tol=max(1e-9,1e-12*max(abs(vals)))
        assert min(vals)>=-tol
        pos=vals>tol
        assert np.linalg.norm(vecs[:,~pos].T@Ba)<=max(1e-8,1e-9*np.linalg.norm(Ba))
        H=vecs[:,pos]@((vecs[:,pos].T@Ba)/vals[pos,None])
        Ka=Ka-Ba.T@H
    w,V=eigh((Ka+Ka.T)/2,np.diag(M[a]));assert min(w)>0
    nm=min(cfg["mode_count"],len(w));w=w[:nm];V=V[:,:nm]
    full=np.zeros((len(M),nm));full[a]=V
    if len(b):full[b]=-H@V
    eff={}
    for i,axis in enumerate("XYZ"):
        r=(a%6==i).astype(float);g=V.T@(M[a]*r);den=float(np.sum(M[a]*r))
        eff[axis]={"mass_kg":1000*g*g,"factor":g,"fraction":float(np.sum(g*g)/den) if den else None}
    return {"frequency_hz":np.sqrt(w)/(2*np.pi),"mass_kg":sum(masses),"participation":eff,"node_shapes":{k:full[6*i:6*i+6,:] for k,i in ids.items()}}

def run(out):
    out.mkdir(parents=True,exist_ok=True);summary=[]
    for fn in SOURCES:
        m,excluded=projection(json.loads((ROOT/"data/examples"/fn).read_bytes()))
        for name,rows in (("steel-only",[]),("D-gravity-equivalent-sensitivity",source_station_rows(m))):
            for n in (1,2,4):
                o=eb_options(rows,include_steel_mass=True,mode_count=60)
                o.update(combination="U1",subdivisions=n)
                o["modal"]["source"]="Source section mass + explicit D/g sensitivity only" if rows else "Source section steel mass only; attached equipment/pipe mass not assumed"
                r=solve_modal_3d(m,o);ref=oracle(m,o)
                f=np.array([x["frequency_hz"] for x in r["modes"]]);err=float(np.max(abs(f/ref["frequency_hz"]-1)))
                assert err<1e-5 and abs(r["mass"]["total_kg"]-ref["mass_kg"])<1e-7
                # Effective mass in a complete near-degenerate eigenspace is
                # invariant to basis rotation; compare cumulative, not signs.
                participation={a:r["participation"][a]["cumulative_fraction"] for a in "XYZ"}
                discrepancies={a:abs(participation[a]-ref["participation"][a]["fraction"]) for a in "XYZ"}
                assert max(discrepancies.values())<1e-5
                row={"source":fn,"mass_hypothesis":name,"mesh":n,"excluded_foundations":excluded,
                    "mass_kg":r["mass"]["total_kg"],"mode_count":len(f),"min_frequency_hz":float(f[0]),
                    "first_six_hz":f[:6].tolist(),"max_frequency_relative_error":err,
                    "participation":participation,"max_participation_absolute_error":max(discrepancies.values()),"engineering_qualified":False}
                # Independent flat spectra controls; no code hazard data.
                if n==4:
                    spectral=[]
                    for method,direction_method in (("SRSS","SRSS"),("CQC","100/30")):
                        so=json.loads(json.dumps(o))
                        so["modal"].update(spectra={a:[[0.,v],[100.,v]] for a,v in zip("XYZ",(1.,2.,3.))},
                                            damping_ratio=.05,modal_combination=method,directional_combination=direction_method)
                        result=solve_modal_3d(m,so)
                        omega=2*np.pi*ref["frequency_hz"];wi,wj=omega[:,None],omega[None,:]
                        rho=np.eye(len(omega)) if method=="SRSS" else 8*.05**2*(wi*wj)**1.5*(wi+wj)/((wi*wi-wj*wj)**2+4*.05**2*wi*wj*(wi+wj)**2)
                        def pk(v):return np.sqrt(np.maximum(np.sum((v@rho)*v,axis=-1),0))
                        peaks={}
                        for axis,sa in zip("XYZ",(1.,2.,3.)):
                            modes=ref["participation"][axis]["mass_kg"]/1000*sa
                            expected=float(pk(modes))
                            actual=result["spectrum_directions"][axis]["base_shear_peak_kn"]
                            assert abs(actual-expected)<=max(1e-8,1e-6*expected)
                            g=ref["participation"][axis]["factor"]
                            peaks[axis]={k:pk(U*(g*sa/omega**2)) for k,U in ref["node_shapes"].items()}
                        maxerr=0.
                        for k in ref["node_shapes"]:
                            arr=np.array([peaks[axis][k] for axis in "XYZ"])
                            exp=np.sqrt(np.sum(arr*arr,axis=0)) if direction_method=="SRSS" else np.max(.7*arr+.3*arr.sum(axis=0),axis=0)
                            act=np.array(result["directional_peak"]["node_peak_m_rad"][k])
                            assert np.allclose(act,exp,rtol=1e-5,atol=1e-8)
                            maxerr=max(maxerr,float(np.max(abs(act-exp))))
                        spectral.append({"method":method,"direction_method":direction_method,"case":result,"max_directional_abs_error":maxerr})
                    row["spectra"]=[{"method":s["method"],"direction_method":s["direction_method"],"status":s["case"]["spectrum_qualification"],"max_directional_abs_error":s["max_directional_abs_error"],
                                     "base_shears":{a:d["base_shear_peak_kn"] for a,d in s["case"]["spectrum_directions"].items()}} for s in spectral]
                    (out/(Path(fn).stem+"-"+name+"-flat-spectrum.json")).write_text(json.dumps(spectral,indent=2))
                dest=out/(Path(fn).stem+"-"+name+"-n"+str(n)+".json")
                dest.write_text(json.dumps({"model":m,"options":o,"candidate":r,"reference":ref},default=lambda v:v.tolist(),indent=2))
                summary.append(row); print(json.dumps(row),flush=True)
    (out/"receipt.json").write_text(json.dumps(summary,indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",required=True,type=Path);run(p.parse_args().out)
