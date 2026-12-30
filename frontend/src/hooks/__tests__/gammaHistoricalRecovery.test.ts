import {afterEach,describe,it,expect,vi} from 'vitest';
import {loadGammaHistoricalDay} from '../useGammaMove';
import {api} from '../../utils/api';
vi.mock('../../utils/api',()=>({api:{get:vi.fn(),post:vi.fn()}}));
afterEach(()=>{vi.clearAllMocks();vi.useRealTimers();});
describe('Gamma asynchronous history transport',()=>{
 it('polls a scoped job and reads its completed historical snapshot',async()=>{
  vi.useFakeTimers();vi.mocked(api.post).mockResolvedValue({job_id:'job-a',day:'2026-12-28',state:'queued'});
  const snapshot={day:'2026-12-28',historical:true,replay:{complete:true},candidates:[]};
  vi.mocked(api.get).mockResolvedValueOnce({state:'running'}).mockResolvedValueOnce({state:'complete'}).mockResolvedValueOnce(snapshot);
  const pending=loadGammaHistoricalDay('2026-12-28');await vi.runAllTimersAsync();expect(await pending).toEqual(snapshot);
  expect(api.post).toHaveBeenCalledWith('/api/v1/config/gamma-move/history/replay',{day:'2026-12-28',force:false,background:true});
  expect(api.get).toHaveBeenCalledWith('/api/v1/config/gamma-move/history/replay/status?day=2026-12-28&job_id=job-a');
 });
 it('retains a partial snapshot as partial instead of claiming a completed quiet day',async()=>{
  vi.mocked(api.post).mockResolvedValue({job_id:'job-a',state:'partial'});
  const partial={historical:true,replay:{complete:false},coverage:['OI unavailable'],candidates:[]};vi.mocked(api.get).mockResolvedValue(partial);
  expect(await loadGammaHistoricalDay('2026-12-28')).toEqual(partial);
 });
 it('explains an interrupted server job without inventing an empty snapshot',async()=>{
  vi.mocked(api.post).mockResolvedValue({state:'interrupted',message:'History loading was interrupted. Retry the selected day.'});
  await expect(loadGammaHistoricalDay('2026-12-28')).rejects.toThrow('interrupted');expect(api.get).not.toHaveBeenCalled();
 });
 it('accepts a previously recorded snapshot without starting another job',async()=>{
  const saved={historical:true,recorded:true,candidates:[{id:'saved'}]};vi.mocked(api.post).mockResolvedValue(saved);
  expect(await loadGammaHistoricalDay('2026-12-28')).toEqual(saved);expect(api.get).not.toHaveBeenCalled();
 });
});
