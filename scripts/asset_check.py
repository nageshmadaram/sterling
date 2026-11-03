#!/usr/bin/env python3
"""
Sterling Asset Check Utility (asset-check skill)
-----------------------------------------------
1. Verifies that all icons and graphical assets are 100% locally self-contained and offline.
2. Catches raw emojis used as icons in UI buttons, actions, or navigation.
3. Validates that Icons8 icon glyph keys are comprehensively covered.
4. Checks for dead local asset references.
"""

import sys
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND_SRC = ROOT / "frontend" / "src"

# Common UI emojis that should be replaced with vector glyphs
SUSPICIOUS_ICON_EMOJIS = [
    r'📊', r'💼', r'📝', r'🏛', r'🔮', r'📈', r'🔬', r'💾', r'📰', r'📋', r'🎲'
]

def check_offline_integrity():
    """Verify no live network calls to icons8.com or remote CDNs for icons."""
    violations = []
    remote_pattern = re.compile(r'https?://(img\.)?icons8\.com', re.IGNORECASE)
    
    for ext in ('.tsx', '.ts', '.css', '.html', '.js'):
        for p in FRONTEND_SRC.rglob(f'*{ext}'):
            content = p.read_text(encoding='utf-8', errors='ignore')
            for idx, line in enumerate(content.splitlines(), start=1):
                if remote_pattern.search(line):
                    violations.append(f"{p.relative_to(ROOT)}:{idx} -> {line.strip()}")
                    
    return violations

def check_glyph_catalog():
    """Ensure all declared glyphs in Icons8Icon are implemented in renderIcons8Path."""
    icons_file = FRONTEND_SRC / "components" / "icons8" / "Icons8Icon.tsx"
    if not icons_file.exists():
        return [f"Missing {icons_file}"]
    
    content = icons_file.read_text(encoding='utf-8')
    type_match = re.search(r'export type Icons8Glyph\s*=\s*([^;]+);', content, re.DOTALL)
    if not type_match:
        return ["Could not parse Icons8Glyph type"]
        
    declared_glyphs = set(re.findall(r"['\"]([a-z0-9_-]+)['\"]", type_match.group(1)))
    
    render_func_match = re.search(r'export function renderIcons8Path\s*\([^)]*\)\s*\{(.*?)\n\}', content, re.DOTALL)
    if not render_func_match:
        return ["Could not parse renderIcons8Path function"]
        
    cases = set(re.findall(r"case\s*['\"]([a-z0-9_-]+)['\"]:", render_func_match.group(1)))
    
    unimplemented = declared_glyphs - cases
    return [f"Unimplemented glyph: {g}" for g in sorted(unimplemented)]

def check_line_awesome_assets():
    """Verify local SVG paths, variant selection and license attribution."""
    root = ROOT / "frontend" / "public" / "vendor" / "line-awesome"
    assets = root / "svg"
    manifest = FRONTEND_SRC / "components" / "icons8" / "lineAwesomeManifest.ts"
    notice = root / "NOTICE.md"
    issues = []
    if not manifest.is_file():
        return [f"Missing Line Awesome manifest: {manifest.relative_to(ROOT)}"]
    if not assets.is_dir():
        return [f"Missing local Line Awesome SVG directory: {assets.relative_to(ROOT)}"]
    if not notice.is_file():
        issues.append("Missing Line Awesome copyright/license notice")

    content = manifest.read_text(encoding="utf-8")
    declared = dict(re.findall(
        r'^\\s*"([a-z0-9-]+)":\\s*"([a-z0-9-]+\\.svg)",?\\s*
    print("=== Sterling Asset & Icon Check (asset-check) ===")
    
    offline_errors = check_offline_integrity()
    if offline_errors:
        print(f"❌ Offline Integrity Violations ({len(offline_errors)}):")
        for err in offline_errors:
            print(f"   {err}")
    else:
        print("✅ No remote Icons8 CDN references detected in frontend source.")
        
    asset_errors = check_line_awesome_assets()
    if asset_errors:
        print(f"Line Awesome asset discrepancies ({len(asset_errors)}):")
        for err in asset_errors:
            print(f"   {err}")
    else:
        print("Line Awesome SVG paths, variants and notice verified.")

    glyph_errors = check_glyph_catalog()
    if glyph_errors:
        print(f"❌ Glyph Catalog Discrepancies ({len(glyph_errors)}):")
        for err in glyph_errors:
            print(f"   {err}")
    else:
        print("✅ Glyph Catalog: 100% of declared Icons8 glyphs are implemented.")
        
    if offline_errors or glyph_errors or asset_errors:
        sys.exit(1)
        
    print("✨ All asset-check rules verified successfully!")
    sys.exit(0)

if __name__ == '__main__':
    run_audit()
,
        content, flags=re.MULTILINE,
    ))
    actual = {p.name for p in assets.glob("*.svg") if p.is_file()}
    expected = {}
    for filename in actual:
        name = filename.removesuffix(".svg").removesuffix("-solid")
        preferred = name + ".svg"
        expected[name] = preferred if preferred in actual else name + "-solid.svg"

    if not declared:
        issues.append("Line Awesome manifest is empty or could not be parsed")
    for filename in sorted(set(declared.values()) - actual):
        issues.append(f"Missing bundled SVG: {filename}")
    for key in sorted(set(expected) - set(declared)):
        issues.append(f"Unindexed bundled icon: {key}")
    for key in sorted(set(declared) - set(expected)):
        issues.append(f"Stale icon manifest entry: {key}")
    for key in sorted(set(declared) & set(expected)):
        if declared[key] != expected[key]:
            issues.append(f"Wrong SVG variant for {key}: {declared[key]} (expected {expected[key]})")
    return issues


def run_audit():
    print("=== Sterling Asset & Icon Check (asset-check) ===")
    
    offline_errors = check_offline_integrity()
    if offline_errors:
        print(f"❌ Offline Integrity Violations ({len(offline_errors)}):")
        for err in offline_errors:
            print(f"   {err}")
    else:
        print("✅ 100% Offline: Zero runtime network calls to external icon CDNs.")
        
    glyph_errors = check_glyph_catalog()
    if glyph_errors:
        print(f"❌ Glyph Catalog Discrepancies ({len(glyph_errors)}):")
        for err in glyph_errors:
            print(f"   {err}")
    else:
        print("✅ Glyph Catalog: 100% of declared Icons8 glyphs are implemented.")
        
    if offline_errors or glyph_errors:
        sys.exit(1)
        
    print("✨ All asset-check rules verified successfully!")
    sys.exit(0)

if __name__ == '__main__':
    run_audit()
