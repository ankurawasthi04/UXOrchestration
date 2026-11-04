"""Import only the supplied DBIM/GIGW source extraction; never label it certified."""
import json
from pathlib import Path
from app.models import KnowledgeBase, KnowledgeDocument, RuleSet, RuleVersion


def import_standards(db):
    root = Path(__file__).resolve().parents[1] / 'standards'
    payload = json.loads((root / 'rules.json').read_text())
    rule_set = db.query(RuleSet).filter_by(name='DBIM').first()
    if not rule_set:
        rule_set = RuleSet(name='DBIM', description='DBIM 3.0 and GIGW 3.0 from supplied PDFs; source extraction requiring manual verification')
        db.add(rule_set)
        db.flush()
    if not any(v.version == payload['version'] for v in rule_set.versions):
        db.add(RuleVersion(rule_set_id=rule_set.id, version=payload['version'], enabled=True, rules=payload['rules']))
    name = 'DBIM 3.0 and GIGW 3.0 source evidence'
    base = db.query(KnowledgeBase).filter_by(name=name).first()
    if not base:
        base = KnowledgeBase(name=name, scope='DBIM')
        db.add(base)
        db.flush()
        for page in json.loads((root / 'pages.json').read_text()):
            db.add(KnowledgeDocument(knowledge_base_id=base.id, title=page['label'], document_type='standard-evidence', content=page['text'], metadata_json={**page, 'rule_set_version': payload['version'], 'status':'ACTIVE'}))
    db.commit()
