#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""지식 자동 저장사 — knowledge/, output/ 파일이 저장(수정)되면 자동 커밋·푸시.
끄려면: pkill -f autocommit.py
"""
import datetime, os, subprocess, time

BASE = os.path.expanduser('~/Ai-agent-memory')
WATCH = ['knowledge', 'output', 'agent']
SNAP  = os.path.expanduser('~/.autocommit_snapshot')

def git(*a):
    return subprocess.run(['git'] + list(a), cwd=BASE, capture_output=True, text=True,
                          env={**os.environ, 'GIT_TERMINAL_PROMPT': '0'})

def scan():
    files = {}
    for w in WATCH:
        d = os.path.join(BASE, w)
        for root, _, names in os.walk(d):
            if '.git' in root: continue
            for n in names:
                p = os.path.join(root, n)
                try: files[p] = os.path.getmtime(p)
                except OSError: pass
    return files

def msg(files, snap):
    changed = [p for p, t in files.items() if snap.get(p) != t]
    if not changed: return None
    parts = []
    for p in changed:
        r = os.path.relpath(p, BASE).split(os.sep)
        parts.append('/'.join(r[:2]) if len(r) > 1 else r[0])
    return '자동저장: ' + ', '.join(sorted(parts))

def main():
    snap = eval(open(SNAP).read()) if os.path.exists(SNAP) else {}
    print('자동저장 감시 시작 — knowledge/, output/, agent/ 의 변경을 저장 즉시 커밋·푸시합니다.')
    while True:
        files = scan()
        m = msg(files, snap)
        if m:
            git('add', '-A')
            c = git('commit', '-m', m)
            if c.returncode == 0:
                p = git('push')
                stamp = datetime.datetime.now().strftime('%H:%M:%S')
                print(f'[{stamp}] {m}' + ('' if 'Everything' in p.stdout + p.stderr or p.returncode == 0 else ' / push: ' + (p.stderr or p.stdout).strip()[:80]))
        snap = files
        with open(SNAP, 'w') as f: f.write(repr(snap))
        time.sleep(6)

if __name__ == '__main__':
    main()
