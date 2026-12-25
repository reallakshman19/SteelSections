"""Engineering screening status, independent of UI and legacy booleans.

FAIL requires an evaluated failing criterion. Incomplete coverage is REVIEW
or NOT_EVALUATED; it is not a physical failure or an affirmative check.
No change to numerical demand, residual or acceptance tolerances.
"""
from __future__ import annotations
import math
from numbers import Real

SCHEMA="steel-sections/engineering-status/v1"
VALID=("PASS","FAIL","REVIEW","NOT_EVALUATED","ERROR")

def finite(value):
    return isinstance(value,Real) and not isinstance(value,bool) and math.isfinite(value)

def normalized(value):
    return value if value in VALID else "NOT_EVALUATED"

def aggregate(statuses):
    statuses=[normalized(x) for x in statuses]
    if not statuses:return "NOT_EVALUATED"
    for s in ("FAIL","ERROR","NOT_EVALUATED","REVIEW"):
        if s in statuses:return s
    return "PASS"

def deflection_check(peak,limit_mm):
    measured=peak.get("max_mm")
    complete=not bool(peak.get("coverage"))
    evaluable=finite(measured) and finite(limit_mm) and limit_mm>0.
    exceeds=measured>limit_mm if evaluable else None
    if not evaluable:
        status="NOT_EVALUATED";reason="A finite observed peak and positive declared limit are required."
    elif exceeds:
        status="FAIL";reason="Observed displacement exceeds the declared limit; incomplete continuous coverage does not erase an observed exceedance."
    elif not complete:
        status="REVIEW";reason="Reported discrete displacement is within the limit, but continuous member-field coverage is incomplete; no affirmative deflection pass."
    else:
        status="PASS";reason="Evaluated continuous linear displacement recovery is within the declared screening limit."
    return {"status":status,"coverage_complete":complete and evaluable,"coverage":peak.get("coverage") or ("CONTINUOUS_LINEAR" if evaluable else "NOT_EVALUATED"),
            "max_mm":float(measured) if finite(measured) else None,"limit_mm":float(limit_mm) if finite(limit_mm) else None,
            "observed_exceeds_limit":exceeds,"basis":peak.get("basis"),"withheld_member_ids":peak.get("withheld_member_ids",[]),
            "reason":reason}

def combined_serviceability_receipt(absolute, spans, combined_status):
    """A verified exceedance and incomplete physical-span coverage can coexist.
    A failing span must not hide another explicitly held span.
    This adds coverage semantics only; the existing A1 status remains authoritative.
    """
    rows=spans.get("spans",[])
    span_complete=bool(rows) and all(
        row.get("status") in ("PASS","FAIL") and bool(row.get("cases")) and
        all(c.get("coverage")=="CONTINUOUS" and c.get("status") in ("PASS","FAIL") for c in row["cases"].values())
        for row in rows)
    return {**absolute,"status":combined_status,
        "coverage_complete":bool(absolute["coverage_complete"] and span_complete),
        "reason":"Combined absolute movement and relative physical-span serviceability: "+combined_status+
           "; absolute "+absolute["status"]+"; physical spans "+spans["status"]+".",
        "basis":"Combined absolute displacement and member-relative physical-span serviceability; separate receipts retained."}


def compatibility_defl_ok(check):
    return True if check["status"]=="PASS" else False if check["status"]=="FAIL" else None

def balance_status(force_status,moment_status):
    return aggregate((force_status,moment_status))

def equilibrium_summary(by_combo,expected=()):
    names=list(dict.fromkeys([*expected,*by_combo]))
    rows={}
    for name in names:
        row=by_combo.get(name,{})
        status=normalized(row.get("status"))
        force=normalized(row.get("force_status",status))
        moment=normalized(row.get("moment_status",status))
        # A declared physical failure remains FAIL even if another component
        # is incomplete. Unknown/missing states cannot manufacture a pass.
        combined=aggregate((status,force,moment))
        rows[name]={"status":combined,"force_status":force,"moment_status":moment}
    counts={s:sum(v["status"]==s for v in rows.values()) for s in VALID}
    def max_evaluated(key,domain):
        values=[float(by_combo[n][key]) for n,r in rows.items()
                if r[domain] in ("PASS","FAIL") and finite(by_combo.get(n,{}).get(key))]
        return max(values,default=None)
    return {"status":aggregate(r["status"] for r in rows.values()),"coverage_complete":bool(rows) and all(r["force_status"] in ("PASS","FAIL") and r["moment_status"] in ("PASS","FAIL") for r in rows.values()),
            "combination_count":len(rows),"counts":counts,"by_combo":rows,
            "max_evaluated_force_norm_kn":max_evaluated("force_norm_kn","force_status"),
            "max_evaluated_moment_norm_knm":max_evaluated("moment_norm_knm","moment_status")}

def engineering_status(peak,limit_mm,by_combo,expected=()):
    return {"schema":SCHEMA,"deflection":deflection_check(peak,limit_mm),"equilibrium":equilibrium_summary(by_combo,expected)}
