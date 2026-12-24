"""Independent custody of standalone project-reviewed environmental support actions.

The original uploaded source bytes are hashed; no upstream solver/standard
qualification is asserted. Existing numerical solver/defaults are untouched.
"""
import hashlib,json,math,re
SOURCE="steel-sections/project-environmental-reactions/v1"
META="environmental_external_receipts";PAIR_META="environmental_external_pairings"
RECEIPT="steel-sections/project-environmental-external-action/v1";PAIR="steel-sections/project-environmental-external-pair/v1"
ROT={"yup-identity":[(0,1),(1,1),(2,1)],"zup-x":[(0,1),(2,1),(1,-1)],"zup-z":[(1,1),(2,1),(0,1)],"zup-negx":[(0,-1),(2,1),(1,1)],"zup-negz":[(1,-1),(2,1),(0,-1)]}
DIR={"+X":[1,0,0],"-X":[-1,0,0],"+Y":[0,1,0],"-Y":[0,-1,0],"+Z":[0,0,1],"-Z":[0,0,-1]}
LEVELS={"SERVICE","CHARACTERISTIC","STRENGTH","PROJECT_DEFINED"};AXES=("FX","FY","FZ","MX","MY","MZ")
def num(x):return type(x) in (int,float) and math.isfinite(x)
def text(x):return isinstance(x,str) and bool(x.strip())
def vec(x,n=3):return isinstance(x,(tuple,list)) and len(x)==n and all(num(a) for a in x)
def eq(a,b):
    if isinstance(a,dict) or isinstance(b,dict):return isinstance(a,dict) and isinstance(b,dict) and set(a)==set(b) and all(eq(a[k],b[k]) for k in a)
    if isinstance(a,(list,tuple)) or isinstance(b,(list,tuple)):return isinstance(a,(list,tuple)) and isinstance(b,(list,tuple)) and len(a)==len(b) and all(eq(x,y) for x,y in zip(a,b))
    if isinstance(a,bool) or isinstance(b,bool):return type(a) is type(b) and a==b
    return a==b
def near(a,b):return num(a) and num(b) and math.isclose(a,b,rel_tol=1e-10,abs_tol=1e-10)
def nearv(a,b):return vec(a,len(b)) and all(near(x,y) for x,y in zip(a,b))
def add(a,b):return [x+y for x,y in zip(a,b)]
def sub(a,b):return [x-y for x,y in zip(a,b)]
def mul(a,k):return [x*k for x in a]
def cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
def rot(v,axes):return [v[i]*s for i,s in ROT[axes]]
def ck(ok,msg):
    if not ok:raise ValueError(msg)
def exact(o,keys):return isinstance(o,dict) and set(o)==set(keys.split())
def unique_object(pairs):
    out={}
    for k,v in pairs:
        ck(k not in out,"duplicate original JSON key");out[k]=v
    return out
