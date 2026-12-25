"""Fresh independent OpenSees reference for R19 actual sleeper contact geometry/wrench."""
import argparse,json,math
from pathlib import Path
import numpy as np
import openseespy.opensees as ops
from core.solve_api import solve_json
from r15d_coupled_external import portal

def main():
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    raw=json.loads((Path(__file__).parents[1]/'data/examples/R19_coupled_stability.json').read_text())
    result=json.loads(solve_json(json.dumps(raw)))['result']['coupled_sleeper_studies']['SL']['foundation_stability']
    rows=[]
    for name in ['S','U']:
        rec=result['cases'][name];eff=.4/1.5 if name=='S' else .4*.7
        for mesh in (64,128):
            x,u,R,Q,_,_=portal(raw,name,mesh)
            k='coarse' if mesh==64 else 'fine';native=rec['meshes'][k];p=native['contact']
            station=x-x[-1]/2;N=float(sum(R));cop=float(R@station/N);J=float(R@((station-cop)**2));trib=np.r_[np.diff(x)[0]/2,(np.diff(x)[:-1]+np.diff(x)[1:])/2,np.diff(x)[-1]/2]
            fraction=float(sum(trib[R>1e-8])/x[-1]);peak=float(max(R/(raw['sleepers'][0]['width_m']*trib)))
            # Independently compute local trial in closed form for x-aligned
            # strip benchmark external H along X and yaw, no transverse action.
            h,torque=(.2,.02) if name=='S' else (10.,0.)
            f=native['friction'];expect_cap=eff*N
            assert math.isclose(p['normal_kn'],N,abs_tol=1e-5)
            assert math.isclose(p['pressure_centroid_xz_m'][0],cop,abs_tol=1e-5)
            assert math.isclose(p['pressure_first_moment_xz_knm'][0],N*cop,abs_tol=1e-5)
            assert p['lifted_or_touchdown_count']==int(sum(R<=1e-8))
            assert math.isclose(p['contact_fraction'],fraction,abs_tol=1e-8)
            assert math.isclose(p['peak_nodal_pressure_kpa'],peak,abs_tol=1e-4)
            assert math.isclose(f['translation_upper_kn'],expect_cap,abs_tol=1e-6)
            row=dict(case=name,mesh=k,OpenSees_normal_kn=N,OpenSees_pressure_centroid_x_m=cop,OpenSees_first_moment_knm=N*cop,OpenSees_contact_fraction=fraction,OpenSees_peak_kpa=peak,translation_upper_expected_kn=expect_cap,native_translation_upper_kn=f['translation_upper_kn'],status=f['status'])
            if name=='S':
                tx=-h/N;tz=torque*(station-cop)/J;trial=max(np.hypot(tx,tz[R>1e-8]))/eff
                assert math.isclose(f['witness']['max_trial_ur'],trial,rel_tol=1e-4,abs_tol=1e-5);row['OpenSees_derived_trial_max_ur']=float(trial);row['native_trial_max_ur']=f['witness']['max_trial_ur']
                assert f['status']=='REVIEW_STATIC_ADMISSIBLE_ONLY'
            else:assert h>expect_cap and f['status']=='FAIL_NECESSARY_FRICTION_BOUND'
            rows.append(row)
    o={'OpenSees_version':ops.version(),'controls':rows,'source':'Fresh independent linear frame/strip springs; synthetic friction limits only. Local friction vector allocation is mathematical, not actual friction traction or project approval.'}
    (a.out/'r19-external.json').write_text(json.dumps(o,indent=2));print(json.dumps(o,indent=2))
if __name__=='__main__':main()
