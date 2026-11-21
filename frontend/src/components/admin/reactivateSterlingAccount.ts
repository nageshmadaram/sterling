import {api} from '../../utils/api';

/** Suspended means sign-in is denied, not archived. Restoring sign-in never
 * restores previously revoked workspace grants, broker authority or settings. */
export type ReactivatableAccount = {
  id: string;
  username: string;
  role: 'admin' | 'user';
  active: boolean;
  primary: boolean;
};

export async function reactivateSterlingAccount<T extends ReactivatableAccount>(account:T):Promise<T>{
  if(account.active || account.primary){
    throw new Error('This account is not eligible for reactivation.');
  }
  const result=await api.put<T>(
    `/api/v1/auth/users/${encodeURIComponent(account.id)}`,
    {username:account.username, password:'', role:account.role, active:true},
  );
  if(!result || result.id!==account.id || result.username!==account.username
    || result.role!==account.role || result.active!==true){
    throw new Error('The server did not confirm reactivation. Refresh the directory before retrying.');
  }
  return result;
}
