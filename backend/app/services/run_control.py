"""Persistent cancellation, resource reservations and exclusive worker leases."""
import contextvars
import functools
import json
import uuid
from datetime import datetime,timedelta,timezone
from pathlib import Path

from app.database import SessionLocal
from app.models import Run,RunControl,RunEvent,RunStatus
from app.settings import settings

CURRENT=contextvars.ContextVar('run_execution',default=None)
ACTIVE={s.value for s in RunStatus}-{'FAILED','FAILED_REVIEW','COMPLETED','WAITING_FOR_APPROVAL'}


class RunStopped(RuntimeError):
    def __init__(self,reason,message):super().__init__(message);self.reason=reason


def utcnow():return datetime.now(timezone.utc)


def budget_check(ledger,reservation=0,now=None):
    """Compatibility checkpoint: usage is observational, never a run cutoff.

    Existing ledgers may contain historic limits; they are not enforced.
    Cancellation and exclusive-worker leases remain checked by Execution.
    """
    return None


def initial_ledger():
    return {'status':'QUEUED','started_at':utcnow().isoformat(),'requests':0,'tokens_reserved':0,'tokens_reported':0,
            'limits':{'requests':None,'tokens':None,'seconds':None},'usage_mode':'REPORTING_ONLY',
            'reservation_basis':'UTF-8 prompt bytes + maximum output tokens; unknown failed-call usage retains its full reservation.'}


def start_ledger(ledger):
    result=dict(ledger)
    if result.get('attempts',0)==0:
        result['queued_at']=result['started_at']
        result['started_at']=utcnow().isoformat()
    return {**result,'status':'ACTIVE','attempts':result.get('attempts',0)+1,'heartbeat_at':utcnow().isoformat()}


class Execution:
    def __init__(self,identifier,token,project_id):self.id=identifier;self.token=token;self.project_id=project_id
    def update(self,stage=None,reservation=0,usage=None,attempt=None):
        with SessionLocal() as db:
            row=db.query(RunControl).filter_by(run_id=self.id).with_for_update().one()
            if row.lease_token!=self.token:raise RunStopped('LEASE_LOST','Another recovery attempt owns this run; this worker stops.')
            reporting=usage is not None or attempt is not None
            if row.cancel_requested and not reporting:raise RunStopped('CANCELLED','Cancelled by user; previous published output is preserved.')
            ledger=dict(row.ledger)
            # A response already consumed tokens. Record it even when a time
            # limit/cancellation arrived during the request; the next work
            # checkpoint still stops further requests and publication.
            if not reporting:budget_check(ledger,reservation)
            if attempt:
                ledger['model_calls']=(ledger.get('model_calls',[])+[attempt])[-1000:]
            if reservation:
                ledger['requests']=ledger.get('requests',0)+1
                ledger['tokens_reserved']=ledger.get('tokens_reserved',0)+reservation
            if usage:
                reported=usage.get('total_tokens') or (usage.get('prompt_tokens',usage.get('input_tokens',0))+usage.get('completion_tokens',usage.get('output_tokens',0)))
                if isinstance(reported,(int,float)) and reported>=0:ledger['tokens_reported']=ledger.get('tokens_reported',0)+int(reported)
                for field, alternate in (('prompt_tokens', 'input_tokens'), ('completion_tokens', 'output_tokens')):
                    value=usage.get(field,usage.get(alternate))
                    if isinstance(value,(int,float)) and value>=0:ledger[field]=ledger.get(field,0)+int(value)
            ledger.update(status='CANCEL_REQUESTED' if row.cancel_requested else 'ACTIVE',heartbeat_at=utcnow().isoformat())
            if stage:ledger['stage']=stage
            if attempt:
                result=str(attempt.get('status') or '')
                if result in ('TRUNCATED','TIMEOUT','CONNECTION_ERROR') or result.startswith(('HTTP_429','HTTP_5')):
                    task_stage=str(attempt.get('stage') or 'model request')
                    model=str(attempt.get('model') or 'Model')
                    if result=='TRUNCATED':
                        if task_stage=='screen-implementation':message=f'{model} reached its output cap for the full screen; the workflow is splitting it into smaller parts.'
                        elif task_stage=='screen-layout':message=f'{model} reached its output cap for the screen markup; the workflow is splitting it by section.'
                        elif task_stage=='screen-section':message=f'{model} reached its output cap for a screen section; the workflow is splitting that section further.'
                        elif task_stage in ('screen-styles','screen-behavior','screen-correction'):message=f'{model} returned a truncated response at the output cap during {task_stage}; the workflow is retrying only that part.'
                        else:message=f'{model} returned a truncated response during {task_stage}; the workflow is retrying or splitting the task.'
                    elif result=='TIMEOUT':
                        message=f'{model} timed out during {task_stage}; the workflow is retrying or splitting the task.'
                    elif result=='CONNECTION_ERROR':
                        message=f'Connection to the model provider failed during {task_stage}; the workflow is retrying.'
                    elif result.startswith('HTTP_429'):
                        message=f'The model provider rate-limited {task_stage}; the workflow is retrying.'
                    else:
                        message=f'The model provider returned a temporary server error during {task_stage}; the workflow is retrying.'
                    details={key:attempt[key] for key in ('stage','provider','model','status','seconds','max_output_tokens') if key in attempt}
                    db.add(RunEvent(run_id=self.id,step_id='model-retry',status='RETRYING',message=message,details=details))
            row.ledger=ledger;row.lease_expires_at=utcnow()+timedelta(seconds=settings.run_lease_seconds);db.commit()


