import { useMemo, useState } from 'react'
import type { Run } from './api'

type ReviewEvidence = { decision?:string; checks?:{criterion_id:string;status:string;reason:string}[] }
type Task = { id:string; agent_id:string; capability:string; responsibility?:string; route?:string; status:string; requirement_ids:string[]; evidence:(string|ReviewEvidence)[]; depends_on?:string[]; reviewed_by?:string; task_contract?:{criteria:{id:string;description:unknown;requirement_id?:string}[]} }

function evidenceText(value:string|ReviewEvidence|undefined) {
  if(typeof value==='string')return value
  if(!value)return ''
  const gaps=value.checks?.filter(c=>c.status==='GAP')??[]
  return `${value.decision??'Review recorded'} Â· ${value.checks?.length??0} criteria checked${gaps.length?` Â· ${gaps.length} gaps`:''}`
}
type Obligation = { id:string; requirement_id?:string; description:string; status:string; action?:string; routes:string[] }
type Finding = { severity:string; message:string; action?:string; source_quote:string }
type Specification = { gate:string; scope:string; screens:{title:string;route:string}[]; obligations:Obligation[]; questions:{id:string;message:string;status:string}[]; review_findings:Finding[]; source?:{association?:string;extraction_id?:string|null;provenance?:{status?:string};entry_route_assumption?:{route:string;task:string;previous_route:string;source_quote:string;reason:string;reversible:boolean}}; plan_review?:{status?:string;findings?:Finding[];reason?:string}; source_coverage?:{status:string;note?:string}; source_tables?:{id:string;kind:string;reason:string;source_quote?:string;records?:unknown[]}[]; traceability?:{issues:string[];requirements:{requirement_id:string;dispositions:string[];routes:string[];source_excerpts:{quote:string}[]}[];source_blocks:{id:string;start:number;end:number;disposition:string;reason:string}[]} }

type RoutePrompt = {task_brief?:Record<string,unknown>;generation_prompt?:string;design?:string;implementation?:string;review?:string}
type PromptPackage = {version?:number;builder?:string;strategy?:string;global_brief?:Record<string,unknown>;route_prompts?:Record<string,RoutePrompt>}

