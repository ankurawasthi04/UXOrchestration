from datetime import timedelta
from types import SimpleNamespace
import pytest
from app.services.run_control import budget_check,initial_ledger,utcnow,RunStopped
from app.services.authorization import can_access
from app.settings import settings

def test_usage_never_stops_paid_requests_even_with_historical_limits():
    ledger=initial_ledger();ledger['limits']={'requests':1,'tokens':100,'seconds':60}
    ledger.update(requests=10000,tokens_reserved=1000000000,started_at=(utcnow()-timedelta(days=10)).isoformat())
    budget_check(ledger,1000000000)
    assert initial_ledger()['usage_mode']=='REPORTING_ONLY'


def test_admin_cannot_cross_tenant(monkeypatch):
    monkeypatch.setattr(settings,'auth_mode','oidc')
    project=SimpleNamespace(created_by='alice',tenant_id='department-a')
    assert can_access(project,{'sub':'alice','tenant_id':'department-a'},{'builder'})
    assert not can_access(project,{'sub':'bob','tenant_id':'department-a'},{'builder'})
    assert can_access(project,{'sub':'bob','tenant_id':'department-a'},{'admin'})
    assert not can_access(project,{'sub':'alice','tenant_id':'department-b'},{'admin'})


