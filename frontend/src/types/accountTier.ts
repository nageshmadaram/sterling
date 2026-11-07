/** Display taxonomy, not an authorization primitive. Effective access is server policy. */
export type AccountTier='basic'|'pro'|'pro_plus';
export type TierFilter=AccountTier|'all'|'unknown';

export const isAccountTier=(value:unknown):value is AccountTier=>
 value==='basic'||value==='pro'||value==='pro_plus';

export const accountTierName=(value:unknown):string=>
 value==='basic'?'Sterling Basic':
 value==='pro'?'Sterling Pro':
 value==='pro_plus'?'Sterling Pro+':'Tier unverified';

/**
 * Admin is an identity role, never a subscription tier. An unknown or
 * older backend tier must stay unknown rather than being guessed from grants.
 */
export const tierMatchesFilter=(tier:unknown,role:string,filter:TierFilter):boolean=>
 filter==='all'||(role!=='admin'&&
   (filter==='unknown'?!isAccountTier(tier):tier===filter));
