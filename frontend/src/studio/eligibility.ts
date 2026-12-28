/** Strategy identity only: trade modes, instrument names and position origins are not admission filters. */
const archivedStrategies=new Set(['adaptive_edge','intraday','opening_volume_leaders','navigator','vector']);
export const isArchivedStrategyIdentity=(value:unknown):boolean=>typeof value==='string'&&archivedStrategies.has(value);
