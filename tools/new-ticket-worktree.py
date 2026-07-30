#!/usr/bin/env python3
import argparse,re,subprocess,sys
from pathlib import Path
def cmd(*args,cwd): return subprocess.check_output(args,cwd=cwd,text=True,stderr=subprocess.STDOUT).strip()
def slug(s): return (re.sub(r'[^a-z0-9]+','-',s.lower()).strip('-') or 'task')[:64]
p=argparse.ArgumentParser(description='Create one safe ticket-specific Git worktree.')
p.add_argument('--repo',required=True); p.add_argument('--ticket',required=True); p.add_argument('--title',required=True); p.add_argument('--base'); p.add_argument('--root',default=r'E:\worktrees'); p.add_argument('--allow-dirty',action='store_true'); p.add_argument('--dry-run',action='store_true')
a=p.parse_args(); repo=Path(a.repo).resolve()
if not (repo/'.git').exists(): p.error(f'not git repo: {repo}')
if not re.fullmatch(r'[A-Za-z][A-Za-z0-9]*-\d+',a.ticket): p.error('ticket must look like APP-123')
if cmd('git','status','--porcelain',cwd=repo) and not a.allow_dirty: p.error('base checkout dirty; commit/stash or use --allow-dirty')
if a.base: base=a.base
else:
    try: base=cmd('git','symbolic-ref','--short','refs/remotes/origin/HEAD',cwd=repo)
    except subprocess.CalledProcessError:
        base=next((x for x in ('main','master') if subprocess.run(['git','rev-parse','--verify',x],cwd=repo,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0),None)
        if not base: p.error('cannot infer base; pass --base')
branch=f'ticket/{a.ticket.lower()}-{slug(a.title)}'; dest=Path(a.root)/repo.name/f'{a.ticket}-{slug(a.title)}'
existing=cmd('git','worktree','list','--porcelain',cwd=repo)
if dest.exists() or f'branch refs/heads/{branch}' in existing: p.error(f'branch/worktree exists: {branch} / {dest}')
print(f'REPOSITORY={repo}\nBASE={base}\nBRANCH={branch}\nWORKTREE={dest}')
if a.dry_run: sys.exit(0)
dest.parent.mkdir(parents=True,exist_ok=True); cmd('git','worktree','add','-b',branch,str(dest),base,cwd=repo)
(dest/'.forge').mkdir(exist_ok=True); (dest/'.forge'/'task.md').write_text(f'# {a.ticket} — {a.title}\n\n- Branch: `{branch}`\n- Base: `{base}`\n- Ticket URL: <add URL>\n',encoding='utf-8')
print('CREATED=yes')
