import {render,screen,cleanup} from '@testing-library/react';
import {afterEach,describe,it,expect} from 'vitest';
import '@testing-library/jest-dom/vitest';
import {MarginCard,positionPnl} from '../KiteDashboard';
afterEach(cleanup);
describe('dashboard margin availability',()=>{
 it('shows missing broker balances as unavailable',()=>{
  render(<MarginCard title="Equity" available={null} used={null} opening={null} loading={false}/>);
  expect(screen.getAllByText('—')).toHaveLength(3);expect(screen.queryByText('0')).not.toBeInTheDocument();
 });
 it('preserves verified negative balances and zero used margin',()=>{
  render(<MarginCard title="Equity" available={-6342.1} used={0} opening={-6342.1} loading={false}/>);
  expect(screen.getAllByText('-6,342.1')).toHaveLength(2);expect(screen.getByText('0')).toBeInTheDocument();
 });
});
describe('dashboard position P&L',()=>{
 it('treats a zero broker P&L as zero instead of falling back to M2M',()=>{
  expect(positionPnl({pnl:0,m2m:250})).toBe(0);
  expect(positionPnl({m2m:250})).toBe(250);
  expect(positionPnl({unrealised:-12})).toBe(-12);
  expect(positionPnl({})).toBeNull();
 });
});
