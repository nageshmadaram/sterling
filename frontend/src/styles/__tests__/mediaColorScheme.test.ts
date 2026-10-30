import {describe,expect,it} from 'vitest';
import css from '../../../public/media/color-scheme.css?raw';

describe('embedded TV/Radio appearance contract',()=>{
  it('defines common light surfaces and ink once through semantic variables',()=>{
    for(const token of [
      '--media-canvas:', '--media-muted:', '--media-transport-bg:',
      '--media-transport-ink:', '--media-control-border:',
    ])expect(css).toContain(token);
  });
  it('does not keep independent light canvas and text declarations',()=>{
    expect(css).not.toMatch(/background:\s*#f7f9fc\b/);
    expect(css).not.toMatch(/(?:^|[;{])\s*color:\s*#151b26\b/m);
    expect(css).not.toMatch(/(?:^|[;{])\s*color:\s*#526074\b/m);
  });
  it('does not suppress the native video and artwork colors',()=>{
    expect(css).toContain('Native video and artwork retain their original colors');
    expect(css).toContain('html:not([data-color-scheme="light"])');
  });
});