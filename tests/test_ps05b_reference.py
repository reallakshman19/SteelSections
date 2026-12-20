from ps05b_frame_reference import run

def test_independent_frame_assembly_all_ten_models(tmp_path):
    r=run(tmp_path)
    assert len(r)==10 and sum(c["combinations"] for c in r)==80
    assert all(c["staad"]=="NOT_RUN" for c in r)
