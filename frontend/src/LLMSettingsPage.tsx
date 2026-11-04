import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, LoaderCircle, Radio, ShieldCheck } from 'lucide-react'
import { api, type LLMProvider } from './api'

type NovitaModel = {id:string;name:string;context_size:number|null;input_modalities:string[];output_modalities:string[];supports_vision:boolean|null;max_output_tokens:number|null}
const recommendedModels = (models: {id:string}[], fallback: string, current: Record<string,string>) => {
  const has = (id: string) => models.some((item) => item.id === id)
  return {
    planning: current.planning || (has('deepseek/deepseek-v4.1-flash') ? 'deepseek/deepseek-v4.1-flash' : fallback),
    design: current.design || (has('zai-org/glm-5.3-flash') ? 'zai-org/glm-5.3-flash' : fallback),
    coding: current.coding || (has('deepseek/deepseek-v4.1-flash') ? 'deepseek/deepseek-v4.1-flash' : fallback),
    visual_review: current.visual_review || (has('zai-org/glm-5.3-flash') ? 'zai-org/glm-5.3-flash' : fallback),
    verification: current.verification || (has('deepseek/deepseek-v4.1-flash') ? 'deepseek/deepseek-v4.1-flash' : fallback),
  }
}

export default function LLMSettingsPage() {
  const queryClient = useQueryClient()
  const configuration = useQuery({ queryKey: ['llm-configuration'], queryFn: api.llmConfiguration })
  const providers = useQuery({ queryKey: ['llm-providers'], queryFn: api.llmProviders })
  const [provider, setProvider] = useState('openai')
  const [baseUrl, setBaseUrl] = useState('https://api.openai.com/v1')
  const [model, setModel] = useState('')
  const [modelRoutes, setModelRoutes] = useState<Record<string, string>>({})
  const [apiVersion, setApiVersion] = useState('2024-10-21')
  const [apiKey, setApiKey] = useState('')
  const [notice, setNotice] = useState('')
  const [failure, setFailure] = useState('')
  const [availableModels, setAvailableModels] = useState<NovitaModel[]>([])
  const savedKeyMatches = Boolean(configuration.data?.api_key_configured && configuration.data.provider === provider && configuration.data.api_base_url.replace(/\/$/, '') === baseUrl.replace(/\/$/, ''))

  useEffect(() => {
    if (configuration.data) {
      setProvider(configuration.data.provider === 'openai-compatible' ? 'custom' : configuration.data.provider)
      setBaseUrl(configuration.data.api_base_url)
      setModel(configuration.data.model)
      setModelRoutes(configuration.data.model_routes ?? {})
      setApiVersion(configuration.data.api_version || '2024-10-21')
    }
  }, [configuration.data])
  useEffect(() => {
    if(configuration.data?.provider !== 'novita' || !configuration.data.api_key_configured) return
    let active = true
    api.llmModels().then((rows) => {if(active){setAvailableModels(rows);setModelRoutes(current=>recommendedModels(rows,configuration.data?.model??'',current))}}).catch(() => {if(active)setFailure('Could not load the saved Novita model catalogue. Use Save and load models to retry.')})
    return () => {active = false}
  }, [configuration.data])

  const selectProvider = (providerId: string) => {
    setApiKey('')
    setAvailableModels([])
    setProvider(providerId)
    const preset = providers.data?.find((item) => item.id === providerId)
    if (preset) {
      setBaseUrl(preset.api_base_url)
      setModel(preset.model)
      setModelRoutes({})
      if (preset.api_version) setApiVersion(preset.api_version)
    }
    setNotice('')
    setFailure('')
  }

  const persistConfiguration = async () => {
    setFailure('')
    const result = await api.updateLLMConfiguration({
      provider,
      api_base_url: baseUrl,
      model,
      model_routes: provider === 'novita' ? modelRoutes : {},
      api_version: apiVersion,
      ...(apiKey ? { api_key: apiKey } : {}),
    })
    setApiKey('')
    await queryClient.invalidateQueries({ queryKey: ['llm-configuration'] })
    return result
  }

  const saveMutation = useMutation({
    mutationFn: persistConfiguration,
    onSuccess: () => setNotice('Configuration saved.'),
    onError: (error) => setFailure(error.message),
  })
  const testMutation = useMutation({
    mutationFn: async () => {
      await persistConfiguration()
      return api.testLLMConnection()
    },
    onSuccess: (result) => setNotice(`Connected to ${result.model}.`),
    onError: (error) => setFailure(error.message),
  })
  const modelsMutation = useMutation({
    mutationFn: async () => {
      await persistConfiguration()
      return api.llmModels()
    },
    onSuccess: (models) => {
      setAvailableModels(models)
      setModelRoutes((current) => recommendedModels(models,model||'',current))
      setNotice(`${models.length} Novita models loaded. Review the recommended role assignments, then save and test.`)
    },
    onError: (error) => setFailure(error.message),
  })
  const busy = saveMutation.isPending || testMutation.isPending || modelsMutation.isPending

  return <div className="content subpage settings-page">
    <div className="subpage-head">
      <div className="eyebrow"><span className="eyebrow-line" />WORKSPACE CONFIGURATION</div>
      <h1>Model <em>connection.</em></h1>
      <p>Configure the provider used by generation runs.</p>
    </div>
    <section className="panel settings-panel">
      <div className="section-head">
        <div><span className="section-kicker">LLM PROVIDER</span><h2>{providers.data?.find((item) => item.id === provider)?.name ?? 'Model provider'}</h2></div>
        <span className={`status-chip ${configuration.data?.api_key_configured ? 'done' : 'idle'}`}>
          {savedKeyMatches ? 'KEY SAVED' : 'KEY REQUIRED'}
        </span>
      </div>
      <div className="settings-body">
        <label>Provider<select value={provider} onChange={(event) => selectProvider(event.target.value)}>{(providers.data ?? []).map((item: LLMProvider) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
        <label>{provider === 'eyq-incubator' ? 'EY Incubator endpoint' : 'API endpoint'}<input type="url" value={baseUrl} onChange={(event) => setBaseUrl(event.target.value)} placeholder={provider === 'eyq-incubator' ? 'https://eyq-incubator.asiapac.fabric.ey.com/eyq/as/api' : 'https://api.example.com/v1'} /></label>
        <label>{provider === 'eyq-incubator' ? 'Deployment name' : 'Model'}{provider === 'novita' ? <select value={model} onChange={(event)=>setModel(event.target.value)} disabled={modelsMutation.isPending}>
          <option value="">Select a Novita model</option>
          {model && !availableModels.some(item=>item.id===model) && <option value={model}>{model} (load catalogue to verify)</option>}
          {availableModels.map(item=><option key={item.id} value={item.id}>{item.id}{item.context_size ? ` · ${item.context_size.toLocaleString()} context` : ''}{item.supports_vision===true?' · image input':''}</option>)}
        </select> : <input value={model} onChange={(event) => setModel(event.target.value)} placeholder="Exact provider model ID" />}</label>
        {provider === 'novita' && <div className="secret-note"><span>The default model handles unassigned stages. Choose a model for each role below; screenshot review needs an image-capable model. Loading the catalogue uses no inference tokens.</span></div>}
        {provider === 'novita' && <div className="model-routing-panel">
          <div><strong>Model roles</strong><p>Use a model suited to each job. Unassigned stages fall back to the default model above.</p></div>
          {([['planning','Requirements and route planning'],['design','UX and layout design'],['coding','Screen generation and repair'],['visual_review','Desktop/mobile screenshot review'],['verification','Independent review and verification']] as const).map(([role,label])=><label key={role}>{label}<select value={modelRoutes[role] ?? ''} onChange={(event)=>setModelRoutes(current=>({...current,[role]:event.target.value}))} disabled={modelsMutation.isPending}>
            <option value="">Use default · {model || 'choose a default model'}</option>
            {availableModels.map(item=><option key={item.id} value={item.id} disabled={role==='visual_review'&&item.supports_vision===false}>{item.id}{item.context_size ? ` · ${item.context_size.toLocaleString()} context` : ''}{item.supports_vision===true?' · image input':''}{role==='visual_review'&&item.supports_vision===false?' · text only':''}</option>)}
          </select></label>)}
        </div>}
        {provider === 'eyq-incubator' && <label>API version<input value={apiVersion} onChange={(event) => setApiVersion(event.target.value)} placeholder="e.g. 2024-10-21" /></label>}
        <label>{provider === 'eyq-incubator' ? 'EY Incubator API key' : 'API key'}<input type="password" autoComplete="new-password" value={apiKey} onChange={(event) => setApiKey(event.target.value)} placeholder={configuration.data?.api_key_configured ? 'Saved securely; enter a new key to replace' : provider === 'eyq-incubator' ? 'Enter EY Incubator API key' : 'Enter provider API key'} /></label>
        <div className="secret-note"><ShieldCheck size={15} /><span>API keys are encrypted at rest and never returned to the browser. Leave the field blank to keep the saved key.{provider === 'eyq-incubator' ? ' EY Incubator uses deployment routing and api-key authentication.' : ''}</span></div>
        {failure && <div className="form-error">{failure}</div>}
        {notice && <div className="settings-success">{notice}</div>}
        <div className="settings-actions">
          <button className="outline-button" disabled={!model || busy || (!apiKey && !savedKeyMatches)} onClick={() => saveMutation.mutate()}>
            {saveMutation.isPending ? <LoaderCircle size={14} className="spin" /> : <Check size={14} />}Save configuration
          </button>
          {provider === 'novita' && <button className="outline-button" disabled={!model || busy || (!apiKey && !savedKeyMatches)} onClick={() => modelsMutation.mutate()}>{modelsMutation.isPending ? <LoaderCircle size={14} className="spin" /> : <Radio size={14} />}Save and load models</button>}
          <button className="primary-button" disabled={!model || (!apiKey && !savedKeyMatches) || busy} onClick={() => testMutation.mutate()}>
            {testMutation.isPending ? <LoaderCircle size={14} className="spin" /> : <Radio size={14} />}Save and test connection
          </button>
        </div>
      </div>
    </section>
    <section className="panel settings-panel">
      <div className="section-head"><h2>Generation usage reporting</h2></div>
      <div className="settings-body"><p>Runs have no application token, request-count or total-duration cutoff. The run monitor shows provider-reported input, output and total tokens, plus model requests. Usage metrics do not stop generation.</p></div>
    </section>
  </div>
}
