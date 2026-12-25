"""Independent slender 3D elastic Euler-Bernoulli corotational comparison.
Different shear formulation deliberately disclosed. Candidate uses Timoshenko,
external OpenSees elasticBeamColumn Corotational. No calibration.
"""
import argparse,json,math
from pathlib import Path
import numpy as np
from test_workbench_shear_3d import SEC,E,G,AY,AZ,setup,opts
from shear_3d_external_reference import axes_independent

def run(out):
    import openseespy.opensees as ops
    from core.workbench_corot_3d import solve_corotational_3d
    # Slender 10 m arbitrary spatial axis with independently chosen elastic
    # load ratios, 20% weaker Euler load and lateral force for 1% span drift.
    L=10.;axis=np.array([.6,.8,0.]);point=axis*L;angle=23.
    Pcr=math.pi**2*E*min(SEC.Ixx,SEC.Iyy)/(4*L**2)
    local=(-.2*Pcr,.03*E*SEC.Ixx/L**2,.03*E*SEC.Iyy/L**2,0,0,0)
    m=setup(point=tuple(map(float,point)),rotation=angle,load=local)
    o=opts("corotational_3d");o["subdivisions"]=8
    refaxes=axes_independent(np.zeros(3),point,angle)
    F=np.r_[refaxes.T@np.array(local[:3]),[0.,0.,0.]]
    ops.wipe();ops.model("basic","-ndm",3,"-ndf",6)
    for i in range(9):ops.node(i+1,*point*(i/8))
    ops.fix(1,1,1,1,1,1,1)
    ops.geomTransf("Corotational",1,*refaxes[2])
    for i in range(8):ops.element("elasticBeamColumn",i+1,i+1,i+2,SEC.A,E,G,SEC.J,SEC.Iyy,SEC.Ixx,1)
    ops.timeSeries("Linear",1);ops.pattern("Plain",1,1);ops.load(9,*F)
    ops.constraints("Transformation");ops.numberer("RCM");ops.system("BandGeneral");ops.test("NormUnbalance",1e-9,50);ops.algorithm("Newton");ops.integrator("LoadControl",1/20);ops.analysis("Static")
    assert ops.analyze(20)==0;ops.reactions()
    external=np.array(ops.nodeDisp(9));reactions=ops.nodeReaction(1);version=ops.version();ops.wipe()
    cand=solve_corotational_3d(m,o);internal=np.array(cand["node_displacements_m_rad"]["B"])
    relative=np.linalg.norm(internal[:3]-external[:3])/np.linalg.norm(external[:3])
    # Independently chosen 1% slender limit; not claiming exact Timoshenko parity.
    assert relative<.01,(internal,external,relative)
    receipt={"opensees_version":version,"external_formulation":"Euler-Bernoulli elasticBeamColumn Corotational, 8 subdivisions","candidate_formulation":"Timoshenko corotational, 8 subdivisions",
         "load_ratio_to_weak_euler":.2,"translation_relative_difference":float(relative),"candidate_translation":internal[:3].tolist(),"external_translation":external[:3].tolist(),"candidate_equilibrium":cand["equilibrium"],"linearized_buckling":cand["convergence"]["linearized_buckling_screen"],"candidate_support":cand["support_reactions_kn_knm"]["SA"],"external_support":reactions,"scope":"slender comparison only; external shear flexibility not represented"}
    out.mkdir(parents=True,exist_ok=True)
    for name,d in [("model.json",m),("options.json",o),("candidate.json",cand),("receipt.json",receipt)]:(out/name).write_text(json.dumps(d,indent=2))
    print(json.dumps(receipt,indent=2))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);run(p.parse_args().out)
