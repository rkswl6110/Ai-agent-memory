#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""나만의 공문 에이전트 v3.2 — 폼 모드 + 웹 조종반용 함수형 API.
CLI 사용법:
  python3 agent.py form "공문 요청"                 # ① 질문 폼 생성 → forms/D-...-질문.md
  python3 agent.py draft forms/D-...-질문.md       # ② 채워진 폼으로 초안 → output/D-....md
  python3 agent.py score D-20261212-2115 4 "교정"  # ③ 평가 기록 + 자동 커밋
  python3 agent.py new                             # (기존) 터미널 질문·답변 방식
웹 조종반:  python3 agent/app.py  →  브라우저 조종반 (app.py가 아래 make_* / record_score 사용)
"""
import csv, datetime, glob, json, os, subprocess, sys, urllib.request

BASE    = os.path.expanduser('~/Ai-agent-memory')
KNOW    = os.path.join(BASE, 'knowledge', '공문')
OUT     = os.path.join(BASE, 'output')
FINAL   = os.path.join(OUT, '확정')
FORMS   = os.path.join(BASE, 'forms')
LEDGER  = os.path.join(BASE, 'agent', '평가부.csv')
LAW     = os.path.join(BASE, 'agent', '헌법.md')
PERSONA = os.path.join(BASE, 'agent', '페르소나.md')
KEYF    = os.path.expanduser('~/.gemini_api_key')

# [모델 혼합] 단계마다 두뇌를 갈아 끼운다 — 오케스트레이션의 축소판.
# ('gemini', 모델명) = 클라우드 API / ('local', 모델명) = 내 맥북 Ollama
ROUTES = {
    '질문': ('gemini', 'gemini-2.5-flash'),  # 빠르고 저렴 — 빠진 정보 묻기
    '초안': ('gemini', 'gemini-2.5-flash'),  # 주력 두뇌 (품질 올릴 땐 gemini-2.5-pro)
    '검증': ('local',  'gemma4:e2b'),        # 예비 두뇌 — Ollama 없으면 자동 대체
}
K_FIX, K_SCORE = '교정내용(뭐가 틀렸고 어떻게 고쳤나)', '점수(1-5)'

def load(p):
    try: return open(p, encoding='utf-8').read()
    except OSError: return ''

def law_block():
    return ('[행동 헌법 — 절대 우선순위, 충돌 시 이것을 따른다]\n' + load(LAW) +
            '\n\n[페르소나 — 나의 말투와 판단 기준]\n' + load(PERSONA))

def gemini(prompt, model):
    key = os.environ.get('GEMINI_API_KEY') or load(KEYF).strip()
    if not key:
        sys.exit("[키 없음] aistudio.google.com/apikey 에서 키 발급 후:\n  echo \"키\" > ~/.gemini_api_key")
    req = urllib.request.Request(
        'https://generativelanguage.googleapis.com/v1beta/models/' + model +
        ':generateContent?key=' + key,
        data=json.dumps({'contents': [{'parts': [{'text': prompt}]}]}).encode(),
        headers={'Content-Type': 'application/json'})
    d = json.load(urllib.request.urlopen(req, timeout=300))
    parts = d.get('candidates', [{}])[0].get('content', {}).get('parts', [])
    text = ''.join(p.get('text', '') for p in parts if not p.get('thought'))
    if not text: raise RuntimeError('Gemini 응답이 비었습니다 — 다시 시도하세요')
    return text

def local(prompt, model):
    req = urllib.request.Request('http://localhost:11434/api/generate',
        data=json.dumps({'model': model, 'prompt': prompt, 'stream': False}).encode(),
        headers={'Content-Type': 'application/json'})
    return json.load(urllib.request.urlopen(req, timeout=600))['response']

def api(prompt, step='초안'):
    """라우팅 호출 — 헌법·페르소나를 머리말에 주입하고, 로컬 두뇌 실패 시 클라우드로 대체."""
    full = law_block() + '\n\n' + prompt
    kind, model = ROUTES[step]
    if kind == 'local':
        try:
            return local(full, model)
        except Exception:
            kind, model = ROUTES['초안']  # fallback: 로컬 꺼져 있으면 클라우드
    return gemini(full, model)

def ledger_rows():
    if not os.path.exists(LEDGER): return []
    with open(LEDGER, encoding='utf-8') as f:
        return list(csv.DictReader(f))

def feedback_block():
    rows = ledger_rows()
    if not rows: return '(아직 평가 기록 없음)'
    txt = ['[누적 피드백 — 아래 교정 규칙을 반드시 반영해라]']
    for r in rows[-12:]:
        txt.append('- ' + str(r.get(K_FIX, '')) + ' (점수 ' + str(r.get(K_SCORE, '')) + ')')
    good = [r for r in rows if r.get(K_SCORE) == '5' and r.get('확정본경로')]
    if good:
        ex = load(os.path.join(BASE, good[-1]['확정본경로']))
        if ex: txt.append('\n[최고평점(5점) 모범 초안 예시]\n' + ex[:3000])
    return '\n'.join(txt)

def context(ask):
    """요청 문장에서 지식팩 6종 + 이름이 맞는 거래처 이력을 끌어온다."""
    spec = ''.join(load(os.path.join(KNOW, '공문_' + n + '.md')) for n in
        ['형식_스펙','문안_관용구','유형별_템플릿','스타일_금기','작성_워크플로','본문전개_기승전'])
    hist = ''.join('\n--- ' + os.path.basename(f) + ' ---\n' + load(f)
                   for f in glob.glob(os.path.join(KNOW, '거래처', '*.md'))
                   if os.path.basename(f)[:-3] in ask)
    return spec, hist

# ─────────────── 함수형 API (웹 조종반 app.py가 사용) ───────────────

def make_form(ask):
    """요청 문장 → 질문 폼 파일 생성. 반환: 폼 파일 경로."""
    if not ask.strip(): raise ValueError('요청이 비었습니다.')
    spec, hist = context(ask)
    q = api('공문 작성 보조 에이전트로서, 요청 "' + ask + '"의 초안 전에 확인할 빠진 정보를 질문하라. '
            '반드시 포함할 것: ① 유형 판별(요청/회신/알림/촉구/확인 중 하나), '
            '② 수신처, ③ 문서번호 연번(모르면 마지막 번호를 묻는다 — 임의로 만들지 않는다). '
            '나머지는 초안에 꼭 필요한 빠진 정보만. 각 질문에는 기본값 후보를 괄호로 달라. '
            '질문은 3~6개.\n'
            '출력 형식(도입 설명 없이 이 모양 그대로):\n'
            '[1] 질문 (기본값: …)\n답변: \n\n[2] 질문 (기본값: …)\n답변: \n\n'
            '[지식 요약]\n' + spec[:5000] + '\n\n[거래처 이력]\n' + hist[:3000], step='질문')
    did = 'D-' + datetime.datetime.now().strftime('%Y%m%d-%H%M')
    os.makedirs(FORMS, exist_ok=True)
    path = os.path.join(FORMS, did + '-질문.md')
    open(path, 'w', encoding='utf-8').write(
        '# id: ' + did + '\n# 요청: ' + ask + '\n'
        '# 작성법: 각 [답변] 뒤에 적고 저장. 비우면 기본값, 모르면 "미정" — 초안에 [미정]으로 남습니다.\n\n'
        + q.strip() + '\n')
    return path

def make_draft_from_text(ask, form_text):
    """폼 텍스트 전체를 그대로 주입해 초안 문자열 생성 (파싱 실패로 답변이 빠지는 일이 없게)."""
    spec, hist = context(ask)
    return api('너는 대외 공문 작성 에이전트다. [지식]의 형식·관용구·유형 템플릿을 따르고, '
               '[거래처 이력]이 있으면 과거 건과의 연속성을 본문에 반영하고, '
               '[누적 피드백]의 교정 규칙을 반드시 적용하라. '
               '[확인 폼]에서 답변이 비었거나 괄호 기본값이면 그 기본값을 쓰고, '
               '"미정"이면 확정하지 말고 [미정]으로 남겨라.\n\n'
               '[요청] ' + ask + '\n\n[확인 폼 — 사용자가 채움]\n' + form_text +
               '\n\n[지식]\n' + spec[:7000] + '\n\n[거래처 이력]\n' + hist[:4000] +
               '\n\n' + feedback_block(), step='초안')

def save_draft(did, ask, form_name, draft):
    """초안을 output/D-....md 로 저장. 반환: 경로."""
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, did + '.md')
    open(path, 'w', encoding='utf-8').write('# id: ' + did + '\n# 요청: ' + ask +
                                            '\n# 폼: ' + form_name + '\n\n' + draft + '\n')
    return path

HIST = os.path.join(OUT, '이력')

def save_version(did, old, new, changes):
    """변경추적: 수정 회차마다 시각·차이·전문을 이력 파일에 누적 기록. 반환: 이력 경로."""
    os.makedirs(HIST, exist_ok=True)
    path = os.path.join(HIST, did + '-변경추적.md')
    if not os.path.exists(path):
        open(path, 'w', encoding='utf-8').write('# 변경추적 — ' + did + '\n\n## v1 (에이전트 초안)\n' + old.strip() + '\n')
    n = open(path, encoding='utf-8').read().count('\n## v')
    stamp = datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    body = ('\n\n## v' + str(n + 1) + ' — ' + stamp + ' (사용자 수정)\n'
            + '\n'.join('- ' + c for c in changes)
            + '\n\n### v' + str(n + 1) + ' 전문\n' + new.strip() + '\n')
    open(path, 'a', encoding='utf-8').write(body)
    return path

def strip_header(text):
    """초안 파일 머리(# id: 등 메타 줄) 제거 — 피드백 비교 노이즈 방지."""
    return '\n'.join(l for l in text.splitlines() if not l.startswith('# '))

def diff_feedback(old, new):
    """초안 vs 확정본 줄 비교 — 사용자가 수정한 부분을 피드백 문장으로 변환 (학습 없는 배움의 흐름 방지)."""
    import difflib
    old_l, new_l = old.splitlines(), new.splitlines()
    sm = difflib.SequenceMatcher(None, old_l, new_l)
    changes = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'replace':
            for k in range(max(i2 - i1, j2 - j1)):
                o = old_l[i1 + k] if i1 + k < i2 else ''
                n = new_l[j1 + k] if j1 + k < j2 else ''
                if o or n: changes.append((o or '(추가)') + ' → ' + (n or '(삭제)'))
        elif tag == 'insert':
            changes.append('(추가) ' + ' / '.join(new_l[j1:j2]))
        elif tag == 'delete':
            changes.append('(삭제) ' + ' / '.join(old_l[i1:i2]))
    return changes

def record_score(did, score, note):
    """평가 한 줄을 평가부에 추가 + git 커밋(푸시는 실패해도 기록은 저장). 반환: 안내 문자열."""
    os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
    used = ROUTES['초안'][1]
    row = [did, str(datetime.date.today()), did, used, str(score), note, 'output/확정/' + did + '.md']
    with open(LEDGER, 'a', encoding='utf-8') as f:
        f.write(','.join(row) + '\n')
    subprocess.run(['git', 'add', '-A'], cwd=BASE)
    subprocess.run(['git', 'commit', '-m', '평가기록 ' + did + ': ' + str(score) + '점 — ' + note[:40]], cwd=BASE)
    push = subprocess.run(['git', 'push'], cwd=BASE, capture_output=True)
    msg = ('평가 기록 완료 (' + str(score) + '점) — 누적 ' + str(len(ledger_rows())) +
           '건 | 이 피드백은 다음 공문부터 자동 반영됩니다.')
    if push.returncode != 0:
        msg += '\n(참고: git push는 아직 인증이 없어 미전송 — gh auth login 후 업로드 예정)'
    return msg

# ─────────────── CLI 명령 (기존 방식 그대로) ───────────────

def cmd_form(ask):
    try: path = make_form(ask)
    except ValueError as e: sys.exit(str(e))
    did = os.path.basename(path).split('-질문')[0]
    print('[1단계] 질문 폼 생성 완료 → forms/' + did + '-질문.md')
    print('\n다음 절차:\n'
          '  1) 폼 파일을 에디터로 열어 [답변] 뒤를 채우고 저장 (메모장·Typora 아무거나)\n'
          '  2) python3 agent.py draft forms/' + did + '-질문.md\n'
          '  (웹 조종반: python3 agent/app.py — 브라우저에서 전부 가능)')

def cmd_draft(formpath):
    body = load(formpath if os.path.isabs(formpath) else os.path.join(BASE, formpath))
    if not body.strip(): sys.exit('[폼 비음] ' + formpath + ' 을(를) 에디터로 채운 뒤 다시 실행하세요.')
    did, ask = '', ''
    for ln in body.splitlines():
        if ln.startswith('# id:') and not did:  did = ln.split(':', 1)[1].strip()
        if ln.startswith('# 요청:') and not ask: ask = ln.split(':', 1)[1].strip()
    if not did: did = 'D-' + datetime.datetime.now().strftime('%Y%m%d-%H%M')
    if not ask: sys.exit('[요청 없음] 폼 파일 첫 줄의 "# 요청:" 이 지워진 것 같습니다.')
    draft = make_draft_from_text(ask, body)
    save_draft(did, ask, os.path.basename(formpath), draft)
    print('\n[2단계] 초안 저장 완료 → output/' + did + '.md')
    print('-' * 50)
    print(draft[:1200])
    print('-' * 50)
    print('\n[3단계] 다음 절차:\n'
          '  1) 초안 검토·수정 후 output/확정/' + did + '.md 로 저장\n'
          '  2) python3 agent.py score ' + did + ' <1-5> "무엇을 어떻게 고쳤나"\n'
          '     → 평가부에 축적되고 다음 공문부터 자동 반영됩니다.')

def cmd_new():
    ask = input('① 무슨 공문을 쓸까요? > ').strip()
    if not ask: sys.exit('요청이 비었습니다.')
    spec, hist = context(ask)
    print('\n[1단계] 이력 검색:', '거래처 이력 발견 OK' if hist else '이력 없음 → 새 거래처')
    q = api('공문 작성 보조 에이전트로서, 요청 "' + ask + '"의 초안 전에 확인할 빠진 정보만 '
            '기본값 후보를 달아 3~5개 질문으로 만들어라.\n\n[지식 요약]\n' + spec[:5000] +
            '\n\n[거래처 이력]\n' + hist[:3000], step='질문')
    print('\n[2단계] 확인 질문:\n' + q + '\n')
    ans = input('③ 답변 (엔터=기본값) > ').strip()
    draft = api('너는 대외 공문 작성 에이전트다. [지식]의 형식·관용구·유형 템플릿을 따르고, '
                '[거래처 이력]이 있으면 과거 건과의 연속성을 본문에 반영하고, '
                '[누적 피드백]의 교정 규칙을 반드시 적용하라. 확정 안 된 값은 [미정]으로 남겨라.\n\n'
                '[요청] ' + ask + '\n[사용자 답변] ' + (ans or '(기본값)') +
                '\n\n[지식]\n' + spec[:7000] + '\n\n[거래처 이력]\n' + hist[:4000] +
                '\n\n' + feedback_block(), step='초안')
    did = 'D-' + datetime.datetime.now().strftime('%Y%m%d-%H%M')
    save_draft(did, ask, '(터미널 new)', draft)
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
    print(record_score(did, score, note))

if __name__ == '__main__':
    a = sys.argv[1:]
    if a and a[0] == 'score' and len(a) >= 3:  cmd_score(a[1], a[2], ' '.join(a[3:]))
    elif a and a[0] == 'form' and len(a) >= 2: cmd_form(' '.join(a[1:]))
    elif a and a[0] == 'draft' and len(a) >= 2: cmd_draft(a[1])
    else: cmd_new()
