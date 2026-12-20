"""Rectangular Mindlin MITC4 plate on compression-only Winkler contact and
individual tension-only anchor springs. Load patch is an explicit traction
distribution, not a stiffened column footprint or verified connection model.
kN, m, radians; no reduction of baseline plate/anchor demand.
"""
import math
import numpy as np

def _shape(x,y,hx,hy):
    signs=np.array([[-1,-1],[1,-1],[1,1],[-1,1]])
    a,b=signs.T
    return (1+a*x)*(1+b*y)/4,a*(1+b*y)/(2*hx),b*(1+a*x)/(2*hy)

def _matrices(x,y,hx,hy):
    N,dx,dy=_shape(x,y,hx,hy);w=np.arange(0,12,3);tx=w+1;ty=w+2
    B=np.zeros((3,12));B[0,tx]=dx;B[1,ty]=dy;B[2,tx]=dy;B[2,ty]=dx
    S=np.zeros((2,12))
    # MITC4 assumed shear: tie x at horizontal edge midpoints, y at vertical.
    for yy,weight in ((-1,(1-y)/2),(1,(1+y)/2)):
        n,d,_=_shape(0,yy,hx,hy);S[0,w]+=weight*d;S[0,tx]-=weight*n
    for xx,weight in ((-1,(1-x)/2),(1,(1+x)/2)):
        n,_,d=_shape(xx,0,hx,hy);S[1,w]+=weight*d;S[1,ty]-=weight*n
    return N,B,S

def _axis(L,patch,anchors,n):
    q=sorted(set([-L/2,-patch/2,0.,patch/2,L/2,*anchors]))
    if any(b-a<1e-9*L for a,b in zip(q,q[1:])):raise ValueError("Near-coincident plate mesh coordinates")
    grid=[q[0]]
    for a,b in zip(q,q[1:]):grid.extend(np.linspace(a,b,max(1,math.ceil(n*(b-a)/L-1e-9))+1)[1:])
    return np.asarray(grid)

