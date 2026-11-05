#!/usr/bin/env python3
"""
Sterling asset check: every visual, audio and font asset is Sterling's own.

1. No third-party asset hosts (icon CDNs, font CDNs) in shipped code.
2. No third-party icon/font/illustration packages, folders or class names.
3. Every Sterling glyph a surface asks for exists in frontend/src/art/glyphs/sets.
4. Every loader scene is a finished original Sterling Clay scene.

Run: python3 scripts/asset_check.py   (exit 1 on any violation)
See docs/ART-AND-ASSETS.md for the policy.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / 'frontend'
SHIPPED = [FRONTEND / 'src', FRONTEND / 'media', FRONTEND / 'public', FRONTEND / 'index.html',
           FRONTEND / 'tv-mobile', ROOT / 'backend' / 'app', ROOT / 'sterling-radio', ROOT / 'sterling-iptv']
SKIP_PARTS = {'node_modules', '__tests__', 'tests', 'dist'}
TEXT_EXT = {'.ts', '.tsx', '.js', '.mjs', '.css', '.html', '.json', '.py', '.svg'}

FORBIDDEN = [
    (re.compile(r'https?://(img\.)?icons8\.com', re.I), 'Icons8 asset host'),
    (re.compile(r'fonts\.(googleapis|gstatic)\.com', re.I), 'Google Fonts host'),
    (re.compile(r'@fontsource/', re.I), 'bundled third-party font package'),
    (re.compile(r'@fortawesome|font-?awesome|\bfa-(solid|regular|brands)\b', re.I), 'Font Awesome'),
    (re.compile(r'line-?awesome', re.I), 'Line Awesome'),
    (re.compile(r'/loaders/[\w-]+\.(webm|webp)', re.I), 'licensed loader media file'),
    (re.compile(r'cdn\.tailwindcss\.com', re.I), 'third-party asset CDN'),
]
FORBIDDEN_PATHS = [FRONTEND / 'public' / 'vendor' / 'line-awesome', FRONTEND / 'public' / 'loaders']
FORBIDDEN_PACKAGES = ['line-awesome', '@fortawesome/fontawesome-free', '@fontsource/inter', '@fontsource/roboto',
                      '@fontsource/ibm-plex-sans', '@fontsource/jetbrains-mono',
                      # Source-available (PolyForm Shield) dev overlay, not open source.
                      'agentation']
# A line may name a retired value only to migrate saved data; mark it explicitly.
ALLOW = 'asset-check: allow'
GLYPH_USE = re.compile(r'<Glyph\b[^>]*\bname="([a-z0-9-]+)"|class(?:Name)?="[^"]*\bsg sg-([a-z0-9-]+)')


def shipped_files():
    for base in SHIPPED:
        files = [base] if base.is_file() else base.rglob('*') if base.exists() else []
        for path in files:
            if path.is_file() and path.suffix in TEXT_EXT and not (SKIP_PARTS & set(path.parts)):
                yield path


def check_forbidden():
    issues = []
    for path in shipped_files():
        for number, line in enumerate(path.read_text(encoding='utf-8', errors='ignore').splitlines(), start=1):
            if ALLOW in line:
                continue
            for pattern, what in FORBIDDEN:
                if pattern.search(line):
                    issues.append(f'{path.relative_to(ROOT)}:{number}: {what}')
    issues += [f'{p.relative_to(ROOT)}: third-party asset folder present' for p in FORBIDDEN_PATHS if p.exists()]
    package = json.loads((FRONTEND / 'package.json').read_text(encoding='utf-8'))
    deps = {**package.get('dependencies', {}), **package.get('devDependencies', {})}
    issues += [f'frontend/package.json: third-party asset package {name}' for name in FORBIDDEN_PACKAGES if name in deps]
    return issues


def check_glyph_usage():
    names = set()
    for file in (FRONTEND / 'src' / 'art' / 'glyphs' / 'sets').glob('*.json'):
        names |= set(json.loads(file.read_text(encoding='utf-8')))
    issues = []
    for path in shipped_files():
        if path.suffix == '.json':
            continue
        for number, line in enumerate(path.read_text(encoding='utf-8', errors='ignore').splitlines(), start=1):
            for match in GLYPH_USE.finditer(line):
                name = match.group(1) or match.group(2)
                if name not in names:
                    issues.append(f'{path.relative_to(ROOT)}:{number}: unknown Sterling glyph "{name}"')
    return issues


def check_scenes():
    placeholder = 'sdSphere(p - vec3(0.0, 0.1 * sin(t * TAU / 6.0), 0.0), 0.8)'
    return [f'{f.relative_to(ROOT)}: placeholder scene'
            for f in (FRONTEND / 'src' / 'art' / 'clay' / 'scenes').glob('*/*.ts')
            if placeholder in f.read_text(encoding='utf-8')]


def main():
    failed = False
    for title, issues in (('Third-party assets', check_forbidden()),
                          ('Glyph usage', check_glyph_usage()),
                          ('Clay scenes', check_scenes())):
        if issues:
            failed = True
            print(f'FAIL {title} ({len(issues)}):')
            for issue in issues[:200]:
                print('   ' + issue)
        else:
            print(f'OK   {title}')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
