# -*- coding: utf-8 -*-
"""推送之後執行：等網站換成新資料，最多等 5 分鐘。用法：python3 -I tools/live_check.py <資料夾> <網址>"""
import sys, os, subprocess, time, hashlib
root, url = os.path.abspath(sys.argv[1]), sys.argv[2].rstrip('/') + '/'
want = {f: hashlib.sha256(open(os.path.join(root, f), 'rb').read()).hexdigest() for f in ('data.json', 'index.html')}
end = time.time() + 300; left, last = dict(want), ''
while left and time.time() < end:
    for f in list(left):
        p = subprocess.run(['curl', '-sS', '-L', '--max-time', '20', '-w', '\n%{http_code}', f'{url}{f}?t={int(time.time())}'], capture_output=True)
        body, _, code = p.stdout.rpartition(b'\n')
        if code == b'200' and hashlib.sha256(body).hexdigest() == want[f]: del left[f]
        else: last = code.decode() + ' ' + p.stderr.decode('utf-8', 'replace').strip()[-120:]
    if left: time.sleep(10)
print('網站已經是新資料' if not left else '等了 5 分鐘，網站還是舊的：' + '、'.join(left) + '（最後一次回應 ' + last + '）'); sys.exit(1 if left else 0)
