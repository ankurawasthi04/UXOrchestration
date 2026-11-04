from datetime import datetime,timezone
from contextlib import nullcontext
import pytest
from app.services.provider_throttle import ProviderGate,retry_delay,bucket
from app.settings import settings

def test_shared_bucket_is_stable_and_does_not_contain_credentials():
    assert bucket('https://provider/a','secret')==bucket('https://provider/a','secret')
    assert bucket('https://provider/a','secret')!=bucket('https://provider/a','other')
    assert 'secret' not in bucket('https://provider/a','secret')

def test_retry_after_supports_seconds_dates_and_invalid_values():
    assert retry_delay('120')==120
    assert retry_delay('Sat, 10 Oct 2026 12:02:00 GMT',datetime(2026,10,10,12,tzinfo=timezone.utc))==120
    assert retry_delay('invalid')==10
    assert retry_delay('-5')==1
    assert retry_delay('999999')==3600

def test_gate_releases_lease_after_provider_exception(monkeypatch):
    class Client:
        released=[]
        def eval(self,*args):return 0
        def zrem(self,key,token):self.released.append(token)
    client=Client();gate=ProviderGate('endpoint','key',client)
    with pytest.raises(ValueError):
        with gate.slot(30):raise ValueError('provider failure')
    assert len(client.released)==1

def test_wait_is_cancellable_before_provider_call(monkeypatch):
    from app.services import provider_throttle as module
    from app.services.run_control import RunStopped
    class Client:
        def eval(self,*args):raise AssertionError('Must stop before admission')
        def zrem(self,*args):pass
    def stopped(*args):raise RunStopped('CANCELLED','cancelled')
    monkeypatch.setattr(module,'checkpoint',stopped)
    with pytest.raises(RunStopped):
        with ProviderGate('endpoint','key',Client()).slot(30):raise AssertionError('paid request')
