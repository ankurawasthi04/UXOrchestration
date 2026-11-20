import ModelUsageDetails from './ModelUsageDetails'
import { useEffect, useRef, useState } from 'react'

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { ReactFlow, Background, Controls, type Edge, type Node } from '@xyflow/react'

import '@xyflow/react/dist/style.css'

import './assets.css'

import { PreviewPanel } from './PreviewPanel'

import Editor from '@monaco-editor/react'

import { Activity, ArrowDownLeft, ArrowRight, Bot, Check, ChevronDown, CircleHelp, Clock3, Code2, FileText, FolderKanban, LayoutDashboard, LoaderCircle, Plus, Radio, Settings2, ShieldCheck, Sparkles, Workflow, X } from 'lucide-react'

import { api, type AssetCategory, type Project, type ProjectWrite, type Run, type RunEvent, type SrsAnalysisProgress, type UIMode } from './api'

import { useWorkspace } from './store'

import AgentSettingsPage from './AgentSettingsPage'

import ConfigurationPage from './ConfigurationPage'

import { type ThemeId } from './ThemeSettingsPage'



const stages = ['Requirements', 'Planning', 'Mode review', 'Generating', 'Validation', 'Review', 'Package']

const statusLabels: Record<string, string> = {

  QUEUED: 'Queued', ANALYZING_REQUIREMENTS: 'Analyzing requirements', RETRIEVING_KNOWLEDGE: 'Retrieving DBIM knowledge', PLANNING: 'Planning', GENERATING: 'Generating', BUILDING: 'Building', RENDERING: 'Rendering', REVIEWING: 'Reviewing', CORRECTING: 'Correcting', WAITING_FOR_APPROVAL: 'Waiting for approval', PACKAGING: 'Packaging', COMPLETED: 'Complete', FAILED: 'Failed', FAILED_REVIEW: 'Review needed',

}

const workflowNodes: Node[] = [

  { id: 'input', position: { x: 0, y: 90 }, data: { label: 'Requirements' }, type: 'input' },

  { id: 'route', position: { x: 180, y: 90 }, data: { label: 'UI mode router' } },

  { id: 'standard', position: { x: 385, y: 10 }, data: { label: 'Standard UI plan' } },

  { id: 'dbim', position: { x: 385, y: 170 }, data: { label: 'DBIM rules + plan' } },

  { id: 'generate', position: { x: 600, y: 90 }, data: { label: 'Generate + validate' } },

  { id: 'review', position: { x: 800, y: 90 }, data: { label: 'Mode-aware review' }, type: 'output' },

]

const workflowEdges: Edge[] = [

  { id: 'e1', source: 'input', target: 'route', animated: true },

  { id: 'e2', source: 'route', target: 'standard', label: 'STANDARD' },

  { id: 'e3', source: 'route', target: 'dbim', label: 'DBIM' },

  { id: 'e4', source: 'standard', target: 'generate' },

  { id: 'e5', source: 'dbim', target: 'generate' },

  { id: 'e6', source: 'generate', target: 'review', animated: true },

]



