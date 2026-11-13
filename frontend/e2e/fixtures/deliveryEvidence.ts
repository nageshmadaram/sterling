const SHA='a'.repeat(40),HEAD='b'.repeat(40);
export function deliveryFixture(){
 const inventory={repository:'nageshmadaram/sterling',main_sha:SHA,fetched_at:new Date().toISOString(),stale:false,
  open_count:1,draft_count:0,ci_complete:true,failed_workflows:0,in_progress_workflows:1,
  pull_requests:[{number:541,title:'Live delivery infographic',draft:false,head_sha:HEAD,updated_at:new Date().toISOString(),url:'https://github.com/nageshmadaram/sterling/pull/541',mergeable:true,mergeable_state:'clean',ci:{status:'in_progress',failed:0,in_progress:1,total:1}}]};
 return {inventory,delivery:{repository:inventory.repository,connection:{connected:true,configured:true,needs_reconnect:false,error:null},github_error:null,
  github:{inventory,recent:[{number:540,title:'Compatible frontend publication',head_sha:HEAD,merge_sha:SHA,merged_at:new Date().toISOString(),state:'merged',url:'https://github.com/nageshmadaram/sterling/pull/540'}],
   checks:{[SHA]:[{name:'Backend regression',provider:'github-actions',status:'in_progress',conclusion:null,execution:'unknown',url:'https://github.com/nageshmadaram/sterling/actions/runs/1'}]},fetched_at:new Date().toISOString(),stale:false,required_checks:[],policy_scope:'branch protection'},
  runtime:{observed_at:new Date().toISOString(),supervisor_fresh:true,target_sha:SHA,build_ready:true,update_pending:false,blocker:null,backend_sha:'c'.repeat(40),dev_mode:'published_alias',
   sites:[{id:'local',url:'http://127.0.0.1:5180',sha:SHA,verified:true},{id:'dev',url:'http://127.0.0.1:5174',sha:SHA,verified:true},{id:'cloudflare',url:'https://sample-tunnel.trycloudflare.com',sha:SHA,verified:true}]}}};
}
