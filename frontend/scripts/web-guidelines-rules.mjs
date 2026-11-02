import ts from 'typescript';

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
  const scanner = ts.createScanner(ts.ScriptTarget.Latest, false, ts.LanguageVariant.JSX, content);
  const comments = [];
  if (/\.[jt]sx?$/.test(file)) {
    let kind;
    while ((kind = scanner.scan()) !== ts.SyntaxKind.EndOfFileToken)
      if (kind === ts.SyntaxKind.SingleLineCommentTrivia || kind === ts.SyntaxKind.MultiLineCommentTrivia)
        comments.push([scanner.getTokenPos(), scanner.getTextPos()]);
  }
  for (const rule of patterns) for (const match of content.matchAll(rule.re)) {
    if (!comments.some(([a,b]) => match.index >= a && match.index < b)) add(rule.id, match.index, rule.severity);
  }
  if (/\.tsx$/.test(file)) {
    const tree = ts.createSourceFile(file, content, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
    const visit = node => {
      if (ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) {
        const tag = node.tagName.getText(tree);
        const attributes = new Set(node.attributes.properties.filter(ts.isJsxAttribute).map(a=>a.name.getText(tree)));
        // Spreads may supply alt/dimensions or names; runtime axe covers those.
        const spread = node.attributes.properties.some(ts.isJsxSpreadAttribute);
        if (tag === 'img' && !spread) {
          if (!attributes.has('alt')) add('image-without-alt', node.getStart(tree));
          if (!attributes.has('width') || !attributes.has('height')) add('image-without-dimensions', node.getStart(tree));
        }
        // Bubbling delegates/backdrops with presentation semantics need manual
        // review; this inventory does not pretend to prove keyboard equivalence.
        if (['div','span'].includes(tag) && attributes.has('onClick')) add('nonsemantic-click', node.getStart(tree));
        if (tag === 'input' && !attributes.has('name') && !spread) add('input-without-name', node.getStart(tree));
      }
      ts.forEachChild(node, visit);
    };
    visit(tree);
  }
  return found;
}
