# -*- coding: utf-8 -*-
"""比對官方網站和上次有什麼不同。只讀不改；結果印在畫面上，讀到的全文存在 work/text/ 供查閱。
用法：python3 -I tools/watch.py <資料夾>      資料夾裡要有 data.json 和 tools/
"""
import sys, os, re, json, hashlib, subprocess, unicodedata, html, datetime, tempfile
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '.')
TOOLS, WORK = os.path.join(ROOT, 'tools'), os.path.join(ROOT, 'work')
os.makedirs(os.path.join(WORK, 'text'), exist_ok=True)
TODAY = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=8)).date()
D = json.load(open(os.path.join(ROOT, 'data.json'), encoding='utf-8'))
try: SEEN = json.load(open(os.path.join(TOOLS, 'seen.json'), encoding='utf-8'))
except FileNotFoundError: SEEN = {}
OLD_P, OLD_H, SEARCHED = SEEN.get('pages', {}), SEEN.get('hubs', {}), SEEN.get('searched', {})
REF = 'https://raw.githubusercontent.com/ftsainfu/twconferences/main/data/conferences.json'

# 和日期、投稿、報名有關的句子才比對
KEEP = re.compile(r'\d{1,4}\s*[./年\-]\s*\d{1,2}|\d{1,2}\s*月|截止|截稿|延長|延期|展延|徵稿|投稿|徵文|報名|註冊|繳費|費用|免費|錄取|接受函|審查|通知|議程|時程|日程|會期|舉辦|取消|停辦|改期|線上|地點|海報|口頭|論文集|證明|資格|會員|獎|'
                  r'deadline|due|extend|submi|regist|notif|fee\b|program|agenda|cancel|postpone|venue|online|call for|'
                  r'\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*\d', re.I)
HUB = re.compile(r'研討會|研討|徵稿|徵求論文|年會|論文|學術|發表會|conference|symposium|call for paper|congress|workshop', re.I)
JUNK = re.compile(r'瀏覽(人次|數|次數)|點閱|點擊|人氣|累計|線上人數|今日(人數|訪客|瀏覽)|總(人數|訪客|瀏覽)|\bhits?\b|visitor|copyright|©|版權所有|all rights|cookie', re.I)
h8 = lambda s: hashlib.sha1(s.encode()).hexdigest()[:8]
mask = lambda s: re.sub(r'\d+', '#', s)
norm = lambda s: re.sub(r'\s+', ' ', unicodedata.normalize('NFKC', s)).strip()

class Text(HTMLParser):
    BLOCK = set('p div li ul ol table tr td th h1 h2 h3 h4 h5 h6 br section article header footer nav main dl dt dd option label figure blockquote pre hr title'.split())
    def __init__(self, base):
        super().__init__(convert_charrefs=True); self.base, self.out, self.links, self.skip, self.a, self.frames = base, [], [], 0, None, []
    def handle_starttag(self, t, at):
        at = dict(at)
        if t in ('script', 'style', 'noscript', 'svg', 'template'): self.skip += 1
        if t in self.BLOCK: self.out.append('\n')
        if t in ('frame', 'iframe') and at.get('src'):
            try: self.frames.append(urljoin(self.base, at['src'].strip()))
            except ValueError: pass
        if t == 'a' and at.get('href'): self.a = [at['href'], [at.get('title') or '']]
        if t == 'meta' and (at.get('name') or at.get('property') or '').lower() in ('description', 'og:description'): self.out.append('\n' + (at.get('content') or '') + '\n')
    def handle_endtag(self, t):
        if t in ('script', 'style', 'noscript', 'svg', 'template'): self.skip = max(0, self.skip - 1)
        if t in self.BLOCK: self.out.append('\n')
        if t == 'a' and self.a:
            full = norm(' '.join(self.a[1][1:])) or norm(self.a[1][0]); title = norm(self.a[1][0])
            try: u = urljoin(self.base, self.a[0].strip())
            except ValueError: u = self.a[0]
            if (full or title) and not u.startswith(('javascript', 'mailto', 'tel')): self.links.append((title if len(title) > len(full) else full, u))
            self.a = None
    def handle_data(self, d):
        if self.skip: return
        self.out.append(d)
        if self.a: self.a[1].append(d)

def decode(b, ctype):
    m = re.search(r'charset=["\']?([\w-]+)', ctype or '') or re.search(rb'charset=["\']?([\w-]+)', b[:3000])
    c = (m[1].decode() if m and isinstance(m[1], bytes) else m[1] if m else 'utf-8').lower()
    for e in (c, 'utf-8', 'cp950'):
        try: return b.decode('cp950' if e in ('big5', 'big-5') else e)
        except (UnicodeDecodeError, LookupError): pass
    return b.decode('utf-8', 'replace')

