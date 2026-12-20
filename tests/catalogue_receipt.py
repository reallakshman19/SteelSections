import csv,math,sys
from core.bs_sections import BS_SECTIONS
w=csv.DictWriter(sys.stdout,fieldnames=["section","family","mass_density_relative_error","rxx_identity_relative_error","ryy_identity_relative_error","A_exact_CHS_relative_error","I_exact_CHS_relative_error","source_status","EA_geometric_vs_principal"])
w.writeheader()
for s in BS_SECTIONS.values():
    chs=s.section_type=="CHS"
    inner=s.D-2*s.t
    A=math.pi/4*(s.D**2-inner**2)
    I=math.pi/64*(s.D**4-inner**4)
    w.writerow(dict(section=s.name,family=s.section_type,mass_density_relative_error=s.mass_kg_m/(7850*s.A)-1,
        rxx_identity_relative_error=s.rxx/math.sqrt(s.Ixx/s.A)-1,ryy_identity_relative_error=s.ryy/math.sqrt(s.Iyy/s.A)-1,
        A_exact_CHS_relative_error=s.A/A-1 if chs else "",I_exact_CHS_relative_error=s.Ixx/I-1 if chs else "",
        source_status="Original v5; SCI P363/vendor row not independently reconciled",
        EA_geometric_vs_principal="Inconsistent ryy vs Iyy/A; source principal inertia required" if s.section_type=="EA" else ""))