def checkpoint(stage='checkpoint'):
    guard=CURRENT.get()
    if guard:guard.update(stage=stage)

def publication_fence(db,run_id):
    """Order final publication against stop/recovery in the same transaction."""
    guard=CURRENT.get()
    if not guard:return
    db.query(Run.id).filter_by(id=run_id).with_for_update().one()
    row=db.query(RunControl).filter_by(run_id=run_id).with_for_update().one()
    if row.lease_token!=guard.token:raise RunStopped('LEASE_LOST','Recovery owns this run; publication stopped.')
    if row.cancel_requested:raise RunStopped('CANCELLED','Cancelled before publication; previous output preserved.')
    budget_check(row.ledger)


def reserve_request(messages,max_tokens):
    guard=CURRENT.get()
    if guard:
        reservation=len(json.dumps(messages,ensure_ascii=False).encode('utf-8'))+max_tokens
        guard.update(stage='LLM request',reservation=reservation)


def ledger_counts():
    """Current request and token totals for this run (empty outside a run)."""
    guard=CURRENT.get()
    if not guard:return {}
    try:
        with SessionLocal() as db:
            row=db.get(RunControl,guard.id)
            ledger=(row.ledger if row else None) or {}
    except Exception:
        return {}
    return {key:ledger.get(key,0) for key in ('requests','tokens_reserved','tokens_reported','prompt_tokens','completion_tokens')}


def record_usage(usage):
    guard=CURRENT.get()
    if guard:guard.update(stage='LLM response',usage=usage)


def record_attempt(attempt):
    guard=CURRENT.get()
    if guard:guard.update(attempt=attempt)


def checkpoint_root(category):
    guard=CURRENT.get();root=Path(settings.workspace_root)
    return root/'project-checkpoints'/str(guard.project_id)/category if guard else root/category


def controlled_execution(function):
    @functools.wraps(function)
    def wrapped(run_id,*args,**kwargs):
        # Legacy refinement can invoke generation within the same owned execution.
        if CURRENT.get():return function(run_id,*args,**kwargs)
        identifier=uuid.UUID(run_id);token=uuid.uuid4().hex
        with SessionLocal() as db:
            run=db.query(Run).filter_by(id=identifier).with_for_update().first()
            if not run or run.status.value not in ACTIVE:return
            row=db.get(RunControl,identifier)
            if row and row.lease_expires_at and row.lease_expires_at>utcnow() and row.lease_token:return
            if row and row.cancel_requested:return
            if not row:row=RunControl(run_id=identifier,ledger=initial_ledger());db.add(row)
            ledger=start_ledger(row.ledger or initial_ledger())
            row.ledger=ledger;row.lease_token=token;row.lease_expires_at=utcnow()+timedelta(seconds=settings.run_lease_seconds)
            project_id=run.project_id;db.commit()
        context=CURRENT.set(Execution(identifier,token,project_id));stopped=None
        try:
            checkpoint('starting');return function(run_id,*args,**kwargs)
        except RunStopped as error:
            stopped=error
        finally:
            CURRENT.reset(context)
            with SessionLocal() as db:
                run=db.query(Run).filter_by(id=identifier).with_for_update().first()
                row=db.query(RunControl).filter_by(run_id=identifier).with_for_update().first()
                if row and run and row.lease_token==token:
                    state=dict(run.state);feedback=state.get('feedback_update')
                    if stopped or row.cancel_requested:
                        reason=stopped.reason if stopped else 'CANCELLED';message=str(stopped) if stopped else 'Cancelled by user'
                        if feedback:
                            run.status=RunStatus(feedback['restore_status']);state['feedback_update']={**feedback,'status':'FAILED','error':message}
                        else:run.status=RunStatus.FAILED;run.errors=[message]
                        state['execution_control']={'status':reason,'message':message};run.state=state
                        db.add(RunEvent(run_id=identifier,step_id='execution_stopped',status=reason,message=message,details={}))
                    else:reason='FINISHED'
                    row.ledger={**row.ledger,'status':reason,'finished_at':utcnow().isoformat()};row.lease_token='';row.lease_expires_at=None;db.commit()
    return wrapped
