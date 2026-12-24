"""Synthetic axis-aligned, independently supported cantilevers for reporting."""
import copy
import json
from pathlib import Path

def rack(n=301,overload=True,code="BS5950_BS8110_LEGACY"):
    b=json.loads((Path(__file__).parent/"fixtures/pipe-reactions/reviewed-wall-model.json").read_text())
    m=copy.deepcopy(b);m.update(project_id=f"TEST-REPORT-{n}",code_basis=code,metadata={"include_self_weight":False},members=[],joint_ports=[],supports=[],interface_loads=[],array_defs=[],array_instances=[],load_combinations={"ULS":{"U":{"D":1}},"SLS":{"S":{"D":1}}})
    for i in range(n):
        a,z=f"A{i:04d}",i*4
        p=f"B{i:04d}";mid=f"M-{i:04d}";sid=f"S-{i:04d}";lid=f"L-{i:04d}"
        for k,row,x in [(a,b["joint_ports"][0],0),(p,b["joint_ports"][1],3)]:
            data=copy.deepcopy(row);data.update(id=k,xyz_m=[x,0,z],provenance={});m["joint_ports"].append(data)
        member=copy.deepcopy(b["members"][0]);member.update(id=mid,physical_span_id=mid,ni_port=a,nj_port=p,xi_m=0,yi_m=0,zi_m=z,xj_m=3,yj_m=0,zj_m=z,section="UB 254x146x37",provenance={});m["members"].append(member)
        support=copy.deepcopy(b["supports"][0]);support.update(id=sid,port_id=a,xyz_m=[0,0,z]);m["supports"].append(support)
        load=copy.deepcopy(b["interface_loads"][0]);load.update(id=lid,label="Synthetic overload" if overload and i==n-1 else "Synthetic load",target_id=mid,xyz_m=[3,0,z],station_ratio=1.,action_reference="target",eccentricity_xyz_m=[0,0,0],actions_by_case={"D":{"FY":-1000 if overload and i==n-1 else -1}});m["interface_loads"].append(load)
    return m
