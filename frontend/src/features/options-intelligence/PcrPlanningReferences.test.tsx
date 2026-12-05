import {render,screen,cleanup} from '@testing-library/react';
import {afterEach,expect,it} from 'vitest';
import {PlanningReferences,validPlanning,type PlanningLevels} from './PcrPlanningReferences';
const levels:PlanningLevels={version:'pcr-planning-levels-v1',target_reference:53,stop_reference:48.5,
 stop_reason:null,round_trip_cost:50,target_rupees:250,stop_rupees:200,reference_only:true,actual_fill:false};
afterEach(cleanup);
it('checks net level arithmetic and rejects forged reference values',()=>{
 expect(validPlanning(levels,50,100,'continuation')).toBe(true);
 expect(validPlanning({...levels,target_reference:52},50,100,'continuation')).toBe(false);
 expect(validPlanning({...levels,stop_reference:51},50,100,'continuation')).toBe(false);
 expect(validPlanning(levels,50,100,'btst')).toBe(false);
});
it('renders actual calculated target and stop only as reference levels',()=>{
 render(<PlanningReferences planning={levels}/>);
 expect(screen.getByText(/53 \(₹250 net objective\)/)).toBeTruthy();
 expect(screen.getByText('48.5')).toBeTruthy();
 expect(screen.getByText('Conditional reference only; not an order or fill')).toBeTruthy();
});
