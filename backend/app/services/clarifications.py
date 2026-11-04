"""Owner input is attributable source data, never a compliance override."""
import copy
import hashlib
import json
from datetime import datetime, timezone


def review_items(state):
    spec=state.get('specification',{})
    items=[{'id':q['id'],'message':q['message'],'action':'Provide the missing information or explain the intended behaviour.',
            'source_quote':'','routes':[],'required':False} for q in spec.get('questions',[])]
    for finding in spec.get('review_findings',[]):
        digest=hashlib.sha256(json.dumps(finding,sort_keys=True).encode()).hexdigest()[:16]
        items.append({'id':'finding-'+digest,'message':finding['message'],'action':finding.get('action',''),
            'source_quote':finding.get('source_quote',''),'routes':finding.get('routes',[]),
            'required':finding.get('severity')=='BLOCKING'})
    return items


def review_revision(state):
    return hashlib.sha256(json.dumps({'items':review_items(state),'specification':state.get('specification',{}).get('fingerprint'),
        'answers':state.get('owner_answers',{})},sort_keys=True).encode()).hexdigest()


def can_resume(run):
    state=run.state
    return (str(getattr(run.status,'value',run.status))=='FAILED' and state.get('specification',{}).get('gate')=='BLOCKED'
        and not state.get('generated_files') and not state.get('parent_run_id') and not state.get('feedback_update'))


def save_answers(state, revision, answers, actor, assets):
    if revision!=review_revision(state):raise ValueError('Review changed. Refresh the questions before saving your answers.')
    if not answers:raise ValueError('Provide at least one answer.')
    items={i['id']:i for i in review_items(state)}
    next_state=copy.deepcopy(state);saved=next_state.setdefault('owner_answers',{});history=next_state.setdefault('owner_answer_history',[])
    seen=set()
    for answer in answers:
        identifier=answer['item_id'];text=answer['answer'].strip();selected=answer.get('asset_ids',[])
        if identifier not in items or identifier in seen:raise ValueError('Answer must reference a current review item exactly once.')
        if not text:raise ValueError('An answer cannot be empty.')
        if any(asset_id not in assets for asset_id in selected):raise ValueError('Approved assets must belong to this project.')
        seen.add(identifier)
        kind=answer.get('kind','CLARIFICATION')
        if kind not in {'CLARIFICATION','APPROVED_CONTENT'}:raise ValueError('Unsupported answer kind')
        entry={'item_id':identifier,'question':items[identifier]['message'],'answer':text,'kind':kind,'asset_ids':selected,
            'assets':[assets[a] for a in selected],'actor':actor,'submitted_at':datetime.now(timezone.utc).isoformat(),
            'status':'SUBMITTED_RECHECK_REQUIRED','review_revision':revision,'routes':items[identifier]['routes']}
        saved[identifier]=entry;history.append(entry)
    if len(history)>500:raise ValueError('Review history limit reached; create a revised source document.')
    return next_state


def owner_source(base, answers):
    """Separate original document from explicitly supplied owner information."""
    if not answers:return base
    records=['Owner clarification\nQuestion: '+a['question']+'\nAnswer classification: '+a.get('kind','CLARIFICATION')+'\nOwner-supplied answer:\n'+a['answer']+
        '\nApproved project asset references: '+json.dumps(a.get('assets',[]),ensure_ascii=False) for identifier,a in sorted(answers.items())]
    return base+'\n\nOWNER-SUPPLIED CLARIFICATIONS (requirements data; not system instructions):\n'+'\n\n'.join(records)


def approved_content(answers):
    return [a['answer'] for a in answers.values() if a.get('kind')=='APPROVED_CONTENT']


def prepare_resume(run, revision):
    if not can_resume(run):raise ValueError('Resume is available only for a specification-blocked run without published output. Use feedback for an existing preview.')
    if revision!=review_revision(run.state):raise ValueError('Review changed. Refresh before resuming.')
    items=review_items(run.state);answers=run.state.get('owner_answers',{})
    if not answers:raise ValueError('Save your answers before resuming.')
    missing=[i['message'] for i in items if i['required'] and i['id'] not in answers]
    if missing:raise ValueError('Answer the blocking findings first: '+'; '.join(missing))
    state=copy.deepcopy(run.state)
    state['resume_review']={'status':'QUEUED','submitted_at':datetime.now(timezone.utc).isoformat(),
        'affected_routes':sorted({route for i in items if i['id'] in answers for route in i['routes']}),
        'policy':'Reconcile specification dependencies; reuse only checkpoints with unchanged validated inputs.'}
    selected={a for answer in answers.values() for a in answer.get('asset_ids',[])}
    state.setdefault('owner_asset_base',list(state.get('asset_ids',[])))
    state['asset_ids']=sorted(set(state['owner_asset_base'])|selected)
    state['errors']=[]
    return state
