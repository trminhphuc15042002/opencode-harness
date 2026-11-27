#!/usr/bin/env python3
from pathlib import Path
import re, sys
ROOT=Path(__file__).resolve().parents[1]
required=['README.md','.gitignore','rules/core.md','rules/security.md','agents/forge.md','agents/agentgit.md','agents/sentinel.md','agents/arbiter.md','workflows/ticket-to-worktree.md','workflows/routing.md','workflows/context-continuity.md','templates/task-brief.md','templates/session-handoff.md']
errors=[f'missing: {p}' for p in required if not (ROOT/p).is_file()]
vendored = {'impeccable', 'apple-design', 'emil-design-eng', 'humanizer', 'pick-ui-library', 'ponytail', 'ponytail-review', 'ponytail-debt', 'diagram-design', 'ui-ux-pro-max', 'insecure-defaults', 'differential-review', 'semgrep', 'volt', 'humanizer-vi', 'grammar-checker-vi'}
for p in (ROOT/'skills').rglob('SKILL.md'):
    text=p.read_text(encoding='utf-8')
    if not text.startswith('---\n') or '\n---\n' not in text: errors.append(f'bad frontmatter: {p.relative_to(ROOT)}')
    is_vendored = any(part in vendored for part in p.parts)
    if not re.search(r'^description: ',text,re.M): errors.append(f'missing description: {p.relative_to(ROOT)}')
    elif not is_vendored and not re.search(r'^description: Use when ',text,re.M): errors.append(f'bad description prefix: {p.relative_to(ROOT)}')
for p in ROOT.rglob('*'):
    if p.is_file() and '.git' not in p.parts and 'node_modules' not in p.parts and 'backups' not in p.parts and '.runtime' not in p.parts and not any(v in p.parts for v in vendored):
        try: text=p.read_text(encoding='utf-8')
        except UnicodeDecodeError: continue
        if re.search(r'\b(hpat_[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{30,}|glpat-[A-Za-z0-9_-]{15,}|sk-[A-Za-z0-9_-]{20,})\b',text,re.I): errors.append(f'possible secret: {p.relative_to(ROOT)}')
if errors: print('HARNESS_INVALID\n'+'\n'.join('- '+e for e in errors)); sys.exit(1)
print('HARNESS_VALID'); print('skills='+str(len(list((ROOT/'skills').rglob('SKILL.md')))))
