"""Explicit AMEC historical worksheet calculation basis.

This is a component-envelope reference, not a single equilibrium frame or
BS5950 resistance. It never changes section catalogue data or FEA settings.
Inputs: kN, m, kg/m, cm4, kNm, MPa; historical gravity divisor is explicit.
"""
from dataclasses import dataclass
from math import isfinite

@dataclass(frozen=True)
class LegacySection:
    label: str
    mass_kg_m: float
    ix_cm4: float
    iy_cm4: float
    moment_x_knm: float
    moment_y_knm: float
    axial_kn: float
    def validate(self):
        if not self.label or not all(type(v) in (int,float) and isfinite(v) and v>0 for k,v in vars(self).items() if k!="label"):
            raise ValueError("Supply positive historical section properties and capacity data")

@dataclass(frozen=True)
class LegacyInput:
    support_type: str
    span_m: float
    offset_m: float
    height_m: float
    vertical_kn: float
    horizontal_kn: float
    transverse_kn: float
    hydro_kn: float
    seismic_vertical_ratio: float
    seismic_horizontal_ratio: float
    elastic_modulus_mpa: float
    kg_per_kn: float
    beam: LegacySection
    post: LegacySection | None = None
    def validate(self):
        if self.support_type not in ("Cantilever","L-Type","T-Post","Goalpost","Inverted Goalpost"):
            raise ValueError("Unsupported legacy support")
        vals=[v for k,v in vars(self).items() if k not in ("support_type","beam","post")]
        if not all(type(v) in (int,float) and isfinite(v) and v>=0 for v in vals) or min(self.span_m,self.height_m,self.elastic_modulus_mpa,self.kg_per_kn)<=0 or not 0<=self.offset_m<=self.span_m:
            raise ValueError("Legacy envelope uses nonnegative magnitudes, explicit dimensions and unit basis")
        if self.support_type=="Cantilever" and self.span_m!=self.offset_m:
            raise ValueError("Legacy cantilever assumes tip load")
        if self.support_type in ("Goalpost","Inverted Goalpost") and self.offset_m>self.span_m/2:
            raise ValueError("Legacy portal worksheet assumes left-most critical load (offset <= half span)")
        self.beam.validate()
        if self.support_type!="Cantilever":
            if self.post is None:raise ValueError("Historical post data required")
            self.post.validate()

def from_dict(raw):
    d=dict(raw);d["beam"]=LegacySection(**d["beam"])
    if d.get("post") is not None:d["post"]=LegacySection(**d["post"])
    return LegacyInput(**d)

