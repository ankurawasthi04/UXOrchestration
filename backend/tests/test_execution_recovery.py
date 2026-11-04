from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

from app.models import RunStatus
from app.services.execution_api import execution_status
from app.services.run_control import utcnow


class FakeDB:
    def __init__(self, run, control):
        self.rows = {run.__class__: run}
        self.run = run
        self.control = control
        self.events = []
        self.commits = 0

    def get(self, model, identifier):
        return self.run if model.__name__ == 'Run' else self.control

    def add(self, value):
        self.events.append(value)

    def commit(self):
        self.commits += 1


def setup_run(cancel_requested):
    identifier = uuid4()
    run = SimpleNamespace(id=identifier, status=RunStatus.GENERATING, state={}, errors=[])
    control = SimpleNamespace(lease_token='expired-owner', lease_expires_at=utcnow()-timedelta(seconds=5),
                              cancel_requested=cancel_requested, ledger={'status':'CANCEL_REQUESTED' if cancel_requested else 'ACTIVE'})
    return run, control


def test_expired_cancelled_worker_lease_finalizes_run_and_preserves_state():
    run, control = setup_run(True)
    db = FakeDB(run, control)
    result = execution_status(run.id, db)

    assert result['run_status'] == 'FAILED'
    assert result['recoverable'] is False
    assert result['cancel_requested'] is False
    assert result['ledger']['status'] == 'CANCELLED'
    assert control.lease_token == '' and control.lease_expires_at is None
    assert run.state['execution_control']['status'] == 'CANCELLED'
    assert db.events[0].step_id == 'execution_stopped'
    assert db.commits == 1


def test_expired_non_cancelled_worker_is_recoverable_without_discarding_run():
    run, control = setup_run(False)
    db = FakeDB(run, control)
    result = execution_status(run.id, db)

    assert result['run_status'] == 'GENERATING'
    assert result['recoverable'] is True
    assert run.status == RunStatus.GENERATING
    assert db.commits == 0
