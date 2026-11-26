import {beforeEach,expect,it,vi} from 'vitest';
import {reactivateSterlingAccount} from '../reactivateSterlingAccount';
import {api} from '../../../utils/api';

vi.mock('../../../utils/api',()=>({api:{put:vi.fn()}}));
const suspended={id:'USR-REACTIVATE',username:'regular.user',role:'user' as const,active:false,primary:false};

beforeEach(()=>vi.clearAllMocks());

it('reactivates a suspended login without restoring grants or editing credentials',async()=>{
  vi.mocked(api.put).mockResolvedValueOnce({...suspended,active:true});
  await expect(reactivateSterlingAccount(suspended)).resolves.toMatchObject({id:suspended.id,active:true});
  expect(api.put).toHaveBeenCalledWith(
    '/api/v1/auth/users/USR-REACTIVATE',
    {username:'regular.user',password:'',role:'user',active:true},
  );
});
it('does not change primary or already active identities',async()=>{
  await expect(reactivateSterlingAccount({...suspended,active:true})).rejects.toThrow('not eligible');
  await expect(reactivateSterlingAccount({...suspended,primary:true})).rejects.toThrow('not eligible');
  expect(api.put).not.toHaveBeenCalled();
});
it('rejects a stale, mismatched or unconfirmed server response',async()=>{
  for(const response of [
    {...suspended,active:false},
    {...suspended,active:true,id:'USR-OTHER'},
    {...suspended,active:true,username:'different'},
    {...suspended,active:true,role:'admin'},
  ]){
    vi.mocked(api.put).mockResolvedValueOnce(response);
    await expect(reactivateSterlingAccount(suspended)).rejects.toThrow('did not confirm');
  }
});
it('leaves a backend-denied or archived account unchanged',async()=>{
  vi.mocked(api.put).mockRejectedValueOnce(new Error('Removed account cannot be edited or reactivated.'));
  await expect(reactivateSterlingAccount(suspended)).rejects.toThrow('Removed account');
});
