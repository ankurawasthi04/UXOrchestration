import json
from concurrent.futures import ThreadPoolExecutor
from app.services.atomic_files import atomic_text

def test_concurrent_checkpoint_replacement_never_leaves_partial_json(tmp_path):
    target=tmp_path/'shared.json'
    def write(number):atomic_text(target,json.dumps({'number':number,'payload':'x'*20000}))
    with ThreadPoolExecutor(max_workers=8) as pool:list(pool.map(write,range(32)))
    result=json.loads(target.read_text());assert result['number'] in range(32) and len(result['payload'])==20000
    assert list(tmp_path.iterdir())==[target]
