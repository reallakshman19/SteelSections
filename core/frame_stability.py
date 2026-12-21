"""Elastic bifurcation diagnostic from first-order signed axial forces.

Euler-Bernoulli 3D centroid beams with St Venant torsion, explicit homogeneous support restraints,
axial-only knee braces and straight undeformed geometry. Does not model
warping, load-height destabilization, material yielding or imperfections.
The positive eigenvalue factor is a diagnostic, not a BS 5950 resistance.
"""
import math
import numpy as np
from scipy.linalg import eigh
from scipy.sparse import coo_matrix, diags, csr_matrix
from scipy.sparse.linalg import eigsh, ArpackNoConvergence
from core.spatial_axes import member_axes

def _beam_stiffness(L, E, G, A, Iy, Iz, J):
    k = np.zeros((12, 12))
    for ids, v in (([0,6], E*A/L), ([3,9], G*J/L)):
        k[np.ix_(ids,ids)] = v*np.array([[1.,-1.],[-1.,1.]])
    for ids,I,s in (([1,5,7,11],Iz,1),([2,4,8,10],Iy,-1)):
        q=np.array([[12,6*L,-12,6*L],[6*L,4*L*L,-6*L,2*L*L],
                    [-12,-6*L,12,-6*L],[6*L,2*L*L,-6*L,4*L*L]])
        sign=np.diag([1,s,1,s])
        k[np.ix_(ids,ids)]=E*I/L**3*(sign@q@sign)
    return k

def _beam_geometric(L, p0, p1):
    # Integral of P(s) dN/dx outer dN/dx; 3 Gauss points exact for
    # linear P and quadratic Hermite derivatives. Compression positive.
    k=np.zeros((12,12)); a=np.zeros((4,4))
    for xi,w in ((-math.sqrt(.6),5/9),(0.,8/9),(math.sqrt(.6),5/9)):
        s=(xi+1)/2
        d=np.array([(-6*s+6*s*s)/L,1-4*s+3*s*s,
                    (6*s-6*s*s)/L,-2*s+3*s*s])
        a+=L*w/2*((1-s)*p0+s*p1)*np.outer(d,d)
    for ids,sgn in (([1,5,7,11],1),([2,4,8,10],-1)):
        S=np.diag([1,sgn,1,sgn]);k[np.ix_(ids,ids)]=S@a@S
    return k

def _largest_factor(K, Q):
    """Scaled generalized eigenproblem. Dense reference for small cases;
    sparse for larger cases; residual and stiffness checks fail explicitly."""
    K,Q=csr_matrix(K),csr_matrix(Q)
    n = K.shape[0]
    if not n:
        return None
    d = np.sqrt(K.diagonal())
    if np.any(~np.isfinite(d)) or np.any(d <= 0):
        raise ValueError("Unrestrained stability degree of freedom")
    S = diags(1/d)
    K = (S @ K @ S).tocsr()
    Q = (S @ Q @ S).tocsr()
    if n <= 300:
        kd, qd = K.toarray(), Q.toarray()
        if eigh(kd, subset_by_index=[0,0], eigvals_only=True)[0] <= 1e-11:
            raise ValueError("Unrestrained or ill-conditioned stability stiffness")
        if not Q.nnz: return None
        mu, vec = eigh(qd,kd,subset_by_index=[n-1,n-1])
    else:
        try:
            low = eigsh(K,k=1,which="SA",return_eigenvectors=False,tol=1e-8)[0]
            if low <= 1e-11:
                raise ValueError("Unrestrained or ill-conditioned stability stiffness")
            if not Q.nnz: return None
            mu, vec = eigsh(Q,k=1,M=K,which="LA",tol=1e-8)
        except (ArpackNoConvergence, RuntimeError) as exc:
            raise ValueError(f"Sparse stability eigenproblem did not converge: {exc}") from exc
    value = float(mu[-1])
    v = vec[:,-1]
    lhs, rhs = Q@v, value*(K@v)
    residual = np.linalg.norm(lhs-rhs)
    scale = max(np.linalg.norm(lhs),np.linalg.norm(rhs),1e-12)
    if not math.isfinite(value) or residual/scale > 1e-5:
        raise ValueError("Stability eigenpair residual exceeds tolerance")
    return float(1/value) if value>1e-12 else None

