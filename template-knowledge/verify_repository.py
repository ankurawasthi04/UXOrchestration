"""Validate the offline corpus and exercise real planner selection without an LLM."""
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent/'backend'))
from app.services.template_knowledge import select_template_references


def verify(node_path=None):
    data=json.loads((ROOT/'repository.json').read_text(encoding='utf-8'))
    graph=json.loads((ROOT/'knowledge-graph.json').read_text(encoding='utf-8'))
    ids={n['id'] for n in graph['nodes']}
    assert len(ids)==len(graph['nodes'])
    assert all(e['source'] in ids and e['target'] in ids for e in graph['edges'])
    assert (ROOT/'repository.json').read_bytes()==(ROOT.parent/'backend/app/template_knowledge/repository.json').read_bytes()
    for capture in data['captures']:
        path=ROOT/'evidence'/capture['file']
        assert path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==capture['sha256']
    for record in data['sites']+data['pages']:
        assert not record.get('screenshot') or (ROOT/'evidence'/record['screenshot']).is_file()
    cases=[
        ('Scholarship scheme eligibility and benefits','scheme-discovery'),
        ('Apply for passport and track application','service-home'),
        ('Procurement tender notices and corrigendum','tender-list'),
        ('## Procurement and tender notices\nUsers browse records.','tender-list'),
        ('Press releases with news filters','news-list'),
        ('Science research mission details','research-detail'),
        ('Department gateway with departments','department-gateway'),
        ('Recruitment vacancies and careers','recruitment'),
        ('No scholarship schemes. Eligibility is not required. Public information website.','ministry-home'),
        ('Department: Scholarship Scheme Office\nPublic information website.','ministry-home'),
        ('','ministry-home'),
    ]
    benchmark=[]
    for text,expected in cases:
        actual=select_template_references(text,[{'title':'Home','route':'/'}],'DBIM')
        assert actual['primary_family']==expected, (text,actual['primary_family'],expected)
        benchmark.append({'requirements_fixture':text,'expected':expected,'selected':actual['primary_family'],
                          'confidence':actual['confidence'],'passed':True})
    assert select_template_references('Government scheme',[], 'STANDARD')=={}
    (ROOT/'selection-benchmark.json').write_text(json.dumps(benchmark,indent=2),encoding='utf-8')
    syntax='not run: Node path not supplied'
    if node_path:
        scripts=re.findall(r'<script>(.*?)</script>',(ROOT/'explorer.html').read_text(encoding='utf-8'),re.S)
        assert len(scripts)==1
        with tempfile.TemporaryDirectory(prefix='template-verification-') as folder:
            script=Path(folder)/'explorer.js'
            script.write_text(scripts[0],encoding='utf-8')
            subprocess.run([node_path,'--check',str(script)],check=True)
        syntax='passed'
    report={'repository_version':data['version'],'graph_nodes':len(ids),'graph_edges':len(graph['edges']),
            'graph_references':'passed','evidence_checksums':'passed','backend_bundle_matches_authoring_repository':True,
            'selection_fixtures':len(benchmark),'selection_benchmark':'passed','standard_mode_isolation':'passed',
            'explorer_javascript_syntax':syntax,
            'explorer_browser_validation':'not performed: in-app browser blocks local file protocol; no bypass attempted',
            'generation_scope':'Advisory model-generation context; no claim of complete production layouts or compliance.'}
    (ROOT/'verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    with zipfile.ZipFile(ROOT.parent/'government-template-knowledge.zip','w',zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(ROOT.rglob('*')):
            if path.is_file() and '__pycache__' not in path.parts:
                archive.write(path,path.relative_to(ROOT.parent))
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    verify(sys.argv[1] if len(sys.argv)>1 else None)