def read_source(r):
    ck(isinstance(r,dict) and r.get("qualification")=="PROJECT_REVIEWED_EXTERNAL_INPUT_NOT_UPSTREAM_SOLVER_VERIFIED" and text(r.get("file_name")) and isinstance(r.get("source_text"),str),"missing reviewed original external source")
    original=r["source_text"].encode("utf-8");ck(len(original)<=1000000 and hashlib.sha256(original).hexdigest()==r.get("sha256"),"original external source SHA-256 mismatch")
    s=json.loads(r["source_text"].lstrip("\ufeff"),object_pairs_hook=unique_object);ck(eq(s,r.get("source")),"original source bytes and parsed source differ")
    ck(exact(s,"schema source_id source_revision authority_ref support_scope action_sense source_axes units supports cases source_reviewed") and s["schema"]==SOURCE and all(text(s[k]) for k in ("source_id","source_revision","authority_ref")) and s["source_reviewed"] is True and s["support_scope"]=="SUPPORTED_SYSTEM_ONLY_NO_DIRECT_STEEL","unreviewed external source and supported system scope")
    units=s["units"];ck(s["action_sense"] in ("ACTION_ON_STEEL","REACTION_ON_SUPPORTED_SYSTEM") and s["source_axes"] in ROT and exact(units,"force moment coordinates") and units["force"] in ("N","kN") and units["moment"] in ("N·mm","kN·m") and units["coordinates"] in ("mm","m"),"missing source axes, sense or original units")
    supports=s["supports"];cases=s["cases"];ck(isinstance(supports,list) and isinstance(cases,list) and 0<len(supports)<=1000 and 0<len(cases)<=16 and len(supports)*len(cases)<=10000,"incomplete source census or outside bounded size")
    ids=set();names=set()
    for q in supports:
        ck(exact(q,"id xyz source_ref") and text(q["id"]) and q["id"] not in ids and vec(q["xyz"]) and text(q["source_ref"]),"invalid or duplicate source support")
        ids.add(q["id"])
    for c in cases:
        ck(exact(c,"id hazard load_level semantics operating_state event_ref physical_input actions") and text(c["id"]) and re.fullmatch(r"[A-Za-z0-9_]{1,32}",c["id"]) and c["id"] not in names and c["hazard"] in ("WIND","SEISMIC") and c["load_level"] in LEVELS and c["semantics"]=="ABSOLUTE_CONCURRENT" and text(c["operating_state"]) and text(c["event_ref"]),"invalid named absolute case, level or operating event")
        names.add(c["id"]);p=c["physical_input"]
        ck(exact(p,"value unit direction_source_xyz gravity_m_s2") and num(p["value"]) and p["value"]>=0 and vec(p["direction_source_xyz"]) and near(math.hypot(*p["direction_source_xyz"]),1),"invalid event input or signed unit direction")
        ck(p["unit"] in ("Pa","kPa") and p["gravity_m_s2"] is None if c["hazard"]=="WIND" else p["unit"] in ("m/s²","g") and (num(p["gravity_m_s2"]) and p["gravity_m_s2"]>0 if p["unit"]=="g" else p["gravity_m_s2"] is None),"invalid original event unit or g conversion")
        ck(isinstance(c["actions"],list) and len(c["actions"])==len(ids),"missing full support vector census")
        got=set()
        for a in c["actions"]:
            ck(exact(a,"support_id six_actions") and a["support_id"] in ids and a["support_id"] not in got and vec(a["six_actions"],6),"duplicate or incomplete six original actions")
            got.add(a["support_id"])
    return s
def target(raw,m):
    typ=m["target_type"];tid=m["target_id"];station=m["station_ratio"]
    if typ=="member":
        rows=[r for r in raw.get("members",[]) if r["id"]==tid]
        ck(len(rows)==1 and rows[0].get("role")!="sleeper" and num(station) and 0<=station<=1,"invalid or ambiguous member station")
        q=rows[0];a=[q[k+"i_m"] for k in "xyz"];b=[q[k+"j_m"] for k in "xyz"]
        ck(vec(a) and vec(b) and math.hypot(*sub(b,a))>0,"invalid target geometry")
        snap={"id":q["id"],"ni_port":q["ni_port"],"nj_port":q["nj_port"],"section":q["section"],"role":q["role"],"physical_span_id":q.get("physical_span_id"),"a":a,"b":b,"rotation_deg":q["rotation_deg"],"rotated_90":q["rotated_90"]}
        return snap,add(a,mul(sub(b,a),station))
    rows=[r for r in raw.get("joint_ports",[]) if r["id"]==tid]
    ck(typ=="port" and len(rows)==1 and vec(rows[0]["xyz_m"]) and station is None,"invalid target port")
    return {"id":tid,"xyz_m":rows[0]["xyz_m"]},rows[0]["xyz_m"]
def plan_pair(raw,r):
    ck(r.get("schema")==PAIR and r.get("ownership_reviewed") is True and r.get("concurrency_reviewed") is True and text(r.get("review_note")),"explicit external/direct ownership and same event review required")
    meta=raw.get("metadata") or {};ext=r["external_case"];dc=r["direct_case"]
    src=next((v for v in meta.get(META,[]) if any(c["name"]==ext for c in v["cases"])),None);ck(src,"missing active external case")
    c=next(q for q in src["cases"] if q["name"]==ext);haz=c["hazard"]
    direct=[q for q in meta.get("environmental_wind_receipts" if haz=="WIND" else "environmental_seismic_receipts",[]) if q["case_name"]==dc]
    ck(len(direct)==1,"matching direct steel case not established");d=direct[0]
    basis=d["basis_snapshot"]["wind" if haz=="WIND" else "seismic"];ck(basis["load_level"]==c["load_level"],"external and direct input levels differ")
    if haz=="WIND":
        a=math.radians(d["inputs"]["azimuth_deg"])
        ck(nearv(c["direction_steel_xyz"],[math.cos(a),0,math.sin(a)]) and near(c["event_magnitude"],d["inputs"]["pressure_kPa"]),"source/direct wind pressure or signed direction differs")
        ck(all(m["method"] in ("CIRCULAR_OUTER_SIDE","RECTANGULAR_OUTER_SIDE","REVIEWED_BOUNDING_ENVELOPE_SIDE") for m in d["members"]),"direct wind not bounded steel-only")
    else:
        ck(nearv(c["direction_steel_xyz"],DIR[d["inputs"]["direction"]]) and near(c["event_magnitude"],d["inputs"]["acceleration_m_s2"]),"source/direct static acceleration or direction differs")
        ck(all(s["category"]=="STEEL_CATALOGUE" for s in d["mass_register"]["sources"]),"attached mass may duplicate external supported-system inertia")
        ck(c["operating_state"]==d["mass_register"]["operating_state"],"operating state differs")
    return {"schema":PAIR,"external_case":ext,"direct_case":dc,"source_sha256":src["original_source"]["sha256"],"source_case_snapshot":c,"direct_case_snapshot":d,"source_support_ids":[s["id"] for s in src["original_source"]["source"]["supports"]],"ownership_reviewed":True,"concurrency_reviewed":True,"review_note":r["review_note"].strip()}
