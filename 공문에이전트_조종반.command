#!/bin/bash
# 공문 에이전트 조종반 — 더블클릭하면 터미널 없이 브라우저 조종반이 열립니다.
cd ~/Ai-agent-memory || exit 1
open http://localhost:8787
exec python3 agent/app.py
