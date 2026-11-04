// Regenerates src/sdl/tokens.css from src/sdl/tokens.ts (the single source).
import {writeFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const {sdlCss}=await import(path.join(root,'src/sdl/tokens.ts'));
writeFileSync(path.join(root,'src/sdl/tokens.css'),sdlCss());
console.log('wrote src/sdl/tokens.css');
