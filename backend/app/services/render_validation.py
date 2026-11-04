"""Invoke the isolated browser checker and retain evidence for the same source."""
import hashlib
import json
import re
import uuid
from datetime import datetime,timezone
import httpx


RENDER_SCHEMA_VERSION = 1
CHECKER_REVISION = '2026-10-24.visual-v5'


def supports_render_schema(rendered):
    """Accept compatible evidence by contract schema, not a duplicated build label."""
    return (isinstance(rendered, dict)
            and rendered.get('schema_version') == RENDER_SCHEMA_VERSION
            and isinstance(rendered.get('executed'), bool)
            and isinstance(rendered.get('results'), list)
            and isinstance(rendered.get('errors'), list)
            and isinstance(rendered.get('expected_page_viewports'), int))


def source_fingerprint(files):
    return hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()


def ensure_no_runtime_errors(rendered):
    if not supports_render_schema(rendered):
        raise ValueError('Browser validation returned an unsupported evidence schema. Refresh the render-validator before accepting this output.')
    if not rendered.get('executed') or rendered.get('status') != 'COMPLETED' or rendered.get('errors'):
        detail = rendered.get('error') or '; '.join(
            str(item.get('page', 'unknown')) + ': ' + str(item.get('error', 'Check failed'))
            for item in rendered.get('errors', [])[:3])
        raise ValueError('Browser validation did not complete. Retry validation before accepting the output'
                         + (': ' + str(detail)[:600] if detail else '.'))
    expected = rendered.get('expected_page_viewports')
    if not rendered.get('results') or (expected is not None and len(rendered['results']) != expected):
        raise ValueError('Browser validation is incomplete; every planned page and screen size must be checked before accepting the output.')
    errors=list(dict.fromkeys(item.get('page','unknown')+': '+str(error) for item in rendered.get('results',[]) for error in item.get('console_errors',[])))
    if errors:
        raise ValueError('Generated UI has browser JavaScript errors; fix these pages before accepting the output: '+'; '.join(errors[:6]))


def inspect_preview(state,preview_key):
    fingerprint=source_fingerprint(state.get('generated_files',{}))
    pages=state.get('build_result',{}).get('pages',[])
    if len(pages)>8:
        from app.services.run_control import checkpoint
        batches=[]
        for index in range(0,len(pages),8):
            checkpoint('Browser layout batch '+str(index//8+1))
            subset={**state,'build_result':{**state['build_result'],'pages':pages[index:index+8]}}
            batches.append(inspect_preview(subset,preview_key))
        errors=[e for batch in batches for e in batch.get('errors',[])]
        for batch in batches:
            if not batch.get('executed'):errors.append({'page':'*','viewport':'all','error':batch.get('error','Batch did not execute')})
        return {**batches[-1],'executed':all(b.get('executed') for b in batches),'status':'PARTIAL' if errors else 'COMPLETED',
            'source_fingerprint':fingerprint,'results':[r for b in batches for r in b.get('results',[])],
            'errors':errors,'expected_page_viewports':sum(b.get('expected_page_viewports',len(pages[index:index+8])*5) for index,b in zip(range(0,len(pages),8),batches)),
            'elapsed_seconds':sum(b.get('elapsed_seconds',0) for b in batches),'execution_batches':len(batches)}
    try:
        response=httpx.post('http://validator:9000/validate',json={'preview_key':preview_key,'pages':state.get('build_result',{}).get('pages',[]),'capture_visuals':True,'allow_external_assets':state.get('ui_mode')=='STANDARD'},timeout=httpx.Timeout(600,connect=10))
        response.raise_for_status();result=response.json()
        css='\n'.join(v for k,v in state.get('generated_files',{}).items() if k.endswith('.css'))
        primary=re.findall(r'--primary\s*:\s*(#[0-9a-fA-F]{6})',css)
        result['theme_primary']=primary[-1].upper() if primary else None
        result.update({'source_fingerprint':fingerprint,'checked_at':datetime.now(timezone.utc).isoformat(),'status':'COMPLETED' if not result.get('errors') else 'PARTIAL'})
        return result
    except Exception as error:
        return {'executed':False,'status':'FAILED','source_fingerprint':fingerprint,'checked_at':datetime.now(timezone.utc).isoformat(),'error':str(error)[:1000],'results':[]}


def run_render_validation(run_id):
    from app.database import SessionLocal
    from app.models import Run,RunEvent,GeneratedFile,LLMConfiguration
    from app.settings import settings
    from pathlib import Path
    with SessionLocal() as db:
        run=db.get(Run,uuid.UUID(run_id))
        if not run:return
        snapshot=dict(run.state);token=snapshot.get('rendered_validation',{}).get('job_id')
        result=inspect_preview(snapshot,str(run.id))
        visual_report=None;visual_usage={}
        if result.get('status')=='COMPLETED' and run.ui_mode.value in ('STANDARD','DBIM') and snapshot.get('execution_plan'):
            configuration=db.query(LLMConfiguration).filter_by(name='default').first()
            if configuration:
                from app.services.visual_review import refresh_visual_report
                visual_report=refresh_visual_report(result,snapshot['execution_plan'],configuration,visual_usage,snapshot.get('visual_review',{}))
        db.rollback();run=db.query(Run).filter(Run.id==uuid.UUID(run_id)).with_for_update().one()
        if run.state.get('rendered_validation',{}).get('job_id')!=token:return
        if source_fingerprint(run.state.get('generated_files',{}))!=result['source_fingerprint']:
            result={'executed':False,'status':'STALE','error':'Output changed during validation. Run validation again.','source_fingerprint':result['source_fingerprint'],'results':[]}
        elif run.state.get('rendered_validation',{}).get('job_id')!=token:
            return
        refreshed_state={**run.state,'rendered_validation':{**result,'job_id':token}}
        if visual_report is not None:
            refreshed_state['visual_review']=visual_report
            token_usage=dict(refreshed_state.get('token_usage',{}))
            for name,value in visual_usage.items():
                if isinstance(value,(int,float)) and not isinstance(value,bool):token_usage[name]=token_usage.get(name,0)+value
            refreshed_state['token_usage']=token_usage
        run.state=refreshed_state
        path=Path(settings.workspace_root)/str(run.id)/'source'/'validation-report.json'
        if path.is_file() and result.get('status')!='STALE':
            from app.services.compatibility import compatibility_report
            report=json.loads(path.read_text());report['rendered_validation']=result
            standards_report=compatibility_report(run.state,run.ui_technology,run.ui_mode.value)
            report['verification_checklist']=standards_report['verification_checklist']
            report['action_plan']=standards_report['action_plan']
            path.write_text(json.dumps(report,indent=2))
            artifact=db.query(GeneratedFile).filter_by(run_id=run.id,path='validation-report.json').first()
            if artifact:artifact.checksum=hashlib.sha256(path.read_bytes()).hexdigest();artifact.size_bytes=path.stat().st_size
        message='Rendered website validation '+result['status'].lower()
        if visual_report is not None:message+='; visual review refreshed: '+visual_report['quality_status'].replace('_',' ').lower()
        db.add(RunEvent(run_id=run.id,step_id='rendered_validation',status=result['status'],message=message,details={'page_viewports':len(result.get('results',[])),'visual_quality_status':visual_report.get('quality_status') if visual_report else None}))
        db.commit()