function App() {

  const [page, setPage] = useState<'overview' | 'workflow' | 'code' | 'settings' | 'agents' | 'new-project'>('overview')

  const [editingProjectId, setEditingProjectId] = useState<string | null>(null)

  const [theme, setTheme] = useState<ThemeId>(() => {

    const stored = window.localStorage.getItem('ux-theme-pattern')

    return stored && ['enterprise', 'blue-enterprise', 'soft-minimal', 'agentic', 'dark-enterprise'].includes(stored) ? stored as ThemeId : 'enterprise'

  })

  const { activeRun, setActiveRun } = useWorkspace()

  const queryClient = useQueryClient()

  const projectsQuery = useQuery({ queryKey: ['projects'], queryFn: api.projects })

  const createProject = useMutation({

    mutationFn: api.createProject,

    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['projects'] }),

  })

  const updateProject = useMutation({

    mutationFn: ({ id, payload }: { id: string; payload: Partial<Omit<Project, 'id' | 'created_at'>> }) => api.updateProject(id, payload),

    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['projects'] }),

  })

  const runQuery = useQuery({ queryKey: ['run', activeRun?.id], queryFn: () => api.run(activeRun!.id), enabled: !!activeRun?.id, refetchInterval: (query) => ['COMPLETED', 'FAILED', 'FAILED_REVIEW'].includes(query.state.data?.status ?? '') ? false : 1600 })

  const eventQuery = useQuery({ queryKey: ['events', activeRun?.id], queryFn: () => api.events(activeRun!.id), enabled: !!activeRun?.id, refetchInterval: 1800 })

  useEffect(() => {

    if (runQuery.data) setActiveRun(runQuery.data)

  }, [runQuery.data, setActiveRun])

  useEffect(() => {

    document.documentElement.dataset.theme = theme

    window.localStorage.setItem('ux-theme-pattern', theme)

  }, [theme])



  const projects = projectsQuery.data ?? []

  const latest = runQuery.data ?? activeRun

  const events = eventQuery.data ?? []



  return <div className="shell">

    <aside className="sidebar">

      <div className="brand"><span className="brand-mark"><span /></span><span>UX Orchestration</span></div>

      <div className="workspace-label">WORKSPACE <ChevronDown size={13} /></div>

      <div className="workspace-select"><span className="workspace-avatar">N</span><span><b>Northstar Studio</b><small>Personal workspace</small></span><ChevronDown size={14} /></div>

      <div className="nav-caption">BUILD</div>

      <button className={`nav-link ${page === 'overview' ? 'selected' : ''}`} onClick={() => setPage('overview')}><LayoutDashboard size={17} />Overview</button>

      <button className={`nav-link ${page === 'workflow' ? 'selected' : ''}`} onClick={() => setPage('workflow')}><Workflow size={17} />Workflow</button>

      <button className={`nav-link ${page === 'code' ? 'selected' : ''}`} onClick={() => setPage('code')}><Code2 size={17} />Source & preview</button>

      <div className="nav-caption nav-caption-gap">MANAGE</div>

      <button className="nav-link" onClick={() => { setEditingProjectId(null); setPage('new-project') }}><FolderKanban size={17} />Projects <span className="nav-count">{projects.length}</span></button>

      <button className={`nav-link ${page === 'agents' ? 'selected' : ''}`} onClick={() => setPage('agents')}><Bot size={17} />Agents</button>

      <button className={`nav-link ${page === 'settings' ? 'selected' : ''}`} onClick={() => setPage('settings')}><Settings2 size={17} />Configuration</button>

      <div className="sidebar-bottom"><div className="online"><span className="online-dot" />All systems operational</div><div className="profile"><div className="profile-avatar">EY</div><span><b>EY Assest</b><small>Administrator</small></span><ChevronDown size={15} /></div></div>

    </aside>



    <main className="main">

      <header className="topbar"><div className="crumb"><span>Workspace</span><span className="slash">/</span><b>{page === 'overview' ? 'Overview' : page === 'workflow' ? 'Workflow' : page === 'code' ? 'Source & preview' : page === 'agents' ? 'Agents' : page === 'new-project' ? 'New project' : 'Configuration'}</b></div><div className="top-actions"><span className="env-pill"><span />DEV ENVIRONMENT</span><button className="icon-button" title="Help"><CircleHelp size={17} /></button><div className="top-avatar">AS</div></div></header>



      {page === 'overview' && <div className="content">

        <section className="page-heading"><div><div className="eyebrow"><span className="eyebrow-line" />GENERATION WORKSPACE</div><h1>Build something<br /><em>considered.</em></h1><p>Turn requirements into production-ready web experiences.</p></div><button className="primary-button" onClick={() => { setEditingProjectId(null); setPage('new-project') }}><Plus size={17} />New project</button></section>



        <section className="metrics"><div className="metric"><div className="metric-head">PROJECTS <FolderKanban size={16} /></div><div className="metric-number">{projects.length.toString().padStart(2, '0')}</div><div className="metric-foot">Across your workspace</div></div><div className="metric"><div className="metric-head">ACTIVE RUN <Radio size={16} /></div><div className="metric-number metric-state">{latest ? statusLabels[latest.status] ?? latest.status : '—'}</div><div className="metric-foot">{latest ? `${latest.ui_mode} mode · ${latest.id.slice(0, 8)}` : 'No generation in progress'}</div></div><div className="metric"><div className="metric-head">QUALITY GATE <ShieldCheck size={16} /></div><div className="metric-number metric-state">{latest?.status === 'COMPLETED' ? 'Ready' : 'Enabled'}</div><div className="metric-foot">Build and review pipeline</div></div></section>



        <section className="work-grid"><div className="panel project-panel"><div className="section-head"><div><span className="section-kicker">YOUR WORK</span><h2>Recent projects</h2></div><button className="text-button" onClick={() => { setEditingProjectId(null); setPage('new-project') }}>Create project <ArrowRight size={14} /></button></div>

          {projectsQuery.isLoading ? <div className="empty-state">Loading projects…</div> : projects.length ? <div className="project-list">{projects.map((project) => <ProjectRow key={project.id} project={project} onRun={async () => { const run = await api.createRun(project.id); setActiveRun(run) }} onEdit={() => { setEditingProjectId(project.id); setPage('new-project') }} />)}</div> : <div className="empty-state"><div className="empty-art"><span /><span /><span /></div><b>Your next project starts here</b><p>Add requirements, select a generation mode, and let the workflow take it from there.</p><button className="outline-button" onClick={() => { setEditingProjectId(null); setPage('new-project') }}><Plus size={15} />Create first project</button></div>}

        </div>

        <div className="panel run-panel"><div className="section-head"><div><span className="section-kicker">LIVE ACTIVITY</span><h2>Run monitor</h2></div><span className={`status-chip ${latest?.status === 'COMPLETED' ? 'done' : latest ? 'running' : 'idle'}`}>{latest ? statusLabels[latest.status] : 'Standby'}</span></div>

          {latest ? <><RunMonitor key={latest.id} run={latest} events={events} onApprove={async () => {
            await api.approve(latest.id)
            const approvedRun: Run = {...latest, status:'COMPLETED', state:{...latest.state, approval_status:'APPROVED'}}
            queryClient.setQueryData(['run', latest.id], approvedRun)
            setActiveRun(approvedRun)
            await Promise.all([queryClient.invalidateQueries({queryKey:['run',latest.id]}), queryClient.invalidateQueries({queryKey:['events',latest.id]})])
          }} /><LiveReleaseProgress run={latest} /></> : <div className="monitor-empty"><div className="monitor-orbit"><Activity size={21} /></div><b>Nothing running yet</b><p>Start a project to see its generation stages, events, and review state here.</p><button className="quiet-button" onClick={() => setPage('new-project')}>Start a generation <ArrowRight size={14} /></button></div>}

        </div></section>

      </div>}



      {page === 'workflow' && <div className="content subpage"><div className="subpage-head"><div className="eyebrow"><span className="eyebrow-line" />ORCHESTRATION</div><h1>Workflow <em>map.</em></h1><p>Mode selection determines planning and review branches before generation begins.</p></div><div className="panel flow-panel"><div className="section-head"><div><span className="section-kicker">CURRENT VERSION</span><h2>Website generation · v1</h2></div><span className="status-chip done">Validated</span></div><div className="flow-canvas"><ReactFlow nodes={workflowNodes} edges={workflowEdges} fitView fitViewOptions={{ padding: 0.18 }} nodesDraggable={false} nodesConnectable={false} proOptions={{ hideAttribution: true }}><Background color="#dce3df" gap={22} /><Controls /></ReactFlow></div><div className="flow-legend"><span><i className="legend-standard" />Standard route</span><span><i className="legend-dbim" />DBIM retrieves versioned rules before planning</span><span className="flow-lock"><ShieldCheck size={14} />Run mode is immutable</span></div></div></div>}



      {page === 'code' && <CodePage run={latest} />}

      {page === 'settings' && <ConfigurationPage theme={theme} onThemeChange={setTheme} />}

      {page === 'agents' && <AgentSettingsPage />}

      {page === 'new-project' && <ProjectWizard asPage existingProject={editingProjectId ? (projects.find((project) => project.id === editingProjectId) ?? null) : null} onClose={() => { setEditingProjectId(null); setPage('overview') }} onSubmit={(payload, savedProjectId) => {

        if (savedProjectId || editingProjectId) return updateProject.mutateAsync({ id: savedProjectId ?? editingProjectId!, payload })

        return createProject.mutateAsync(payload)

      }} onComplete={async (project) => {

        if (editingProjectId) {

          setEditingProjectId(null)

          setPage('overview')

          return

        }

        const run = await api.createRun(project.id)

        setActiveRun(run)

        setPage('overview')

      }} pending={createProject.isPending || updateProject.isPending} error={createProject.error?.message ?? updateProject.error?.message} />}

      <footer className="footer global-footer"><span>EY Asset</span><span>UX Orchestration</span></footer>

    </main>

  </div>

}



function ProjectRow({ project, onRun, onEdit }: { project: Project; onRun: () => void; onEdit: () => void }) {

  return <div className="project-row"><div className="project-symbol">{project.name.slice(0, 1).toUpperCase()}</div><div className="project-info"><b>{project.name}</b><span>{project.ui_technology === 'REACT' ? 'React' : 'HTML'}{project.codebase_enabled ? ` + ${project.detected_framework ?? project.project_framework} project` : ''}  |  {project.description || 'No description'} <i>·</i> {new Date(project.created_at).toLocaleDateString()}</span></div><span className={`mode-tag ${project.ui_mode.toLowerCase()}`}>{project.ui_mode === 'DBIM' ? <ShieldCheck size={12} /> : <Sparkles size={12} />}{project.ui_mode}</span><button className="row-action" onClick={onEdit} title="Edit project"><FileText size={15} /></button><button className="row-action" onClick={onRun} title="Start new run"><ArrowDownLeft size={16} /></button></div>

}


function LiveReleaseProgress({run}:{run:Run}) {
  const versioning=run.state.versioning as {version_number?:number;version_index?:number;plan?:{versions?:{number:number;name:string;routes:string[];remaining_routes_after:string[]}[]}}|undefined
  const executionPlan=run.state.execution_plan as {version_scope?:{routes?:string[];deferred_routes?:string[]}}|undefined
  const versions=versioning?.plan?.versions??[]
  const index=versioning?.version_index??Math.max(0,(versioning?.version_number??1)-1)
  const current=versions[index]
  const scope=executionPlan?.version_scope
  if(!versioning||!current)return null
  const routes=scope?.routes?.length?scope.routes:current.routes
  const remaining=scope?.deferred_routes?.length??current.remaining_routes_after.length
  return <section className="live-release-progress" aria-label="Current SRS release">
    <div className="live-release-heading"><span>VERSION {versioning.version_number??index+1} OF {versions.length}</span><b>{current.name}</b></div>
    <p>{run.status==='GENERATING'?'Generating':'Assigned'} {routes.length} screen{routes.length===1?'':'s'} in this release · {remaining} screen{remaining===1?'':'s'} planned for later releases</p>
    <div className="live-release-routes">{routes.slice(0,5).map(route=><code key={route}>{route}</code>)}{routes.length>5&&<small>+{routes.length-5} more</small>}</div>
  </section>
}



