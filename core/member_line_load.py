"""Signed force-per-length mechanics for member line loads.

Independent canonical vocabulary used by A2b. This is not a point-load
replacement or an eccentric moment-density formulation. Station and intensity
must be explicitly supplied, with no inferred projected-length directions.
"""
from __future__ import annotations
from dataclasses import dataclass
import math
import numpy as np


def vector3(value):
    if not isinstance(value,(list,tuple)) or len(value)!=3 or any(type(x) not in (float,int) or not math.isfinite(x) for x in value):
        raise ValueError("Line loads require three explicit finite intensity components in kN/m")
    return tuple(float(x) for x in value)


@dataclass(frozen=True)
class LineIntensity:
    start_ratio: float
    end_ratio: float
    start_kn_m: tuple[float,float,float]
    end_kn_m: tuple[float,float,float]
    axes: str

    def __post_init__(self):
        if any(type(x) not in (int,float) or not math.isfinite(x) for x in (self.start_ratio,self.end_ratio)) or not 0<=self.start_ratio<self.end_ratio<=1:
            raise ValueError("Explicit nonzero line-load interval in [0,1] required")
        if self.axes not in ("global","local"):
            raise ValueError("Choose actual global or local member axes; projected loads not inferred")
        object.__setattr__(self,"start_kn_m",vector3(self.start_kn_m))
        object.__setattr__(self,"end_kn_m",vector3(self.end_kn_m))

    def intensity(self,ratio):
        if not self.start_ratio<=ratio<=self.end_ratio:
            raise ValueError("Station outside loaded interval")
        t=(ratio-self.start_ratio)/(self.end_ratio-self.start_ratio)
        return (1-t)*np.asarray(self.start_kn_m)+t*np.asarray(self.end_kn_m)

    def global_ends(self,local_to_global=None):
        w=np.array([self.start_kn_m,self.end_kn_m])
        if self.axes=="global":
            return w
        R=np.asarray(local_to_global,dtype=float)
        if R.shape!=(3,3) or not np.isfinite(R).all() or not np.allclose(R.T@R,np.eye(3),rtol=0,atol=1e-9) or not math.isclose(float(np.linalg.det(R)),1.,abs_tol=1e-9):
            raise ValueError("Exact proper orthonormal member basis required")
        return w@R.T

    def resultants(self,i_xyz_m,j_xyz_m,local_to_global=None):
        """Exact integrals F and M about global origin; valid even when F=0."""
        i,j=np.array(vector3(i_xyz_m)),np.array(vector3(j_xyz_m))
        d=j-i;L=float(np.linalg.norm(d))
        if L<=0:raise ValueError("Nonzero member length required")
        a,b=self.start_ratio,self.end_ratio
        wa,wb=self.global_ends(local_to_global)
        A=i+a*d;D=(b-a)*d;ell=L*(b-a)
        F=ell*(wa+wb)/2
        M=np.cross(A,F)+ell*np.cross(D,wa/6+wb/3)
        return F,M

    def linear_end_forces(self,length,local_to_global=None):
        """Exact forces for a truss with linear endpoint translation fields."""
        a,b=self.start_ratio,self.end_ratio
        wa,wb=self.global_ends(local_to_global)
        loaded=length*(b-a)
        force=loaded*(wa+wb)/2
        j=a*force+loaded*(b-a)*(wa+2*wb)/6
        return force-j,j

    def clip_to_subspan(self,start,end):
        """Clip to a forward subspan, retaining physical intensity and remapping stations."""
        if not 0<=start<end<=1:raise ValueError("Nonzero in-order subspan required")
        a=max(start,self.start_ratio);b=min(end,self.end_ratio)
        if b<=a:return None
        return LineIntensity((a-start)/(end-start),(b-start)/(end-start),tuple(map(float,self.intensity(a))),tuple(map(float,self.intensity(b))),self.axes)

    def apply_to_pynite(self,fe,member_id,case):
        """Actual line-load elements; no conversion to a point sequence."""
        if not isinstance(case,str) or not case.strip():raise ValueError("Explicit named action case required")
        member=fe.members[member_id];L=member.L()
        if L<=0:raise ValueError("Nonzero member length required")
        # PyNite uses FX/FY/FZ for global axes and Fx/Fy/Fz for local.
        directions=("FX","FY","FZ") if self.axes=="global" else ("Fx","Fy","Fz")
        for k,direction in enumerate(directions):
            wa,wb=self.start_kn_m[k],self.end_kn_m[k]
            if wa or wb:
                fe.add_member_dist_load(member_id,direction,wa,wb,self.start_ratio*L,self.end_ratio*L,case=case)


@dataclass(frozen=True)
class MemberLineLoad:
    id: str
    member_id: str
    start_ratio: float
    end_ratio: float
    axes: str
    actions_by_case: dict

    def __post_init__(self):
        for key, value in (("id",self.id),("member_id",self.member_id)):
            if not isinstance(value,str) or not value.strip() or value!=value.strip():
                raise ValueError(f"Line load {key}: explicit nonempty identifier required")
        if self.id.startswith(("PCD-","ENVW_","ENVS_","ENVR_")):
            raise ValueError("Line loads cannot impersonate imported source records")
        if not isinstance(self.actions_by_case,dict) or not self.actions_by_case:
            raise ValueError("Line load requires a nonempty explicit case register")
        cases={}
        for case,value in self.actions_by_case.items():
            if not isinstance(case,str) or not case.strip() or case!=case.strip() or case.startswith(("PCD_","ENVW_","ENVS_","ENVR_")):
                raise ValueError("Line load case must be explicit and not reserved for imported actions")
            if not isinstance(value,dict) or set(value)!={"start_kn_m","end_kn_m"}:
                raise ValueError("Line load case requires exactly start_kn_m and end_kn_m vectors")
            li=LineIntensity(self.start_ratio,self.end_ratio,value["start_kn_m"],value["end_kn_m"],self.axes)
            cases[case]={"start_kn_m":li.start_kn_m,"end_kn_m":li.end_kn_m}
        object.__setattr__(self,"actions_by_case",cases)

    @classmethod
    def from_dict(cls, raw):
        if not isinstance(raw,dict) or set(raw)!={"id","member_id","start_ratio","end_ratio","axes","actions_by_case"}:
            raise ValueError("Line load requires exactly id, member_id, start_ratio, end_ratio, axes, actions_by_case")
        return cls(**raw)

    def intensity_for(self, case):
        value=self.actions_by_case[case]
        return LineIntensity(self.start_ratio,self.end_ratio,value["start_kn_m"],value["end_kn_m"],self.axes)
