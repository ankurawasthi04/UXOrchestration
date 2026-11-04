from app.schemas import ProjectUpdate
from app.models import UIMode
from app.main import project_run_snapshot
from types import SimpleNamespace
import uuid


def test_project_update_accepts_partial_project_details():
    payload = ProjectUpdate(
        name='Updated clinic portal',
        requirements='SRS: patient intake flow\n- login\n- dashboard\n- appointment booking',
        description='Updated project brief',
    )

    assert payload.name == 'Updated clinic portal'
    assert 'appointment booking' in payload.requirements
    assert payload.description == 'Updated project brief'


def test_run_snapshot_preserves_source_identity_and_edited_requirements():
    extraction_id=uuid.uuid4()
    project=SimpleNamespace(ui_mode=UIMode.STANDARD,requirements='Edited requirements overlay',
        source_extraction_id=extraction_id,name='Project',identity={},dbim_rule_set_version=None,
        knowledge_base_id=None)
    snapshot=project_run_snapshot(project,[uuid.UUID('00000000-0000-0000-0000-000000000001')])
    assert snapshot['source_extraction_id']==str(extraction_id)
    assert snapshot['requirements']=='Edited requirements overlay'
    assert snapshot['asset_ids']==['00000000-0000-0000-0000-000000000001']
