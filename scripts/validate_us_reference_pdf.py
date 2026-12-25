"""Replay exact public manufacturer source rows, no PDF or AISC DB redistributed.

Usage: python scripts/validate_us_reference_pdf.py <authorized downloaded PDF>
Requires pdftotext. Geometry and property pages paired by original nominal
designation and exact printed weight. Compare primary and independent rounded
metric values for all captured fields, never manufacture a missing property.
"""
import argparse,hashlib,json,re,subprocess
from pathlib import Path

def verify(pdf,registry):
    pdf=Path(pdf); doc=json.loads(Path(registry).read_text()); actual=hashlib.sha256(pdf.read_bytes()).hexdigest()
    rows=[]
    for r in doc['records']:
        assert actual==r['source_pdf_sha256'],'Exact source PDF changed'
        page=int(re.search(r'PDF pages (\d+)/',r['source_line'])[1])
        lines=subprocess.check_output(['pdftotext','-layout','-f',str(page),'-l',str(page+1),str(pdf),'-'],stderr=subprocess.DEVNULL).decode().split('\f')
        geom=[]
        for line in lines[0].splitlines():
            m=re.match(r'^\s*(W\d+)?\s*x\s+(\d+(?:\.\d+)?)\s{2,}(.*)$',line)
            if m:geom.append(m.groups())
        family=None;matches=[]
        for j in range(0,len(geom)-1,2):
            f,w,row=geom[j];family=f or family
            if family and family+'x'+w==r['nominal_designation']:
                matches.append((row,geom[j+1][2]))
        if len(matches)!=1:raise ValueError('Unresolved exact shape '+r['nominal_designation'])
        imp=r['source_unit_values']['imperial'];met=r['source_unit_values']['metric_printed']
        props=[re.split(r'\s{2,}',l.strip()) for l in lines[1].splitlines() if re.match(r'^\s*\d+(?:\.\d+)?\s{2,}\d[\d.,]*\s{2,}',l)]
        candidates=[j for j,p in enumerate(props[:-1]) if len(p)==14 and len(props[j+1])==14 and float(p[0])==imp['weight_lb_ft'] and float(props[j+1][0])==met['weight_kg_m']]
        if len(candidates)!=1:raise ValueError('Ambiguous properties '+r['nominal_designation'])
        j=candidates[0];p,q=props[j:j+2]
        for text,source,keys in [
            (matches[0][0],imp,['A_in2','d_in','tw_in',None,'bf_in','tf_in','kdes_in']),
            (matches[0][1],met,['A_mm2','d_mm','tw_mm',None,'bf_mm','tf_mm','kdes_mm'])]:
            cells=re.split(r'\s{2,}',text.strip())
            for k,v in zip(keys,cells):
                if k and float(v)!=source[k]:raise ValueError((r['nominal_designation'],k,v,source[k]))
        ik=['weight_lb_ft','Ix_in4','Sx_in3','rx_in','Zx_in3','Iy_in4','Sy_in3','ry_in','Zy_in3','rts_in','ho_in','J_in4','Cw_in6']
        mk=['weight_kg_m','Ix_million_mm4','Sx_thousand_mm3','rx_mm','Zx_thousand_mm3','Iy_million_mm4','Sy_thousand_mm3','ry_mm','Zy_thousand_mm3','rts_mm','ho_mm','J_thousand_mm4','Cw_billion_mm6']
        for key,val in zip(ik,p):
            if float(val)!=imp[key]:raise ValueError((r['nominal_designation'],key,val,imp[key]))
        for key,val in zip(mk,q):
            if float(val)!=met[key]:raise ValueError((r['nominal_designation'],key,val,met[key]))
        rows.append({'designation':r['nominal_designation'],'pdf_pages':[page,page+1],'primary_fields':19,'metric_fields':19,'source_match':True})
    return {'pdf_sha256':actual,'source_matched_rows':len(rows),'fields_verified':len(rows)*38,'records':rows,'physical_product_qualification':False}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('pdf',type=Path);p.add_argument('--registry',type=Path,default=Path(__file__).resolve().parents[1]/'data/published_us_reference_r01.json');a=p.parse_args();print(json.dumps(verify(a.pdf,a.registry),indent=2))
