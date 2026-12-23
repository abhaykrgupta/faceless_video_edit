#!/bin/bash
cd "$(dirname "$0")"
source .venv/bin/activate
( sleep 1.5 && open http://localhost:8000 ) &
uvicorn webui.server:app --host 127.0.0.1 --port 8000

