"""Explicit symmetric perimeter starter-bar elastic tension screen.
No anchorage/development claim, no full nonlinear RC interaction.
"""
import math
def starter_screen(b,spec,fy,N_tension,Mx,Mz):
    keys={"count","diameter_mm","cover_mm","link_mm"}
    if not isinstance(spec,dict) or not keys<=set(spec)<=keys|{"development"} or spec["count"] not in (4,8,12):
        raise ValueError("Starter layout requires 4/8/12 perimeter bars, diameter, cover, link")
    count=spec["count"];dia,cover,link=(spec[k] for k in ("diameter_mm","cover_mm","link_mm"))
    if not all(isinstance(x,(int,float)) and math.isfinite(x) and x>0 for x in (dia,cover,link)):raise ValueError("Invalid starter geometry")
    r=b/2-cover-link-dia/2;n=int(count/4)
    if 2*r/n<=dia:raise ValueError("Starter bars overlap or do not fit pedestal")
    steps=[-r+j*2*r/n for j in range(n)]
    pts=[(x,-r) for x in steps]+[(r,x) for x in steps]+[(-x,r) for x in steps]+[(-r,-x) for x in steps]
    a=math.pi*dia**2/4;As=count*a;I=a*sum(x*x for x,y in pts)
    stresses=[N_tension*1000/As+Mx*1e6*y/I-Mz*1e6*x/I for x,y in pts]
    return {"area_mm2":As,"effective_depth_mm":b/2+r,"bar_centres_mm":pts,"max_elastic_tension_mpa":max(0.,max(stresses)),
        "elastic_bar_tension_ur":max(0.,max(stresses))/(.87*fy),"basis":"Elastic tension-only demand screen; verify anchorage, links and RC section interaction"}