def external_pair_errors(raw):
    try:
        rows=(raw.get("metadata") or {}).get(PAIR_META,[]);ck(isinstance(rows,(tuple,list)),"invalid pair ledger")
        seen=set()
        for r in rows:
            k=(r["external_case"],r["direct_case"]);ck(k not in seen and eq(r,plan_pair(raw,r)),"duplicate or stale external pairing");seen.add(k)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,IndexError) as e:return ["External environmental pairing HOLD: "+str(e)]
    return []
def external_pair_permits(raw,ext,dc,factors):
    if external_pair_errors(raw):return False
    r=next((r for r in (raw.get("metadata") or {}).get(PAIR_META,[]) if r["external_case"]==ext and r["direct_case"]==dc),None)
    return bool(r) and num(factors.get(ext)) and factors[ext]>0 and num(factors.get(dc)) and factors[dc]>0 and (r["source_case_snapshot"]["load_level"] not in ("SERVICE","STRENGTH") or factors[ext]==factors[dc]==1)
def external_action_errors(raw,*,require_combinations=True):
    meta=raw.get("metadata") or {};loads=raw.get("interface_loads") or [];receipts=meta.get(META,[])
    active=[l for l in loads if isinstance(l,dict) and (l.get("interface_kind")=="environmental_external" or str(l.get("id","")).startswith("ENVR_") or any(str(c).startswith("ENVR_") for c in (l.get("actions_by_case") or {})))]
    if isinstance(receipts,(tuple,list)) and not receipts and not active:return external_pair_errors(raw)
    try:
        ck(isinstance(receipts,(tuple,list)) and len(receipts)==1,"one reviewed complete external source required")
        r=receipts[0];batch=r["batch_id"]
        ck(r.get("schema")==RECEIPT and r.get("qualification")=="PROJECT_REVIEWED_EXTERNAL_INPUT_ONLY" and text(batch) and re.fullmatch(r"[A-Za-z0-9_]{1,32}",batch) and text(r.get("review_note")) and r.get("complete_reviewed") is True and r.get("datum_reviewed") is True and meta.get("analysis_method","linear")=="linear","unreviewed source, batch or static analysis scope")
        ck(not any(str(l.get("id","")).startswith(("PCD-","HYP-PCD-")) or any(str(k).startswith(("PCD_","HYP_PCD_")) for k in (l.get("actions_by_case") or {})) for l in loads),"keep external and other original absolute source studies separate")
        ck(not any(v.get("batch_id")==batch for v in meta.get("environmental_external_removals",[])),"reused retired batch")
        s=read_source(r["original_source"]);cases=[];rows=r["generated_rows"];mapped=r["mappings"]
        ck(isinstance(rows,(tuple,list)) and isinstance(mapped,(tuple,list)) and len(rows)==len(mapped)==len(s["supports"]),"missing source/action mappings")
        by={l["id"]:l for l in loads};ck(len(by)==len(loads),"ambiguous active load IDs")
        for c in s["cases"]:
            p=c["physical_input"];direction=rot(p["direction_source_xyz"],s["source_axes"])
            if c["hazard"]=="WIND":ck(abs(direction[1])<1e-10,"wind not horizontal in steel axes")
            mag=p["value"]*(.001 if p["unit"]=="Pa" else p["gravity_m_s2"] if p["unit"]=="g" else 1);ck(num(mag) and (mag!=0 or p["value"]==0),"unrepresentable event conversion")
            cases.append({"name":"ENVR_"+batch+"_"+c["id"],"source_case":c["id"],"hazard":c["hazard"],"load_level":c["load_level"],"direction_steel_xyz":direction,"event_magnitude":mag,"event_unit":"kPa" if c["hazard"]=="WIND" else "m/s²","operating_state":c["operating_state"],"event_ref":c["event_ref"]})
        ck(eq(cases,r["cases"]),"case magnitude, sign or custody differs")
        totals={c["name"]:{"force_kN":[0.,0.,0.],"moment_origin_kNm":[0.,0.,0.]} for c in cases};covered=set()
        sign=1 if s["action_sense"]=="ACTION_ON_STEEL" else -1;fs=.001 if s["units"]["force"]=="N" else 1;ms=1e-6 if s["units"]["moment"]=="N·mm" else 1
        action_indices=[{a["support_id"]:a["six_actions"] for a in c["actions"]} for c in s["cases"]]
        for i,support in enumerate(s["supports"],1):
            m=mapped[i-1];row=rows[i-1];lid="ENVR_"+batch+"_"+str(i);snap,xyz=target(raw,m);offset=m["offset_xyz_m"]
            ck(m["support_id"]==support["id"] and eq(m["source_xyz"],support["xyz"]) and m["source_ref"]==support["source_ref"] and text(m["datum_ref"]) and vec(offset) and eq(m["target_snapshot"],snap) and nearv(m["target_xyz_m"],xyz) and m["load_id"]==lid,"source datum or target mapping changed")
            ck(lid not in covered and row["id"]==lid and lid in by and eq(row,by[lid]),"external action missing, duplicated or edited");covered.add(lid)
            ck(row["interface_kind"]=="environmental_external" and row["target_type"]==m["target_type"] and row["target_id"]==m["target_id"] and nearv(row["xyz_m"],xyz) and eq(row["station_ratio"],m["station_ratio"]) and row["action_reference"]=="target" and eq(row["eccentricity_xyz_m"],[0,0,0]) and row.get("friction_mu") is None,"external reaction datum/target differs")
            acts=row["actions_by_case"];ck(set(acts)==set(totals),"missing or extra concurrent source case")
            for c,index in zip(cases,action_indices):
                raw6=index[support["id"]];f=mul(rot(raw6[:3],s["source_axes"]),sign*fs);mo=mul(rot(raw6[3:],s["source_axes"]),sign*ms);at=add(mo,cross(offset,f));v=acts[c["name"]]
                ck(vec(f) and vec(at) and set(v)==set(AXES) and all(near(v[k],a) for k,a in zip(AXES,f+at)),"signed six components or single datum transport differs")
                z=totals[c["name"]];z["force_kN"]=add(z["force_kN"],f);z["moment_origin_kNm"]=add(z["moment_origin_kNm"],add(at,cross(xyz,f)))
        ck({l["id"] for l in active}==covered and set(r["resultants"])==set(totals) and all(nearv(r["resultants"][c][k],v) for c,t in totals.items() for k,v in t.items()),"source resultant or action coverage differs")
        pair=external_pair_errors(raw);ck(not pair,"; ".join(pair))
        if require_combinations:
            combos=raw.get("load_combinations");ck(isinstance(combos,dict) and set(combos)=={"ULS","SLS"} and all(bool(g) for g in combos.values()),"explicit combination groups required")
            levels={r["name"]:r["load_level"] for r in cases};coverage={c:set() for c in levels}
            for group,by in combos.items():
                for factors in by.values():
                    selected=[c for c in levels if num(factors.get(c)) and factors[c]!=0];ck(len(selected)<=1,"cannot sum absolute concurrent external cases")
                    if selected:
                        c=selected[0];lev=levels[c];factor=factors[c];ck(factor>0,"positive signed source factor required")
                        ck(lev!="SERVICE" or group=="SLS" and factor==1,"service source unity SLS only")
                        ck(lev!="STRENGTH" or group=="ULS" and factor==1,"strength source unity ULS only")
                        for k,v in factors.items():
                            if num(v) and v!=0 and str(k).startswith(("ENVW_","ENVS_")):ck(external_pair_permits(raw,c,k,factors),"external source plus direct steel requires reviewed exact pairing")
                        coverage[c].add(group)
            for c,lev in levels.items():ck(({"SLS"} if lev=="SERVICE" else {"ULS"} if lev=="STRENGTH" else {"ULS","SLS"})<=coverage[c],"external absolute case omitted from required combinations")
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,IndexError) as e:return ["External environmental HOLD: "+str(e)]
    return []
