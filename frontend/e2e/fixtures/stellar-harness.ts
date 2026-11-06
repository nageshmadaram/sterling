import {stellarFixtureData, type StellarScenario} from './stellarFixture';

// Development-only full-app preview. All API traffic is isolated from real services.
const params = new URLSearchParams(location.search);
const preset = params.get('theme') === 'stellar-dark' ? 'stellar-dark' : 'stellar';
const scenario = (['verified','offline','empty','partial','failed'].includes(params.get('scenario') || '') ? params.get('scenario') : 'verified') as StellarScenario;
const base = preset.endsWith('dark') ? 'dark' : 'light';
const values: Record<string,string> = {sterling_theme:base,sterling_theme_default_migrated_v1:'true',sterling_appearance_v1:JSON.stringify({interfaceGuidelines:true,base,preset,font:'preset',motion:'system',background:'plain',corners:'preset',accent:'',favorites:[]})};
for (const [key,value] of Object.entries(values)) localStorage.setItem(key,value);
sessionStorage.setItem('sterling.auth.access','stellar-isolated-validation');
sessionStorage.setItem('sterling.page.workspace.nav','"dashboard"');
const originalFetch = window.fetch.bind(window);
window.fetch = async (input, init) => {
  const request = input instanceof Request ? input : new Request(new URL(String(input),location.href),init);
  const path = new URL(request.url).pathname;
  if (!path.startsWith('/api/')) return originalFetch(input,init);
  const method = init?.method || request.method;
  let data: unknown;
  if (path === '/api/v1/auth/preferences' && method === 'PATCH') {
    const payload = JSON.parse(String(init?.body || '{}'));
    Object.assign(values,payload.values || {});
    data = {initialized:true,values};
  } else if (!['GET','HEAD'].includes(method)) return Response.json({detail:'Mutations blocked in the isolated preview'},{status:405});
  else if (path === '/api/v1/auth/me') data = {user_id:'stellar-qa',username:'Stellar QA',role:'user',administrator:false,features:{kite:true,radio:true,tv:true},policy_revision:1};
  else if (path === '/api/v1/auth/profile') data = {user_id:'stellar-qa',username:'stellar.qa',display_name:'Stellar QA',photo:'',role:'user'};
  else if (path === '/api/v1/auth/preferences') data = {initialized:true,values};
  else if (path === '/api/v1/settings/capabilities') data = {user_id:'stellar-qa',revision:1,administrator:false,active:true,sections:{}};
  else if (path === '/api/v1/kite/accounts') data = {accounts:[],active_account_id:null};
  else {
    const result = stellarFixtureData(path,scenario);
    return result ? Response.json(result.json,{status:result.status || 200}) : Response.json({detail:'Service omitted from isolated preview'},{status:503});
  }
  return Response.json(data);
};
// Keep native streaming transports inside the fixture as well as fetch requests.
class IsolatedSocket extends EventTarget {
  static CONNECTING=0;static OPEN=1;static CLOSING=2;static CLOSED=3;
  readonly CONNECTING=0;readonly OPEN=1;readonly CLOSING=2;readonly CLOSED=3;
  readyState=0;bufferedAmount=0;extensions='';protocol='';binaryType='blob';
  onopen:((event:Event)=>void)|null=null;onclose:((event:Event)=>void)|null=null;onmessage:((event:MessageEvent)=>void)|null=null;onerror:((event:Event)=>void)|null=null;
  constructor(public url:string){super();queueMicrotask(()=>{this.readyState=1;const event=new Event('open');this.dispatchEvent(event);this.onopen?.(event);});}
  send(){} close(){this.readyState=3;const event=new Event('close');this.dispatchEvent(event);this.onclose?.(event);}
}
window.WebSocket = IsolatedSocket as unknown as typeof WebSocket;
class IsolatedSource extends EventTarget {readyState=0;withCredentials=false;onopen=null;onmessage=null;onerror=null;constructor(public url:string){super();}close(){this.readyState=2;}}
window.EventSource = IsolatedSource as unknown as typeof EventSource;
const target = params.get('workspace') === 'home' ? '/hub' : params.get('workspace') === 'radio' ? '/radio' : params.get('workspace') === 'tv' ? '/tv' : '/kite';
history.replaceState({},'',target + location.search);
await import('../../src/main');