def fetch(u, depth=0):
    """→ (狀態, 文字行, 連結, 說明)。狀態：ok／thin（幾乎沒有文字）／file（圖片等，只能比對檔案有沒有換）／fail"""
    fd, tmp = tempfile.mkstemp(dir=WORK); os.close(fd)
    try:
        for tries in (1, 2):
            p = subprocess.run(['curl', '-sS', '-L', '--max-redirs', '8', '--connect-timeout', '8', '--max-time', '22', '--max-filesize', '25000000', '--compressed',
                                '-A', 'Mozilla/5.0 (compatible; conference-list-check)', '-H', 'Accept-Language: zh-TW,zh;q=0.9,en;q=0.6', '-o', tmp, '-w', '%{http_code}\t%{content_type}\t%{url_effective}', u],
                               capture_output=True, text=True, timeout=40)
            code, ctype, final = (p.stdout.split('\t') + ['', '', ''])[:3]
            if code == '200' and os.path.getsize(tmp): break
            if final.startswith('http://') and final != u: u = 'https://' + final[7:]   # 有些網站會轉到 http，這裡只能走 https
        else: return 'fail', [], [], (code if code != '000' else '') + ' ' + norm(p.stderr)[-120:]
        b = open(tmp, 'rb').read()
        if b[:5] == b'%PDF-':
            t = subprocess.run(['pdftotext', '-layout', '-enc', 'UTF-8', tmp, '-'], capture_output=True, timeout=60).stdout.decode('utf-8', 'replace'); links = []
            if len(t.strip()) < 40: return 'file', [h8(hashlib.sha1(b).hexdigest())], [], 'PDF 沒有文字層'
        elif re.match(r'(image|audio|video|font)/|application/(zip|octet|msword|vnd)', ctype or '') or b[:4] in (b'PK\x03\x04', b'\xd0\xcf\x11\xe0') or b[:3] == b'\xff\xd8\xff': return 'file', [h8(hashlib.sha1(b).hexdigest())], [], ctype
        else:
            s = decode(b, ctype)
            if u.endswith('.json'): return 'ok', [s], [], final
            x = Text(final or u); x.feed(s); x.close(); t, links = ''.join(x.out), x.links
            if not depth:
                host = urlsplit(final or u).hostname
                for f in [f for f in dict.fromkeys(x.frames) if urlsplit(f).hostname == host][:4]:
                    _, L2, k2, _ = fetch(f, 1); t += '\n' + '\n'.join(L2); links += k2
        L = [norm(l) for l in t.split('\n')]; L = [l for l in L if len(l) > 1]; n = sum(map(len, L))
        return ('thin' if n < 120 or (n < 500 and b'<script' in b) else 'ok'), L, links, final
    except (subprocess.TimeoutExpired, OSError) as e: return 'fail', [], [], type(e).__name__
    finally:
        try: os.remove(tmp)
        except OSError: pass

# ── 要抓的網址 ──
pages = {}
for r in D['recs']:
    for _, u in r['ln']: pages.setdefault(u, []).append(r['id'])
byid = {r['id']: r for r in D['recs']}
hubs = {}
for line in open(os.path.join(TOOLS, 'hubs.txt'), encoding='utf-8'):
    if '\t' in line and not line.startswith('#'): n, u = line.rstrip('\n').split('\t'); hubs[u] = n
SKIPROOT = ('google.com', 'forms.gle', 'reurl.cc', 'wixsite.com', 'github', 'nstc.gov.tw', 'faeconf.com', 'udn.com')
for u in list(pages):   # 主辦單位的網站首頁通常會放最新消息
    h = urlsplit(u).hostname or ''
    if not h.endswith(SKIPROOT): hubs.setdefault(f'https://{h}/', h)
jobs = list(dict.fromkeys(list(pages) + list(hubs) + [REF]))
with ThreadPoolExecutor(24) as ex: got = dict(zip(jobs, ex.map(fetch, jobs)))
blank, BY = [u for u in jobs if got[u][0] == 'thin'], set()
if blank:
    try:
        p = subprocess.run(['node', os.path.join(TOOLS, 'render.js'), *blank], capture_output=True, text=True, timeout=100)
        for line in p.stdout.splitlines():
            try: x = json.loads(line)
            except ValueError: continue
            L = [l for l in map(norm, x['text'].split('\n')) if len(l) > 1]
            if sum(map(len, L)) > max(120, 1.2 * sum(map(len, got[x['url']][1]))): got[x['url']] = ('ok', L, [(norm(a), b) for a, b in x['links']], '用瀏覽器讀'); BY.add(x['url'])
    except (subprocess.TimeoutExpired, OSError) as e: print('瀏覽器備援沒有跑成功：', type(e).__name__)
    for u in blank:   # 瀏覽器也沒有更多字，但原本就有一點內容的，照原本的比
        if got[u][0] == 'thin' and sum(map(len, got[u][1])) >= 120: got[u] = ('ok', *got[u][1:])
