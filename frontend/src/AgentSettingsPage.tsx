import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Bot, ChevronDown, ChevronRight, FileText, FolderTree, LockKeyhole, LoaderCircle, Plus, Save, ShieldCheck, Upload, UserRoundCog } from 'lucide-react'
import { api, type AgentNode } from './api'

function flatten(nodes: AgentNode[]): AgentNode[] {
  return nodes.flatMap((node) => [node, ...flatten(node.children)])
}

export default function AgentSettingsPage() {
  const queryClient = useQueryClient()
  const agentsQuery = useQuery({ queryKey: ['agents'], queryFn: api.agents })
  const [selectedId, setSelectedId] = useState('')
  const [expanded, setExpanded] = useState<Record<string, boolean>>({})
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [prompt, setPrompt] = useState('')
  const [promptFormat, setPromptFormat] = useState<'text' | 'markdown'>('markdown')
  const [enabled, setEnabled] = useState(true)
  const [notice, setNotice] = useState('')
  const [failure, setFailure] = useState('')
  const [adding, setAdding] = useState(false)
  const [newName, setNewName] = useState('')
  const [newDescription, setNewDescription] = useState('')
  const [newPrompt, setNewPrompt] = useState('')

  const allAgents = useMemo(() => flatten(agentsQuery.data ?? []), [agentsQuery.data])
  const selected = allAgents.find((agent) => agent.id === selectedId) ?? agentsQuery.data?.[0] ?? null

  useEffect(() => {
    if (!selected) return
    setSelectedId(selected.id)
    setName(selected.name)
    setDescription(selected.description)
    setPrompt(selected.prompt?.content ?? '')
    setPromptFormat(selected.prompt?.format ?? 'markdown')
    setEnabled(selected.enabled)
  }, [selected?.id, selected?.updated_at, selected?.prompt?.version])

  const saveMutation = useMutation({
    mutationFn: () => api.updateAgent(selected!.id, { name, description, enabled, prompt_content: prompt, prompt_format: promptFormat }),
    onSuccess: async () => {
      setNotice('Agent configuration saved as a new prompt version.')
      setFailure('')
      await queryClient.invalidateQueries({ queryKey: ['agents'] })
    },
    onError: (error) => { setFailure(error.message); setNotice('') },
  })
  const createMutation = useMutation({
    mutationFn: async () => {
      const parent = selected ?? agentsQuery.data?.[0]
      if (!parent) throw new Error('Agent hierarchy is not ready yet')
      const key = newName.trim().toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')
      return api.createAgent({ key, name: newName.trim(), description: newDescription, parent_id: parent.id, enabled: true, prompt_content: newPrompt, prompt_format: 'markdown' })
    },
    onSuccess: async (agent) => {
      setExpanded((value) => ({ ...value, [agent.parent_id ?? '']: true }))
      setSelectedId(agent.id)
      setAdding(false)
      setNewName('')
      setNewDescription('')
      setNewPrompt('')
      await queryClient.invalidateQueries({ queryKey: ['agents'] })
    },
    onError: (error) => setFailure(error.message),
  })

  const importMarkdown = async (file?: File) => {
    if (!file) return
    setPrompt(await file.text())
    setPromptFormat('markdown')
    setNotice(`Loaded ${file.name}; save to add it as a prompt version.`)
    setFailure('')
  }

  const toggle = (agent: AgentNode) => setExpanded((value) => ({ ...value, [agent.id]: !value[agent.id] }))
  const renderTree = (agent: AgentNode, depth = 0) => <div key={agent.id}>
    <div className={`agent-tree-row ${selected?.id === agent.id ? 'active' : ''} ${agent.is_master ? 'master-row' : ''}`} style={{ '--depth': depth } as React.CSSProperties}>
      <button className="tree-toggle" onClick={() => toggle(agent)} aria-label={expanded[agent.id] ? 'Collapse agent' : 'Expand agent'}>{agent.children.length ? expanded[agent.id] ? <ChevronDown size={14} /> : <ChevronRight size={14} /> : <span />}</button>
      <button className="tree-agent" onClick={() => { setSelectedId(agent.id); setAdding(false); setNotice(''); setFailure('') }}><span className={`agent-tree-icon ${agent.is_master ? 'master' : ''}`}>{agent.is_master ? <ShieldCheck size={14} /> : <Bot size={14} />}</span><span>{agent.name}</span>{agent.is_master && <LockKeyhole size={12} className="tree-lock" />}</button>
    </div>
    {expanded[agent.id] && agent.children.map((child) => renderTree(child, depth + 1))}
  </div>

  if (agentsQuery.isLoading) return <div className="content subpage"><div className="empty-state">Loading agent hierarchy…</div></div>
  if (agentsQuery.error) return <div className="content subpage"><div className="form-error">{agentsQuery.error.message}</div></div>

  return <div className="content subpage agent-page">
    <div className="subpage-head"><div className="eyebrow"><span className="eyebrow-line" />WORKSPACE CONFIGURATION</div><h1>Agent <em>hierarchy.</em></h1><p>Configure fixed role prompts. Per-run dynamic tasks are assigned to these capabilities from the SRS plan; disabling a prompt stops its custom guidance, not the required workflow step.</p></div>
    <div className="agent-layout">
      <section className="panel agent-tree-panel">
        <div className="agent-tree-header"><div><span className="section-kicker">ORCHESTRATION ROLES</span><h2>Agent structure</h2></div><FolderTree size={16} /></div>
        <div className="agent-tree">{(agentsQuery.data ?? []).map((agent) => renderTree(agent))}</div>
        <div className="agent-tree-footer"><span><span className="tree-status" />{allAgents.length} profiles · fixed role routing</span><button className="outline-button add-agent-button" disabled={!selected || selected.is_master} title={selected?.is_master ? 'Select a fixed role to add its specialization' : undefined} onClick={() => setAdding(true)}><Plus size={14} />Add specialization</button></div>
      </section>

      <section className="panel agent-editor-panel">
        {adding ? <>
          <div className="agent-editor-header"><div><span className="section-kicker">FIXED ROLE SPECIALIZATION</span><h2>Add specialization</h2><p>Parent role: {selected?.name ?? 'Select a fixed role'}</p></div><UserRoundCog size={18} /></div>
          <div className="agent-editor-body">
            <label>Agent name<input value={newName} onChange={(event) => setNewName(event.target.value)} placeholder="e.g. Accessibility Reviewer" /></label>
            <label>Description<textarea rows={3} value={newDescription} onChange={(event) => setNewDescription(event.target.value)} placeholder="What is this agent responsible for?" /></label>
            <label>Specialization prompt <span className="optional">MARKDOWN</span><textarea className="agent-prompt-editor" rows={9} value={newPrompt} onChange={(event) => setNewPrompt(event.target.value)} placeholder="Add focused guidance for this role’s tasks…" /></label><p className="agent-specialization-note">This profile is applied as extra guidance when its parent fixed role runs. It is not scheduled as a separate worker.</p>
            <div className="agent-form-actions"><button className="quiet-button" onClick={() => setAdding(false)}>Cancel</button><button className="primary-button" disabled={!newName.trim() || createMutation.isPending} onClick={() => createMutation.mutate()}>{createMutation.isPending ? <LoaderCircle size={14} className="spin" /> : <Plus size={14} />}Create agent</button></div>
          </div>
        </> : selected?.is_master ? <>
          <div className="agent-editor-header"><div><span className="section-kicker">ROOT · SYSTEM CONTROL</span><h2>{selected.name}</h2><p>{selected.description}</p></div><LockKeyhole size={17} /></div>
          <div className="master-locked"><div className="locked-icon"><ShieldCheck size={18} /></div><div><b>Master configuration is locked</b><p>The master coordinates the fixed workflow. Runs create route-specific dynamic tasks and assign them to applicable fixed roles. Configure a role’s prompt to change its behavior.</p></div></div>
          <div className="master-children"><span className="section-kicker">CHILD AGENTS</span>{selected.children.map((child) => <button key={child.id} onClick={() => setSelectedId(child.id)}><Bot size={15} /><span>{child.name}</span><ChevronRight size={14} /></button>)}</div>
        </> : selected && <>
          <div className="agent-editor-header"><div><span className="section-kicker">AGENT DETAILS · {selected.key.toUpperCase()}</span><h2>{selected.name}</h2><p>Parent: {allAgents.find((agent) => agent.id === selected.parent_id)?.name ?? 'Master Orchestrator'}</p></div><span className={`status-chip ${enabled ? 'done' : 'idle'}`}>{selected.key === 'compliance' ? 'PROMPT UNUSED' : enabled ? 'GUIDANCE ON' : 'GUIDANCE OFF'}</span></div>
          <div className="agent-editor-body">
            {selected.key === 'compliance' && <p className="agent-specialization-note">DBIM compatibility currently uses fixed, evidence-based checks. This role’s saved prompt is not invoked during runs.</p>}
            <div className="agent-fields"><label>Agent name<input value={name} onChange={(event) => setName(event.target.value)} /></label><label>Description<textarea rows={3} value={description} onChange={(event) => setDescription(event.target.value)} /></label></div>
            <label className="agent-prompt-label">{selected.parent_id ? 'Specialization instructions' : 'Role instructions'} <span className="optional">VERSIONED</span><textarea className="agent-prompt-editor" rows={13} value={prompt} onChange={(event) => setPrompt(event.target.value)} placeholder="Enter prompt instructions or import a .md file…" /></label>
            <div className="prompt-toolbar"><span><FileText size={14} />{promptFormat === 'markdown' ? 'Markdown prompt' : 'Plain text prompt'}{selected.prompt && <i> · saved v{selected.prompt.version}</i>}</span><label className="md-upload"><Upload size={14} />Import .md<input type="file" accept=".md,text/markdown,text/plain" onChange={(event) => importMarkdown(event.target.files?.[0])} /></label></div>
            <div className="prompt-history"><span className="section-kicker">PROMPT HISTORY</span>{selected.prompt_versions.length ? selected.prompt_versions.map((version) => <button key={version.version} className="prompt-version" onClick={() => { setPrompt(version.content); setPromptFormat(version.format); setNotice(`Viewing saved prompt v${version.version}; save to create a new version.`) }}><span>v{version.version}</span><span>{version.format.toUpperCase()}</span><time>{version.created_at ? new Date(version.created_at).toLocaleString() : ''}</time></button>) : <p>No prompt version saved yet.</p>}</div>
            <div className="agent-editor-bottom">{selected.key === 'compliance' ? <span className="enabled-toggle">This workflow uses deterministic checks here.</span> : <label className="enabled-toggle"><input type="checkbox" checked={enabled} onChange={(event) => setEnabled(event.target.checked)} /><span>{selected.parent_id ? 'Include specialization guidance' : 'Include role prompt guidance'}</span></label>}<div className="agent-form-actions"><button className="primary-button" disabled={!name.trim() || saveMutation.isPending} onClick={() => saveMutation.mutate()}>{saveMutation.isPending ? <LoaderCircle size={14} className="spin" /> : <Save size={14} />}Save changes</button></div></div>
            {failure && <div className="form-error">{failure}</div>}{notice && <div className="settings-success">{notice}</div>}
          </div>
        </>}
      </section>
    </div>
  </div>
}