def solve_plate(B,L,t,E,nu,coords,N,Mx,My,kc,kb,patch_B,patch_L,n):
    if not all(math.isfinite(v) and v>0 for v in (B,L,t,E,kc,kb,patch_B,patch_L)) or not -1<nu<.5 or type(n) is not int or not 3<=n<=16 or not all(math.isfinite(v) for v in (N,Mx,My)) or patch_B>B or patch_L>L:
        raise ValueError("Invalid 2D plate or load patch inputs")
    if not coords or any(not (-B/2<x<B/2 and -L/2<y<L/2) for x,y in coords):raise ValueError("Anchor coordinates outside plate")
    xs=_axis(B,patch_B,[p[0] for p in coords],n);ys=_axis(L,patch_L,[p[1] for p in coords],n)
    nodes=np.array([(x,y) for y in ys for x in xs]);nd=3*len(nodes);K=np.zeros((nd,nd));F=np.zeros(nd)
    D=E*t**3/(12*(1-nu*nu))*np.array([[1,nu,0],[nu,1,0],[0,0,(1-nu)/2]])
    G=5/6*E/(2*(1+nu))*t
    C=[];weights=[];points=[];elems=[]
    gauss=(-1/math.sqrt(3),1/math.sqrt(3))
    for j in range(len(ys)-1):
        for i in range(len(xs)-1):
            ix=j*len(xs)+i;ids=np.array([ix,ix+1,ix+1+len(xs),ix+len(xs)])
            dofs=np.ravel([3*ids,3*ids+1,3*ids+2],order="F")
            hx=xs[i+1]-xs[i];hy=ys[j+1]-ys[j];area=hx*hy/4;xy=nodes[ids]
            ke=np.zeros((12,12))
            for xi in gauss:
                for eta in gauss:
                    sh,b,s=_matrices(xi,eta,hx,hy)
                    ke+=area*(b.T@D@b+G*s.T@s)
                    p=sh@xy;row=np.zeros(nd);row[3*ids]=sh;C.append(row);points.append(p);weights.append(area)
                    if abs(p[0])<patch_B/2 and abs(p[1])<patch_L/2:
                        # Linear traction over actual patch gives exact N and first moments.
                        pressure=(N+12*Mx*p[0]/patch_B**2+12*My*p[1]/patch_L**2)/(patch_B*patch_L)
                        F+=row*pressure*area
            K[np.ix_(dofs,dofs)]+=ke;elems.append((dofs,hx,hy))
    C=np.asarray(C);weights=np.asarray(weights);points=np.asarray(points)
    A=np.zeros((len(coords),nd))
    for i,p in enumerate(coords):A[i,3*np.argmin(np.linalg.norm(nodes-p,axis=1))]=1.
    H0=K+C.T@((kc*weights)[:,None]*C)+kb*A.T@A
    scale=np.sqrt(np.diag(H0));u=np.linalg.solve(H0/scale[:,None]/scale[None,:],F/scale)/scale
    rigid=np.zeros((3,nd));rigid[0,::3]=1;rigid[1,::3]=nodes[:,0];rigid[1,1::3]=1;rigid[2,::3]=nodes[:,1];rigid[2,2::3]=1
    def state(u,tangent=True):
        cp=np.maximum(C@u,0);tn=np.minimum(A@u,0)
        f=K@u+C.T@(kc*weights*cp)+kb*A.T@tn-F
        energy=.5*(u@K@u+kc*np.dot(weights,cp*cp)+kb*np.dot(tn,tn))-F@u
        if not tangent:return energy
        active=cp>0
        H=K+C[active].T@((kc*weights[active])[:,None]*C[active])+kb*A[tn<0].T@A[tn<0]
        return f,H,energy
    tol=1e-7*max(1,abs(N),abs(Mx)/B,abs(My)/L)
    for it in range(100):
        f,H,energy=state(u)
        if max(np.max(abs(f[::3])),np.max(abs(f[1::3]))/B,np.max(abs(f[2::3]))/L,max(abs(rigid@f)/[1.,B,L]))<tol:break
        du=np.linalg.solve(H/scale[:,None]/scale[None,:]+1e-12*np.eye(nd),-f/scale)/scale
        step=1.
        for _ in range(40):
            trial=u+du*step
            if state(trial,False)<=energy+1e-4*step*(f@du)+1e-11:u=trial;break
            step*=.5
        else:raise ValueError("2D plate line search not converged")
    else:raise ValueError("2D plate contact did not converge")
    cp=kc*np.maximum(C@u,0);tn=np.maximum(-kb*A@u,0)
    cforce=float(cp@weights);first=points.T@(cp*weights)
    residual=np.r_[cforce-sum(tn)-N,first-np.asarray(coords).T@tn-[Mx,My]]
    stress=0.
    for ids,hx,hy in elems:
        for x in (-1,0,1):
            for y in (-1,0,1):
                _,b,_=_matrices(x,y,hx,hy);sx,sy,txy=(D@b@u[ids])*6/(t*t)/1000
                stress=max(stress,math.sqrt(sx*sx+sy*sy-sx*sy+3*txy*txy))
    return {"tensions_kn":tn.tolist(),"compression_kn":cforce,"compression_first_knm":first.tolist(),
        "peak_pressure_kpa":float(max(cp)),"max_elastic_bending_stress_mpa":stress,"residual_force_moments":residual.tolist(),
        "nodes":len(nodes),"elements":len(elems),"max_displacement_mm":float(max(abs(u[::3]))*1000),"iterations":it+1}

def plate2d_screen(spec,B,L,t,coords,actions,kc,kb,py):
    keys={"elastic_modulus_mpa","poisson_ratio","patch_B_mm","patch_L_mm","divisions"}
    if not isinstance(spec,dict) or set(spec)!=keys:raise ValueError("2D plate requires E, nu, actual patch dimensions and mesh divisions")
    args=(B,L,t,spec["elastic_modulus_mpa"]*1000,spec["poisson_ratio"],coords,actions["normal_signed_kn"],actions["first_x_knm"],actions["first_y_knm"],kc,kb,spec["patch_B_mm"]/1000,spec["patch_L_mm"]/1000)
    n=spec["divisions"];coarse=solve_plate(*args,max(3,n//2));fine=solve_plate(*args,n)
    fine.update(bending_ur=fine["max_elastic_bending_stress_mpa"]/py,
        mesh_tension_difference_kn=max(abs(a-b) for a,b in zip(coarse["tensions_kn"],fine["tensions_kn"])),
        basis="MITC4 rectangular Mindlin elastic bending with assumed linear traction patch; unilateral contact. Local weld load introduction, mesh convergence and concrete/bolt resistance must be verified.")
    return fine
