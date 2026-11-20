import {useState} from 'react';
import {useQuery,useQueryClient} from '@tanstack/react-query';
import {api} from '../../utils/api';
import {ConfirmDialog} from './ConfirmDialog';

type Decision={status:string;reason:string;manual_ci:boolean;merge_sha?:string;head_sha:string};
type Preview={number:number;title:string;head_sha:string;can_merge:boolean;blockers:string[];requires_manual_ci:boolean;last_decision:Decision|null};
export function GitHubMergePanel({number,headSha}:{number:number;headSha:string}){
 const cache=useQueryClient();
 const access=useQuery({queryKey:['sterling-github-connection'],queryFn:()=>api.get<{can_merge:boolean;connected:boolean}>('/api/v1/ops/github-connection'),staleTime:30_000,retry:false});
 const [review,setReview]=useState<Preview|null>(null),[reason,setReason]=useState(''),[manual,setManual]=useState(false);
 const [busy,setBusy]=useState(false),[confirm,setConfirm]=useState(false),[error,setError]=useState(''),[result,setResult]=useState<Decision|null>(null);
 const current=review?.number===number&&review.head_sha===headSha;
 const reset=()=>{setReview(null);setManual(false);setReason('');setResult(null);setError('');};
 const inspect=async()=>{
  reset();setBusy(true);
  try{const next=await api.get<Preview>('/api/v1/ops/github-merge/'+number);setReview(next);}
  catch{setError('Could not verify merge readiness. Check GitHub connection and App permissions, then refresh.');}
  finally{setBusy(false);}
 };
 const submit=async()=>{
  setConfirm(false);setBusy(true);setError('');
  try{
   const next=await api.post<Decision>('/api/v1/ops/github-merge/'+number,{expected_head_sha:review!.head_sha,manual_ci:manual,reason:reason.trim()});
   if(next.status!=='merged'||!next.merge_sha)throw Error('Unverified merge');
   setResult(next);setReview(null);
   void cache.invalidateQueries({queryKey:['sterling-delivery-view']});
   void cache.invalidateQueries({queryKey:['sterling-pr-report']});
  }catch{setReview(null);setError('Merge was not verified. Refresh GitHub before trying again; the PR, permissions or required checks may have changed.');}
  finally{setBusy(false);}
 };
 if(!access.data?.can_merge)return <p className="delivery-caption">Merge inside SterlingHQ is available only to the designated SterlingHQ administrator.</p>;
 return <div className="delivery-setup" aria-label="Merge pull request">
  <h4>Merge PR #{number}</h4><p>Review the latest commit and GitHub requirements. This action merges source. Your existing publisher may then publish a compatible frontend automatically; backend rollout stays separate.</p>
  <button type="button" disabled={busy||!access.data.connected} onClick={()=>void inspect()}>{busy?'Checking…':'Review merge readiness'}</button>
  {review?.number===number&&<>
   <p>{review.title} · commit <code>{review.head_sha.slice(0,8)}</code></p>
   {!current&&<p role="alert">The commit changed. Refresh the delivery view and review again.</p>}
   {review.blockers.map(message=><p role="status" key={message}>{message}</p>)}
   {review.last_decision?.manual_ci&&<p>Previous manual continuation: {review.last_decision.reason} · {review.last_decision.status}</p>}
   {review.requires_manual_ci&&<><label className="delivery-manual-choice"><input type="checkbox" checked={manual} onChange={e=>setManual(e.target.checked)}/> Continue without passing advisory CI</label>
    <p>CI remains failing, pending or unknown. Required checks cannot be skipped here.</p>
    <label className="delivery-reason">Reason for manual continuation<textarea value={reason} onChange={e=>setReason(e.target.value)} maxLength={1000}/></label></>}
   <button type="button" disabled={busy||!current||!review.can_merge||(review.requires_manual_ci&&(!manual||reason.trim().length<10))} onClick={()=>setConfirm(true)}>Merge PR #{number}</button>
  </>}
  {error&&<p role="status">{error}</p>}
  {result?.head_sha===headSha&&<p role="status">Merged and verified · {result.merge_sha?.slice(0,8)}. Deployment is separate.{result.manual_ci?' Advisory CI was continued manually: '+result.reason:''}</p>}
  <ConfirmDialog open={confirm&&current} title={`Merge PR #${number}?`} body={`Merge commit ${review?.head_sha.slice(0,8)} into main.${manual?' Advisory CI is not passing. Reason: '+reason.trim():''} GitHub rules still apply. Publication follows your existing release policy; no service is restarted by this action.`} confirmLabel="Confirm merge" onConfirm={()=>void submit()} onCancel={()=>setConfirm(false)}/>
 </div>;
}
