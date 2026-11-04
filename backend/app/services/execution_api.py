"""Run cancellation and same-run recovery without resetting paid-call counters."""
import uuid
from pathlib import Path
from fastapi import APIRouter,Depends,HTTPException
from redis import Redis
from rq import Queue
from app.database import get_db
from app.models import Project,Run,RunControl,RunEvent,RunStatus
from app.settings import settings
from app.services.run_control import ACTIVE,utcnow,initial_ledger

router=APIRouter(prefix='/api/v1/runs')

def reserve_project_slot(db,project_id,exclude_run=None):
    db.query(Project.id).filter_by(id=project_id).with_for_update().one()
    query=db.query(Run).filter(Run.project_id==project_id,Run.status.in_(ACTIVE))
    if exclude_run is not None:query=query.filter(Run.id!=exclude_run)
    if query.count()>=settings.project_active_run_limit:raise HTTPException(409,'Project active generation limit reached; wait or cancel an active run')


def new_operation(db,run):
    reserve_project_slot(db,run.project_id,run.id)
    row=db.query(RunControl).filter_by(run_id=run.id).with_for_update().first()
    if not row:row=RunControl(run_id=run.id,ledger=initial_ledger());db.add(row)
    elif row.lease_token and row.lease_expires_at and row.lease_expires_at>utcnow():raise HTTPException(409,'An execution still owns this run')
    row.cancel_requested=False;row.lease_token='';row.lease_expires_at=None
    row.ledger={**row.ledger,'started_at':utcnow().isoformat(),'status':'QUEUED'}


@router.get('/{run_id}/control')
def execution_status(run_id:uuid.UUID,db=Depends(get_db)):
    run=db.get(Run,run_id)
    if not run:raise HTTPException(404,'Run not found')
    row=db.get(RunControl,run_id)
    expired=bool(row and row.lease_token and row.lease_expires_at and row.lease_expires_at<=utcnow())
    if expired and row.cancel_requested and run.status.value in ACTIVE:
        # A worker can disappear after cancellation was requested, so its
        # finally block never gets a chance to close out the run. Finalize only
        # after the exclusive lease expires; an in-flight worker still owns it.
        recover_staged_feedback(run)
        feedback=run.state.get('feedback_update')
        message='Cancelled by user; the worker stopped before acknowledging cancellation.'
        if feedback:
            run.status=RunStatus(feedback['restore_status'])
            run.state={**run.state,'feedback_update':{**feedback,'status':'FAILED','error':message}}
        else:
            run.status=RunStatus.FAILED
            run.errors=[message]
        run.state={**run.state,'execution_control':{'status':'CANCELLED','message':message}}
        row.ledger={**row.ledger,'status':'CANCELLED','finished_at':utcnow().isoformat()}
        row.lease_token='';row.lease_expires_at=None
        db.add(RunEvent(run_id=run.id,step_id='execution_stopped',status='CANCELLED',message=message,details={}))
        db.commit()
        expired=False
    return {'ledger':row.ledger if row else {},'cancel_requested':bool(row and row.cancel_requested and run.status.value in ACTIVE),
            'recoverable':expired and run.status.value in ACTIVE and not row.cancel_requested,
            'run_status':run.status.value,
            'lease_expires_at':row.lease_expires_at.isoformat() if row and row.lease_expires_at else None,
            'cancellation_policy':'Cooperative: an in-flight provider/browser call can finish; later calls and publication stop at the next checkpoint.'}


@router.post('/{run_id}/stop')
def stop_execution(run_id:uuid.UUID,db=Depends(get_db)):
    run=db.query(Run).filter_by(id=run_id).with_for_update().first()
    if not run:raise HTTPException(404,'Run not found')
    if run.status.value not in ACTIVE:raise HTTPException(409,'Run has no active execution')
    row=db.query(RunControl).filter_by(run_id=run_id).with_for_update().first()
    if not row:row=RunControl(run_id=run_id,ledger=initial_ledger());db.add(row)
    row.cancel_requested=True;row.ledger={**row.ledger,'status':'CANCEL_REQUESTED'}
    if not row.lease_token:
        feedback=run.state.get('feedback_update')
        if feedback:run.status=RunStatus(feedback['restore_status']);run.state={**run.state,'feedback_update':{**feedback,'status':'FAILED','error':'Cancelled by user; previous output preserved'}}
        else:run.status=RunStatus.FAILED;run.errors=['Cancelled by user']
        row.ledger={**row.ledger,'status':'CANCELLED'}
    db.add(RunEvent(run_id=run.id,step_id='cancel_requested',status='CANCEL_REQUESTED',message='Cancellation requested; later work is blocked',details={}))
    db.commit();return {'status':row.ledger['status']}


def recover_staged_feedback(run):
    """Restore pre-commit backups; archive incomplete staging for inspection."""
    feedback=run.state.get('feedback_update')
    if not feedback:return
    token=str(uuid.UUID(feedback['id']));identifier=str(run.id)
    workspace=Path(settings.workspace_root).resolve()/identifier;preview_root=Path(settings.preview_root).resolve()
    pairs=[(workspace/'source',workspace/('feedback-backup-'+token)),
           (preview_root/identifier,preview_root/(identifier+'-feedback-'+token+'-backup'))]
    for target,backup in pairs:
        root=workspace if target.parent==workspace else preview_root
        if target.resolve().parent!=root.resolve() or backup.resolve().parent!=root.resolve():raise ValueError('Recovery path escaped its run')
        if backup.exists():
            if target.exists():target.rename(root/('abandoned-'+identifier+'-'+uuid.uuid4().hex))
            backup.rename(target)
    for stage in (workspace/('feedback-stage-'+token),preview_root/(identifier+'-feedback-'+token)):
        if stage.exists():stage.rename(stage.parent/('abandoned-'+identifier+'-'+uuid.uuid4().hex))


@router.post('/{run_id}/recover',status_code=202)
def recover_execution(run_id:uuid.UUID,db=Depends(get_db)):
    run=db.query(Run).filter_by(id=run_id).with_for_update().first()
    if not run:raise HTTPException(404,'Run not found')
    row=db.query(RunControl).filter_by(run_id=run_id).with_for_update().first()
    if not row or not row.lease_token or not row.lease_expires_at or row.lease_expires_at>utcnow() or row.cancel_requested or run.status.value not in ACTIVE:raise HTTPException(409,'Only an interrupted execution with an expired lease can recover')
    recover_staged_feedback(run)
    row.lease_token='';row.lease_expires_at=None;row.ledger={**row.ledger,'status':'QUEUED','recovered_at':utcnow().isoformat()}
    previous_status=run.status;run.status=RunStatus.QUEUED
    db.add(RunEvent(run_id=run.id,step_id='recover',status='QUEUED',message='Interrupted run requeued; unchanged validated checkpoints reused',details={}))
    db.commit()
    from app.services.workflow import run_generation
    from app.services.refinement import run_refinement
    try:Queue('generation',connection=Redis.from_url(settings.redis_url)).enqueue(run_refinement if run.state.get('feedback_update') else run_generation,str(run.id),job_timeout=settings.generation_job_timeout)
    except Exception as error:
        run.status=previous_status;row.ledger={**row.ledger,'status':'RECOVERY_QUEUE_FAILED'};row.lease_token='queue-failed';row.lease_expires_at=utcnow();db.commit()
        raise HTTPException(503,'Recovery queue unavailable; original run/output preserved') from error
    return {'id':str(run.id),'status':'QUEUED'}