function PromptUsed({run}:{run:Run}) {
  const state=run.state as Record<string,unknown>
  const execution=state.execution_plan as {agent_prompts?:PromptPackage}|undefined
  const specification=state.specification as {agent_prompts?:PromptPackage}|undefined
  const prompts=execution?.agent_prompts??specification?.agent_prompts
  const routes=prompts?.route_prompts??{}
  const routeList=Object.keys(routes)
  const [route,setRoute]=useState(routeList[0]??'')
  const [copied,setCopied]=useState(false)
  const selected=routes[route]??routes[routeList[0]??'']
  const global=prompts?.global_brief??{}
  const promptText=useMemo(()=>[
    '# '+(prompts?.builder??'Prompt Builder')+' - saved prompt package',
    'Run: '+run.id+' | '+run.ui_mode+' | '+run.ui_technology,
    '\n## Global brief\n'+JSON.stringify(global,null,2),
    '\n## Route: '+(route||'not selected')+'\n'+JSON.stringify(selected??{},null,2)
  ].join('\n'),[prompts?.builder,run.id,run.ui_mode,run.ui_technology,global,route,selected])
  if(!prompts||!routeList.length)return null
  async function copyPrompt(){
    try{await navigator.clipboard.writeText(promptText);setCopied(true);window.setTimeout(()=>setCopied(false),1800)}catch{setCopied(false)}
  }
  return <details className="prompt-used-panel">
    <summary>Prompt used - {routeList.length} page briefs</summary>
    <p>Saved Prompt Builder instructions for this version. The master prompt sets the product-wide direction; each screen prompt carries that route's SRS task, implementation constraints, and acceptance direction.</p>
    {(prompts.version??0)<3&&<p className="prompt-version-note" role="note">This version was created with the earlier compact prompt package (v{prompts.version??'unknown'}). The expanded SRS-derived prompt applies to new runs; a saved run's prompt record is not rewritten.</p>}
    <div className="prompt-used-controls"><label>Screen prompt<select value={routeList.includes(route)?route:routeList[0]} onChange={event=>setRoute(event.target.value)}>{routeList.map(path=><option key={path} value={path}>{String(routes[path]?.task_brief?.screen_title??path)} - {path}</option>)}</select></label><button type="button" className="outline-button" onClick={()=>void copyPrompt()}>{copied?'Copied':'Copy prompt'}</button></div>
    <div className="prompt-brief-grid"><article><h3>Shared brief</h3><p><b>Mode / output</b><br/>{String(global.mode??run.ui_mode)} - {String(global.technology??run.ui_technology)}</p><p><b>Visual direction</b><br/>{String(global.visual_direction??'Not recorded')}</p><p><b>Quality target</b><br/>{String(global.quality??'Not recorded')}</p><p><b>Source of truth</b><br/>{String(global.source_of_truth??'Not recorded')}</p></article><article><h3>Page-specific instructions</h3><p><b>Design</b><br/>{selected?.design??'Not recorded'}</p><p><b>Implementation</b><br/>{selected?.implementation??'Not recorded'}</p><p><b>Review</b><br/>{selected?.review??'Not recorded'}</p></article></div>
    {typeof global.master_prompt==='string'&&<article className="prompt-instruction"><h3>Master prompt</h3><pre>{global.master_prompt}</pre></article>}
    {selected?.generation_prompt&&<article className="prompt-instruction"><h3>Screen generation prompt</h3><pre>{selected.generation_prompt}</pre></article>}
    <details className="prompt-source-details"><summary>Show complete saved prompt payload</summary><pre>{promptText}</pre></details>
    <small>Prompt Builder package version {prompts.version??'unknown'} - {prompts.strategy??'strategy not recorded'}</small>
  </details>
}

export function GenerationPlan({run}:{run:Run}) {
  const spec=run.state.specification as Specification|undefined
  if(!spec?.screens||!spec.obligations)return <section className="generation-plan"><PromptUsed run={run}/></section>
  const tasks=(run.state.task_graph as {tasks?:Task[]}|undefined)?.tasks??[]
  const evidence=run.state.verification_evidence as {obligations?:Obligation[];release_status?:string}|undefined
  const obligations=evidence?.obligations??spec.obligations
  const pending=obligations.filter(o=>['NOT_TESTED','PARTLY_CHECKED','EXTERNAL_OBLIGATION','MANUAL'].includes(o.status)).length
  const sourceStatus=spec.source?.provenance?.status
  return <section className="generation-plan" aria-labelledby="generation-plan-title">
    <h2 id="generation-plan-title">SRS generation plan</h2>
    <PromptUsed run={run}/>
    {!!run.state.poc_acceptance&&<PocSummary value={run.state.poc_acceptance as PocResult}/> }
    {spec.source&&<div className="agent-map-activity" role="note"><h3>Source provenance</h3><p>{sourceStatus==='VERIFIED_EXTRACTION'?`Linked to uploaded SRS extraction ${spec.source.extraction_id}.`:'Legacy project requirements draft only; the original uploaded SRS is not linked, so complete source coverage cannot be established.'}</p>{spec.source.entry_route_assumption&&<p>Entry-page assumption: “{spec.source.entry_route_assumption.task}” is served at {spec.source.entry_route_assumption.route} (previous route {spec.source.entry_route_assumption.previous_route}). {spec.source.entry_route_assumption.reason} This choice is reversible.</p>}</div>}
    {spec.plan_review&&<p role="status">Independent source-to-screen plan review: {spec.plan_review.status??'not recorded'}{spec.plan_review.reason?` · ${spec.plan_review.reason}`:''}{spec.plan_review.findings?.length?` · ${spec.plan_review.findings.length} finding(s)`:''}</p>}
    <p>Frontend only Â· {spec.screens.length} screens Â· {spec.obligations.length} obligations Â· {tasks.length} agent tasks</p>
    <p role="status">{spec.gate==='BLOCKED'?'Blocked by specification findings':evidence?.release_status==='BLOCKED'?'Browser journeys or source checks failed; fix the listed issues before approval':evidence?.release_status==='REVIEW_REQUIRED'?'Generated output requires functional and manual review':'Specification reviewed; implementation and verification continue'}. {pending>0&&`${pending} obligations still need testing or external evidence.`}</p>
    {spec.review_findings.length>0&&<details><summary>Specification findings ({spec.review_findings.length})</summary>{spec.review_findings.map((f,i)=><article key={i}><strong>{f.severity}: {f.message}</strong><p>{f.action}</p><blockquote>{f.source_quote}</blockquote></article>)}</details>}
    {spec.questions.length>0&&<details><summary>Assumptions and source uncertainties ({spec.questions.length})</summary><ul>{spec.questions.map(q=><li key={q.id}>{q.message}</li>)}</ul></details>}
    {spec.traceability&&<details><summary>Source coverage and page mapping ({spec.traceability.requirements.length} requirements)</summary><p>Every source block is accounted for. Mapping needs review against the SRS; it does not prove correct implementation.</p>{spec.traceability.issues.length>0&&<ul>{spec.traceability.issues.map(issue=><li key={issue}>{issue}</li>)}</ul>}{spec.traceability.requirements.map(r=><article key={r.requirement_id}><strong>{r.requirement_id} Â· {r.dispositions.join(', ')}</strong><p>{r.routes.length?r.routes.join(', '):'External or manual evidence required'}</p>{r.source_excerpts.map((e,i)=><blockquote key={i}>{e.quote}</blockquote>)}</article>)}<details><summary>Source block dispositions</summary>{spec.traceability.source_blocks.map(b=><p key={b.id}>Characters {b.start}â€“{b.end} Â· {b.disposition}: {b.reason}</p>)}</details></details>}
    {!!spec.source_tables?.length&&<details><summary>Source table interpretation ({spec.source_tables.length})</summary><p>Product records supply mock data. Navigation, requirements, tests and governance tables remain specification evidence.</p>{spec.source_tables.map(t=><article key={t.id}><strong>{t.kind.replaceAll('_',' ')} Â· {t.records?.length??0} supplied records</strong><p>{t.reason}</p>{t.source_quote&&<pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{t.source_quote}</pre>}</article>)}</details>}
    <details><summary>Agent responsibilities and progress</summary><div className="plan-table" role="table" aria-label="Agent tasks"><div role="row"><b role="columnheader">Agent task</b><b role="columnheader">Page</b><b role="columnheader">Status</b></div>{tasks.map(t=><div role="row" key={t.id}><span role="cell">{t.capability}<small>{t.agent_id}</small><details><summary>Task requirements and review</summary><p>{t.responsibility}</p><small>Requirements: {t.requirement_ids.join(', ')||'Shared contract'} Â· Depends on: {t.depends_on?.join(', ')||'Source review'}{t.reviewed_by&&` Â· Reviewer: ${t.reviewed_by}`}</small>{t.task_contract?.criteria.map(c=><p key={c.id}><strong>{c.requirement_id??c.id}</strong> Â· {typeof c.description==='string'?c.description:JSON.stringify(c.description)}</p>)}{t.evidence.filter((e):e is ReviewEvidence=>typeof e!=='string').map((e,i)=><div key={i}>{e.checks?.map(c=><p key={c.criterion_id}><strong>{c.status} Â· {c.criterion_id}</strong> Â· {c.reason}</p>)}</div>)}</details></span><span role="cell">{t.route??'Shared'}</span><span role="cell">{t.status.replaceAll('_',' ')}{t.evidence.length>0&&<small>{evidenceText(t.evidence.at(-1))}</small>}</span></div>)}</div></details>
    <details><summary>Requirement evidence and remaining work</summary><p>Source presence and a successful browser build do not prove workflows or standards compliance.</p>{obligations.map(o=><article key={o.id}><strong>{o.requirement_id??'User journey'} Â· {o.status.replaceAll('_',' ')}</strong><p>{o.description}</p><small>{o.routes.join(', ')}</small><p>{o.action??'Implement and verify against the source.'}</p></article>)}</details>
  </section>
}


type PocResult={status:string;coverage_percent:number|null;target_percent:number;passed:number;applicable:number;not_checked:number;gaps:{route:string;description:unknown;reason:string}[];warnings:{message:string}[];coverage_basis:string;functional_status?:string;browser_results?:{status:string}[];source_coverage?:{status:string;registered_requirements?:number;unmapped_ui_obligations?:{requirement_id:string;description:string}[];note?:string};plan_review?:{status?:string;findings?:Finding[];reason?:string};visual_review?:{status?:string;reason?:string}}
function PocSummary({value}:{value:PocResult}) {
  const source=value.source_coverage
  const unmapped=source?.unmapped_ui_obligations??[]
  const browser=value.browser_results??[]
  return <div className="agent-map-activity">
    <h3>{value.status==='POC_TARGET_MET'?'POC target reached':'Partial POC'}</h3>
    <p>Per-screen artifact review: {value.coverage_percent===null?'Not established':value.coverage_percent+'%'} · Target {value.target_percent}% · {value.passed}/{value.applicable} criteria supported · {value.not_checked} not checked.</p>
    <p>{value.coverage_basis} Preview and ZIP remain available with disclosed gaps.</p>
    {source&&<p>Source mapping: {source.status.replaceAll('_',' ')}{source.registered_requirements!==undefined?` · ${source.registered_requirements} obligations registered`:''} · {unmapped.length} UI obligations need a route. {source.note}</p>}
    {value.plan_review&&<p>Independent planning review: {value.plan_review.status??'not recorded'}{value.plan_review.findings?.length?` · ${value.plan_review.findings.length} finding(s)`:''}{value.plan_review.reason?` · ${value.plan_review.reason}`:''}</p>}
    {value.visual_review&&<p>Rendered visual review: {value.visual_review.status??'not recorded'}{value.visual_review.reason?` · ${value.visual_review.reason}`:''}</p>}
    <p>Browser checks: {browser.filter(r=>r.status==='PASSED').length} passed · {browser.filter(r=>r.status==='FAILED').length} failed · {value.functional_status??'Not checked'}. Functional failures keep this output labelled Partial POC. Optional checks may remain unexecuted.</p>
    {(value.gaps.length>0||value.warnings.length>0||unmapped.length>0||!!value.plan_review?.findings?.length)&&<details><summary>Remaining gaps and warnings ({value.gaps.length+value.warnings.length+unmapped.length+(value.plan_review?.findings?.length??0)})</summary>
      {unmapped.map((item,i)=><p key={'source-'+i}><b>{item.requirement_id}</b> · {item.description}</p>)}
      {(value.plan_review?.findings??[]).map((finding,i)=><article key={'review-'+i}><b>{finding.severity}: {finding.message}</b><p>{finding.action}</p><blockquote>{finding.source_quote}</blockquote></article>)}
      {value.gaps.map((g,i)=><p key={i}><b>{g.route}</b> · {typeof g.description==='string'?g.description:JSON.stringify(g.description)}: {g.reason}</p>)}
      {value.warnings.map((w,i)=><p key={'warning'+i}>{w.message}</p>)}
    </details>}
  </div>
}