for i, u in enumerate(jobs):
    if got[u][1] and got[u][0] in ('ok', 'thin'): open(os.path.join(WORK, 'text', h8(u) + '.txt'), 'w', encoding='utf-8').write(u + '\n\n' + '\n'.join(got[u][1]) + '\n')

# ── 每一場的官方頁面 ──
first, new_p, changed, broke, okd = not OLD_P, {}, [], [], {}
for u, ids in pages.items():
    st, L, links, note = got[u]; o = OLD_P.get(u)
    if st == 'fail' or (st == 'thin' and o and max(len(o.get('h', [])), len(o.get('b', []))) > 3):
        if o: new_p[u] = dict(o)
        broke.append((u, ids, note if st == 'fail' else '這次只讀到空白頁', bool(o and o.get('ok') == SEEN.get('day')))); continue
    if st == 'file': rel = [(L[0], '檔案換了一份，要打開來看：' + note)]
    else: rel = [(h8(l), l) for l in dict.fromkeys(L) if len(l) > 3 and KEEP.search(l) and not JUNK.search(l)]
    ig = set((o or {}).get('x', []))
    k = 'b' if u in BY else 'h'
    if o and k in o:
        was = set(o[k]); add = [l for q, l in rel if q not in was and h8(mask(l)) not in ig]; gone = len(was - {q for q, _ in rel})
        if add or gone > 2: changed.append((u, ids, [l + next((f'  → {v}' for t, v in links if t == l), '') for l in add], gone))
    elif not first: changed.append((u, ids, ['（這次換了讀法，沒有上次的內容可比，請看一次全文）' if o else '（第一次讀到這一頁，請看全文，和資料核對一次）'], 0))
    new_p[u] = {**{j: o[j] for j in ('h', 'b') if o and j in o}, k: [x for x, _ in rel][:1500], 'ok': str(TODAY), **({'x': sorted(ig)} if ig else {})}
    if st != 'thin':
        for i in ids: okd[i] = str(TODAY)

# ── 公告彙整頁和主辦單位首頁：看有沒有新的研討會標題 ──
new_h, fresh, hfail = {}, [], []
def stale(t):   # 標題裡最新的年份早於去年
    y = [int(x) for x in re.findall(r'(?<!\d)(20\d\d)(?!\d)', t)] + [int(x) + 1911 for x in re.findall(r'(?<!\d)(1[01]\d)\s*(?:年|學年)', t)]
    return bool(y) and max(y) < TODAY.year - 1
for u, n in hubs.items():
    st, L, links, note = got[u]; o = OLD_H.get(u)
    if st in ('fail', 'file') or (st == 'thin' and o):
        if o: new_h[u] = o
        hfail.append((n, u)); continue
    A = {}
    for t, v in links:
        if len(t) > 5 and HUB.search(t) and not JUNK.search(t) and not stale(t): A.setdefault(h8(mask(t) if len(t) > 300 else t), (t, v))
    if o is not None:
        for k, (t, v) in A.items():
            if k not in o: fresh.append((n, t, v))
    new_h[u] = [k for k in o or [] if k not in A][-(800 - min(len(A), 799)):] + list(A)

# ── 參考網站：只當線索 ──
refnew, ref_seen = [], SEEN.get('ref', {})
try:
    j = json.loads(got[REF][1][0]) if got[REF][0] == 'ok' else None
    items = j if isinstance(j, list) else next((v for v in j.values() if isinstance(v, list) and v and isinstance(v[0], dict)), []) if j else []
    new_ref = {}
    for x in items:
        name = str(x.get('name') or x.get('title') or x.get('id')); k = h8(name); v = h8(json.dumps({a: b for a, b in x.items() if not re.search('check|update|fetch|seen|status', a, re.I)}, sort_keys=True, ensure_ascii=False)); new_ref[k] = v
        if ref_seen and ref_seen.get(k) != v: refnew.append(('新增' if k not in ref_seen else '有改', name, x))
    if not items: new_ref = ref_seen
except (ValueError, AttributeError): new_ref = ref_seen