function RunMonitor({ run, events, onApprove }: { run: Run; events: RunEvent[]; onApprove: () => Promise<void> }) {
  const queryClient=useQueryClient()
  const control=useQuery({queryKey:['execution-control',run.id],queryFn:()=>api.executionControl(run.id),refetchInterval:5000})
  useEffect(()=>{if(control.data&&control.data.run_status!==run.status)queryClient.invalidateQueries()},[control.data?.run_status,run.status,queryClient])
  const [controlPending,setControlPending]=useState(false)
  const [controlError,setControlError]=useState('')
  const changeExecution=async(action:'stop'|'recover')=>{
    setControlPending(true);setControlError('')
    try { if(action==='stop')await api.stopRun(run.id);else await api.recoverRun(run.id);await queryClient.invalidateQueries() }
    catch(error){setControlError(error instanceof Error?error.message:'Unable to update execution')}
    finally{setControlPending(false)}
  }

  const approvalInFlight = useRef(false)
  const [approvalPending, setApprovalPending] = useState(false)
  const [approvalError, setApprovalError] = useState('')
  const [approvalConfirmed, setApprovalConfirmed] = useState(false)
  const approved = approvalConfirmed || run.state.approval_status === 'APPROVED'
  const handleApprove = async () => {
    if (approvalInFlight.current || approved || run.status !== 'WAITING_FOR_APPROVAL') return
    approvalInFlight.current = true; setApprovalPending(true); setApprovalError('')
    try { await onApprove(); setApprovalConfirmed(true) }
    catch (error) { setApprovalError(error instanceof Error ? error.message : 'Unable to approve this artifact. Please try again.') }
    finally { approvalInFlight.current=false; setApprovalPending(false) }
  }

  const lastStep = events.filter(e => e.step_id !== 'fail_run').at(-1)?.step_id
  const failedStep = ({queued:0,parse_requirements:0,dbim_retrieve_rules:1,standard_ui_plan:1,dbim_ui_plan:1,generate_application:3,build_ui:4,repair_generation:4,visual_quality_fallback:4,standard_review:5,dbim_compliance_review:5,package_application:6} as Record<string,number>)[lastStep ?? ''] ?? 4
  const activeIndex = ['FAILED','FAILED_REVIEW'].includes(run.status) ? failedStep : run.status === 'COMPLETED' ? stages.length : Math.max(0, ['QUEUED', 'ANALYZING_REQUIREMENTS'].includes(run.status) ? 0 : ['PLANNING', 'RETRIEVING_KNOWLEDGE'].includes(run.status) ? 1 : ['GENERATING'].includes(run.status) ? 3 : ['BUILDING', 'RENDERING'].includes(run.status) ? 4 : ['REVIEWING', 'CORRECTING', 'WAITING_FOR_APPROVAL'].includes(run.status) ? 5 : 6)

  const awaitingApproval = run.status === 'WAITING_FOR_APPROVAL'
  const verificationBlocked = (run.state.verification_evidence as {release_status?:string}|undefined)?.release_status === 'BLOCKED'

  const finished = awaitingApproval || run.status === 'COMPLETED'

  const interrupted = Boolean(control.data?.recoverable)
  const isActive = !interrupted && !['WAITING_FOR_APPROVAL', 'COMPLETED', 'FAILED', 'FAILED_REVIEW'].includes(run.status)
  const executionState=run.state.execution_control as {status?:string}|undefined
  const displayStatus = interrupted ? 'Interrupted · recovery available' : executionState?.status==='CANCELLED' ? 'Cancelled' : statusLabels[run.status]

  return <><div className="run-summary"><span className={`run-pulse ${isActive ? 'pulse-on' : ''}`} /><div><b>{run.ui_mode === 'DBIM' ? 'DBIM guided generation' : 'Standard generation'}</b><small>Run {run.id.slice(0, 8)} · {displayStatus}</small></div><Clock3 size={15} /><span className="elapsed">{new Date(run.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</span></div>{interrupted&&<p className="muted" role="status">The worker lease expired. Your saved checkpoints and existing preview are preserved; recover to continue.</p>}<div className="stage-list">{stages.map((stage, index) => <div className={`stage ${index < activeIndex ? 'stage-done' : index === activeIndex && isActive ? 'stage-active' : ''}`} key={stage}><span className="stage-marker">{index < activeIndex || (finished && index < stages.length) ? <Check size={12} /> : index === activeIndex && isActive ? <LoaderCircle size={13} className="spin" /> : <span>{String(index + 1).padStart(2, '0')}</span>}</span><span>{stage}</span>{stage === 'Mode review' && <span className={`stage-mode ${run.ui_mode.toLowerCase()}`}>{run.ui_mode}</span>}</div>)}</div><div className="event-box"><div className="event-title"><span>EVENT LOG</span><span>{events.length.toString().padStart(2, '0')} EVENTS</span></div>{events.length ? events.slice(-4).reverse().map((event) => <div className="event-line" key={event.id}><time>{new Date(event.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}</time><span>{event.message}{typeof event.details.error === 'string' && <small role="alert" style={{display:'block',overflowWrap:'anywhere'}}>{event.details.error}</small>}</span></div>) : <div className="event-line muted">Waiting for worker events…</div>}</div>{awaitingApproval && !approved && <button className="approve-button" disabled={approvalPending || verificationBlocked} onClick={handleApprove}>{approvalPending ? <LoaderCircle size={15} className="spin" /> : <Check size={15} />}{verificationBlocked ? 'Fix failed checks before approval' : approvalPending ? 'Approving…' : 'Approve generated artifact'}</button>}{approved && <p role="status"><Check size={15} /> Artifact approved</p>}{control.data && <div className="execution-controls"><small>Model requests: {control.data.ledger.requests ?? "—"} / {control.data.ledger.limits?.requests ?? "—"} · Reported tokens: {control.data.ledger.tokens_reported ?? "—"}</small><small>Prompt allowance estimate: {control.data.ledger.tokens_reserved?.toLocaleString() ?? "—"} / {control.data.ledger.limits?.tokens?.toLocaleString() ?? "—"} · Input: {control.data.ledger.prompt_tokens?.toLocaleString() ?? "—"} · Output: {control.data.ledger.completion_tokens?.toLocaleString() ?? "—"}</small>{isActive && <button className="outline-button" disabled={controlPending || control.data.cancel_requested} onClick={()=>changeExecution("stop")}>{control.data.cancel_requested ? "Cancellation requested" : "Stop generation"}</button>}{control.data.recoverable && <button className="outline-button" disabled={controlPending} onClick={()=>changeExecution("recover")}>Recover interrupted run</button>}{control.data.cancel_requested && <small>An in-flight call may finish; later work stops at the next checkpoint.</small>}</div>}{control.data?.ledger.model_calls && <ModelUsageDetails calls={control.data.ledger.model_calls} />}{controlError && <div className="error-message">{controlError}</div>}{approvalError && <div className="form-error" role="alert">{approvalError}</div>}</>

}



type PendingAsset = { id: string; file: File; category: AssetCategory; reason: string; uploaded: boolean }

const assetCategories: { id: AssetCategory; label: string }[] = [

  { id: 'logo', label: 'Logo' }, { id: 'banner', label: 'Banner / hero' }, { id: 'font', label: 'Font file' },

  { id: 'color-palette', label: 'Color palette' }, { id: 'icon', label: 'Icon' }, { id: 'illustration', label: 'Illustration' },

  { id: 'persona', label: 'Persona illustration' }, { id: 'emblem', label: 'Organisation emblem' }, { id: 'reference', label: 'Design reference' }, { id: 'other', label: 'Other' },

]



function fallbackAssetCategory(file: File): AssetCategory {

  const filename = file.name.toLowerCase()

  if (/\.(woff2?|ttf|otf)$/i.test(filename)) return 'font'

  if (/\.(ase|aco|gpl|json|css)$/i.test(filename) && /(color|palette|theme|brand)/i.test(filename)) return 'color-palette'

  if (/emblem|state.?symbol/i.test(filename)) return 'emblem'
  if (/persona|portrait/i.test(filename)) return 'persona'
  if (/logo|brandmark|wordmark/i.test(filename)) return 'logo'

  if (/banner|hero|header/i.test(filename)) return 'banner'

  if (/icon|favicon/i.test(filename)) return 'icon'

  return file.type.startsWith('image/') ? 'illustration' : 'other'

}



function ProjectWizard({ onClose, onSubmit, onComplete, pending, error, asPage = false, existingProject = null }: { onClose: () => void; onSubmit: (payload: ProjectWrite, savedProjectId: string) => Promise<Project>; onComplete: (project: Project) => Promise<void>; pending: boolean; error?: string; asPage?: boolean; existingProject?: Project | null }) {

  const [step, setStep] = useState(0)

  const [identity, setIdentity] = useState<Record<string,string>>(existingProject?.identity ?? {})
  const [name, setName] = useState(existingProject?.name ?? '')

  const [description, setDescription] = useState(existingProject?.description ?? '')

  const [portalExtensionEnabled, setPortalExtensionEnabled] = useState(Boolean(existingProject?.portal_url))
  const [portalUrl, setPortalUrl] = useState(existingProject?.portal_url ?? '')
  const [portalUsername, setPortalUsername] = useState(existingProject?.portal_username ?? '')
  const [portalPassword, setPortalPassword] = useState('')
  const [codebaseEnabled, setCodebaseEnabled] = useState(Boolean(existingProject?.codebase_enabled))
  const [projectFramework, setProjectFramework] = useState(existingProject?.project_framework ?? 'AUTO')
  const [codebaseZip, setCodebaseZip] = useState<File | null>(null)
  const [codebasePending, setCodebasePending] = useState(false)

  const [requirements, setRequirements] = useState(existingProject?.requirements ?? '')

  const [analysisPending, setAnalysisPending] = useState(false)

  const [analysisStage, setAnalysisStage] = useState<'extracting' | 'analyzing' | ''>('')

  const [analysisChunkCount, setAnalysisChunkCount] = useState(0)

  const [analysisProgress, setAnalysisProgress] = useState<SrsAnalysisProgress | null>(null)

  const [analysisError, setAnalysisError] = useState('')

  const [analysisNotice, setAnalysisNotice] = useState('')
  const [srsExtraction, setSrsExtraction] = useState<Awaited<ReturnType<typeof api.extractSrs>> | null>(null)
  const activeExtractionStorageKey = 'uxorchestration:srs-extraction:active'
  const extractionStorageKey = existingProject ? `uxorchestration:srs-extraction:${existingProject.id}` : activeExtractionStorageKey
  useEffect(() => {
    const analysisId = existingProject?.source_extraction_id || window.sessionStorage.getItem(extractionStorageKey) || (!existingProject ? window.sessionStorage.getItem(activeExtractionStorageKey) : null)
    if (!analysisId) return
    let active = true
    let pollTimer: number | undefined
    void api.srsExtraction(analysisId).then((extraction) => {
      if (!active) return
      setSrsExtraction(extraction)
      setAnalysisChunkCount(extraction.extraction_report.chunk_count)
      setAnalysisProgress(extraction.analysis_progress ?? null)
      setStep(1)
      if (extraction.requirements && !existingProject) {
        setRequirements(extraction.requirements)
        setAnalysisNotice('Restored the analyzed SRS draft for this project.')
      } else {
        setAnalysisNotice('Restored the extracted SRS. Continue analysis from this saved source without uploading again.')
      }
      if (extraction.analysis_progress?.status === 'running') {
        setAnalysisPending(true)
        setAnalysisStage('analyzing')
        let active = true
        const poll = async () => {
          try {
            const progress = await api.srsAnalysisProgress(analysisId)
            if (!active) return
            setAnalysisProgress(progress)
            if (progress.status === 'running') pollTimer = window.setTimeout(() => void poll(), 1800)
            else {
              setAnalysisPending(false)
              setAnalysisStage('')
              if (progress.status === 'completed') {
                const latest = await api.srsExtraction(analysisId)
                if (!active) return
                setSrsExtraction(latest)
                if (latest.requirements && !existingProject) setRequirements(latest.requirements)
                setAnalysisNotice('Resumed analysis completed. Review the saved requirements draft.')
              } else if (progress.status === 'failed') {
                setAnalysisError(progress.error || 'Analysis paused. Resume to continue from saved sections.')
              }
            }
          } catch {
            if (active) pollTimer = window.setTimeout(() => void poll(), 2500)
          }
        }
        void poll()
      }
    }).catch(() => window.sessionStorage.removeItem(extractionStorageKey))
    return () => { active = false; if (pollTimer) window.clearTimeout(pollTimer) }
  }, [extractionStorageKey])
  const downloadExtractionReport = () => { if (!srsExtraction) return; const url=URL.createObjectURL(new Blob([JSON.stringify({analysis_id:srsExtraction.analysis_id, ...srsExtraction.extraction_report},null,2)], {type:'application/json'})); const a=document.createElement('a');a.href=url;a.download='srs-extraction-report.json';a.click();URL.revokeObjectURL(url) }
  const downloadSource = () => { if (!srsExtraction) return; const url = URL.createObjectURL(new Blob([srsExtraction.extracted_text], {type:'text/plain;charset=utf-8'})); const a=document.createElement('a'); a.href=url; a.download='srs-extracted-text.txt'; a.click(); URL.revokeObjectURL(url) }

  const [assets, setAssets] = useState<PendingAsset[]>([])

  const [assetAnalysisPending, setAssetAnalysisPending] = useState(false)

  const [assetNotice, setAssetNotice] = useState('')

  const [assetError, setAssetError] = useState('')
  const [portalError, setPortalError] = useState('')
  const [portalInspectionPending, setPortalInspectionPending] = useState(false)

  const [savedProjectId, setSavedProjectId] = useState(existingProject?.id ?? '')

  const [submitting, setSubmitting] = useState(false)

  const [technology, setTechnology] = useState<'HTML' | 'REACT'>(existingProject?.ui_technology ?? 'HTML')

  const [mode, setMode] = useState<UIMode>(existingProject?.ui_mode ?? 'STANDARD')

  const [ruleVersion, setRuleVersion] = useState(existingProject?.dbim_rule_set_version ?? '')

  const [knowledgeBaseId, setKnowledgeBaseId] = useState(existingProject?.knowledge_base_id ?? '')

  const ruleSetsQuery = useQuery({ queryKey: ['rule-sets'], queryFn: api.ruleSets, enabled: step === 4 })

  const knowledgeQuery = useQuery({ queryKey: ['knowledge-bases'], queryFn: api.knowledgeBases, enabled: step === 4 })

  const dbimVersions = (ruleSetsQuery.data ?? []).find((item) => item.name === 'DBIM')?.versions.filter((item) => item.enabled && item.rules.length) ?? []

  const steps = ['Project', 'Requirements', 'Assets', 'UI technology', 'UI approach', 'Review']

  const next = () => setStep((current) => Math.min(steps.length - 1, current + 1))

  const submit = async () => {

    setAssetError('')
    setPortalError('')
    let portalInspectionStarted = false
    let codebaseInspectionStarted = false

    setSubmitting(true)

    try {

      const project = await onSubmit({ name: name.trim(), identity, description, requirements, source_extraction_id: srsExtraction?.analysis_id ?? existingProject?.source_extraction_id ?? null, ui_technology: technology, ui_mode: mode, codebase_enabled: codebaseEnabled, project_framework: projectFramework, dbim_rule_set_version: mode === 'DBIM' ? ruleVersion : null, knowledge_base_id: mode === 'DBIM' && knowledgeBaseId ? knowledgeBaseId : null, portal_url: portalExtensionEnabled ? portalUrl.trim() : null, portal_username: portalExtensionEnabled ? portalUsername.trim() : null, portal_password: portalPassword || undefined, clear_portal_password: !portalExtensionEnabled }, savedProjectId)

      setSavedProjectId(project.id)

      if (codebaseEnabled && codebaseZip) {
        codebaseInspectionStarted = true
        setCodebasePending(true)
        setAssetNotice('Inspecting the project ZIP safely. Source scripts and dependencies will not be run.')
        const profile = await api.uploadCodebase(project.id, codebaseZip)
        setAssetNotice(`Project scan complete: ${profile.framework}; ${profile.file_count.toLocaleString()} files indexed, ${profile.page_template_count.toLocaleString()} page templates found, ${profile.page_example_count.toLocaleString()} pages sampled (${profile.form_example_count.toLocaleString()} form examples), and ${profile.asset_count.toLocaleString()} assets catalogued. The original ZIP was discarded after inspection.`)
        setCodebasePending(false)
        codebaseInspectionStarted = false
      }

      for (const asset of assets.filter((item) => !item.uploaded)) {

        await api.uploadAsset(project.id, asset.file, asset.category)

        setAssets((current) => current.map((item) => item.id === asset.id ? { ...item, uploaded: true } : item))

      }

      if (portalExtensionEnabled) {
        portalInspectionStarted = true
        setPortalInspectionPending(true)
        setAssetNotice('Inspecting the authenticated portal and cataloguing its design system…')
        const scan = await api.inspectPortal(project.id)
        setAssetNotice(`Portal inspection complete: ${scan.pages_inspected} pages reviewed and ${scan.assets_found} CSS/JavaScript/image resources catalogued.`)
        setPortalInspectionPending(false)
        portalInspectionStarted = false
      }

      await onComplete(project)

    } catch (submitError) {
      const message = submitError instanceof Error ? submitError.message : 'Unable to save project or assets'
      if (portalInspectionStarted) setPortalError(`${message}. The project and encrypted credentials are saved; correct the portal details or retry to scan before generation.`)
      else if (codebaseInspectionStarted) setAssetError(`${message}. The project settings are saved; select the ZIP again to retry the scan.`)
      else setAssetError(message)

    } finally {

      setPortalInspectionPending(false)
      setCodebasePending(false)
      setSubmitting(false)

    }

  }

  const addAssets = async (files: File[]) => {

    const selected = files.filter((file) => !assets.some((asset) => asset.file.name === file.name && asset.file.size === file.size && asset.file.lastModified === file.lastModified)).slice(0, 30 - assets.length)

    if (!selected.length) return

    setAssetAnalysisPending(true)

    setAssetError('')

    setAssetNotice('')

    try {

      const result = await api.classifyAssets(selected)

      const suggestions = new Map(result.assets.map((item) => [item.index, item]))

      setAssets((current) => [...current, ...selected.map((file, index) => ({ id: crypto.randomUUID(), file, category: suggestions.get(index)?.category ?? fallbackAssetCategory(file), reason: suggestions.get(index)?.reason ?? 'Review this suggested category.', uploaded: false }))])

      setAssetNotice('AI suggestions are ready. Review or change each asset category below.')

    } catch {

      setAssets((current) => [...current, ...selected.map((file) => ({ id: crypto.randomUUID(), file, category: fallbackAssetCategory(file), reason: 'Suggested from the file name and format. You can change this category.', uploaded: false }))])

      setAssetNotice('AI suggestions are unavailable. File-based suggestions are shown; choose or change categories below.')

    } finally {

      setAssetAnalysisPending(false)

    }

  }

  const analyzeSrsExtraction = async (extraction: Awaited<ReturnType<typeof api.extractSrs>>) => {
    setAnalysisError('')
    setAnalysisNotice('')
    setAnalysisStage('analyzing')
    setAnalysisChunkCount(extraction.extraction_report.chunk_count)
    let active = true
    let timer: number | undefined
    const pollProgress = async () => {
      try {
        const progress = await api.srsAnalysisProgress(extraction.analysis_id)
        if (!active) return
        setAnalysisProgress(progress)
        if (progress.status === 'pending' || progress.status === 'running') {
          timer = window.setTimeout(() => void pollProgress(), 1600)
        }
      } catch {
        if (active) timer = window.setTimeout(() => void pollProgress(), 2500)
      }
    }
    void pollProgress()
    try {
      const result = await api.analyzeSrs(extraction.analysis_id, requirements)
      setSrsExtraction(result)
      setAnalysisProgress(result.analysis_progress ?? null)
      setRequirements(result.requirements)
      setAnalysisNotice(`Analyzed all ${result.extraction_report.chunk_count} text chunks. Review the draft and extraction warnings before continuing.`)
    } catch (error) {
      setAnalysisError(error instanceof Error ? error.message : 'Unable to analyze this document')
      try { setAnalysisProgress(await api.srsAnalysisProgress(extraction.analysis_id)) } catch { /* preserve the provider error */ }
    } finally {
      active = false
      if (timer) window.clearTimeout(timer)
    }
  }

  const retrySrsAnalysis = async () => {
    if (!srsExtraction) return
    setAnalysisPending(true)
    await analyzeSrsExtraction(srsExtraction)
    setAnalysisPending(false)
    setAnalysisStage('')
  }

  const handleSrsUpload = async (event: React.ChangeEvent<HTMLInputElement>) => {

    const file = event.target.files?.[0]

    if (!file) return

    setAnalysisPending(true)
    setAnalysisStage('extracting')

    setAnalysisError('')

    setAnalysisNotice('')

    try {

      setSrsExtraction(null)
      const extraction = await api.extractSrs(file)
      setSrsExtraction(extraction)
      window.sessionStorage.setItem(extractionStorageKey, extraction.analysis_id)
      window.sessionStorage.setItem(activeExtractionStorageKey, extraction.analysis_id)
      await analyzeSrsExtraction(extraction)

    } catch (error) {

      setAnalysisError(error instanceof Error ? error.message : 'Unable to analyze this document')

    } finally {

      setAnalysisPending(false)
      setAnalysisStage('')

    }

    event.target.value = ''

  }

  const wizard = <section className={`wizard ${asPage ? 'wizard-page' : ''}`} role={asPage ? 'region' : 'dialog'} aria-modal={asPage ? 'false' : 'true'} aria-labelledby="wizard-title" style={asPage ? { width: '100%', maxWidth: 'none', maxHeight: 'none', margin: 0 } : undefined}><header className="wizard-top"><div><span className="section-kicker">NEW GENERATION</span><h2 id="wizard-title">{existingProject ? 'Edit project' : 'Project setup'}</h2></div><button className="icon-button" onClick={onClose} title="Close"><X size={18} /></button></header><div className="wizard-progress">{steps.map((label, index) => <button type="button" className={`wizard-step ${index === step ? 'current' : index < step ? 'passed' : ''}`} key={label} onClick={() => index < step && setStep(index)}><span>{index < step ? <Check size={12} /> : index + 1}</span>{label}</button>)}</div><div className="wizard-body">{step === 0 && assetError && <div className="form-error" role="alert">{assetError}</div>}

    {step === 0 && <div className="wizard-section"><div className="wizard-intro"><span>01 / PROJECT DETAILS</span><h3>Give the work a name.</h3><p>Start a new UI project or extend an existing portal with additional screens.</p></div><label>Project name<input autoFocus placeholder="e.g. Meridian Health" value={name} onChange={(event) => setName(event.target.value)} /></label><label>Description <span className="optional">OPTIONAL</span><textarea rows={3} placeholder="What are you building?" value={description} onChange={(event) => setDescription(event.target.value)} /></label><section className="portal-extension-card"><label className="portal-extension-toggle"><input type="checkbox" checked={portalExtensionEnabled} onChange={event => setPortalExtensionEnabled(event.target.checked)} /><span><b>Extend an existing portal</b><small>Use a UAT website as a visual reference and generate only the screens requested in your FRS/change request.</small></span></label>{portalExtensionEnabled && <div className="portal-extension-fields"><label>UAT portal URL<input type="url" inputMode="url" placeholder="https://uat.example.gov.in" value={portalUrl} onChange={event => setPortalUrl(event.target.value)} /></label><label>Login username<input autoComplete="username" placeholder="UAT username" value={portalUsername} onChange={event => setPortalUsername(event.target.value)} /></label><label>Login password<input type="password" autoComplete={existingProject?.portal_password_configured ? 'new-password' : 'current-password'} placeholder={existingProject?.portal_password_configured ? 'Saved securely · leave blank to keep' : 'UAT password'} value={portalPassword} onChange={event => setPortalPassword(event.target.value)} /></label>{existingProject?.portal_password_configured && <small className="portal-secret-note">Password is stored encrypted with this project. It is used only to sign in for inspection and is never returned to the browser or included in generated files.</small>}<small>Inspection follows same-site pages only, up to 8 pages. Page content and customer records are not copied.</small></div>}</section><section className="portal-extension-card codebase-extension-card"><label className="portal-extension-toggle"><input type="checkbox" checked={codebaseEnabled} onChange={event => setCodebaseEnabled(event.target.checked)} /><span><b>Extend an existing codebase</b><small>Upload a project ZIP and generate new framework-native UI modules alongside the regular live preview.</small></span></label>{codebaseEnabled && <div className="portal-extension-fields"><label>Framework / technology<select value={projectFramework} onChange={event => setProjectFramework(event.target.value)}><option value="AUTO">Auto-detect from project ZIP</option><option value="CODEIGNITER_3">CodeIgniter 3</option><option value="CODEIGNITER_4">CodeIgniter 4</option><option value="LARAVEL">Laravel</option><option value="ANGULAR">Angular</option><option value="REACT">React</option><option value="NEXTJS">Next.js</option><option value="VUE">Vue</option><option value="DJANGO">Django</option><option value="FLASK">Flask</option><option value="SPRING_BOOT">Spring Boot</option><option value="ASP_NET">ASP.NET</option><option value="OTHER">Other / custom</option></select></label><label className="asset-dropzone codebase-dropzone"><input type="file" accept=".zip,application/zip" onChange={event => { const file = event.target.files?.[0] ?? null; if (file && file.size > 200 * 1024 * 1024) { setAssetError('Project ZIP must be 200 MB or smaller.'); setCodebaseZip(null) } else { setAssetError(''); setCodebaseZip(file) } event.target.value = '' }} /><span className="asset-drop-icon"><FileText size={17} /></span><b>{codebaseZip?.name ?? (existingProject?.codebase_profile_status === 'READY' ? `Scanned project saved · ${existingProject.detected_framework ?? existingProject.project_framework}` : 'Choose project ZIP')}</b><small>{codebaseZip ? `${(codebaseZip.size / (1024 * 1024)).toFixed(1)} MB · upload to inspect` : 'ZIP only · up to 200 MB · original archive discarded after safe static inspection'}</small></label>{existingProject?.codebase_profile_status === 'READY' && !codebaseZip && <small className="portal-secret-note">Previously scanned profile: {existingProject.codebase_file_count?.toLocaleString() ?? 0} files, {existingProject.codebase_template_count ?? 0} page templates, and {existingProject.codebase_form_example_count ?? 0} form examples. {existingProject.codebase_page_example_count ? 'Saved page examples will guide the next run.' : 'This saved scan did not capture page templates. Upload the ZIP again so it can inspect existing forms and pages.'}</small>}<small>The scanner explores existing view/page files, extracts form controls and page structure, and samples shared layouts, styles, fonts, images and routes. It excludes secrets, dependency directories and binaries, and never executes project code.</small></div>}</section></div>}

    {step === 1 && <div className="wizard-section"><div className="wizard-intro"><span>02 / REQUIREMENTS</span><h3>What should it do?</h3><p>Describe the product, audience, pages, and key interactions.</p></div><label>Requirements<textarea className="requirements-area" placeholder="Paste your SRS or describe the site you need…" value={requirements} onChange={(event) => { setRequirements(event.target.value); setAnalysisNotice('') }} /></label><button className="upload-line" type="button" disabled={analysisPending} onClick={() => document.getElementById('srs-upload')?.click()}>{analysisPending ? <LoaderCircle size={16} className="spin" /> : <FileText size={16} />}{analysisPending ? (analysisStage === 'extracting' ? 'Extracting SRS text…' : `Analyzing ${analysisChunkCount || ''} source sections…`) : 'Attach SRS for LLM analysis'}<span>PDF, DOCX, TXT, MD</span><input id="srs-upload" type="file" accept=".pdf,.docx,.md,.txt" onChange={handleSrsUpload} hidden /></button>{analysisPending && <div className="notice-line" role="status">{analysisStage === 'extracting' ? 'Reading and preserving the uploaded document.' : `${analysisProgress?.message || 'Analyzing the extracted SRS'}${analysisProgress ? ` · ${analysisProgress.completed_chunks} of ${analysisProgress.total_chunks} source sections complete` : ''}`}</div>}{analysisProgress && analysisProgress.total_chunks > 0 && <div className="srs-analysis-progress" aria-label="SRS analysis progress"><div><span>{analysisProgress.status === 'completed' ? 'Analysis complete' : analysisProgress.status === 'failed' ? 'Analysis paused' : `${analysisProgress.completed_chunks} / ${analysisProgress.total_chunks} sections`}</span><span>{Math.round((analysisProgress.completed_chunks / analysisProgress.total_chunks) * 100)}%</span></div><progress value={analysisProgress.completed_chunks} max={analysisProgress.total_chunks} />{analysisProgress.status === 'failed' && analysisProgress.error && <p role="status">{analysisProgress.error}</p>}</div>}{analysisError && <div className="form-error" role="alert">{analysisError}</div>}{srsExtraction && !srsExtraction.requirements && !analysisPending && <button type="button" className="outline-button" onClick={() => void retrySrsAnalysis()}>{analysisProgress?.completed_chunks ? 'Resume SRS analysis' : 'Analyze saved SRS'}</button>}{analysisNotice && <div className="notice-line" role="status">{analysisNotice}</div>}{srsExtraction && <section className="srs-extraction"><h4>Source extraction</h4><p>{srsExtraction.extraction_report.characters.toLocaleString()} characters preserved · {srsExtraction.extraction_report.chunk_count} analysis chunks · No text truncation</p><button type="button" className="outline-button" onClick={downloadSource}>Download extracted text</button><button type="button" className="outline-button" onClick={downloadExtractionReport}>Download extraction report</button>{srsExtraction.extraction_report.warnings.length > 0 && <details open><summary>Extraction warnings ({srsExtraction.extraction_report.warnings.length})</summary><ul>{srsExtraction.extraction_report.warnings.map((warning,index) => <li key={index}>{warning}</li>)}</ul></details>}<details><summary>Review full extracted text</summary><textarea aria-label="Full extracted SRS text" readOnly value={srsExtraction.extracted_text} rows={12} /></details><details><summary>Source coverage</summary><ul>{srsExtraction.extraction_report.sections.map((section,index) => <li key={index}>{section.source}: {section.characters.toLocaleString()} characters ({section.method})</li>)}</ul></details><p>The editable requirements above are an analysis draft. The preserved source is separate; image meaning and semantic completeness still need review.</p></section>}</div>}

    {step === 2 && <div className="wizard-section"><div className="wizard-intro"><span>03 / ASSETS</span><h3>Bring your materials.</h3><p>Upload brand files together, then review the suggested use for each one.</p></div><label className="asset-dropzone" onDragOver={(event) => event.preventDefault()} onDrop={(event) => { event.preventDefault(); void addAssets(Array.from(event.dataTransfer.files)) }}><input type="file" accept="image/*,.svg,.woff,.woff2,.ttf,.otf,.ase,.aco,.gpl,.css,.json,.fig,.sketch" multiple onChange={(event) => { void addAssets(Array.from(event.target.files ?? [])); event.target.value = '' }} /><span className="asset-drop-icon"><Plus size={19} /></span><b>{assetAnalysisPending ? 'Reviewing selected files…' : 'Drop multiple assets or browse'}</b><small>Images, logos, emblems, personas, banners, fonts, palettes, and design references</small></label>{assets.length > 0 && <div className="asset-review"><div className="asset-review-heading"><b>ASSET REVIEW</b><span>{assets.filter((asset) => asset.uploaded).length}/{assets.length} uploaded</span></div>{assets.map((asset) => <div className="asset-row" key={asset.id}><div className="asset-file-mark"><FileText size={16} /></div><div className="asset-file-details"><b title={asset.file.name}>{asset.file.name}</b><small>{asset.file.type || 'Unknown file type'} · {(asset.file.size / 1024).toFixed(0)} KB{asset.reason ? ` · ${asset.reason}` : ''}</small></div><select aria-label={`Use ${asset.file.name} as`} value={asset.category} onChange={(event) => setAssets((current) => current.map((item) => item.id === asset.id ? { ...item, category: event.target.value as AssetCategory } : item))}>{assetCategories.map((category) => <option value={category.id} key={category.id}>{category.label}</option>)}</select><button className="asset-remove" type="button" title={asset.uploaded ? 'Already uploaded' : 'Remove asset'} disabled={asset.uploaded} onClick={() => setAssets((current) => current.filter((item) => item.id !== asset.id))}><X size={15} /></button></div>)}</div>}{assetNotice && <div className="notice-line" role="status">{assetNotice}</div>}{assetError && <div className="form-error" role="alert">{assetError}</div>}<div className="asset-category-hints">Suggested roles: {assetCategories.slice(0, 7).map((category) => <span key={category.id}>{category.label}</span>)}</div></div>}

    {step === 3 && <div className="wizard-section"><div className="wizard-intro"><span>04 / UI TECHNOLOGY</span><h3>Choose your output.</h3><p>Both options support Standard and DBIM-guided design, with mock data for backend interactions.</p></div><div className="mode-options">{(['HTML', 'REACT'] as const).map((value) => <button type="button" aria-pressed={technology === value} className={`mode-option ${technology === value ? 'chosen' : ''}`} key={value} onClick={() => setTechnology(value)}><span className="mode-icon standard-icon"><Code2 size={18} /></span><span className="mode-option-copy"><b>{value === 'HTML' ? 'HTML' : 'React'}</b><small>{value === 'HTML' ? 'Multi-page HTML with shared CSS and JavaScript. No build required.' : 'React components and routes, with source and build instructions.'}</small></span><span className="radio-mark" /></button>)}</div></div>}

    {step === 4 && <div className="wizard-section"><div className="wizard-intro"><span>05 / UI APPROACH</span><h3>Choose the design system.</h3><p>This choice shapes page elements, layout, typography, colours, and review. DBIM guidance is not a compliance certificate.</p></div><div className="mode-options"><button type="button" className={`mode-option ${mode === 'STANDARD' ? 'chosen' : ''}`} onClick={() => setMode('STANDARD')}><span className="mode-icon standard-icon"><Sparkles size={18} /></span><span className="mode-option-copy"><b>Standard UI Plan</b><small>Modern professional design guided by your project requirements.</small><span className="mode-points">Responsive layout · Accessibility · Consistent components</span></span><span className="radio-mark" /></button><button type="button" className={`mode-option ${mode === 'DBIM' ? 'chosen' : ''}`} onClick={() => setMode('DBIM')}><span className="mode-icon dbim-icon"><ShieldCheck size={18} /></span><span className="mode-option-copy"><b>DBIM compatible</b><small>Design planned against versioned DBIM knowledge and rules.</small><span className="mode-points">Versioned rules | DBIM-guided design | Validation report</span></span><span className="radio-mark" /></button></div>{mode === 'DBIM' && <div className="dbim-config"><fieldset><legend>Government website identity (for DBIM)</legend><label>Ministry name<input value={identity.ministry ?? ''} onChange={e => setIdentity(v => ({...v,ministry:e.target.value}))} /></label><label>Department / organisation name<input value={identity.department ?? ''} onChange={e => setIdentity(v => ({...v,department:e.target.value}))} /></label><label>Organisation type<select value={identity.organisation_type ?? ''} onChange={e => setIdentity(v => ({...v,organisation_type:e.target.value}))}><option value="">Select type</option><option value="central">Central government</option><option value="state">State government</option><option value="other">Other organisation</option></select></label><small>Optional overrides: ministry and department can also be extracted from the SRS. The public header uses the resolved identity. Matching downloaded logos are selected automatically; uploaded identity assets take precedence.</small></fieldset><label>Rule-set version<select value={ruleVersion} onChange={(event) => setRuleVersion(event.target.value)}><option value="">Select enabled version</option>{dbimVersions.map((version) => <option value={version.version} key={version.id}>{version.version}</option>)}</select></label><label>Knowledge base<select value={knowledgeBaseId} onChange={(event) => setKnowledgeBaseId(event.target.value)}><option value="">No knowledge base</option>{(knowledgeQuery.data ?? []).map((base) => <option value={base.id} key={base.id}>{base.name}</option>)}</select></label><p>{dbimVersions.length ? 'DBIM rules are retrieved before UI planning.' : 'No enabled DBIM rule version with rules is configured yet. Add one through the rule-sets API before starting a DBIM run.'}</p></div>}</div>}

    {step === 5 && <div className="wizard-section"><div className="wizard-intro"><span>06 / REVIEW</span><h3>Ready to generate.</h3><p>Review the run context before creating the project.</p></div><div className="review-table"><div><span>PROJECT</span><b>{name || 'Untitled project'}</b></div><div><span>REQUIREMENTS</span><b>{requirements ? `${requirements.trim().split(/\s+/).length} words provided` : 'No written requirements'}</b></div><div><span>UI TECHNOLOGY</span><b>{technology === 'REACT' ? 'React' : 'HTML'}</b></div>{codebaseEnabled && <div><span>NATIVE PROJECT STACK</span><b>{projectFramework === 'AUTO' ? 'Auto-detect' : projectFramework.replace(/_/g, ' ')}{codebaseZip ? ` · ${codebaseZip.name}` : existingProject?.codebase_profile_status === 'READY' ? ' · scanned profile ready' : ' · ZIP required'}</b></div>}<div><span>UI APPROACH</span><b className={`mode-tag ${mode.toLowerCase()}`}>{mode === 'DBIM' ? <ShieldCheck size={12} /> : <Sparkles size={12} />}{mode}</b></div><div><span>EXECUTION</span><b>Queued worker · isolated run workspace</b></div>{portalExtensionEnabled && <><div><span>PORTAL REFERENCE</span><b>{portalUrl || 'Enter an HTTPS UAT URL'}</b></div><div className="portal-new-screen-notice"><b>New screens only</b><span>Existing portal pages are reference-only. The generated package adds new screens and a handoff guide; it does not replace your live site.</span></div></>}{codebaseEnabled && <div className="portal-new-screen-notice"><b>Framework patch + browser preview</b><span>The run generates a standalone preview and a separate additive UI patch for the selected project stack. It will not modify existing files or create backend services.</span></div>}</div>{assetNotice && <div className="notice-line" role="status">{assetNotice}</div>}{assetError && <div className="form-error" role="alert">{assetError}</div>}{portalError && <div className="form-error" role="alert">{portalError}</div>}{error && <div className="form-error">{error}</div>}</div>}

    </div><footer className="wizard-footer"><button className="quiet-button" disabled={submitting} onClick={() => step === 0 ? onClose() : setStep(step - 1)}>{step === 0 ? 'Cancel' : 'Back'}</button><span>{String(step + 1).padStart(2, '0')} <i>/</i> {String(steps.length).padStart(2, '0')}</span>{step < steps.length - 1 ? <button className="primary-button" disabled={(step === 0 && !name.trim()) || (step === 2 && assetAnalysisPending)} onClick={next}>Continue <ArrowRight size={15} /></button> : <button className="primary-button" disabled={!name.trim() || pending || submitting || (codebaseEnabled && !codebaseZip && existingProject?.codebase_profile_status !== 'READY') || (mode === 'DBIM' && !ruleVersion) || (portalExtensionEnabled && (!portalUrl.startsWith('https://') || !portalUsername.trim() || (!portalPassword && !existingProject?.portal_password_configured)))} onClick={() => void submit()}>{pending || submitting ? <LoaderCircle size={15} className="spin" /> : <Sparkles size={15} />}{portalInspectionPending ? 'Inspecting portal…' : codebasePending ? 'Scanning project ZIP…' : existingProject ? 'Save changes' : 'Generate website'}</button>}</footer></section>



  return asPage ? <div className="wizard-page-shell">{wizard}</div> : <div className="modal-scrim" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>{wizard}</div>

}



function CodePage({ run }: { run: Run | null }) {

  const [view, setView] = useState<'preview' | 'source'>('preview')

  const { setActiveRun } = useWorkspace()

  const runs = useQuery({ queryKey: ['runs'], queryFn: api.runs })
  const selectedRunDetail=useQuery({queryKey:['run-detail',run?.id],queryFn:()=>api.run(run!.id),enabled:!!run?.id})
  useEffect(()=>{if(selectedRunDetail.data)setActiveRun(selectedRunDetail.data)},[selectedRunDetail.data])
  const projectList = useQuery({ queryKey: ['projects'], queryFn: api.projects })
  const [selectedProject, setSelectedProject] = useState(run?.project_id ?? '')
  useEffect(() => { if (run) setSelectedProject(run.project_id) }, [run?.project_id])
  const knownRuns = (runs.data ?? []).map(item => item.id===run?.id ? run : item)
  if (run && !knownRuns.some(item => item.id === run.id)) knownRuns.push(run)
  const projectOptions = new Map((projectList.data ?? []).map(project => [project.id, project.name]))
  knownRuns.forEach(item => { if (!projectOptions.has(item.project_id)) projectOptions.set(item.project_id, String(item.state.project_name ?? 'Project')) })
  const versions = knownRuns.filter(item => item.project_id === selectedProject).sort((a,b) => a.created_at.localeCompare(b.created_at) || a.id.localeCompare(b.id))
  const chooseProject = (id: string) => {
    setSelectedProject(id)
    setSelectedPath('')
    const latest = knownRuns.filter(item => item.project_id === id).sort((a,b) => b.created_at.localeCompare(a.created_at) || b.id.localeCompare(a.id))[0]
    setActiveRun(latest ?? null)
  }


  const artifacts = useQuery({ queryKey: ['artifacts', run?.id], queryFn: () => api.artifacts(run!.id), enabled: !!run?.id })

  const [selectedPath, setSelectedPath] = useState('')

  const file = (artifacts.data ?? []).find((artifact) => artifact.path === selectedPath) ?? (artifacts.data ?? [])[0]
  const codebaseReport = run?.state.codebase_report as {status?:string;framework?:string;file_count?:number;error?:string} | undefined

  useEffect(() => { if (file && !selectedPath) setSelectedPath(file.path) }, [file, selectedPath])

  const source = useQuery({ queryKey: ['artifact-content', file?.id], queryFn: () => api.artifactContent(file!.id), enabled: !!file?.id })

  return <div className="content subpage code-page"><div className="subpage-head"><div className="eyebrow"><span className="eyebrow-line" />ARTIFACT INSPECTOR</div><h1>Generated <em>UI.</em></h1><p>Preview every generated page, inspect source, or download the complete project.</p>{run && !!artifacts.data?.length && <a className="primary-button source-download" href={`/api/v1/runs/${run.id}/artifacts/archive`}><ArrowDownLeft size={15} />Download ZIP</a>}{run && codebaseReport?.status === 'READY' && <a className="outline-button source-download" href={`/api/v1/runs/${run.id}/artifacts/codebase-patch`}><ArrowDownLeft size={15} />Download {codebaseReport.framework ?? 'framework'} patch ZIP</a>}{codebaseReport?.status === 'FAILED' && <p className="form-error">Framework patch generation failed: {codebaseReport.error ?? 'Review the run events for details.'}</p>}</div><div className="output-tabs"><label>Project<select className="run-selector" value={selectedProject} onChange={e => chooseProject(e.target.value)}><option value="">Select project</option>{[...projectOptions].map(([id,name]) => <option key={id} value={id}>{name}</option>)}</select></label><label>Version<select className="run-selector" value={run?.project_id === selectedProject ? run.id : ''} disabled={!selectedProject || !versions.length} onChange={e => { setSelectedPath(''); setActiveRun(versions.find(item => item.id === e.target.value) ?? null) }}><option value="">{runs.isLoading ? 'Loading versions...' : selectedProject && !versions.length ? 'No versions yet' : 'Select version'}</option>{versions.map((item,index) => <option key={item.id} value={item.id}>Version {((item.state.versioning as {version_number?:number}|undefined)?.version_number ?? index+1)} · {item.ui_technology} · {item.ui_mode} · {item.status} · {item.id.slice(0,8)}</option>).reverse()}</select></label><button className="outline-button" aria-pressed={view === 'preview'} onClick={() => setView('preview')}>Live preview</button><button className="outline-button" aria-pressed={view === 'source'} onClick={() => setView('source')}>Source files</button></div>{view === 'preview' ? <PreviewPanel key={run?.id} run={run} onRevision={setActiveRun} /> : <div className="editor-shell"><aside className="file-tree"><div className="tree-heading">FILES <span>{artifacts.data?.length ?? 0}</span></div>{(artifacts.data ?? []).map((artifact) => <button key={artifact.path} className={`file-item ${selectedPath === artifact.path ? 'file-selected' : ''}`} onClick={() => setSelectedPath(artifact.path)}><FileText size={14} />{artifact.path}</button>)}{!run && <div className="tree-empty">Start a project run to view generated files.</div>}</aside><div className="editor-main"><div className="editor-bar"><span><Code2 size={14} />{selectedPath || 'No file selected'}</span><span>{run ? run.ui_mode : 'NO RUN'}</span></div><Editor height="100%" language={selectedPath.endsWith('.json') ? 'json' : /\.(jsx?|tsx?)$/.test(selectedPath) ? 'javascript' : selectedPath.endsWith('.css') ? 'css' : selectedPath.endsWith('.md') ? 'markdown' : 'html'} theme="vs-dark" value={source.data ?? ''} options={{ readOnly: true, minimap: { enabled: false }, fontSize: 13, padding: { top: 20 }, scrollBeyondLastLine: false }} /></div></div>}</div>

}



export default App





