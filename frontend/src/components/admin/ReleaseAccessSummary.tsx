import {useQuery} from '@tanstack/react-query';
import {api} from '../../utils/api';
import {configurationAllowed, type ConfigurationCapabilities} from '../../hooks/useConfigurationCapabilities';

/** Per-person privileges come from the same durable server policy as HTTP. */
export function ReleaseAccessSummary({userId,onEdit}:{userId:string;onEdit:()=>void}){
  const query=useQuery({
    queryKey:['admin-configuration',userId],
    queryFn:()=>api.get<ConfigurationCapabilities>(`/api/v1/auth/users/${encodeURIComponent(userId)}/configuration-access`),
    retry:false,
  });
  const policy=query.data?.user_id===userId?query.data:undefined;
  const valid=!!policy&&typeof policy.active==='boolean'&&typeof policy.sections?.releases?.visible==='boolean';
  const viewing=valid&&configurationAllowed(policy,'releases');
  const fetching=valid&&configurationAllowed(policy,'releases','refresh');
  return <div className="directory-release-access" aria-label="User Release Control permissions">
    <span>Release Control viewing: <strong>{query.isLoading?'Checking…':!valid||query.isError?'Unverified':viewing?'Enabled':'Disabled'}</strong></span>
    <span>Request safe fetch: <strong>{query.isLoading?'Checking…':!valid||query.isError?'Unverified':fetching?'Enabled':'Disabled'}</strong></span>
    <button className="bac-btn" type="button" onClick={onEdit}>Edit Release Control permissions</button>
  </div>;
}
