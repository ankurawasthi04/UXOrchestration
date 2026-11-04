export interface ModelCall {
  stage: string
  model: string
  status: string
  seconds: number
  usage: {prompt_tokens?:number;input_tokens?:number;completion_tokens?:number;output_tokens?:number;total_tokens?:number;completion_tokens_details?:{reasoning_tokens?:number}} | null
}

export default function ModelUsageDetails({calls}:{calls:ModelCall[]}) {
  if(!calls.length)return null
  const rows=new Map<string,{stage:string;model:string;attempts:number;input:number;output:number;reasoning:number;reasoningKnown:boolean;unknown:number;truncated:number;seconds:number}>()
  for(const call of calls){
    const key=call.stage+'|'+call.model
    const row=rows.get(key) ?? {stage:call.stage,model:call.model,attempts:0,input:0,output:0,reasoning:0,reasoningKnown:false,unknown:0,truncated:0,seconds:0}
    row.attempts++;row.seconds+=call.seconds || 0
    const input=call.usage?.prompt_tokens ?? call.usage?.input_tokens
    const output=call.usage?.completion_tokens ?? call.usage?.output_tokens
    if(input==null || output==null)row.unknown++
    row.input+=input ?? 0;row.output+=output ?? 0
    const reasoning=call.usage?.completion_tokens_details?.reasoning_tokens
    if(reasoning!=null){row.reasoning+=reasoning;row.reasoningKnown=true}
    if(call.status==='TRUNCATED')row.truncated++
    rows.set(key,row)
  }
  return <details><summary>Model usage by stage</summary><div style={{overflowX:'auto'}}><table>
    <thead><tr><th>Stage / model</th><th>Attempts</th><th>Input tokens</th><th>Output tokens</th><th>Reasoning subset</th><th>Truncated</th><th>Seconds</th></tr></thead>
    <tbody>{[...rows.values()].map(row=><tr key={row.stage+'|'+row.model}><td>{row.stage}<small style={{display:'block'}}>{row.model}</small></td><td>{row.attempts}</td><td>{row.input.toLocaleString()}{row.unknown ? ' + unknown' : ''}</td><td>{row.output.toLocaleString()}{row.unknown ? ' + unknown' : ''}</td><td>{row.reasoningKnown ? row.reasoning.toLocaleString() : '—'}</td><td>{row.truncated}</td><td>{Math.round(row.seconds)}</td></tr>)}</tbody>
  </table></div><small>Reasoning is a reported subset of output, not extra tokens to add again. Missing usage remains unknown. These figures are not dollar charges. Older runs may have no stage breakdown.</small></details>
}
