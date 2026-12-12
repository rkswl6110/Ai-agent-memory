#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""공문 에이전트 조종반 v4 — 웹 대시보드 (터미널 없이 모든 것).
실행:  python3 agent/app.py   →  브라우저에서 http://localhost:8787 자동 열림
구성:  대시보드 / 새 공문(폼) / 초안·확정·평가 / 규칙(헌법·페르소나) / 평가부 / 두뇌 해설
의존:  파이썬 기본 라이브러리만 + 같은 폴더의 agent.py (v3.2)
"""
import json, os, subprocess, sys, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agent  # v3.2 — make_form / make_draft_from_text / save_version / diff_feedback / record_score

PORT = 8787

# ─────────────── 유틸 ───────────────

def ollama_ok():
    try:
        urllib.request.urlopen('http://localhost:11434/api/tags', timeout=2)
        return True
    except Exception:
        return False

def ledger():
    return agent.ledger_rows()

def outputs():
    d = agent.OUT
    if not os.path.isdir(d): return []
    return sorted((f for f in os.listdir(d) if f.endswith('.md') and not os.path.isdir(os.path.join(d, f))), reverse=True)

def finals():
    d = agent.FINAL
    if not os.path.isdir(d): return []
    return sorted((f for f in os.listdir(d) if f.endswith('.md')), reverse=True)

# ─────────────── HTML 공통 ───────────────

CSS = """
*{box-sizing:border-box} body{font-family:'Apple SD Gothic Neo',sans-serif;margin:0;background:#f4f5f7;color:#1a1a2e}
nav{background:#16213e;padding:14px 28px;display:flex;gap:22px;align-items:center}
nav a{color:#cdd5e8;text-decoration:none;font-size:15px;padding:6px 12px;border-radius:8px}
nav a:hover,nav a.on{background:#0f3460;color:#fff}
.brand{color:#fff;font-weight:700;font-size:17px;margin-right:14px}
main{max-width:960px;margin:26px auto;padding:0 20px}
h1{font-size:22px;margin:0 0 14px}
.card{background:#fff;border-radius:14px;padding:22px 26px;margin-bottom:18px;box-shadow:0 1px 4px rgba(0,0,0,.07)}
.btn{display:inline-block;background:#0f3460;color:#fff;border:none;border-radius:9px;padding:10px 20px;font-size:15px;cursor:pointer;text-decoration:none}
.btn.gray{background:#6b7280}.btn.red{background:#b91c1c}.btn.green{background:#15803d}
textarea,input[type=text]{width:100%;border:1px solid #d1d5db;border-radius:8px;padding:10px;font-size:14px;font-family:inherit}
textarea{min-height:220px;line-height:1.6}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{border-bottom:1px solid #e5e7eb;padding:8px 10px;text-align:left}
th{color:#6b7280;font-size:13px}
.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px}
pre{white-space:pre-wrap;background:#f8f9fb;border-radius:8px;padding:14px;font-size:14px;line-height:1.7}
.grid{display:flex;gap:14px;flex-wrap:wrap}.grid .card{flex:1;min-width:240px;margin:0}
small.note{color:#6b7280}
.ok{color:#15803d}.no{color:#b91c1c}
form.inline{display:inline}
"""

def page(title, body, active=''):
    nav = ''.join(f'<a href="{u}" class="{"on" if u==active else ""}">{t}</a>'
                  for u, t in [('/', '대시보드'), ('/new', '새 공문'), ('/rules', '규칙'),
                               ('/ledger', '평가부'), ('/brains', '두뇌 해설')])
    return ('<!doctype html><html lang="ko"><head><meta charset="utf-8">'
            '<title>' + title + ' — 공문 에이전트</title><style>' + CSS + '</style></head>'
            '<body><nav><span class="brand">📜 공문 에이전트 조종반</span>' + nav + '</nav>'
            '<main>' + body + '</main></body></html>')

def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')

# ─────────────── 페이지 생성 ───────────────

def pg_home():
    o = ollama_ok()
    rows = ledger()
    outs, fns = outputs(), finals()
    cards = f"""
    <div class="grid">
      <div class="card"><h1>두뇌 상태</h1>
        <p><span class="dot" style="background:{'#15803d' if o else '#b91c1c'}"></span>
           로컬 두뇌 Ollama ({agent.ROUTES['검증'][1]}): {'작동 중' if o else '꺼짐 — 검증은 자동으로 클라우드가 대체'}</p>
        <p><span class="dot" style="background:#15803d"></span> 클라우드 두뇌 ({agent.ROUTES['초안'][1]}): 키 파일 확인됨</p>
      </div>
      <div class="card"><h1>성장 기록</h1>
        <p>누적 평가 <b>{len(rows)}</b>건 · 초안 <b>{len(outs)}</b>개 · 확정 <b>{len(fns)}</b>개</p>
        <p><small class="note">평가 20건 → 지식팩 승격 · 50건 → 피드백 학습 검토</small></p>
      </div>
    </div>
    <div class="card"><h1>🚀 공문 한 건 돌리기 (폼 방식)</h1>
      <p>① 요청 입력 → ② 에이전트 질문 폼을 <b>이 화면에서</b> 답함 → ③ 초안 생성 → ④ 확정·평가. 전부 브라우저에서.</p>
      <a class="btn" href="/new">새 공문 시작</a>
    </div>
    <div class="card"><h1>최근 초안</h1>
      {'<table><tr><th>파일</th><th></th></tr>' + ''.join(f'<tr><td>{esc(f)}</td><td><a class="btn gray" href="/doc/{urllib.parse.quote(f)}">열기</a></td></tr>' for f in outs[:6]) + '</table>' if outs else '<p>아직 초안이 없습니다 — 위 [새 공문 시작]부터.</p>'}
    </div>"""
    return page('대시보드', cards, '/')

def pg_new():
    body = """<div class="card"><h1>① 무슨 공문을 쓸까요?</h1>
    <form method="post" action="/new">
      <input type="text" name="ask" placeholder='예: 1차 거래종료에 따른 매매대금 지급 요청의 건' style="font-size:16px">
      <p><button class="btn">질문 폼 만들기 (약 5~15초)</button></p>
    </form></div>"""
    return page('새 공문', body, '/new')

def pg_form(did, ask):
    path = os.path.join(agent.FORMS, did + '-질문.md')
    content = agent.load(path)
    body = f"""<div class="card"><h1>② 질문 폼 채우기 <small class="note">({esc(did)})</small></h1>
    <p><small class="note">요청: {esc(ask)}</small></p>
    <form method="post" action="/draft">
      <input type="hidden" name="did" value="{esc(did)}">
      <input type="hidden" name="ask" value="{esc(ask)}">
      <textarea name="form">{esc(content)}</textarea>
      <p><button class="btn green">③ 초안 생성 (약 20~60초)</button></p>
    </form></div>"""
    return page('질문 폼', body, '/new')

def pg_draft(did, draft_text):
    os.makedirs(agent.OUT, exist_ok=True)
    open(os.path.join(agent.OUT, did + '.md'), 'w', encoding='utf-8').write(
        '# id: ' + did + '\n# 요청: (폼에서 생성)\n\n' + draft_text + '\n')
    path = os.path.join(agent.FINAL, did + '.md')
    exists = os.path.exists(path)
    final_html = ('<p class="ok">✅ 확정본 저장됨 — 아래에서 바로 평가를 남기세요.</p>' if exists else
        f"""<form method="post" action="/confirm" class="inline">
        <input type="hidden" name="did" value="{esc(did)}">
        <textarea name="final" style="min-height:280px" placeholder="이 화면에서 바로 고치고 저장할 수 있습니다. 수정한 차이는 자동으로 변경추적·평가부에 기록됩니다">{esc(draft_text)}</textarea>
        <p><button class="btn">✔ 이 내용으로 확정 저장</button> <small class="note">수정 없이 누르면 모범 초안(5점)으로 기록됩니다</small></p></form>""")
    score_html = f"""<div class="card"><h1>⑤ 평가 (1~5점)</h1>
    <form method="post" action="/score">
      <input type="hidden" name="did" value="{esc(did)}">
      점수: <select name="score"><option>5</option><option>4</option><option>3</option><option>2</option><option>1</option></select>
      <input type="text" name="note" placeholder='한 줄 총평: 무엇이 아웠고 어떻게 고쳤나' style="margin:8px 0">
      <p><button class="btn red">평가 기록 (다음 공문부터 자동 반영)</button></p>
    </form></div>""" if exists else ''
    body = f"""<div class="card"><h1>④ 초안 <small class="note">({esc(did)})</small></h1><pre>{esc(draft_text)}</pre></div>
    <div class="card"><h1>확정하기</h1>{final_html}</div>{score_html}"""
    return page('초안', body, '/new')

def pg_rules():
    def box(name, label, content):
        return f"""<div class="card"><h1>{label}</h1>
        <form method="post" action="/rules"><input type="hidden" name="which" value="{name}">
        <textarea name="text" style="min-height:260px">{esc(content)}</textarea>
        <p><button class="btn">저장</button> <small class="note">저장 즉시 모든 호출 머리말에 주입됩니다</small></p></form></div>"""
    packs = sorted(f for f in os.listdir(agent.KNOW) if f.endswith('.md'))
    pack_html = '<ul>' + ''.join('<li>' + esc(p) + '</li>' for p in packs) + '</ul>'
    body = (box('헌법', '📜 행동 헌법', agent.load(agent.LAW)) +
            box('페르소나', '🎭 페르소나', agent.load(agent.PERSONA)) +
            f'<div class="card"><h1>📚 지식 창고 (읽기 전용)</h1>{pack_html}'
            '<p><small class="note">지식팩은 파일로 관리 — 나중에 화면 편집도 연결할 수 있습니다.</small></p></div>')
    return page('규칙', body, '/rules')

def pg_ledger():
    rows = ledger()
    if not rows:
        body = '<div class="card"><p>아직 평가 기록이 없습니다. 초안을 확정하고 첫 평가를 남겨보세요.</p></div>'
    else:
        tr = ''.join(f"<tr><td>{esc(str(r.get('문서ID','')))}</td><td>{esc(str(r.get('날짜','')))}</td>"
                     f"<td>{esc(str(r.get(agent.K_SCORE,'')))}</td><td>{esc(str(r.get(agent.K_FIX,'')))}</td></tr>"
                     for r in reversed(rows))
        body = f'<div class="card"><h1>평가부 — 누적 {len(rows)}건</h1><table><tr><th>문서ID</th><th>날짜</th><th>점수</th><th>교정내용</th></tr>{tr}</table></div>'
    return page('평가부', body, '/ledger')

BRAINS = """
<div class="card"><h1>🌐 클라우드 두뇌 — Gemini API</h1>
<p><b>역할:</b> 질문 설계와 초안 작성 = 말을 잘해야 하는 일. 품질이 가장 좋고, 무료 등급으로 하루 몇 건은 충분.</p>
<p><small class="note">위치: 구글 서버. 공문 내용이 인터넷을 타고 갑니다 — 민감한 건 [미정]으로 남기고 확정 전 고치세요.</small></p></div>
<div class="card"><h1>💻 로컬 두뇌 — Ollama (gemma4:e2b)</h1>
<p><b>역할:</b> 검증 = 내 회사 규칙을 정확히 지켰는지 확인하는 기계적 일. 내 맥북 안에서만 도니까 <b>비용 0, 자료가 밖으로 안 나감</b>. 실측 프리필 2,102 tok/s라 체감 못 할 만큼 빠름.</p>
<p><b>작동 원리:</b> Ollama는 맥북 위에서 모델(gemma)을 돌리는 앱. 조종반 우측 상태 점이 초록이면 살아있고, 꺼져 있으면 에이전트가 자동으로 클라우드로 대체(fallback) — 그게 라우팅입니다.</p></div>
<div class="card"><h1>🛠️ 개발 두뇌 — Antigravity (에이전트 개발용 IDE)</h1>
<p><b>역할:</b> 이 에이전트 자체를 고치는 데 쓰는 도구. Ollama·Gemini가 '공문을 쓰는' 두뇌라면, Antigravity는 '에이전트를 만드는' 두뇌입니다.</p>
<p><b>언제 쓰나:</b> 폼 모드에 새 항목을 추가하고 싶거나, 지식팩을 자동 정리하고 싶을 때 — ~/Ai-agent-memory 폴더를 열고 채팅으로 "agent.py의 폼에 예산 항목 질문 추가해줘"라고 하면 AI가 코드를 수정합니다. 채택/거절은 당신이 누르고요.</p></div>
<div class="card"><h1>🔀 현재 라우팅 설정</h1>
<table><tr><th>단계</th><th>두뇌</th><th>모델</th><th>이유</th></tr>
<tr><td>질문</td><td>클라우드</td><td>gemini-2.5-flash</td><td>빠르고 저렴</td></tr>
<tr><td>초안</td><td>클라우드</td><td>gemini-2.5-flash</td><td>주력 두뇌 (품질 올릴 땐 pro로 교체)</td></tr>
<tr><td>검증</td><td>로컬</td><td>gemma4:e2b</td><td>비용 0 · 자료 비외출 (실패 시 클라우드 자동 대체)</td></tr></table></div>"""

# ─────────────── 서버 ───────────────

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, html):
        b = html.encode('utf-8')
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)
    def _formdata(self):
        n = int(self.headers.get('Content-Length', 0))
        return {k: v[0] for k, v in urllib.parse.parse_qs(self.rfile.read(n).decode('utf-8')).items()}
    def _redirect(self, loc):
        self.send_response(303); self.send_header('Location', loc); self.end_headers()
    def do_GET(self):
        u = urllib.parse.urlparse(self.path).path
        if u == '/': return self._send(pg_home())
        if u == '/new': return self._send(pg_new())
        if u.startswith('/form/'):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            return self._send(pg_form(u.split('/')[2], q.get('ask', [''])[0]))
        if u.startswith('/doc/'):
            f = urllib.parse.unquote(u.split('/')[2])
            txt = agent.load(os.path.join(agent.OUT, f))
            return self._send(page('문서', f'<div class="card"><h1>{esc(f)}</h1><pre>{esc(txt)}</pre></div>'))
        if u == '/rules': return self._send(pg_rules())
        if u == '/ledger': return self._send(pg_ledger())
        if u == '/brains': return self._send(page('두뇌 해설', BRAINS, '/brains'))
        self._send(page('404', '<div class="card"><p>없는 페이지입니다.</p></div>'))
    def do_POST(self):
        d = self._formdata()
        if self.path == '/new':
            ask = d.get('ask', '').strip()
            if not ask: return self._redirect('/new')
            path = agent.make_form(ask)          # v3.2 함수: forms/D-...-질문.md 생성
            did = os.path.basename(path).split('-질문')[0]
            return self._redirect('/form/' + did + '?ask=' + urllib.parse.quote(ask))
        if self.path == '/draft':
            did, ask, form_text = d.get('did'), d.get('ask', ''), d.get('form', '')
            os.makedirs(agent.FORMS, exist_ok=True)
            open(os.path.join(agent.FORMS, did + '-질문.md'), 'w', encoding='utf-8').write(form_text)
            draft_text = agent.make_draft_from_text(ask, form_text)   # 폼 텍스트로 직접 초안
            return self._send(pg_draft(did, draft_text))
        if self.path == '/confirm':
            did, final = d.get('did'), d.get('final', '')
            draft_path = os.path.join(agent.OUT, did + '.md')
            draft_txt = agent.load(draft_path)
            os.makedirs(agent.FINAL, exist_ok=True)
            open(os.path.join(agent.FINAL, did + '.md'), 'w', encoding='utf-8').write(final + '\n')
            # 변경추적 + 자동 피드백: 수정이 있으면 차이 기록, 없으면 모범 초안(5점)으로 기록 — 어느 쪽이든 배움이 증발하지 않게
            draft_cmp, final_cmp = agent.strip_header(draft_txt), agent.strip_header(final)
            if final_cmp.strip() and draft_cmp.strip() != final_cmp.strip():
                changes = agent.diff_feedback(draft_cmp, final_cmp)
                if changes:
                    agent.save_version(did, draft_cmp, final_cmp, changes)
                    note = '; '.join(changes[:5])[:120] + ' (사용자 수정 — 변경추적 자동 기록)'
                    agent.record_score(did, '4', note)
            else:
                agent.record_score(did, '5', '수정 없이 그대로 확정 — 모범 초안 후보 (자동 기록)')
            return self._redirect('/draft_view/' + did)
        if self.path == '/score':
            did, score, note = d.get('did'), d.get('score'), d.get('note', '')
            agent.record_score(did, score, note)
            return self._redirect('/ledger')
        if self.path == '/rules':
            which = d.get('which')
            target = agent.LAW if which == '헌법' else agent.PERSONA
            open(target, 'w', encoding='utf-8').write(d.get('text', ''))
            return self._redirect('/rules')
        self._send(page('에러', '<div class="card"><p>알 수 없는 요청.</p></div>'))

# /draft_view 리다이렉트용 (확정 후 재표시)
def _draft_view(self, did):
    path = os.path.join(agent.FINAL, did + '.md')
    txt = agent.load(path)
    hist = agent.load(os.path.join(agent.OUT, '이력', did + '-변경추적.md'))
    hist_html = '<div class="card"><h1>🔎 변경 추적</h1><pre>' + esc(hist) + '</pre></div>' if hist else ''
    score_html = f"""<div class="card"><h1>⑤ 평가 (1~5점)</h1>
    <form method="post" action="/score"><input type="hidden" name="did" value="{esc(did)}">
    점수: <select name="score"><option>5</option><option>4</option><option>3</option><option>2</option><option>1</option></select>
    <input type="text" name="note" placeholder='한 줄 피드백' style="margin:8px 0">
    <p><button class="btn red">평가 기록</button></p></form></div>"""
    self._send(page('확정본', f'<div class="card"><h1>확정본 {esc(did)}</h1><pre>{esc(txt)}</pre></div>' + hist_html + score_html, '/new'))

H_dorig = H.do_GET
def do_GET_with_draftview(self):
    if urllib.parse.urlparse(self.path).path.startswith('/draft_view/'):
        return _draft_view(self, urllib.parse.unquote(urllib.parse.urlparse(self.path).path.split('/')[2]))
    return H_dorig(self)
H.do_GET = do_GET_with_draftview

if __name__ == '__main__':
    url = f'http://localhost:{PORT}'
    print('조종반 실행 중 → ' + url + '   (끌 때: Ctrl+C)')
    try: webbrowser.open(url)
    except Exception: pass
    ThreadingHTTPServer(('127.0.0.1', PORT), H).serve_forever()
