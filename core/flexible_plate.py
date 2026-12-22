"""One-way elastic plate on unilateral concrete and individual anchor springs.
Explicit strip axis and actual full transverse tributary width. A sensitivity
calculation, not a 2D plate-shell solution; no reduction of baseline demands.
"""
import math
import numpy as np
from core.ltb_solver import _shape

def strip_contact(length,width,t,E,points,N,M,kc,kb,divisions):
    if not all(math.isfinite(x) and x>0 for x in (length,width,t,E,kc,kb)) or not math.isfinite(N+M):
        raise ValueError("Invalid plate strip data")
    if any(not -length/2<x<length/2 for x in points):raise ValueError("Anchor outside strip")
    base=sorted(set([-length/2,length/2,0.,*points]))
    xs=[base[0]]
    for a,b in zip(base,base[1:]):
        xs.extend(np.linspace(a,b,max(1,math.ceil((b-a)/length*divisions-1e-9))+1)[1:].tolist())
    nd=2*len(xs);K=np.zeros((nd,nd));C=[];weights=[]
    EIx=E*width*t**3/12
    g,w=np.polynomial.legendre.leggauss(5)
    for i,(a,b) in enumerate(zip(xs,xs[1:])):
        h=b-a;ids=np.arange(2*i,2*i+4)
        K[np.ix_(ids,ids)]+=EIx/h**3*np.array([[12,6*h,-12,6*h],[6*h,4*h*h,-6*h,2*h*h],[-12,-6*h,12,-6*h],[6*h,2*h*h,-6*h,4*h*h]])
        for xi,wi in zip(g,w):
            row=np.zeros(nd);row[ids]=_shape((1+xi)/2,h)[0];C.append(row);weights.append(width*h*wi/2)
    C=np.asarray(C);weights=np.asarray(weights)
    ix=[min(range(len(xs)),key=lambda i:abs(xs[i]-p))*2 for p in points]
    A=np.eye(nd)[ix];F=np.zeros(nd);j=min(range(len(xs)),key=lambda i:abs(xs[i]))
    F[2*j]=N;F[2*j+1]=M
    def eval_state(u):
        c=np.maximum(C@u,0);a=np.minimum(A@u,0)
        f=K@u+C.T@(kc*weights*c)+A.T@(kb*a)-F
        active=C[c>0];H=K+active.T@((kc*weights[c>0])[:,None]*active)+kb*A[a<0].T@A[a<0]
        energy=.5*(u@K@u+kc*np.dot(weights,c*c)+kb*np.dot(a,a))-F@u
        return f,H,energy
    H0=K+C.T@((kc*weights)[:,None]*C)+kb*A.T@A
    u=np.linalg.solve(H0,F);tol=2e-8*max(1.,abs(N),abs(M)/length)
    rotation=np.zeros(nd);rotation[::2]=xs;rotation[1::2]=1
    for it in range(80):
        f,H,energy=eval_state(u)
        if max(np.max(abs(f[::2])),np.max(abs(f[1::2]))/length,abs(sum(f[::2])),abs(f@rotation)/length)<=tol:break
        scale=np.sqrt(np.diag(H0));hs=H/scale[:,None]/scale[None,:]
        du=np.linalg.solve(hs+1e-12*np.eye(nd),-f/scale)/scale
        step=1.
        for _ in range(40):
            trial=u+step*du
            if eval_state(trial)[2]<=energy+1e-4*step*(f@du)+1e-12:
                u=trial;break
            step*=.5
        else:raise ValueError("Flexible plate line search did not converge")
    else:raise ValueError("Flexible plate contact did not converge")
    tns=np.maximum(-kb*A@u,0.);cp=kc*np.maximum(C@u,0.)
    pmax=0.;mmax=0.
    for i,(a,b) in enumerate(zip(xs,xs[1:])):
        h=b-a;d=u[2*i:2*i+4]
        for s in np.linspace(0,1,21):
            Nf,_,dd=_shape(s,h);pmax=max(pmax,kc*(Nf@d));mmax=max(mmax,abs(EIx*(dd@d)))
    # Integrated equilibrium: straight virtual translation/rotation.
    rigid=np.zeros(nd);rigid[::2]=1;rotation=np.zeros(nd);rotation[::2]=xs;rotation[1::2]=1
    cforce=float(cp@weights);cfirst=float(cp@(weights*(C@rotation)))
    return {"tensions_kn":tns.tolist(),"compression_kn":cforce,"compression_first_knm":cfirst,
            "peak_pressure_kpa":float(pmax),"max_bending_knm":float(mmax),
            "max_elastic_stress_mpa":float(mmax*6/(width*t*t)/1000),
            "force_residual_kn":float(cforce-tns.sum()-N),
            "moment_residual_knm":float(cfirst-np.dot(tns,points)-M),
            "iterations":it+1,"max_displacement_mm":float(max(abs(u[::2]))*1000)}

def plate_contact_screen(spec,B,L,t,coords,actions,kc,kb,py):
    if not isinstance(spec,dict) or set(spec)!={"axis","elastic_modulus_mpa"} or spec["axis"] not in ("x","y"):
        raise ValueError("Flexible plate strip requires axis x/y and elastic_modulus_mpa")
    ax=0 if spec["axis"]=="x" else 1
    length,width=(B,L) if ax==0 else (L,B)
    N=actions["normal_signed_kn"];M=actions["first_x_knm" if ax==0 else "first_y_knm"]
    args=(length,width,t,spec["elastic_modulus_mpa"]*1000,[p[ax] for p in coords],N,M,kc,kb)
    coarse=strip_contact(*args,12);fine=strip_contact(*args,24)
    fine["bending_ur"]=fine["max_elastic_stress_mpa"]/py
    fine["refinement_tension_delta_kn"]=max(abs(a-b) for a,b in zip(coarse["tensions_kn"],fine["tensions_kn"]))
    fine["axis"]=spec["axis"];fine["basis"]="Full-width one-way Vlasov-free plate strip; compression-only contact, tension-only anchor springs. Orthogonal flexibility not included; no reduction of rigid fixture demands."
    return fine
