"""Parse pipe-grid rows consistently, with explicit errors for partially filled rows."""
import math
from core.frame_topology import PipeLoad
def parse_pipe_rows(rows):
    def blank(v):
        return v is None or (isinstance(v,float) and math.isnan(v)) or str(v).strip()==""
    parsed=[]
    for i,row in enumerate(rows,1):
        if all(blank(v) for v in row.values()): continue
        try:
            if any(blank(row.get(k)) for k in ("offset_ratio","fy_vertical_kn")):
                raise ValueError("offset and vertical load required")
            nums={k:float(0 if blank(row.get(k)) else row[k]) for k in
                  ("offset_ratio","fy_vertical_kn","fz_friction_kn","fx_lateral_kn","fy_hydrotest_kn","fx_seismic_kn","eccentricity_y_m","eccentricity_z_m")}
            if not all(math.isfinite(v) for v in nums.values()) or not 0<=nums["offset_ratio"]<=1:
                raise ValueError("nonfinite force or offset outside [0,1]")
            parsed.append(PipeLoad(label=f"Pipe_{i}" if blank(row.get("label")) else str(row["label"]),**nums))
        except (TypeError,ValueError) as exc:
            raise ValueError(f"Pipe row {i}: {exc}") from exc
    return parsed
