#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""나만의 공문 에이전트 v2 — 도화지(초안)→평가(점수)→성장 루프.
사용법:
  python3 agent.py new                                  # 공문 작성 시작
  python3 agent.py score D-20261212-1600 5 "교정 요약"  # 평가 기록 + 자동 커밋
"""
import csv, datetime, glob, json, os, subprocess, sys, urllib.request

BASE   = os.path.expanduser('~/Ai-agent-memory')
KNOW   = os.path.join(BASE, 'knowledge', '공문')
OUT    = os.path.join(BASE, 'output')
FINAL  = os.path.join(OUT, '확정')
LEDGER = os.path.join(BASE, 'agent', '평가부.csv')
KEYF   = os.path.expanduser('~/.gemini_api_key')
MODEL  = 'gemini-2.5-flash'
K_FIX, K_SCORE = '교정내용(뭐가 틀렸고 어떻게 고쳤나)', '점수(1-5)'

def load(p):
    try: return open(p, encoding='utf-8').read()
    except OSError: return ''

def api(prompt):
    key = os.environ.get('GEMINI_API_KEY') or load(KEYF).strip()
    if not key:
        sys.exit("[키 없음] aistudio.google.com/apikey 에서 키 발급 후:\n  echo \"키\" > ~/.gemini_api_key")
    req = urllib.request.Request(
        f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={key}',
        data=json.dumps({'contents': [{'parts': [{'text': prompt}]}]}).encode(),
        headers={'Content-Type': 'application/json'})
    d = json.load(urllib.request.urlopen(req, timeout=300))
    return d['candidates'][0]['content']['parts'][0]['text']

def ledger_rows():
    if not os.path.exists(LEDGER): return []
    with open(LEDGER, encoding='utf-8') as f:
        return list(csv.DictReader(f))

def feedback_block():
    rows = ledger_rows()
    if not rows: return '(아직 평가 기록 없음)'
    txt = ['[누적 피드백 — 아래 교정 규칙을 반드시 반영해라]']
    for r in rows[-12:]:
        line = '- ' + str(r.get(K_FIX, '')) + ' (점수 ' + str(r.get(K_SCORE, '')) + ')'
        txt.append(line)
    good = [r for r in rows if r.get(K_SCORE) == '5' and r.get('확정본경로')]
    if good:
        ex = load(os.path.join(BASE, good[-1]['확정본경로']))
        if ex: txt.append('\n[최고평점(5점) 모범 초안 예시]\n' + ex[:3000])
    return '\n'.join(txt)

def cmd_new():
    ask = input('① 무슨 공문을 쓸까요? > ').strip()
    if not ask: sys.exit('요청이 비었습니다.')
    spec = ''.join(load(os.path.join(KNOW, '공문_' + n + '.md')) for n in
        ['형식_스펙','문안_관용구','유형별_템플릿','스타일_금기','작성_워크플로','본문전개_기승전'])
    hist = ''.join('\n--- ' + os.path.basename(f) + ' ---\n' + load(f)
                   for f in glob.glob(os.path.join(KNOW, '거래처', '*.md'))
                   if os.path.basename(f)[:-3] in ask)
    print('\n[1단계] 이력 검색:', '거래처 이력 발견 OK' if hist else '이력 없음 → 새 거래처')

    q = api('공문 작성 보조 에이전트로서, 요청 "' + ask + '"의 초안 전에 확인할 빠진 정보만 '
            '기본값 후보를 달아 3~5개 질문으로 만들어라.\n\n[지식 요약]\n' + spec[:5000] + '\n\n[거래처 이력]\n' + hist[:3000])
    print('\n[2단계] 확인 질문:\n' + q + '\n')
    ans = input('③ 답변 (엔터=기본값) > ').strip()

    draft = api('너는 대외 공문 작성 에이전트다. [지식]의 형식·관용구·유형 템플릿을 따르고, '
                '[거래처 이력]이 있으면 과거 건과의 연속성을 본문에 반영하고, '
                '[누적 피드백]의 교정 규칙을 반드시 적용하라. 확정 안 된 값은 [미정]으로 남겨라.\n\n'
                '[요청] ' + ask + '\n[사용자 답변] ' + (ans or '(기본값)') +
                '\n\n[지식]\n' + spec[:7000] + '\n\n[거래처 이력]\n' + hist[:4000] + '\n\n' + feedback_block())
    did = 'D-' + datetime.datetime.now().strftime('%Y%m%d-%H%M')
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, did + '.md')
    open(path, 'w', encoding='utf-8').write('# id: ' + did + '\n# 요청: ' + ask + '\n# 답변: ' + ans + '\n\n' + draft + '\n')
    print('\n[3단계] 초안 저장 완료 → output/' + did + '.md')
    print('-' * 50)
    print(draft[:1200])
    print('-' * 50)
    print('\n[4단계] 다음 절차:\n'
          '  1) 초안 검토·수정 후 output/확정/' + did + '.md 로 저장\n'
          '  2) python3 agent.py score ' + did + ' <1-5> "무엇을 어떻게 고쳤나"\n'
          '     → 평가부에 축적되고 다음 공문부터 자동 반영됩니다.')

def cmd_score(did, score, note):
    path = os.path.join(FINAL, did + '.md')
    if not os.path.exists(path):
        sys.exit('[확정본 없음] output/확정/' + did + '.md 를 만든 뒤 다시 실행하세요.')
    row = [did, str(datetime.date.today()), did, MODEL, score, note, 'output/확정/' + did + '.md']
    with open(LEDGER, 'a', encoding='utf-8') as f:
        f.write(','.join(row) + '\n')
    subprocess.run(['git', 'add', '-A'], cwd=BASE)
    subprocess.run(['git', 'commit', '-m', '평가기록 ' + did + ': ' + score + '점 — ' + note[:40]], cwd=BASE)
    subprocess.run(['git', 'push'], cwd=BASE)
    print('평가 기록 완료 (' + score + '점) — 누적 ' + str(len(ledger_rows())) + '건 | 이 피드백은 다음 공문부터 자동 반영됩니다.')

if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == 'score' and len(a) >= 3: cmd_score(a[1], a[2], ' '.join(a[3:]))
    else: cmd_new()
