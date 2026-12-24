"""One canonical semantic hash for independent source-declared member checks.

Declaration records do not change geometry, actions or material. Omit only
the explicit scoped-check namespaces, never arbitrary design options.
"""
from dataclasses import replace
from core.workbench_schema import compute_model_hashes

BINDING_NAMESPACES=frozenset(("us_h_bindings","us_g2_bindings","us_member_bindings","us_aci_breakout_bindings","us_aci_base_bindings","us_aci_foundation_bindings","us_aci_sleeper_bindings"))

def member_basis_sha(model):
    return compute_model_hashes(replace(model,design_opts={k:v for k,v in model.design_opts.items() if k not in BINDING_NAMESPACES}))["canonical_sha256"]
