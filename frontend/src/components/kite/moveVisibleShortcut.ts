/** Move adjacent visible shortcuts while preserving inaccessible or feature-gated
 * saved positions. Hidden entries must not consume the user's move action. */
export function moveVisibleShortcut(
  storedOrder:readonly string[],
  visibleOrder:readonly string[],
  id:string,
  direction:-1|1,
):string[]|null {
  const from=visibleOrder.indexOf(id);
  const to=from+direction;
  if(from<0||to<0||to>=visibleOrder.length)return null;
  const source=storedOrder.indexOf(id),target=storedOrder.indexOf(visibleOrder[to]);
  if(source<0||target<0)return null;
  const next=[...storedOrder];
  [next[source],next[target]]=[next[target],next[source]];
  return next;
}
