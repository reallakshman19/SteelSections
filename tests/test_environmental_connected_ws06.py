"""One actual 102-port connected environmental static witness in full regression.
Larger 300 and 1002-port native/browser matrices are separate qualification."""
import json
from ws06_connected_environmental import generate,verify
from core.solve_api import solve_json
def test_connected_environmental_102_ports(tmp_path):
    model,gen=generate(17,tmp_path)
    result=json.loads(solve_json(json.dumps(model)));receipt=verify(model,result)
    assert receipt["nodes"]==102 and receipt["members"]==166 and receipt["supports"]==34
    assert len(receipt["checks"])==4 and gen["wind_action_rows"]==332
