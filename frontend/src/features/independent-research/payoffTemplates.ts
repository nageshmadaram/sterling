import type {OptionRight,PositionSide} from './expiryPayoff';

/**
 * Sterling-authored leg-geometry scaffolds based on elementary option payoff
 * definitions. These supply ONLY side and option type; they never choose a
 * strike, premium, account, brokerage fee, lot size, contract or execution.
 *
 * The names identify a starting pattern, not a validated trading structure.
 * The user must enter and verify actual strike ordering and symbol identity.
 */
export type TemplateLeg={right:OptionRight;side:PositionSide};
export type PayoffTemplateId=
  |'call-vertical'
  |'put-vertical'
  |'long-straddle'
  |'short-straddle'
  |'long-strangle'
  |'put-call-condor';

export type PayoffTemplateDefinition={
  id:PayoffTemplateId;
  label:string;
  description:string;
  legs:readonly TemplateLeg[];
};
export const PAYOFF_TEMPLATES:readonly PayoffTemplateDefinition[]=[
  {id:'call-vertical',label:'Call vertical (two calls)',
    description:'One long call and one short call; strike and net credit/debit are entirely user-defined.',
    legs:[{right:'call',side:'long'},{right:'call',side:'short'}]},
  {id:'put-vertical',label:'Put vertical (two puts)',
    description:'One long put and one short put; choose both actual strikes and premiums.',
    legs:[{right:'put',side:'long'},{right:'put',side:'short'}]},
  {id:'long-straddle',label:'Long call + long put',
    description:'Both options bought; entering the same strike is required to form a conventional straddle.',
    legs:[{right:'call',side:'long'},{right:'put',side:'long'}]},
  {id:'short-straddle',label:'Short call + short put',
    description:'Both options written; conventional straddle strikes must match and the call tail may be unlimited.',
    legs:[{right:'call',side:'short'},{right:'put',side:'short'}]},
  {id:'long-strangle',label:'Long put + long call',
    description:'Buy both wings; a conventional strangle uses a lower put and a higher call strike.',
    legs:[{right:'put',side:'long'},{right:'call',side:'long'}]},
  {id:'put-call-condor',label:'Four-leg short-body wings',
    description:'Long put, short put, short call, long call. A conventional iron condor requires strictly ordered put/call wings.',
    legs:[
      {right:'put',side:'long'},
      {right:'put',side:'short'},
      {right:'call',side:'short'},
      {right:'call',side:'long'},
    ]},
];

/** Return a new mutable detached skeleton or null for an unknown identifier. */
export function payoffTemplateLegs(templateId:string):TemplateLeg[]|null{
  const template=PAYOFF_TEMPLATES.find(item=>item.id===templateId);
  return template?template.legs.map(row=>({...row})):null;
}
