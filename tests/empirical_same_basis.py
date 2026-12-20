"""Read five actual BIFF workbooks; compare typed closed-form reference output.
Run standalone: PYTHONPATH=. python tests/empirical_same_basis.py ORIGINALS CONVERTED OUTPUT.
Expected output is original spreadsheet cached cell, independently recalc'd by Calc.
"""
import hashlib,json,sys
from pathlib import Path
from dataclasses import asdict
import xlrd
from openpyxl import load_workbook
from core.empirical_reference import LegacyInput,LegacySection,evaluate_legacy_reference
from empirical_replay import CASES

def get_cell(s,cell):
    c=0;i=0
    while cell[i].isalpha():
        c=c*26+ord(cell[i])-64;i+=1
    return s.cell_value(int(cell[i:])-1,c-1)
def extract(path,typ):
    book=xlrd.open_workbook(path);s=book.sheet_by_index(0);d=book.sheet_by_name("section data")
    v=lambda c:get_cell(s,c)
    def section(cell):
        n=int(v(cell));name,ix,iy,_,_,_,mass,mx,my,ncap=d.row_values(n+1)[:10]
        return LegacySection(name,mass,ix,iy,mx,my,ncap)
    V,H,T,Hy=map(v,("B15","B16","B17","B14"))
    if typ=="Cantilever":L=a=v("C21");h=1.;ev,eh=v("C44"),v("C45");p=None
    elif typ in ("L-Type","T-Post"):
        L=v("B23");a=v("B26" if typ=="L-Type" else "B19");h=v("E24" if typ=="L-Type" else "E25")
        ev,eh=v("B60"),v("B61");p=section("J21")
    else:
        L=v("C23");a=v("B19" if typ=="Goalpost" else "B25");h=v("E24")
        ev,eh=v("B65"),v("B66");p=section("J22")
    return s,LegacyInput(typ,L,a,h,V,H,T,Hy,ev,eh,205000.,102.,section("J13"),p)

def campaign(originals,converted):
    cases=[]
    for typ,prefix in CASES:
        path=next(Path(originals).glob(prefix+"*.xls"))
        s,x=extract(path,typ);out=evaluate_legacy_reference(x)
        cv=Path(converted)/(path.stem+".xlsx");lo=load_workbook(cv,data_only=True,read_only=True).worksheets[0]
        rows=[]
        for cell,actual in out["cells"].items():
            expected=get_cell(s,cell);calc=lo[cell].value
            if isinstance(actual,(int,float)):
                absolute=abs(actual-expected);relative=absolute/abs(expected)*100 if expected else None
                passed=absolute<=max(1e-8,.1*abs(expected))
            else:
                absolute=relative=None;passed=actual==expected
            rows.append({"cell":cell,"original":expected,"recalculated":calc,"actual":actual,"abs_error":absolute,"error_pct":relative,"pass":passed})
        cases.append({"type":typ,"source":path.name,"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"input":asdict(x),"rows":rows,"reference":out})
    return cases

if __name__=="__main__":
    cases=campaign(*sys.argv[1:3]);Path(sys.argv[3]).write_text(json.dumps(cases,indent=2))
    for c in cases:
        numerical=[r for r in c["rows"] if r["abs_error"] is not None]
        print(c["type"],len(numerical),sum(r["pass"] for r in numerical),max(r["error_pct"] or 0 for r in numerical))
        for r in c["rows"]:
            if not r["pass"]:print(" DIFFERENCE",r)
