import {parse} from '@babel/parser';

export const patterns = [
  { id: 'transition-all', re: /\btransition\s*:\s*['"]?all\b/g, severity: 'review' },
  { id: 'outline-removed', re: /\boutline\s*:\s*(?:none|0)(?![\d.])/g, severity: 'review' },
  { id: 'zoom-disabled', re: /\b(?:user-scalable\s*=\s*no|maximum-scale\s*=\s*1(?:\.0)?(?:\s|,|"|$))/gi, severity: 'critical' },
  { id: 'paste-blocked', re: /\bonPaste\s*=\s*\{[\s\S]{0,200}?preventDefault\s*\(/g, severity: 'critical' },
  { id: 'unqualified-autofocus', re: /\bautoFocus(?:\s|=|\/?>)/g, severity: 'review' },
  { id: 'nonresponsive-transition', re: /\btransition\s*:\s*(?:width|height|top|left)\b/g, severity: 'review' },
];
// Parse JSX rather than matching tags in comments, strings, or arrow callbacks.
export function inspect(file, content) {
  const found = [];
  const add = (rule, offset, severity = 'review') => found.push({file,
    line: content.slice(0, offset).split('\n').length, rule, severity});
  // TypeScript 7's native CLI does not expose the legacy compiler API. Keep
  // syntax inspection independent of the compiler used for the product build.
  const tree = /\.[jt]sx?$/.test(file) ? parse(content, {
    sourceType: 'unambiguous',
    plugins: ['typescript', ...(/\.[jt]sx$/.test(file) ? ['jsx'] : [])],
  }) : null;
  const comments = (tree?.comments || []).map(comment => [comment.start, comment.end]);
  for (const rule of patterns) for (const match of content.matchAll(rule.re)) {
    if (!comments.some(([a,b]) => match.index >= a && match.index < b)) add(rule.id, match.index, rule.severity);
  }
  if (/\.tsx$/.test(file)) {
    const visit = node => {
      if (node.type === 'JSXOpeningElement') {
        const tag = content.slice(node.name.start, node.name.end);
        const attributes = new Set(node.attributes.filter(a=>a.type==='JSXAttribute').map(a=>content.slice(a.name.start,a.name.end)));
        // Spreads may supply alt/dimensions or names; runtime axe covers those.
        const spread = node.attributes.some(a=>a.type==='JSXSpreadAttribute');
        if (tag === 'img' && !spread) {
          if (!attributes.has('alt')) add('image-without-alt', node.start);
          if (!attributes.has('width') || !attributes.has('height')) add('image-without-dimensions', node.start);
        }
        // Bubbling delegates/backdrops with presentation semantics need manual
        // review; this inventory does not pretend to prove keyboard equivalence.
        if (['div','span'].includes(tag) && attributes.has('onClick')) add('nonsemantic-click', node.start);
        if (tag === 'input' && !attributes.has('name') && !spread) add('input-without-name', node.start);
      }
      for (const [key, value] of Object.entries(node)) {
        if (['comments','leadingComments','trailingComments','innerComments'].includes(key)) continue;
        for (const child of Array.isArray(value) ? value : [value])
          if (child && typeof child === 'object' && typeof child.type === 'string') visit(child);
      }
    };
    visit(tree);
  }
  return found;
}