def evaluate_legacy_reference(x: LegacyInput):
    x.validate()
    V,H,T,Hy=x.vertical_kn,x.horizontal_kn,x.transverse_kn,x.hydro_kn
    L,a,h=x.span_m,x.offset_m,x.height_m
    ev,eh=x.seismic_vertical_ratio,x.seismic_horizontal_ratio
    b,p=x.beam,x.post
    wb=b.mass_kg_m*L/x.kg_per_kn
    wp=p.mass_kg_m*h/x.kg_per_kn if p else 0.
    E=x.elastic_modulus_mpa*1000  # kN/m²
    cells={}; checks=[];warnings=[]
    def put(names,values):
        cells.update(zip(names.split(),values))
    def delta(F,l,I,den=3):return 1000*F*l**3/(den*E*I*1e-8)
    def rotation_delta(M,l,I):return 1000*M*l*l/(2*E*I*1e-8)
    def ratio(M,m,N,s,rot=False):
        C,D=(s.moment_y_knm,s.moment_x_knm) if rot else (s.moment_x_knm,s.moment_y_knm)
        return M/C+m/D+N/s.axial_kn
    def check(label,cell,flag,value,limit=1.,strict=False):
        cells[cell]=value
        okay=value<limit if strict else value<=limit
        cells[flag]="OK" if okay else "FAIL"
        checks.append({"quantity":label,"cell":cell,"flag_cell":flag,"value":value,"limit":limit,"status":cells[flag]})
    def moment(names,ur,flag,M,m,N,s,rot=False,label="combined legacy utilization"):
        put(names,(M,m,N));check(label,ur,flag,ratio(M,m,N,s,rot))
    if x.support_type=="Cantilever":
        put("L13 N13 E15 H19 J19 L19 J31 H39 J39 L39",(b.ix_cm4,b.iy_cm4,wb*x.kg_per_kn,b.moment_x_knm,b.moment_y_knm,b.axial_kn,b.moment_x_knm,b.moment_x_knm,b.moment_y_knm,b.axial_kn))
        M=(V+wb/2)*L
        moment("H18 J18 L18","M18","N18",M,H*L,T,b)
        check("vertical deflection mm","L23","N23",delta(V+wb/4,L,b.ix_cm4),L*1000/360)
        check("horizontal deflection mm","L26","N26",delta(H,L,b.iy_cm4),L*1000/360)
        cells["J30"]=(Hy+wb/2)*L
        check("hydro bending utilization","L30","N30",cells["J30"]/b.moment_x_knm)
        moment("H38 J38 L38","M38","N38",M*(1+ev),V*eh*L,T*eh,b)
        check("seismic vertical deflection mm","L43","N43",delta((V+wb/4)*(1+ev),L,b.ix_cm4),L*1000/360,True)
        check("seismic horizontal deflection mm","L46","N46",delta(V*eh,L,b.iy_cm4),L*1000/360,True)
        warnings+=["Tip self-weight deflection uses historical quarter-weight approximation; equal-angle leg inertias ignore product-of-inertia coupling."]
    elif x.support_type in ("L-Type","T-Post"):
        put("N13 Q13 E15 N21 Q21 E16 E17 H19 K19 N19 I28 L28 N28 I31 L31 N31 L55 N55 H64 K64 N64 H70 K70 N70 H76 K76 N76",
            (b.ix_cm4,b.iy_cm4,wb*x.kg_per_kn,p.ix_cm4,p.iy_cm4,wp*x.kg_per_kn,(wb+wp)*x.kg_per_kn,b.moment_x_knm,b.moment_y_knm,b.axial_kn,p.moment_x_knm,p.moment_y_knm,p.axial_kn,p.moment_y_knm,p.moment_x_knm,p.axial_kn,b.moment_x_knm,p.axial_kn,b.moment_x_knm,b.moment_y_knm,b.axial_kn,p.moment_x_knm,p.moment_y_knm,p.axial_kn,p.moment_y_knm,p.moment_x_knm,p.axial_kn))
        M=V*a+wb*L/2; PM=M+T*h; N=V+wb+wp
        moment("H18 K18 N18","P18","Q18",M,H*a,T,b)
        moment("I27 L27 N27","P27","Q27",PM,H*h,N,p)
        moment("I30 L30 N30","P30","Q30",PM,H*h,N,p,True)
        for cell,flag,F,l,I,den in (("N34","Q34",V+wb,a,b.ix_cm4,3),("N37","Q37",H,a,b.iy_cm4,3)):
            check("arm deflection mm",cell,flag,delta(F,l,I,den),L*10)
        for row,I1,I2 in ((40,p.iy_cm4,p.ix_cm4),(46,p.ix_cm4,p.iy_cm4)):
            check("post horizontal deflection mm",f"P{row}",f"Q{row}",delta(H,h,I1),h*10,True)
            check("post transverse deflection mm",f"P{row+3}",f"Q{row+3}",delta(T,h,I2)+rotation_delta((V+wb)*a,h,I2),h*10,True)
        put("L54 N54",(Hy*a+wb*L/2,Hy+wb+wp));check("hydro arm bending utilization","P54","Q54",cells["L54"]/b.moment_x_knm)
        moment("H63 K63 N63","P63","Q63",M*(1+ev),(V+wb)*eh*a,(V+wb)*eh,b)
        SM=(V+wb+wp)*h*eh+M*(1+ev); sm=(V+wb+wp/2)*h*eh; sn=N*(1+ev)
        moment("H69 K69 N69","P69","Q69",SM,sm,sn,p)
        moment("H75 K75 N75","P75","Q75",SM,sm,sn,p,True)
        check("seismic arm vertical deflection mm","N80","Q80",delta((V+wb)*(1+ev),a,b.ix_cm4),L*10)
        check("seismic arm horizontal deflection mm","N83","Q83",delta((V+wb)*eh,a,b.iy_cm4),L*10)
        for row,I in ((86,p.iy_cm4),(89,p.ix_cm4),(92,p.ix_cm4),(95,p.iy_cm4)):
            check("seismic post deflection mm",f"N{row}",f"Q{row}",delta((V+wb+wp/2)*eh,h,I),h*10,True)
        warnings += ["Historical L/T case-2 flags Q30 and Q75 referenced case 1; Q86/89/92/95 referenced wrong column. Flags corrected independently; numeric references retained.","One loaded arm only; no post torsion in worksheet capacity checks. Historical hydro check excludes post UR despite showing axial load."]
    else:
        r1=V*(L-a)/L+wb/2; r_h=Hy*(L-a)/L+wb/2
        put("N13 Q13 E15 E16 E17 E18 N22 Q22 J19 L19 N19 J29 L29 N29 J32 L32 N32 N57 J65 L65 N65 J71 L71 N71 J74 L74 N74",
            (b.ix_cm4,b.iy_cm4,wb*x.kg_per_kn,wp*x.kg_per_kn,wp*x.kg_per_kn,(wb+2*wp)*x.kg_per_kn,p.ix_cm4,p.iy_cm4,b.moment_x_knm,b.moment_y_knm,b.axial_kn,p.moment_x_knm,p.moment_y_knm,p.axial_kn,p.moment_y_knm,p.moment_x_knm,p.axial_kn,b.moment_x_knm,b.moment_x_knm,b.moment_y_knm,b.axial_kn,p.moment_x_knm,p.moment_y_knm,p.axial_kn,p.moment_y_knm,p.moment_x_knm,p.axial_kn))
        put("B29 B30" if x.support_type=="Goalpost" else "C21 C22",(r1,r_h))
        moment("J18 L18 N18","P18","Q18",r1*a+T*h/2,H*L/4,T,b)
        fixed_end=V*a*(L-a)**2/L**2;pm=T*h/2+fixed_end; pn=r1+T*h/L; sm=H*(L-a)/L*h
        moment("J28 L28 N28","P28","Q28",pm,sm,pn,p)
        moment("J31 L31 N31","P31","Q31",pm,sm,pn,p,True)
        check("beam vertical deflection mm","N35","Q35",delta(V+wb,L,b.ix_cm4,48),L*1000/360)
        check("beam horizontal deflection mm","N38","Q38",delta(H,L,b.iy_cm4,48),L*1000/360)
        for row,F,I in ((41,H*(L-a)/L,p.iy_cm4),(44,T/2,p.ix_cm4),(47,H*(L-a)/L,p.ix_cm4),(50,T/2,p.iy_cm4)):
            check("post deflection mm",f"N{row}",f"Q{row}",delta(F,h,I),h*1000/360,True)
        cells["N56"]=r_h*a;check("hydro beam utilization","P56","Q56",cells["N56"]/b.moment_x_knm)
        moment("J64 L64 N64","P64","Q64",r1*a*(1+ev)+V/2*eh*h,(V+wb/2)*eh*L/4,(V+wb)*eh,b)
        SM=(V+wb)/2*eh*h+fixed_end*(1+ev);sm=(V+wb+wp)*(L-a)/L*eh*h;sn=r1*(1+ev)+(V+wb+wp)*eh*h/L
        moment("J70 L70 N70","P70","Q70",SM,sm,sn,p)
        moment("J73 L73 N73","P73","Q73",SM,sm,sn,p,True)
        check("seismic beam vertical deflection mm","N78","Q78",delta((V+wb)*(1+ev),L,b.ix_cm4,48),L*1000/360)
        check("seismic beam horizontal deflection mm","N81","Q81",delta((V+wb)*eh,L,b.iy_cm4,48),L*1000/360)
        for row,F,I in ((84,V*(L-a)/L+(wb+2*wp)/2,p.iy_cm4),(87,(V+wb+2*wp)/2,p.ix_cm4),(90,V*(L-a)/L+(wb+2*wp)/2,p.ix_cm4),(93,(V+wb+2*wp)/2,p.iy_cm4)):
            check("seismic post deflection mm",f"N{row}",f"Q{row}",delta(F*eh,h,I),h*1000/360,True)
        warnings += ["Portal historical beam uses simple-span reaction, half-shear cantilever moment and centred deflection approximation; post uses fixed-fixed beam end moment. Mutually different component idealizations, not a single frame. Inverted reference magnitudes are not signed hanger/anchor forces.","Q31 case-2 flag corrected."]
    return {"basis":"Historical workbook component-envelope comparison only; no design status credit", "support_type":x.support_type,"cells":cells,"checks":checks,"warnings":warnings}
