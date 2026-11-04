"""Shared provider admission and cooldown; no credentials stored in Redis."""
import hashlib
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import redis
from app.settings import settings
from app.services.run_control import checkpoint

ADMIT = '''
local t=redis.call('TIME'); local now=t[1]*1000+math.floor(t[2]/1000)
redis.call('ZREMRANGEBYSCORE',KEYS[1],'-inf',now)
local next=tonumber(redis.call('GET',KEYS[2]) or '0')
if next>now then return next-now end
if redis.call('ZCARD',KEYS[1])>=tonumber(ARGV[2]) then return 250 end
redis.call('ZADD',KEYS[1],now+tonumber(ARGV[3]),ARGV[1])
redis.call('PEXPIRE',KEYS[1],tonumber(ARGV[3])+1000)
redis.call('SET',KEYS[2],now+tonumber(ARGV[4]),'PX',tonumber(ARGV[4])+1000)
return 0
'''
COOLDOWN = '''
local t=redis.call('TIME'); local now=t[1]*1000+math.floor(t[2]/1000)
local untilTime=now+tonumber(ARGV[1]); local old=tonumber(redis.call('GET',KEYS[1]) or '0')
if untilTime>old then redis.call('SET',KEYS[1],untilTime,'PX',tonumber(ARGV[1])+1000) end
return 1
'''

def bucket(endpoint,credential):
    return 'ux:provider:'+hashlib.sha256((endpoint+'\0'+credential).encode()).hexdigest()

def retry_delay(value,now=None):
    try:return max(1,min(3600,float(value)))
    except (ValueError,TypeError):
        try:return max(1,min(3600,(parsedate_to_datetime(value)-(now or datetime.now(timezone.utc))).total_seconds()))
        except (ValueError,TypeError,OverflowError):return 10

class ProviderGate:
    def __init__(self,endpoint,credential,client=None):
        self.key=bucket(endpoint,credential)
        self.client=client or redis.Redis.from_url(settings.redis_url,socket_timeout=5,socket_connect_timeout=5)
    def cooldown(self,seconds):
        self.client.eval(COOLDOWN,1,self.key+':next',int(seconds*1000))
    @contextmanager
    def slot(self,read_timeout):
        token=uuid.uuid4().hex;deadline=time.monotonic()+settings.provider_wait_seconds;admitted=False
        try:
            while True:
                checkpoint('Waiting for provider capacity')
                delay=self.client.eval(ADMIT,2,self.key+':leases',self.key+':next',token,
                    settings.provider_max_concurrency,int((read_timeout+120)*1000),int(settings.provider_min_interval_seconds*1000))
                if not delay:admitted=True;break
                if time.monotonic()>=deadline:raise RuntimeError('Provider capacity wait limit reached; retry this run after the shared cooldown.')
                time.sleep(min(1,float(delay)/1000))
            yield
        finally:
            if admitted:self.client.zrem(self.key+':leases',token)
