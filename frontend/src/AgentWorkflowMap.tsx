import { useEffect, useMemo, useState } from 'react'
import { Background, Controls, MarkerType, Position, ReactFlow, useReactFlow, type Edge, type Node } from '@xyflow/react'
import type { Run } from './api'
import './workflow-map.css'

type Task = {task_type?:string;id:string;name?:string;capability:string;parent_agent?:string;responsibility?:string;route?:string;status:string;attempts?:number;depends_on?:string[];requirement_ids?:string[];mandatory?:boolean;mandatory_reason?:string;evidence?:unknown[];history?:{at:string;status:string;attempt:number}[]}
type Event = {id:number;at:string;role?:string;task_id?:string;status:string;message:string;attempt?:number;cycle_id?:string;kind?:string;capability?:string;cache_hit?:boolean;activity_status?:string}
type Role = {id:string;name:string;status:string}
type Workflow = {execution_tasks?:Task[];roles:Role[];events:Event[];cycles:{id:string;kind:string;started_at:string}[]}
const defaults: [string,string][] = [['requirements','Requirements Agent'],['planner','Planner Agent'],['prompt-builder','Prompt Builder Agent'],['domain-research','Domain Inspiration Agent'],['standard-ui','Standard UI Agent'],['dbim-ui','DBIM UI Agent'],['generation','Generation Agent'],['review','Review Agent'],['compliance','Compliance Agent'],['correction','Correction Agent']]
function parent(t:Task,mode:string) {return t.parent_agent??({'domain-inspiration':'domain-research','ux-design':mode==='DBIM'?'dbim-ui':'standard-ui','mock-data':'generation','screen-implementation':'generation','integration':'generation','packaging':'generation','standards-review':'compliance','feedback-edit':'correction'} as Record<string,string>)[t.capability]??'review'}
function statusLabel(value:string) {return value.replaceAll('_',' ').toLowerCase()}
function time(value:string) {return new Date(value).toLocaleString()}
function accepted(s:string) {return ['ACCEPTED','APPROVED','ACCEPTED_WITH_WARNINGS'].includes(s)}
function Focus({target,enabled}:{target:string;enabled:boolean}) {
  const flow=useReactFlow()
  useEffect(()=>{if(enabled&&target){const timer=setTimeout(()=>flow.fitView({nodes:[{id:target}],maxZoom:1,padding:.5,duration:350}),250);return()=>clearTimeout(timer)}},[target,enabled,flow])
  return null
}
export function AgentWorkflowMap({run}:{run:Run}) {
  const workflow=run.state.agent_workflow as Workflow|undefined
  const graphTasks=(run.state.task_graph as {tasks?:Task[]}|undefined)?.tasks
  // New runs use task_graph as the sole worker record. Older runs without a
  // graph may still have observed-call entries; keep those readable as legacy.
  const recordedTasks=graphTasks?.length?graphTasks:(workflow?.execution_tasks??[])
  const recordedRoles=workflow?.roles??defaults.map(([id,name])=>({id,name,status:(id==='standard-ui'&&run.ui_mode==='DBIM')||(id==='dbim-ui'&&run.ui_mode!=='DBIM')||(id==='domain-research'&&run.ui_mode==='DBIM')?'NOT_APPLICABLE':'NO_HISTORY'}))
  const roleEvidence=new Set([...(workflow?.events??[]).map(event=>event.role).filter((id):id is string=>!!id),...recordedTasks.map(task=>parent(task,run.ui_mode))])
  const roles=recordedRoles.filter(r=>r.status!=='NOT_APPLICABLE' && roleEvidence.has(r.id) && !(r.id==='standard-ui'&&run.ui_mode==='DBIM') && !(r.id==='dbim-ui'&&run.ui_mode!=='DBIM') && !(r.id==='domain-research'&&run.ui_mode==='DBIM'))
  const tasks=recordedTasks.filter(t=>t.status!=='NOT_APPLICABLE' && roles.some(r=>r.id===parent(t,run.ui_mode)))
  const [selected,setSelected]=useState('')
  const [collapsed,setCollapsed]=useState<string[]>([])
  const [expanded,setExpanded]=useState<string[]>([])
  const [filter,setFilter]=useState('ALL')
  const [follow,setFollow]=useState(false)
  const [mobile,setMobile]=useState(()=>window.matchMedia('(max-width:700px)').matches)
  const [eventCount,setEventCount]=useState(50)
  useEffect(()=>{const q=window.matchMedia('(max-width:700px)');const update=()=>setMobile(q.matches);q.addEventListener('change',update);return()=>q.removeEventListener('change',update)},[])
  const selectedTask=tasks.find(t=>t.id===selected)
  const selectedRole=roles.find(r=>'role:'+r.id===selected)
  const events=workflow?.events??[]
  const running=tasks.find(t=>t.status==='RUNNING')
  const runningRole=roles.find(r=>r.status==='RUNNING')
  const runningOwner=running?parent(running,run.ui_mode):''
  useEffect(()=>{if(follow&&runningOwner)setCollapsed(c=>c.includes(runningOwner)?c.filter(x=>x!==runningOwner):c)},[follow,runningOwner])
  const graph=useMemo(()=>{
    const nodes:Node[]=[];const edges:Edge[]=[];const visible=new Map<string,string>()
    let offset=0
    const first=(role:string)=>{
      const stamps=events.filter(e=>e.role===role && !['PENDING','QUEUED'].includes(e.status)).map(e=>Date.parse(e.at)).filter(Number.isFinite)
      return stamps.length?Math.min(...stamps):Infinity
    }
    const orderedRoles=roles.map((role,index)=>({role,index})).sort((a,b)=>first(a.role.id)-first(b.role.id)||a.index-b.index).map(item=>item.role)
    orderedRoles.forEach(r=>{
      const workers=tasks.filter(t=>parent(t,run.ui_mode)===r.id)
      const active=r.status==='RUNNING'||workers.some(t=>t.status==='RUNNING')
      const completed=['PRODUCED','ACCEPTED','APPROVED','CACHED'].includes(r.status)&&!workers.some(t=>['RUNNING','PENDING'].includes(t.status))
      const folded=!active&&(collapsed.includes(r.id)||(completed&&!expanded.includes(r.id)))
      const roleId='role:'+r.id
      const x=mobile?0:165;const y=offset
      nodes.push({id:roleId,position:{x,y},sourcePosition:Position.Bottom,targetPosition:Position.Top,style:{width:290},className:`agent-node agent-role status-${r.status.toLowerCase()}`,data:{label:<div className="agent-map-label"><div className="agent-badges"><span>Fixed agent</span><span>Capability owner</span></div><strong>{r.name}</strong><span className={`agent-status status-${r.status.toLowerCase()}`}>{statusLabel(r.status)}</span><small>{workers.length} task{workers.length===1?'':'s'} · {folded?'collapsed':'expanded'}</small></div>}})
      const local=new Map(workers.map(t=>[t.id,t]))
      const ranks=new Map<string,number>()
      function rank(id:string,visiting=new Set<string>()):number {
        if(ranks.has(id))return ranks.get(id)!
        if(visiting.has(id))return 0
        const next=new Set(visiting);next.add(id)
        const deps=(local.get(id)?.depends_on??[]).filter(d=>local.has(d))
        const value=deps.length?1+Math.max(...deps.map(d=>rank(d,next))):0
        ranks.set(id,value);return value
      }
      workers.forEach(t=>rank(t.id))
      const layers=[...new Set(ranks.values())].sort((a,b)=>a-b)
      const positions=new Map<string,{x:number;y:number}>();let rows=0
      layers.forEach(layer=>{
        const members=workers.filter(t=>ranks.get(t.id)===layer).sort((a,b)=>{
          const firstTask=(t:Task)=>Math.min(...(t.history??[]).filter(h=>h.status!=='PENDING').map(h=>Date.parse(h.at)),Infinity)
          return firstTask(a)-firstTask(b)
        })
        members.forEach((t,j)=>positions.set(t.id,{x:mobile?10:(j%2)*330,y:y+195+(rows+Math.floor(j/(mobile?1:2)))*235}))
        rows+=Math.ceil(members.length/(mobile?1:2))
      })
      workers.forEach(t=>{
        visible.set(t.id,folded?roleId:t.id)
        if(folded)return
        const matches=filter==='ALL'||filter==='RUNNING'&&t.status==='RUNNING'||filter==='FAILED'&&['FAILED','BLOCKED','REVIEW_ERROR','NEEDS_CORRECTION','NEEDS_REVIEW'].includes(t.status)||filter==='REQUIRED'&&t.mandatory===true
        const waiting=(t.depends_on??[]).filter(d=>{const dep=tasks.find(a=>a.id===d);return dep&&!accepted(dep.status)})
        nodes.push({id:t.id,position:positions.get(t.id)!,sourcePosition:Position.Bottom,targetPosition:Position.Top,style:{width:mobile?270:290,opacity:matches?1:.3},className:`agent-node status-${t.status.toLowerCase()}`,data:{label:<div className="agent-map-label"><div className="agent-badges"><span className="badge-dynamic">{t.task_type==='OBSERVED_EXECUTION'?'Legacy call':'Dynamic task'}</span>{t.mandatory&&<span className="badge-required" title={t.mandatory_reason}>Required</span>}</div><strong>{t.name??t.capability.replaceAll('-',' ')}</strong><span className={`agent-status status-${t.status.toLowerCase()}`}>{statusLabel(t.status)}</span><small>{t.route??'Shared task'} · {t.attempts??0} attempts</small>{waiting.length>0&&!accepted(t.status)&&<small>Waiting for {waiting.length} prerequisite{waiting.length>1?'s':''}</small>}</div>}})
        edges.push({id:'owns:'+t.id,source:roleId,target:t.id,style:{stroke:'#a6b4c9',strokeDasharray:'4 4'}})
      })
      offset+=195+(folded?0:rows*235)+70
    })
    const connected=new Set<string>()
    tasks.forEach(t=>(t.depends_on??[]).forEach(d=>{const source=visible.get(d),target=visible.get(t.id);if(!source||!target||source===target||connected.has(source+'>'+target))return;connected.add(source+'>'+target);edges.push({id:'dep:'+d+'>'+t.id,source,target,animated:t.status==='RUNNING',markerEnd:{type:MarkerType.ArrowClosed},style:{stroke:t.status==='RUNNING'?'#2557af':'#7c8ca8',strokeWidth:1.5}})}))
    return {nodes,edges}

  },[roles,tasks,run.ui_mode,collapsed,expanded,filter,mobile,events])
  const toggle=(id:string)=>{const r=roles.find(r=>r.id===id);const folded=collapsed.includes(id)||(['PRODUCED','ACCEPTED','APPROVED','CACHED'].includes(r?.status??'')&&!expanded.includes(id));setCollapsed(c=>folded?c.filter(x=>x!==id):[...c,id]);setExpanded(c=>folded?[...c.filter(x=>x!==id),id]:c.filter(x=>x!==id))}
  const counts={accepted:tasks.filter(t=>accepted(t.status)).length,running:tasks.filter(t=>t.status==='RUNNING').length,pending:tasks.filter(t=>t.status==='PENDING').length,blocked:tasks.filter(t=>['FAILED','BLOCKED','REVIEW_ERROR','NEEDS_CORRECTION','NEEDS_REVIEW'].includes(t.status)).length}
  const attentionTasks=tasks.filter(t=>['FAILED','BLOCKED','REVIEW_ERROR','NEEDS_CORRECTION','NEEDS_REVIEW'].includes(t.status))
  return <section className="agent-workflow" aria-labelledby="agent-workflow-heading">
    <div className="agent-workflow-heading"><div><h2 id="agent-workflow-heading">Agent workflow map</h2><p>Version run {run.id.slice(0,8)} · {run.ui_mode} · {tasks.length} recorded tasks · {statusLabel(run.status)}</p></div></div>
    <div className="agent-map-toolbar"><label>Highlight tasks <select value={filter} onChange={e=>setFilter(e.target.value)}><option value="ALL">All tasks</option><option value="RUNNING">Running</option><option value="FAILED">Blocked / needs attention</option><option value="REQUIRED">Required tasks</option></select></label><button onClick={()=>{setCollapsed([]);setExpanded(roles.map(r=>r.id))}}>Expand all</button><button onClick={()=>{setExpanded([]);setCollapsed(roles.map(r=>r.id))}}>Collapse completed / waiting</button><button aria-pressed={follow} onClick={()=>{if(running)setCollapsed(c=>c.filter(x=>x!==parent(running,run.ui_mode)));setFollow(!follow)}}>Follow running task</button></div>
    <p className="agent-map-activity" role="status">{running?'Running: '+(running.name??running.capability):runningRole?'Active agent: '+runningRole.name:'No task currently running.'} · {counts.accepted} accepted · {counts.running} running · {counts.pending} pending · {counts.blocked} need attention</p>
    {attentionTasks.length>0&&<aside className="agent-attention-summary" aria-label="Tasks needing attention"><strong>{attentionTasks.length} tasks need attention</strong><p>These tasks stopped after their correction attempts or require a review decision. Open a task below to see its recorded evidence.</p><ul>{attentionTasks.slice(0,4).map(t=><li key={t.id}><button type="button" onClick={()=>setSelected(t.id)}>{t.name??t.capability} · {statusLabel(t.status)}</button><span>{typeof t.evidence?.at(-1)==='string'?String(t.evidence.at(-1)):t.evidence?.length?'Review evidence recorded':'No evidence recorded'}</span></li>)}</ul>{attentionTasks.length>4&&<small>Showing 4 of {attentionTasks.length}; use the attention filter to inspect the rest.</small>}</aside>}
    <p className="agent-map-note">Fixed agents own capabilities; dynamic tasks are created from this run’s screens and shared work. Groups are ordered by first recorded activity. Solid arrows show declared task dependencies; dotted lines show task ownership. Model requests and prompt-building activity appear in the timeline, not as extra workers. Not-applicable and unused agents are hidden. Select an agent to inspect its tasks. Required marks a pipeline gate, not a claim that every source requirement is mandatory.</p>
    {!workflow&&<p className="agent-map-note">{['QUEUED','ANALYZING_REQUIREMENTS','PLANNING','GENERATING','RENDERING'].includes(run.status)?'Waiting for captured execution events; workers appear as the task plan is created.':'Historical snapshot: recorded task states are shown where available. Detailed agent history was not captured for this older version.'}</p>}
    <div className="agent-map-canvas"><ReactFlow key={run.id+(mobile?'-mobile':'-desktop')} nodes={graph.nodes} edges={graph.edges} defaultViewport={{x:24,y:32,zoom:mobile?.8:.85}} minZoom={0.03} maxZoom={1.6} nodesDraggable={false} nodesConnectable={false} onMoveStart={event=>{if(event)setFollow(false)}} onNodeClick={(_,node)=>setSelected(node.id)}><Background/><Controls showInteractive={false}/><Focus enabled={follow} target={running?.id??(runningRole?'role:'+runningRole.id:'')}/></ReactFlow></div>
    <div className="agent-map-legend"><span>Grey · Pending</span><span className="status-running">Blue · Running</span><span className="status-accepted">Green · Accepted</span><span className="status-needs_review">Amber · Review / correction</span><span className="status-failed">Red · Failed / blocked</span><span className="status-cached">Purple · Cached</span><span>Badges: Fixed agent / Dynamic task / Required</span></div>
    <details open={!!selected}><summary>Fixed agents and dynamic tasks</summary>{selectedRole&&<div><p>{selectedRole.name} · {statusLabel(selectedRole.status)}</p><button onClick={()=>toggle(selectedRole.id)}>{collapsed.includes(selectedRole.id)?'Expand tasks':'Collapse tasks'}</button></div>}<div className="agent-task-picker">{(selectedRole?tasks.filter(t=>parent(t,run.ui_mode)===selectedRole.id):tasks).map(t=><button key={t.id} onClick={()=>setSelected(t.id)}>{t.name??t.capability} · {statusLabel(t.status)}</button>)}</div>{selectedTask&&<article><h3>{selectedTask.name??selectedTask.capability}</h3><p>{selectedTask.responsibility}</p><p>Owner: {roles.find(r=>r.id===parent(selectedTask,run.ui_mode))?.name} · Route: {selectedTask.route??'Shared task'} · Attempts: {selectedTask.attempts??0}</p>{selectedTask.mandatory&&<p>Required: {selectedTask.mandatory_reason}</p>}<p>Requirements: {selectedTask.requirement_ids?.join(', ')||'Shared contract'}</p><p>Dependencies: {selectedTask.depends_on?.map(d=>{const t=tasks.find(t=>t.id===d);return (t?.name??d)+' ('+statusLabel(t?.status??'UNKNOWN')+')'}).join(', ')||'None'}</p>{selectedTask.evidence?.map((e,i)=><pre key={i}>{typeof e==='string'?e:JSON.stringify(e,null,2)}</pre>)}{selectedTask.history?.map((h,i)=><p key={i}>{time(h.at)} · {statusLabel(h.status)} · Attempt {h.attempt}</p>)}</article>}</details>
    <details><summary>Execution timeline ({events.length} events · {workflow?.cycles?.length??0} cycles)</summary><p>Task state changes are the execution record. Model requests are shown as activity within their owning fixed agent. Same-version feedback adds another cycle; earlier history remains available.</p>{events.length>eventCount&&<button onClick={()=>setEventCount(n=>n+100)}>Show 100 earlier events</button>}<ol className="agent-timeline">{events.slice(-eventCount).map(e=><li key={e.id}><time>{time(e.at)}</time><strong>{roles.find(r=>r.id===e.role)?.name??'Run'}{e.capability?` · ${e.capability.replaceAll('-',' ')}`:''}</strong><span>{e.message}</span><small>{e.kind==='MODEL_REQUEST'?(e.cache_hit?'Cached model result':'Model request')+' · ':''}{statusLabel(e.activity_status??e.status)} · Cycle {e.cycle_id??'generation'}{e.attempt?` · Attempt ${e.attempt}`:''}</small></li>)}</ol></details>
  </section>
}


