import { GenerationPlan } from './GenerationPlan'
import { AgentWorkflowMap } from './AgentWorkflowMap'
import { useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api, type Run } from './api'
import './preview.css'
import { SrsCoverage } from './SrsCoverage'
import { CompatibilityPanel } from './CompatibilityPanel'

export function PreviewPanel({ run, onRevision }: { run: Run | null; onRevision: (run: Run) => void }) {
  const client = useQueryClient()
  const events = useQuery({queryKey:['events',run?.id],queryFn:()=>api.events(run!.id),enabled:!!run,refetchInterval:run&&!['COMPLETED','WAITING_FOR_APPROVAL','FAILED','FAILED_REVIEW'].includes(run.status)?2000:false})
  const lastEvent=events.data?.at(-1)
  const failures=Array.isArray(run?.state.errors)?run.state.errors.filter((v):v is string=>typeof v==='string'):[]
  const [feedback, setFeedback] = useState('')
  const [scope, setScope] = useState('current')
  const [routes, setRoutes] = useState<string[]>([])
  const [changeColors, setChangeColors] = useState(false)
  const [primary, setPrimary] = useState('#162F6A')
  const [secondary, setSecondary] = useState('#214AAB')
  const [pending, setPending] = useState(false)
  const sending = useRef(false)
  const [error, setError] = useState('')
  const [resuming,setResuming]=useState(false)
  const [startingVersion,setStartingVersion]=useState(false)
  const unfinished=((run?.state.poc_acceptance as {warnings?:{incomplete?:boolean;route?:string;stage?:string}[]}|undefined)?.warnings??[]).filter(w=>w.incomplete)
  const savedVisualReview=run?.state.visual_review as {status?:string;quality_status?:string;reviewer?:string;repair_attempts?:number;improved_routes?:string[];remaining_actionable_findings?:number;reason?:string;stop_reason?:string;routes?:{route:string;score?:number;status:string;reason?:string;strengths?:string[];findings?:{priority:string;area:string;problem:string;fix:string}[]}[]}|undefined
  const pocVisualReview=(run?.state.poc_acceptance as {visual_review?:typeof savedVisualReview}|undefined)?.visual_review
  const visualReview=savedVisualReview??pocVisualReview
  const visualQualityStatus=visualReview?.quality_status??(visualReview?.remaining_actionable_findings?'NEEDS_IMPROVEMENT':visualReview?.status==='COMPLETED'?'VISUAL_CHECKS_CLEAR':visualReview?.status==='PARTIAL'?'REVIEW_INCOMPLETE':visualReview?.status??(run&&!['COMPLETED','WAITING_FOR_APPROVAL','FAILED','FAILED_REVIEW'].includes(run.status)?'WAITING':'NOT_AVAILABLE'))
  const visualReviewReason=visualReview?.reason??(visualReview?.status==='NOT_RECORDED'?'No visual-review result was saved for this run. The preview can still be reviewed manually.':run&&!['COMPLETED','WAITING_FOR_APPROVAL','FAILED','FAILED_REVIEW'].includes(run.status)?'Visual review starts after desktop and mobile rendering completes.':'No visual-review result was recorded. Check whether rendering completed, then retry or review the preview manually.')
  async function resumeTasks(){
    if(!run||resuming)return
    setResuming(true);setError('')
    try{const next=await api.retryRun(run.id);await client.invalidateQueries({queryKey:['runs']});onRevision(next)}
    catch(e){setError(e instanceof Error?e.message:'Could not resume unfinished generation')}
    finally{setResuming(false)}
  }
  const [childId, setChildId] = useState(run?.state.feedback_update ? run.id : '')
  const handledUpdate = useRef('')
  const options = useQuery({queryKey:['feedback-options', run?.id], queryFn:()=>api.feedbackOptions(run!.id), enabled:!!run})
  useEffect(()=>{if(options.data){setPrimary(options.data.primary.toUpperCase());setSecondary(options.data.secondary.toUpperCase())}},[options.data])
  const child = useQuery({queryKey:['feedback-revision',childId],queryFn:()=>api.run(childId),enabled:!!childId,refetchInterval:query=>['APPLIED','FAILED'].includes((query.state.data?.state.feedback_update as {status?:string})?.status ?? '') ? false : 2000})
  const update = child.data?.state.feedback_update as {id?:string;status?:string;error?:string} | undefined
  const impact=(child.data?.state.feedback_update??run?.state.feedback_update) as {dependency_plan?:{requested_routes:string[];affected_routes:string[];reason:string;shared_dependencies?:string[];changed_files?:string[]};regression_count?:number;new_case_count?:number;repair_attempts?:number}|undefined
  const busy = pending || (!!childId && !['APPLIED','FAILED'].includes(update?.status ?? ''))
  const palettes = options.data?.palettes ?? {}
  const group = Object.entries(palettes).find(([,colors])=>colors[0]===primary)
  const [selected, setSelected] = useState('')
  const [width, setWidth] = useState('100%')
  const [revision, setRevision] = useState(0)
  const preview = useQuery({ queryKey: ['preview', run?.id], queryFn: () => api.preview(run!.id), enabled: !!run,
    refetchInterval: run && !['COMPLETED', 'WAITING_FOR_APPROVAL', 'FAILED', 'FAILED_REVIEW'].includes(run.status) ? 2000 : false })
  useEffect(()=>{if(run&&['COMPLETED','WAITING_FOR_APPROVAL','FAILED','FAILED_REVIEW'].includes(run.status))void preview.refetch()},[run?.id,run?.status])
  const page = preview.data?.pages.find(p => p.preview_path === selected) ?? preview.data?.pages[0]
  const [stateKey, setStateKey] = useState('')
  useEffect(()=>{setStateKey('')},[page?.preview_path])
  const versioning=run?.state.versioning as {version_number?:number;version_index?:number;plan?:{versions?:{number:number;name:string;routes:string[];remaining_routes_after:string[]}[]};completed_routes?:string[];product_complete?:boolean;next_version_available?:boolean;readme?:string}|undefined
  const currentVersion=versioning?.plan?.versions?.[versioning.version_index??Math.max(0,(versioning.version_number??1)-1)]
  async function generateNextVersion(){
    if(!run||startingVersion||!versioning?.next_version_available)return
    setStartingVersion(true);setError('')
    try{const next=await api.createRun(run.project_id,run.id);await client.invalidateQueries({queryKey:['runs']});onRevision(next)}
    catch(e){setError(e instanceof Error?e.message:'Could not start the next screen version')}
    finally{setStartingVersion(false)}
  }
  const pathParts = page?.preview_path.split('#') ?? []
  const cacheStamp = (child.data?.state.feedback_update as {updated_at?:string})?.updated_at ?? (run?.state.feedback_update as {updated_at?:string})?.updated_at ?? (preview.data?.partial ? preview.data.updated_at : `${run?.status}-${revision}`)
  // Review a planned screen state (loading, empty, error...) through ?state=<key>; hash routes carry it after the route.
  const stateQuery = stateKey ? `state=${encodeURIComponent(stateKey)}` : ''
  const hashRoute = pathParts.length>1 ? pathParts.slice(1).join('#') : ''
  const url = page && run ? `http://${window.location.hostname}:8081/${run.id}/${pathParts[0]}?update=${encodeURIComponent(String(cacheStamp))}${stateQuery && !hashRoute ? '&'+stateQuery : ''}${hashRoute ? '#'+hashRoute+(stateQuery ? (hashRoute.includes('?') ? '&' : '?')+stateQuery : '') : ''}` : ''
  useEffect(()=>{
    if (!child.data || !update?.id || !['APPLIED','FAILED'].includes(update.status ?? '') || handledUpdate.current===update.id) return
    handledUpdate.current=update.id
    if(update.status==='APPLIED') {setRevision(r=>r+1);setFeedback('');setChangeColors(false)}
    onRevision(child.data)
    for (const key of ['runs','preview','artifacts','artifact-content','feedback-options','run-events','compatibility']) void client.invalidateQueries({queryKey:[key]})
  },[child.data,update?.id,update?.status,client,onRevision])
  async function submit(feedbackText=feedback) {
    if (!run || sending.current || busy || (!feedbackText.trim()&&!changeColors)) return
    sending.current = true; setPending(true); setError('')
    try {
      const next = await api.submitFeedback(run.id,{feedback:feedbackText,routes:scope==='all'?null:scope==='current'?[page!.route]:routes,...(changeColors?{colors:{primary,secondary}}:{})})
      setChildId(next.id); client.setQueryData(['feedback-revision',next.id],next); onRevision(next)
      void client.invalidateQueries({queryKey:['runs']})
    } catch (err) {setError(err instanceof Error?err.message:'Unable to submit feedback')}
    finally {sending.current=false;setPending(false)}
  }
  return <section className="preview-panel">
    {versioning&&currentVersion&&<section className="release-version-panel" aria-labelledby="release-version-title"><div className="release-version-top"><div><span className="section-kicker">INCREMENTAL SRS RELEASE</span><h2 id="release-version-title">Version {versioning.version_number}: {currentVersion.name}</h2><p>{versioning.completed_routes?.length??0} screens generated so far · {currentVersion.routes.length} assigned to this version · {currentVersion.remaining_routes_after.length?`${currentVersion.remaining_routes_after.length} routes remain in later versions`:'All planned routes are in this version'}</p></div>{versioning.next_version_available&&['WAITING_FOR_APPROVAL','COMPLETED'].includes(run?.status??'')&&<button className="primary-button" disabled={startingVersion} onClick={()=>void generateNextVersion()}>{startingVersion?'Starting next version…':'Generate next version'}</button>}</div><div className="release-route-list"><b>This version</b>{currentVersion.routes.map(route=><code key={route}>{route}</code>)}{currentVersion.remaining_routes_after.length>0&&<><b>Later versions</b>{currentVersion.remaining_routes_after.slice(0,12).map(route=><code className="deferred-route" key={route}>{route}</code>)}{currentVersion.remaining_routes_after.length>12&&<small>and {currentVersion.remaining_routes_after.length-12} more</small>}</>}</div>{versioning.product_complete&&<p className="release-complete" role="status">Every route in the planned SRS screen inventory has a generated version.</p>}{versioning.readme&&<details className="release-readme"><summary>Version handoff README · preserves design and SRS context</summary><pre>{versioning.readme}</pre></details>}{error&&<p role="alert">{error}</p>}</section>}
    {run && <AgentWorkflowMap key={run.id} run={run} />}
    {run && (['FAILED','FAILED_REVIEW'].includes(run.status)||unfinished.length>0&&['WAITING_FOR_APPROVAL','COMPLETED'].includes(run.status))&&<div className="agent-map-activity"><h3>{unfinished.length?'Generation has unfinished tasks':'Generation needs recovery'}</h3><p>Retry creates a recovery run using saved compatible checkpoints. Your existing preview and ZIP remain available.</p>{unfinished.map((task,index)=><p key={index}>{task.stage??'Planning'}: {task.route??'Source sections'}</p>)}<button className="outline-button" disabled={resuming} onClick={resumeTasks}>{resuming?'Queuing recovery...':'Retry unfinished generation'}</button>{error&&<p role="alert">{error}</p>}</div>}
    {run && <GenerationPlan run={run} />}
    {run&&<section className="visual-review-panel" aria-labelledby="visual-review-heading"><div className="visual-review-title"><div><span className="section-kicker">RENDERED DESIGN QA</span><h2 id="visual-review-heading">Visual quality review</h2><p>After rendering, the app reviews desktop and mobile screenshots, applies route-specific fixes, then rerenders and reviews again while findings improve.</p></div><span className={`visual-review-status ${(visualQualityStatus??'not-run').toLowerCase().replaceAll('_','-')}`}>{visualQualityStatus==='NEEDS_IMPROVEMENT'?'Needs improvement':visualQualityStatus==='VISUAL_CHECKS_CLEAR'?'Checks clear':visualQualityStatus==='REVIEW_INCOMPLETE'?'Review incomplete':visualQualityStatus==='NOT_AVAILABLE'?'Not available':visualQualityStatus==='NOT_RECORDED'?'Not recorded':visualQualityStatus??'NOT RUN'}</span></div><p role="status">{visualReviewReason}</p>{visualReview?.routes?.length?<div className="visual-review-routes">{visualReview.routes.map(item=><article key={item.route}><div className="visual-route-heading"><b>{item.route}</b><span>{item.status==='REVIEWED'?`Visual score ${item.score ?? '—'} / 5`:item.reason??item.status}</span></div>{item.strengths?.slice(0,2).map((text,index)=><p className="visual-strength" key={index}>{text}</p>)}{item.findings?.map((finding,index)=><div className="visual-finding" key={index}><b>{finding.priority} · {finding.area}</b><p>{finding.problem}</p><small>Suggested fix: {finding.fix}</small></div>)}</article>)}</div>:<p>No route-level visual results are available yet.</p>}{visualReview?.stop_reason&&<p role="status">{visualReview.stop_reason}</p>}{visualReview?.repair_attempts!==undefined&&<p className="visual-review-footer">Automatic correction passes: {visualReview.repair_attempts} · Improved pages: {visualReview.improved_routes?.join(', ')||'None confirmed'} · Remaining visual findings: {visualReview.remaining_actionable_findings??0}</p>}</section>}
    {run && <SrsCoverage run={run} onPage={preview.data?.ready?route=>{const target=preview.data?.pages.find(p=>p.route===route);if(target){setSelected(target.preview_path);document.querySelector('.preview-controls')?.scrollIntoView({behavior:'smooth',block:'start'})}}:undefined} onFix={preview.data?.ready&&!preview.data.partial?(text,route)=>{setFeedback(text);setScope('selected');setRoutes([route]);setChangeColors(false);document.getElementById('feedback-heading')?.scrollIntoView({behavior:'smooth',block:'start'})}:undefined} />}
    {lastEvent&&!preview.data?.ready&&<p className="preview-notice" role="status">{lastEvent.message}</p>}
    {!preview.data?.ready&&failures.map((message,i)=><p key={i} role="alert">{message}</p>)}
    <div className="preview-controls"><label>Page / route<select value={page?.preview_path ?? ''} onChange={e => setSelected(e.target.value)}>
      {(preview.data?.pages ?? []).map(p => <option key={p.preview_path} value={p.preview_path}>{p.title} · {p.route}</option>)}
    </select></label>{(page?.states?.length ?? 0) > 0 && <label>Screen state<select value={stateKey} onChange={e => setStateKey(e.target.value)}><option value="">Default view</option>{(page?.states ?? []).map(state => <option key={state.key} value={state.key}>{state.name}</option>)}</select></label>}<label>Viewport<select value={width} onChange={e => setWidth(e.target.value)}><option value="100%">Desktop</option><option value="768px">Tablet · 768px</option><option value="390px">Mobile · 390px</option></select></label>
      <button className="outline-button" onClick={() => { setRevision(r => r + 1); void preview.refetch(); if(run)void api.run(run.id).then(onRevision).catch(err=>setError(err instanceof Error?err.message:'Unable to refresh run status')); for(const key of ['runs','artifacts','compatibility','events'])void client.invalidateQueries({queryKey:[key]}) }}>Refresh preview</button>
      {preview.data?.ready&&<a className="outline-button" href={url} target="_blank" rel="noopener noreferrer">{preview.data.partial?'Open live preview':'Open standalone preview'}</a>}
    </div>
    {preview.data?.partial&&<p className="preview-notice" role="status">Live HTML preview · {preview.data.completed_screens} of {preview.data.total_screens} screens ready. Select any completed screen above; this preview updates as more screens finish.</p>}
    <p className="preview-notice">{run ? `${run.ui_technology === 'REACT' ? 'React' : 'HTML'} · ${run.ui_mode === 'DBIM' ? 'DBIM-guided — manual compliance review required' : 'Standard UI Plan'}` : 'Select a generated run.'} · Mock backend interactions</p>
    {preview.data?.ready&&<p className="preview-notice">Embedded preview storage is temporary. Use the standalone preview to review saved values after reloading or navigating between HTML pages.</p>}
    {!!run?.state.llm_metadata && typeof run.state.llm_metadata === 'object' && 'fallback' in run.state.llm_metadata && <p className="preview-notice">Model output was incomplete; a DBIM template was used. Review SRS-specific content and functionality.</p>}
    {preview.isError && <p role="alert">{preview.error.message}</p>}
    {!preview.data?.ready ? <div className="empty-state">{preview.data?.errors?.join(' ') || (run?.ui_technology==='HTML'&&['QUEUED','ANALYZING_REQUIREMENTS','RETRIEVING_KNOWLEDGE','PLANNING','GENERATING'].includes(run.status)?'The live HTML preview will appear when the first screen finishes.':'Preview becomes available after a successful build. Earlier runs need regeneration.')}</div> :
      <div className="preview-canvas"><iframe key={`${run?.id}-${page?.preview_path}-${stateKey}-${revision}`} title={`Generated page: ${page?.title}`} src={url} sandbox="allow-scripts allow-forms" referrerPolicy="no-referrer" style={{ width, maxWidth: '100%' }} /></div>}

    {preview.data?.ready && !preview.data.partial && run && <section className="preview-feedback" aria-labelledby="feedback-heading">
      <div><h2 id="feedback-heading">Refine this UI</h2><p>Describe improvements to an element or the overall design. Your feedback stays in the review workspace.</p></div>

      <label>Feedback<textarea rows={4} maxLength={6000} value={feedback} onChange={e=>setFeedback(e.target.value)} placeholder="Describe the change you want. Automatic visual review will check the updated pages after they are rebuilt." /></label>
      <label>Apply feedback to<select value={scope} onChange={e=>{setScope(e.target.value);if(e.target.value!=='all')setChangeColors(false)}}><option value="current">Current page: {page?.title}</option><option value="selected">Selected pages</option><option value="all">All pages</option></select></label>
      {scope==='selected' && <fieldset className="feedback-pages"><legend>Select pages</legend>{preview.data.pages.map(p=><label key={p.route}><input type="checkbox" checked={routes.includes(p.route)} onChange={e=>setRoutes(list=>e.target.checked?[...list,p.route]:list.filter(r=>r!==p.route))}/>{p.title}</label>)}</fieldset>}
      <p className="feedback-hint">Select the pages you want changed. Shared navigation, styles or mock state can require checks across dependent pages; the update records that scope. Theme colors require All pages.</p>
      <label className="feedback-check"><input type="checkbox" checked={changeColors} disabled={scope!=='all'} onChange={e=>setChangeColors(e.target.checked)}/>Change site colors</label>
      {changeColors && <div className="feedback-colors">{run.ui_mode==='DBIM'?<>
        <label>Primary palette group<select value={group?.[0] ?? ''} onChange={e=>{const shades=palettes[e.target.value];setPrimary(shades[0]);setSecondary(shades[1])}}><option value="" disabled>Choose guideline palette</option>{Object.keys(palettes).map(name=><option key={name}>{name}</option>)}</select></label>
        <div className="feedback-swatch"><span style={{background:primary}}/>Primary {primary}</div>
        <fieldset><legend>Secondary shade</legend><div className="feedback-shades">{(group?.[1] ?? []).map(color=><button key={color} type="button" aria-label={`Secondary ${color}`} aria-pressed={secondary===color} onClick={()=>setSecondary(color)} style={{background:color}}><span>{color}</span></button>)}</div></fieldset>
        <p>DBIM 2.1: one primary palette group. The darkest shade anchors the footer; secondary is an application accent from that group. Text foreground is chosen for contrast. Context and accessibility still require review.</p>
      </>:<><label>Primary color<input type="color" value={primary} onChange={e=>setPrimary(e.target.value)}/><span>{primary}</span></label><label>Secondary color<input type="color" value={secondary} onChange={e=>setSecondary(e.target.value)}/><span>{secondary}</span></label></>}</div>}
      {error && <p role="alert">{error}</p>}
      <button className="primary-button" disabled={busy || (!feedback.trim()&&!changeColors) || (scope==='selected'&&!routes.length) || (changeColors&&run.ui_mode==='DBIM'&&!group)} onClick={()=>void submit()}>{busy?'Updating UI…':changeColors&&!feedback.trim()?'Apply color change':'Apply feedback'}</button>
      {childId && <div className="feedback-progress" role="status"><b>Run {childId.slice(0,8)}</b> · {update?.status==='APPLIED'?'Feedback applied. Preview and ZIP updated.':update?.status==='FAILED'?'Update failed; previous output preserved.':child.data?.status ?? 'QUEUED'}{child.isError && <p>Unable to read update status: {child.error.message}</p>}{update?.error && <p role="alert">{update.error}</p>}</div>}
      {impact?.dependency_plan&&<details><summary>Feedback scope and verification</summary><p>Requested pages: {impact.dependency_plan.requested_routes.join(', ')}</p><p>Affected pages: {impact.dependency_plan.affected_routes.join(', ')}</p><p>{impact.dependency_plan.reason}</p>{!!impact.dependency_plan.shared_dependencies?.length&&<p>Shared code requires regression checks across the site.</p>}{impact.regression_count!==undefined&&<p>{impact.regression_count} original checks retained · {impact.new_case_count??0} new feedback checks · {impact.repair_attempts??0} repair attempts</p>}</details>}
    </section>}
    {!!preview.data?.assets?.length && <details className="asset-usage-panel"><summary>Design assets ({preview.data.assets.filter(a => a.used_in_source).length} used / {preview.data.assets.length} selected)</summary><p>Selected assets are included in the ZIP. Official identity and asset suitability still require review.</p><div className="asset-usage-table">{preview.data.assets.map(asset => <div key={asset.filename + asset.role}><b>{asset.filename}</b><span>{asset.category} · {asset.role ?? 'Project asset'}</span><span>{asset.used_in_source ? 'Referenced in generated UI' : 'Included, no matching placement'}</span><span>{asset.source_url ? <a href={asset.source_url} target="_blank" rel="noreferrer">DBIM Toolkit source</a> : 'Project upload'}</span></div>)}</div></details>}
    {preview.data?.ready && !preview.data.partial && run && <CompatibilityPanel run={run} onPage={route=>{const target=preview.data?.pages.find(p=>p.route===route);if(target){setSelected(target.preview_path);document.querySelector('.preview-controls')?.scrollIntoView({behavior:'smooth',block:'start'})}}} onFix={(text,route)=>{setFeedback(text);setScope(route==='*'?'all':'selected');setRoutes(Array.isArray(route)?route:route==='*'?[]:[route]);setChangeColors(false);document.getElementById('feedback-heading')?.scrollIntoView({behavior:'smooth',block:'start'})}} />}

  </section>
}

