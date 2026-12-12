#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""나만의 공문 에이전트 — 두뇌는 API LLM, 절차와 지식은 이 코드와 knowledge/ 저장소."""
import json, os, re, sys, glob, datetime, urllib.request

BASE  = os.path.expanduser('~/Ai-agent-memory')
KNOW  = os.path.join(BASE, 'knowledge', '공문')
OUT   = os.path.join(BASE, 'output')
KEYF  = os.path.expanduser('~/.gemini_api_key')
MODEL = 'gemini-2.5-flash'

def load(p):
    try: return open(p, encoding='utf-8').read()
    except OSError: return ''

def api(prompt):
    key = os.environ.get('GEMINI_API_KEY') or load(KEYF).strip()
    if not key:
        sys.exit("[키 없음] aistudio.google.com/apikey 에서 무료 키를 발급한 뒤:\n"
                 "  echo \"여기에_키_붙여넣기\" > ~/.gemini_api_key")
    url = f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={key}'
    body = json.dumps({'contents': [{'parts': [{'text': prompt}]}]}).encode()
    req = urllib.request.Request(url, data=body, headers={'Content-Type': 'application/json'})
    d = json.load(urllib.request.urlopen(req, timeout=180))
    return d['candidates'][0]['content']['parts'][0]['text']

def find_dealer_files(text):
    d = os.path.join(KNOW, '거래처')
    return [f for f in glob.glob(os.path.join(d, '*.md')) if os.path.basename(f)[:-3] in text]

def main():
    ask = input('① 무슨 공문을 쓸까요? (예: 모두투어에 렌트프리 요청) > ').strip()
    if not ask: sys.exit('요청이 비었습니다.')

    # [1단계] 이력 검색 — 코드가 강제로 먼저 읽는다
    spec = ''.join(load(f) for f in ['형식_스펙','문안_관용구','유형별_템플릿','스타일_금기','작성_워크플로']
                   for f in [os.path.join(KNOW, f'공문_{f}.md')] if os.path.exists(f))
    history = ''.join(f'\n--- {os.path.basename(f)} ---\n{load(f)}' for f in find_dealer_files(ask))
    print('\n[1단계] 이력 검색:', '거래처 이력 발견' if history else '이력 없음 → 새 거래처')

    # [2단계] 질문 생성
    q = api(f'너는 공문 작성 보조 에이전트다. 아래 지식과 거래처 이력을 참고해, '
            f'공문 요청 "{ask}"의 초안을 쓰기 전에 반드시 확인해야 할 빠진 정보만 '
            f'기본값 후보를 달아 3~5개 질문으로 만들어라.\n\n[지식 요약]\n{spec[:6000]}\n\n[거래처 이력]\n{history[:4000]}')
    print(f'\n[2단계] 확인 질문:\n{q}\n')
    ans = input('③ 위 질문에 답해주세요 (엔터만 치면 기본값 사용) > ').strip()

    # [3단계] 초안 생성
    draft = api(f'너는 대외 공문 작성 에이전트다. 아래 [지식]의 형식·관용구·유형 템플릿을 반드시 따르고, '
                f'[거래처 이력]이 있으면 과거 건과의 연속성을 본문에 반영하라. '
                f'확정 안 된 값은 [미정]으로 남겨라.\n\n[요청] {ask}\n[사용자 답변] {ans or "(기본값)"}\n\n[지식]\n{spec[:8000]}\n\n[거래처 이력]\n{history[:5000]}')
    print(f'\n[3단계] 초안:\n{"="*50}\n{draft}\n{"="*50}')

    # [4단계] 코드 검증 — 모델이 아니라 프로그램이 체크
    checks = {'문서번호 패턴': bool(re.search(r'SSD&I-\d{4}-\d{2,3}호|\[미정\]', draft)),
              '표준 인사말': ('번창하심' in draft) or ('무궁한 발전' in draft) or ('[미정]' in draft),
              '요청 마무리': ('바랍니다' in draft) or ('드립니다' in draft) or ('드리겠습니다' in draft)}
    print('[4단계] 자동 검증:', ' / '.join(f"{k}:{'✓' if v else '✗'}" for k, v in checks.values().__iter__().__class__ and checks.items()))

    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"{datetime.date.today()}_{ask.split()[0]}.md")
    with open(path, 'w', encoding='utf-8') as f:
        f.write(f'# 요청: {ask}\n# 답변: {ans}\n\n{draft}\n')
    print(f'\n저장 완료 → {path}\n(수정 확정 후 git add/commit/push 하면 지식이 축적됩니다)')

if __name__ == '__main__':
    main()