def _mesh(topology, sections, E, G, axial, divisions):
    nodes={n:np.array(x,dtype=float) for n,x in topology["nodes"].items()}
    elems=[];brace_alpha=[]
    for name,m in topology["members"].items():
        a,b=nodes[m["ni"]],nodes[m["nj"]];L=float(np.linalg.norm(b-a))
        R=np.kron(np.eye(4),member_axes(a,b,m.get("section_rotation_deg",0.)))
        sec=sections[m["section"]];Iy,Iz=(sec.Ixx,sec.Iyy) if m.get("rotated_90") else (sec.Iyy,sec.Ixx)
        p0,p1=axial[name]
        if m.get("pinned"):
            # Pins transmit no end moment; lateral geometric stiffness from
            # axial prestress, and independent pinned-pinned Euler mode.
            K=np.zeros((12,12));K[np.ix_([0,6],[0,6])]=E*sec.A/L*np.array([[1,-1],[-1,1]])
            Q=np.zeros((12,12))
            for ids in ([1,7],[2,8]):Q[np.ix_(ids,ids)]=(p0+p1)/(2*L)*np.array([[1,-1],[-1,1]])
            elems.append((m["ni"],m["nj"],R,K,Q,[]))
            if max(p0,p1)>0:brace_alpha.append((math.pi**2*E*min(Iy,Iz)/L**2/max(p0,p1),name))
            continue
        # Avoid interpreting pipe nodes as lateral supports. Choose per-segment
        # refinement on total physical span; every actual joint always retained.
        n=max(1,math.ceil(divisions*L/m.get("physical_span_m",L)-1e-9))
        chain=[m["ni"]]
        for j in range(1,n):
            key=(name,j);nodes[key]=a+(b-a)*j/n;chain.append(key)
        chain.append(m["nj"])
        k=_beam_stiffness(L/n,E,G,sec.A,Iy,Iz,sec.J)
        for j in range(n):
            pa=p0+(p1-p0)*j/n;pb=p0+(p1-p0)*(j+1)/n
            q=_beam_geometric(L/n,pa,pb)
            releases=[d for d in m.get("joint_release_local_dofs",[]) if (d<6 and j==0) or (d>=6 and j==n-1)]
            elems.append((chain[j],chain[j+1],R,k,q,releases))
    ids={n:np.arange(6*i,6*i+6) for i,n in enumerate(nodes)}
    extra=6*len(nodes);ndof=extra+sum(len(e[-1]) for e in elems)
    rows=[]; cols=[]; kvals=[]; qvals=[]
    for a,b,R,k,q,releases in elems:
        ix=list(np.r_[ids[a],ids[b]]);T=np.zeros((12,12+len(releases)));T[:,:12]=R
        for i,row in enumerate(releases):
            T[row,:]=0.;T[row,12+i]=1.;ix.append(extra);extra+=1
        kk,qq=T.T@k@T,T.T@q@T
        rows.extend(np.repeat(ix,len(ix)));cols.extend(np.tile(ix,len(ix)))
        kvals.extend(kk.ravel());qvals.extend(qq.ravel())
    fixed=[]
    # Legacy topology explicitly means fixed anchors; v2 supplies actual DOFs.
    restraints=topology.get("support_restraints")
    if restraints is None:
        restraints={n:{"fixed":(True,)*6,"springs":{},"directions":{}} for n in topology["support_nodes"]}
    dofs=("DX","DY","DZ","RX","RY","RZ")
    for node,spec in restraints.items():
        for j, flag in enumerate(spec["fixed"]):
            if flag: fixed.append(ids[node][j])
        for dof,k in spec.get("springs",{}).items():
            if spec.get("directions",{}).get(dof) is not None:
                raise ValueError("Unilateral support tangent stability not qualified")
            j=ids[node][dofs.index(dof)]
            rows.append(j);cols.append(j);kvals.append(k);qvals.append(0.)
    K=coo_matrix((kvals,(rows,cols)),shape=(ndof,ndof)).tocsr()
    Q=coo_matrix((qvals,(rows,cols)),shape=(ndof,ndof)).tocsr()
    K.eliminate_zeros();Q.eliminate_zeros()
    free=np.setdiff1d(np.arange(ndof),fixed)
    factor=_largest_factor(K[free][:,free],Q[free][:,free])
    brace=min(brace_alpha,default=(None,None),key=lambda p:p[0])
    return factor,brace

def elastic_stability(topology,sections,E,G,member_results,combos):
    """Two refinements give a sensitivity receipt; no hidden effective lengths."""
    cases={}
    for combo in combos:
        axial={}
        for n,m in member_results.items():
            ss=m["combo_forces"][combo]["signed_station_actions"]
            axial[n]=(ss[0]["local"]["N_compression_kn"],ss[-1]["local"]["N_compression_kn"])
        try:
            coarse,_=_mesh(topology,sections,E,G,axial,2)
            fine,brace=_mesh(topology,sections,E,G,axial,4)
            candidates=[(v,k) for v,k in ((fine,"frame flexural"),brace) if v is not None]
            alpha,mode=min(candidates,default=(None,"no positive mode"))
            cases[combo]={"alpha_cr":alpha,"mode":mode,
                "frame_alpha_coarse":coarse,"frame_alpha_fine":fine,
                "brace_alpha":brace[0],"refinement_change_pct":abs(fine-coarse)/fine*100 if fine and coarse else None,
                "status":"FAIL" if alpha is not None and alpha<=1 else "REVIEW"}
        except (ValueError,np.linalg.LinAlgError,RuntimeError) as exc:
            cases[combo]={"status":"ERROR","message":str(exc),"alpha_cr":None}
    candidates=[(v["alpha_cr"],k) for k,v in cases.items() if v["alpha_cr"] is not None]
    alpha,combo=min(candidates,default=(None,None))
    return {"alpha_cr":alpha,"governing_combo":combo,"cases":cases,
        "status":"FAIL" if any(v["status"]=="FAIL" for v in cases.values()) else "ERROR" if any(v["status"]=="ERROR" for v in cases.values()) else "REVIEW",
        "coverage_complete":all(v["status"]!="ERROR" for v in cases.values()),
        "basis":"Elastic axial-geometric flexural eigenvalue; 2/4 subdivisions per physical span; no warping/LTB/follower-load/imperfection or nonlinear equilibrium. Actual declared bilateral support restraints; legacy fixed anchors; explicit beam joint release rotations retained as independent DOFs. Brace Euler diagnostic separately."}
