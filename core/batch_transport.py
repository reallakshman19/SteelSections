"""CSV schedule to common project schema. Template supplies editable project settings."""
import copy
import csv
import io
import math
from core.frame_topology import SUPPORT_TYPES

def projects_from_csv(csv_text,template):
    reader=csv.DictReader(io.StringIO(csv_text))
    required={"support_type","height_m","width_m","beam_section","fy_vertical_kn"}
    if not required.issubset(reader.fieldnames or []):
        raise ValueError("CSV missing columns: "+", ".join(sorted(required-set(reader.fieldnames or []))))
    projects=[]
    for index,row in enumerate(reader,2):
        tag=row.get("support_tag") or f"Row {index}"
        if not any(v and str(v).strip() for v in row.values()): continue
        p=copy.deepcopy(template);p.update(tag=tag,command="design",report=False)
        try:
            inp=p["input"];design=p["design"];footing=design["footing"]
            for k in ("support_type","post_section","beam_section","brace_section"):
                if row.get(k): inp[k]=row[k].strip()
            for k in ("height_m","width_m","fy_vertical_kn","fz_friction_kn","fx_lateral_kn","fy_hydrotest_kn","fx_seismic_kn","load_offset_ratio","brace_offset_m"):
                if row.get(k) not in (None,""):
                    v=float(row[k]);
                    if not math.isfinite(v): raise ValueError(f"{k} nonfinite")
                    inp[k]=v
            if inp["support_type"] not in SUPPORT_TYPES: raise ValueError("Unknown support type")
            for k in ("use_knee_brace","rotate_post_90","include_self_weight","tpost_eccentric"):
                if row.get(k): inp[k]=row[k].strip().lower() in {"yes","true","1","y"}
            if row.get("grade"): design["grade"]=row["grade"]
            if row.get("footing_mode"): footing["mode"]=row["footing_mode"]
            if row.get("use_shear_lug"): design["baseplate"]["use_shear_lug"]=row["use_shear_lug"].lower() in {"yes","true","1"}
            for k,v in {"B_pad_m":"B_m","L_pad_m":"L_m","h_pad_m":"h_m","q_allow_kpa":"q_allow_kpa","gwt_depth_m":"gwt_depth_m"}.items():
                if row.get(k) not in (None,""): footing[v]=float(row[k])
            inp["pipe_loads"]=None
            projects.append(p)
        except (KeyError,TypeError,ValueError) as ex:
            projects.append({"tag":tag,"parse_error":f"CSV row {index}: {ex}"})
    return projects
