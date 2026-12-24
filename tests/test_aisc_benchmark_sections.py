"""Regression gate; actual CSV replay is opt-in because no source data is bundled."""
import hashlib,json,os,pathlib
import pytest
from core.aisc_benchmark_sections import manifest,read_benchmark_csv,validate_aisc_reference,from_source_values
from core.published_supplement import is_elastic_reference
from core.bs_sections import BS_SECTIONS
from core.engineering_db import validate_custom_section

def test_pin_and_scope_unchanged():
    m=manifest()
    assert len(m["row_sha256"])==13 and all(len(h)==64 for h in m["row_sha256"].values())
    assert len(BS_SECTIONS)==89
    assert is_elastic_reference("AISC-V16 | W16X40")
    assert not is_elastic_reference("UB 254x146x31")
    with pytest.raises(ValueError,match="hash mismatch"):read_benchmark_csv(b"not the source")
    with pytest.raises(ValueError,match="Invalid AISC source row"):validate_custom_section({"name":"AISC-V16 | W16X40"})

def test_fabricated_row_cannot_claim_source_identity():
    fake=["W","W16X40","W16X40"]+["1"]*(len(manifest()["source_fields"])-3)
    with pytest.raises(ValueError,match="altered"):from_source_values(fake)

def test_actual_csv_if_supplied():
    path=os.environ.get("AISC_BENCHMARK_CSV")
    if not path:pytest.skip("Authorised external CSV required; not bundled")
    records=read_benchmark_csv(pathlib.Path(path).read_bytes())
    assert len(records)==13
    for r in records:
        sec=validate_aisc_reference(r);assert sec.source==r["source"] and sec.u is None and sec.x is None
        bad={**r,"Ixx":r["Ixx"]*1.01}
        with pytest.raises(ValueError,match="Ixx"):validate_aisc_reference(bad)
        with pytest.raises(ValueError,match="schema"):validate_aisc_reference({**r,"u":1,"invented":0})
        bad={**r,"source_values":[*r["source_values"]]}
        bad["source_values"][4]="999"
        with pytest.raises(ValueError,match="altered"):validate_aisc_reference(bad)
    r=next(r for r in records if r["nominal_designation"]=="W16X40")
    assert r["Ixx"]==pytest.approx(518*.0254**4)
    assert r["A"]==pytest.approx(11.8*.0254**2)
    assert r["Zxx"]==pytest.approx(64.7*.0254**3) and r["Sxx"]==pytest.approx(73*.0254**3)

def test_synthetic_conversion_contract(monkeypatch):
    # Explicit synthetic test only: exercise numeric mapping without distributing
    # any of the actual source CSV. Production path uses immutable real manifest.
    from core import aisc_benchmark_sections as aisc
    m=manifest()
    names=m["source_fields"]
    values=["W","W-SYNTH","W-SYNTH"]+["2"]*(len(names)-3)
    values[names.index("Sx")]="3";values[names.index("Zx")]="5"
    digest=hashlib.sha256(json.dumps(values,separators=(",",":")).encode()).hexdigest()
    monkeypatch.setattr(aisc,"manifest",lambda:{**m,"row_sha256":{"W-SYNTH":digest}})
    r=aisc.from_source_values(values)
    sec=aisc.validate_aisc_reference(r)
    assert sec.Zxx==pytest.approx(3*.0254**3) and sec.Sxx==pytest.approx(5*.0254**3)
    assert sec.Ixx==pytest.approx(2*.0254**4) and sec.J==pytest.approx(2*.0254**4)
    assert sec.mass_kg_m==pytest.approx(2*.45359237/.3048)
    with pytest.raises(ValueError,match="mass_kg_m"):aisc.validate_aisc_reference({**r,"mass_kg_m":9})