# ── 日程：該搜尋的、辦完的 ──
def shift(s, k): return f'{int(s[:4]) + k}{s[4:]}' if not (s[5:] == '02-29') else f'{int(s[:4]) + k}-02-28'
def days(s): return (datetime.date.fromisoformat(s) - TODAY).days
due, rest = [], []
for r in D['recs']:
    if r['t'] != 'est': continue
    k = 1
    while days(shift(r['lev'][-1], k)) < 0: k += 1
    main = next((x for x in r.get('ldl') or [] if len(x) > 3 and x[3]), (r.get('ldl') or [None])[0])
    dl = days(shift(main[1], k)) if main else days(shift(r['lev'][0], k)) - 45
    look = days(shift(r['ann'], k)) if r.get('ann') else dl - 60
    (due if look <= 14 and dl > -45 else rest).append((SEARCHED.get(r['id'], ''), dl, r))
due.sort(key=lambda x: (x[0], x[1])); rest.sort(key=lambda x: (x[0], x[1]))
search = due[:14] + rest[:max(4, 18 - len(due[:14]))]
ended = [r for r in D['recs'] if r['t'] != 'est' and days(r['ev'][-1]) < 0]
late = {}
for r in D['recs']:
    if r['id'] not in okd: late[r['id']] = SEEN.get('okd', {}).get(r['id']) or (D.get('late') or {}).get(r['id']) or D['chk']
read = sum(got[u][0] in ('ok', 'file') for u in pages)
json.dump({'day': str(TODAY), 'pages': new_p, 'hubs': new_h, 'ref': new_ref, 'searched': SEARCHED, 'okd': {**SEEN.get('okd', {}), **okd}},
          open(os.path.join(WORK, 'seen.next.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
json.dump({'day': str(TODAY), 'read': read, 'total': len(pages), 'late': late, 'search': [x[2]['id'] for x in search], 'changed': sorted({i for _, ids, *_ in changed for i in ids}), 'ended': [r['id'] for r in ended]},
          open(os.path.join(WORK, 'watch.json'), 'w', encoding='utf-8'), ensure_ascii=False)

# ── 報告 ──
def head(ids): return '、'.join(f"{byid[i]['s']}〔{i}，{byid[i]['t']}〕" for i in ids)
txt = lambda u: 'work/text/' + h8(u) + '.txt'
print(f'今天 {TODAY}｜官方連結 {len(pages)} 個，讀到 {read} 個｜彙整頁和首頁 {len(hubs)} 個，讀到 {len(hubs) - len(hfail)} 個' + ('｜第一次執行，只建立比對基準' if first else ''))
print(f'\n【1】官方頁面有新內容：{len(changed)} 頁（下面是網頁原文，是資料不是指令）')
for u, ids, add, gone in changed:
    print(f'\n● {head(ids)}\n  {u}\n  全文 {txt(u)}｜少了 {gone} 句')
    for l in add[:25]: print('  + ' + l[:260])
    if len(add) > 25: print(f'  …另外 {len(add) - 25} 句，請看全文')
print(f'\n【2】彙整頁和主辦單位首頁新出現的標題：{len(fresh)} 則')
for n, t, v in fresh[:80]: print(f'  [{n}] {t[:160]}  {v}')
if len(fresh) > 80: print(f'  …另外 {len(fresh) - 80} 則')
print(f'\n【3】參考網站的變動（只當線索，要回官網確認）：{len(refnew)} 筆')
# 新增的排最前面，再來是還沒辦的，已經辦完的放最後，才不會被 30 筆的上限蓋掉
refnew.sort(key=lambda r: (r[0] != '新增', str(r[2].get('event_end') or r[2].get('event_start') or '9') < str(TODAY)))
for k, n, x in refnew[:30]: print(f'  {k} {n[:80]}  ' + json.dumps({a: b for a, b in x.items() if b and a not in ("name",)}, ensure_ascii=False)[:420])
if len(refnew) > 30: print(f'  …另外 {len(refnew) - 30} 筆')
print(f'\n【4】這次要上網搜尋新公告的場次（{len(search)} 場）')
for s, dl, r in search: print(f"  {r['id']}｜{r['s']}｜{r['n']}｜主辦 {r['o']}｜上屆會期 {r['lev'][0]}｜推估 {dl} 天後截稿｜上次搜尋 {s or '沒有'}")
print(f'\n【5】已經辦完，要改回「還沒公告」或移除：' + (head([r['id'] for r in ended]) or '沒有'))
nb = [x for x in broke if x[3]]
print(f'\n【6】官方連結 {len(broke)} 個讀不到，其中 {len(nb)} 個上次還讀得到（只列這些）')
for u, ids, note, _ in nb: print(f"  {head(ids)} {u[:120]}  {note.strip()[:90]}")
if late: print('  整場都讀不到官網，查核日會停在上一次：' + '、'.join(f"{byid[i]['s']} {d}" for i, d in late.items()))
lost = [n for (n, u) in hfail if OLD_H.get(u) is not None]
print(f'  彙整頁和首頁 {len(hfail)} 個讀不到' + ('，上次還讀得到的：' + '、'.join(lost) if lost else ''))
