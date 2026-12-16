#!/usr/bin/env python3
"""Small genuine-generation readiness check, no credential printing."""
import json
import os
import re
from urllib.error import HTTPError
from pathlib import Path
from urllib.request import Request, urlopen

key_file = Path(os.getenv('TRAE_KEY_FILE',str(Path.home()/'.config/trae_key')))
key = key_file.read_text(encoding='utf8').strip()
base = os.getenv('TRAE_BASE_URL','http://127.0.0.1:8000/v1')
required = ('glm-5.3-flash','deepseek-v4.1-flash','qwen3.8-flash')
all_good = True
for model in required:
    body = {'model': model, 'messages': [{'role':'user','content':'Reply exactly OK'}],
            'stream':False,'max_tokens':128}
    req = Request(base+'/chat/completions',data=json.dumps(body).encode(),
                  headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
    try:
        with urlopen(req,timeout=120) as response:
            result = json.load(response)
        answer = ((result.get('choices') or [{}])[0].get('message') or {}).get('content')
        passed = result.get('model') == model and str(answer).strip() == 'OK'
        print(model,'PASS' if passed else 'FAIL','input_tokens',(result.get('usage') or {}).get('prompt_tokens'),'reasoning_tokens',((result.get('usage') or {}).get('completion_tokens_details') or {}).get('reasoning_tokens'))
    except HTTPError as error:
        passed = False
        try:
            payload = json.loads(error.read(65536))
            detail = payload.get("error", {}) if isinstance(payload, dict) else {}
            message = str(detail.get("message", "")) if isinstance(detail, dict) else ""
            match = re.search(r"Trae upstream error (\d+)", message)
            upstream_code = match.group(1) if match else "unknown"
        except (ValueError, TypeError, OSError):
            upstream_code = "unknown"
        print(model, "FAIL", "http_status", error.code, "upstream_code", upstream_code)
        if error.code == 429 or upstream_code in {"3004", "4008", "4011", "429"}:
            print("UPSTREAM_LIMIT_REPORTED: stopping remaining readiness probes; check provider access and limits")
            all_good = False
            break
    except Exception as error:
        passed = False
        print(model,'FAIL',type(error).__name__)
    all_good &= passed
print('ALL_REQUIRED_MODELS_READY' if all_good else 'NOT_READY')
raise SystemExit(0 if all_good else 1)
