"""Independent OpenSees uplift and project resistance comparison for R16."""
import argparse,json,math
from pathlib import Path
import numpy as np
import openseespy.opensees as ops
from core.solve_api import solve_json
from r15d_coupled_external import portal

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--out",type=Path,required=True);a=ap.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    raw=json.loads((Path(__file__).resolve().parents[1]/"data/examples/R16_coupled_resistance.json").read_text())
    result=json.loads(solve_json(json.dumps(raw)))["result"]["coupled_sleeper_studies"]["SL"]
    assert result["foundation_resistance"]["status"]=="FAIL_BOUNDED_SCREEN"
    rows=[]
    for case in ("S","U"):
        c=result["cases"][case];r=result["foundation_resistance"]["cases"][case];refs=[]
        for mesh in (64,128):
            xs,u,R,Q,_,_=portal(raw,case,mesh)
            trib=np.r_[np.diff(xs)[0]/2,(np.diff(xs)[:-1]+np.diff(xs)[1:])/2,np.diff(xs)[-1]/2]
            pressure=R/(raw["sleepers"][0]["width_m"]*trib)
            native=c["coarse" if mesh==64 else "fine"]
            assert np.allclose(xs,native["station_m"],atol=1e-9)
            assert np.allclose(Q,native["seat_force_down_kn"],atol=1e-5)
            assert np.allclose(u,native["settlement_m"],atol=1e-8)
            refs.append(dict(N=float(sum(R)),qmax=float(max(pressure)),settlement_mm=float(max(u)*1000),tension_kn=float(max(0.,-Q[1])),open_nodes=int(sum(R<1e-8))))
        # Independent hand expressions using only OpenSees reactions and
        # explicitly synthetic project limit values from the loadable fixture.
        b=max(x["qmax"] for x in refs)/(12 if case=="S" else 25)
        sliding=math.hypot(.5,.5)/(.4*min(x["N"] for x in refs)/1.5) if case=="S" else math.hypot(1,.4)/(.4*.7*min(x["N"] for x in refs))
        assert math.isclose(b,r["bearing"]["ur"],rel_tol=1e-6)
        assert math.isclose(sliding,r["sliding"]["ur"],rel_tol=1e-6)
        row={"case":case,"OpenSees_contact":refs,"bearing_expected_ur":b,"sliding_expected_ur":sliding}
        if case=="S":
            v=max(x["settlement_mm"] for x in refs)/15
            assert math.isclose(v,r["settlement"]["ur"],rel_tol=1e-6);row["settlement_expected_ur"]=v
        else:
            v=max(x["tension_kn"] for x in refs)/.2
            assert math.isclose(v,r["anchors"]["SC"]["ur"],rel_tol=1e-6);row["anchor_expected_ur"]=v
        rows.append(row)
    payload={"OpenSees":ops.version(),"cases":rows,"source":"Explicit synthetic project resistance control only; actual independent frame/soil forces, not geotechnical or project qualification."}
    (a.out/"r16-external.json").write_text(json.dumps(payload,indent=2));print(json.dumps(payload,indent=2))
if __name__=="__main__":main()
