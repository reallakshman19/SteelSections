"""B1 non-equivalent mesh sensitivity; does not tune the accepted source model.
Subdivide each physical member without changing original nodes, source section,
distributed gravity or plane constraints. Fixed 2/4/8 subdivisions, no altered
solver tolerance. Native check separately reports physical equilibrium.
"""
import argparse,json,math
from pathlib import Path
from dataclasses import replace
import numpy as np
from bentley_b1_reference import freeze,project,_dump,LATERAL,KIP
from core.workbench_schema import ProjectModel,PhysicalMember,JointPort,SupportAssembly,InterfaceLoad
from core.solve_api import solve_json

def run(csv,out):
    doc,digest,sec=freeze(csv,out)
    base=ProjectModel.from_dict(project(doc,digest,sec,"p_delta"))
    receipts=[]
    for n in (2,4,8):
        ports=list(base.joint_ports);members=[];supports=list(base.supports);loads=[ld for ld in base.interface_loads if ld.target_type=="port"]
        xq,wq=np.polynomial.legendre.leggauss(4)
        for m,source in zip(base.members,doc["members"]):
            a=np.array([m.xi_m,m.yi_m,m.zi_m]);b=np.array([m.xj_m,m.yj_m,m.zj_m])
            ids=[m.ni_port];pts=[a]
            for j in range(1,n):
                id=f"M{m.id}-P{j}";pt=tuple(a+(b-a)*j/n);ports.append(JointPort(id,pt));supports.append(SupportAssembly("PLANE"+id,id,pt,restraint_6dof=(False,False,True,True,True,False)));ids.append(id);pts.append(np.array(pt))
            ids.append(m.nj_port);pts.append(b)
            w=source["density_weight_kN_m"]+source["source_superimposed_kN_m"]
            for j in range(n):
                i,k=pts[j],pts[j+1];mid=f"M{m.id}-{j+1}";members.append(replace(m,id=mid,ni_port=ids[j],nj_port=ids[j+1],xi_m=float(i[0]),yi_m=float(i[1]),zi_m=float(i[2]),xj_m=float(k[0]),yj_m=float(k[1]),zj_m=float(k[2])))
                L=math.dist(i,k)
                for h,(x,wgt) in enumerate(zip(xq,wq),1):
                    t=float((1+x)/2);pt=tuple(i+(k-i)*t)
                    loads.append(InterfaceLoad(f"UDL{mid}-{h}","Gauss source UDL","member",mid,pt,station_ratio=t,action_reference="target",actions_by_case={"D":{"FY":-float(wgt)*w*L/2}}))
        model=replace(base,project_id=f"B1-MESH{n}",joint_ports=tuple(ports),members=tuple(members),supports=tuple(supports),interface_loads=tuple(loads))
        try:
            r=json.loads(solve_json(model.to_json()))["result"]
            e=r["equilibrium_by_combo"]["B1"]
            row={"subdivisions":n,"nodes":len(ports),"members":len(members),"top_mm":r["node_displacements_all"]["B1"]["41"][0]*1000,"equilibrium":e,"convergence":r["p_delta_convergence_by_combo"]["B1"],"scope":"diagnostic mesh, not same published 44/70 model"}
        except Exception as ex:row={"subdivisions":n,"nodes":len(ports),"members":len(members),"error":str(ex)}
        receipts.append(row);print(row,flush=True);_dump(out/"mesh-diagnostic.json", receipts)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--csv",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();run(a.csv,a.out)
