"""CSV schedule to common project schema. Template supplies editable project settings."""
import copy
import csv
import io
import math
from core.frame_topology import SUPPORT_TYPES

_TEXT=("support_type","post_section","beam_section","brace_section")
_NUM=("height_m","width_m","fy_vertical_kn","fz_friction_kn","fx_lateral_kn","fy_hydrotest_kn","fx_seismic_kn","load_offset_ratio","brace_offset_m")
_BOOL=("use_knee_brace","rotate_post_90","include_self_weight","tpost_eccentric")
_FOOT={"B_pad_m":"B_m","L_pad_m":"L_m","h_pad_m":"h_m","q_allow_kpa":"q_allow_kpa","gwt_depth_m":"gwt_depth_m"}
_ALLOWED=set(_TEXT+_NUM+_BOOL+tuple(_FOOT)+("support_tag","grade","footing_mode","use_shear_lug","combined_overhang_m"))

def _boolean(raw,key):
    value=raw.strip().lower()
    if value in {"yes","true","1","y"}: return True
    if value in {"no","false","0","n"}: return False
    raise ValueError(f"{key}: expected explicit boolean")

def projects_from_csv(csv_text,template):
    reader=csv.DictReader(io.StringIO(csv_text))
    required={"support_type","height_m","width_m","beam_section","fy_vertical_kn"}
    if not required.issubset(reader.fieldnames or []):
        raise ValueError("CSV missing columns: "+", ".join(sorted(required-set(reader.fieldnames or []))))
    if len(set(reader.fieldnames or []))!=len(reader.fieldnames or []): raise ValueError("Duplicate CSV column")
    projects=[]
    for index,row in enumerate(reader,2):
        tag=row.get("support_tag") or f"Row {index}"
        if not any(v and str(v).strip() for v in row.values()): continue
        p=copy.deepcopy(template);p.update(tag=tag,command="design",report=False)
        try:
            if None in row: raise ValueError("Unexpected extra CSV values")
            blank=[k for k in sorted(required) if not str(row.get(k) or "").strip()]
            if blank: raise ValueError("Required blank fields: "+", ".join(blank))
            unknown=[k for k,v in row.items() if k not in _ALLOWED and str(v or "").strip()]
            if unknown: raise ValueError("Unsupported populated CSV columns/units: "+", ".join(unknown))
            inp=p["input"];design=p["design"];footing=design["footing"]
            for k in _TEXT:
                if row.get(k): inp[k]=row[k].strip()
            for k in _NUM:
                if str(row.get(k) or "").strip():
                    v=float(row[k]);
                    if not math.isfinite(v): raise ValueError(f"{k} nonfinite")
                    inp[k]=v
            if inp["support_type"] not in SUPPORT_TYPES: raise ValueError("Unknown support type")
            for k in _BOOL:
                if str(row.get(k) or "").strip(): inp[k]=_boolean(row[k],k)
            if row.get("grade"): design["grade"]=row["grade"]
            if str(row.get("footing_mode") or "").strip():
                raw_mode=row["footing_mode"].strip().casefold()
                modes={"isolated pads":"Isolated Pads","combined strip":"Combined Strip"}
                if raw_mode not in modes: raise ValueError("footing_mode must be Isolated Pads or Combined Strip")
                footing["mode"]=modes[raw_mode]
            if str(row.get("use_shear_lug") or "").strip(): design["baseplate"]["use_shear_lug"]=_boolean(row["use_shear_lug"],"use_shear_lug")
            for k,v in _FOOT.items():
                if str(row.get(k) or "").strip():
                    value=float(row[k])
                    if not math.isfinite(value): raise ValueError(f"{k} nonfinite")
                    footing[v]=value
            # The legacy interactive field L_m is explicitly labelled overhang
            # for a combined strip. A CSV column named L_pad_m is not that field.
            if inp["support_type"]=="Goalpost" and footing.get("mode")=="Combined Strip":
                raw=str(row.get("combined_overhang_m") or "").strip()
                value=float(raw) if raw else None
                if value is not None and (not math.isfinite(value) or value<=0):
                    raise ValueError("combined_overhang_m must be finite and positive")
                footing["combined_overhang_m"]=value
            elif str(row.get("combined_overhang_m") or "").strip():
                raise ValueError("combined_overhang_m is only for a Goalpost Combined Strip")
            inp["pipe_loads"]=None
            projects.append(p)
        except (KeyError,TypeError,ValueError) as ex:
            projects.append({"tag":tag,"parse_error":f"CSV row {index}: {ex}"})
    return projects
