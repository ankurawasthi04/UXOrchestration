import { useEffect, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api, type Run, type AssetCategory } from './api'

export function OwnerReview({run,onUpdated}:{run:Run;onUpdated:(run:Run)=>void}) {
  const client=useQueryClient()
  const review=useQuery({queryKey:['clarifications',run.id,run.status,(run.state.specification as {fingerprint?:string}|undefined)?.fingerprint],queryFn:()=>api.clarifications(run.id),
    enabled:!!run.state.specification})
  const [drafts,setDrafts]=useState<Record<string,{answer:string;kind:'CLARIFICATION'|'APPROVED_CONTENT';asset_ids:string[]}>>({})
  const [busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('')
  const [category,setCategory]=useState<AssetCategory>('reference')
  useEffect(()=>{if(review.data){setDrafts(Object.fromEntries(review.data.items.map(i=>[i.id,
    {answer:review.data.answers[i.id]?.answer??'',kind:review.data.answers[i.id]?.kind??'CLARIFICATION',asset_ids:review.data.answers[i.id]?.asset_ids??[]}])))}},[review.data?.revision,run.id])
  const data=review.data
  if(!data?.items.length)return null
  const dirty=data.items.some(i=>drafts[i.id]?.answer!==(data.answers[i.id]?.answer??'')||
    drafts[i.id]?.kind!==(data.answers[i.id]?.kind??'CLARIFICATION')||
    JSON.stringify(drafts[i.id]?.asset_ids??[])!==JSON.stringify(data.answers[i.id]?.asset_ids??[]))
  async function save() {
    if(!data||busy)return
    setBusy(true);setError('');setNotice('')
    try {
      const answers=Object.entries(drafts).filter(([,d])=>d.answer.trim()).map(([item_id,d])=>({item_id,...d}))
      const next=await api.saveClarifications(run.id,data.revision,answers)
      onUpdated(next);await review.refetch();setNotice('Answers saved. Resume will recheck the specification; findings are not automatically cleared.')
    } catch(e){setError(e instanceof Error?e.message:'Unable to save answers')}
    finally{setBusy(false)}
  }
  async function resume() {
    if(!data||busy||dirty)return
    setBusy(true);setError('');setNotice('')
    try {
      const next=await api.resumeReview(run.id,data.revision)
      onUpdated(next)
      for(const key of ['runs','events','clarifications','preview'])void client.invalidateQueries({queryKey:[key]})
      setNotice('The same run is queued for source reconciliation and review.')
    }catch(e){setError(e instanceof Error?e.message:'Unable to resume')}
    finally{setBusy(false)}
  }
  return <section className="generation-plan" aria-labelledby="owner-review-title">
    <h2 id="owner-review-title">Resolve SRS questions</h2>
    <p>{data.policy}</p>
    {!data.can_resume&&<p>Answers can be submitted when a specification-blocked run has no published output. Existing previews use the feedback workflow.</p>}
    <details open={data.can_resume}><summary>Questions and findings ({data.items.length})</summary>
      {data.items.map(item=><article key={item.id}>
        <strong>{item.message}{item.required?' · Blocking finding':''}</strong><p>{item.action}</p>
        {item.source_quote&&<blockquote>{item.source_quote}</blockquote>}
        {item.routes.length>0&&<small>Affected pages: {item.routes.join(', ')}</small>}
        <label htmlFor={'answer-'+item.id}>Your answer or approved content</label>
        <label>Input type<select disabled={!data.can_resume||busy} value={drafts[item.id]?.kind??'CLARIFICATION'} onChange={e=>setDrafts(d=>({...d,[item.id]:{answer:d[item.id]?.answer??'',asset_ids:d[item.id]?.asset_ids??[],kind:e.target.value as 'CLARIFICATION'|'APPROVED_CONTENT'}}))}><option value="CLARIFICATION">Clarification for planning</option><option value="APPROVED_CONTENT">Approved content to display</option></select></label>
        <textarea id={'answer-'+item.id} rows={3} maxLength={12000} disabled={!data.can_resume||busy}
          style={{width:'100%',maxWidth:'48rem'}} value={drafts[item.id]?.answer??''}
          onChange={e=>setDrafts(d=>({...d,[item.id]:{answer:e.target.value,kind:d[item.id]?.kind??'CLARIFICATION',asset_ids:d[item.id]?.asset_ids??[]}}))}/>
        {data.assets.length>0&&<details><summary>Attach approved project assets</summary>{data.assets.map(a=><label key={a.id} style={{display:'block'}}>
          <input type="checkbox" disabled={!data.can_resume||busy} checked={drafts[item.id]?.asset_ids.includes(a.id)??false}
            onChange={e=>setDrafts(d=>({...d,[item.id]:{answer:d[item.id]?.answer??'',kind:d[item.id]?.kind??'CLARIFICATION',asset_ids:e.target.checked?
              [...(d[item.id]?.asset_ids??[]),a.id]:(d[item.id]?.asset_ids??[]).filter(id=>id!==a.id)}}))}/>
          {a.filename} · {a.category}</label>)}</details>}
        {data.answers[item.id]&&<small>Saved by {data.answers[item.id].actor} · {new Date(data.answers[item.id].submitted_at).toLocaleString()} · Recheck required</small>}
      </article>)}
    </details>
    {data.can_resume&&<>
      <details><summary>Upload a project asset</summary><label>Asset category<select value={category} disabled={busy} onChange={e=>setCategory(e.target.value as AssetCategory)}>
        {(['reference','logo','emblem','icon','banner','illustration','persona','font','color-palette','other'] as AssetCategory[]).map(c=><option key={c} value={c}>{c}</option>)}
      </select></label><label>Choose file<input type="file" disabled={busy} onChange={async e=>{
        const file=e.target.files?.[0];e.target.value='';if(!file)return
        setBusy(true);setError('')
        try{await api.uploadAsset(run.project_id,file,category);await review.refetch();setNotice('Asset uploaded. Select it under the appropriate question and save your answer.')}
        catch(err){setError(err instanceof Error?err.message:'Upload failed')}finally{setBusy(false)}
      }}/></label></details>
      <button disabled={busy||!dirty} onClick={()=>void save()}>Save answers</button>{' '}
      <button disabled={busy||dirty||!Object.keys(data.answers).length} onClick={()=>void resume()}>Resume this run</button>
      {dirty&&<small> Save your changes before resuming.</small>}
    </>}
    {error&&<p role="alert">{error}</p>}{notice&&<p role="status">{notice}</p>}
    {!!data.history.length&&<details><summary>Answer history ({data.history.length})</summary>{data.history.map((a,i)=><article key={i}><strong>{a.question}</strong><p style={{whiteSpace:'pre-wrap'}}>{a.answer}</p><small>{a.actor} · {new Date(a.submitted_at).toLocaleString()}</small></article>)}</details>}
  </section>
}
