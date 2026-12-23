# -*- coding: utf-8 -*-
"""更新完 data.json 之後執行：檢查欄位、列出改了什麼、蓋上查核日、整理格式、更新比對基準。有錯就不寫檔。
用法：python3 -I tools/finish.py <資料夾> [--searched id,id,…] [--reread id,id,…] [--many]
  --searched  這次真的上網搜尋過的場次（watch.py 第 4 段列的）
  --reread    watch.py 說讀不到、但你重試後真的讀到官方頁面的場次，查核日才會更新
  --many      一次改超過 20 場或移除超過 5 場時才需要，用之前要逐場確認過
資料夾裡要有 work/before.json（下載時的 data.json 原檔）、work/watch.json、work/seen.next.json。
"""
import sys, os, re, json, datetime
def option(name):   # --searched a,b,c → ['a','b','c']
    if name not in sys.argv: return []
    i = sys.argv.index(name); v = sys.argv[i + 1] if i + 1 < len(sys.argv) else ''; del sys.argv[i:i + 2]; return [x for x in v.split(',') if x]
SEARCHED, REREAD = option('--searched'), option('--reread')
ROOT = os.path.abspath(next((a for a in sys.argv[1:] if not a.startswith('--')), '.'))
J = lambda *p: json.load(open(os.path.join(ROOT, *p), encoding='utf-8'))
D, B, W, NEXT = J('data.json'), J('work', 'before.json'), J('work', 'watch.json'), J('work', 'seen.next.json')
TODAY = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=8)).date(); T = str(TODAY)
err, warn = [], []

ALL = 'id t fit n s o city area v ev evn dl dlt nf nft lev levt ldl ann annt ed yrs ext fee feet usd fs fm fmt lg lgt rv rvt st stt mb mbok pg pub key topic tp fin ct mail ln nt warn weak'.split()
NEED = 'id t fit n s o city area v feet fmt lg rvt st stt key topic tp ln'.split()
TEXT = 'n s o city v evn dlt nft levt annt ed yrs feet fs fmt lgt rvt stt mb pg pub key topic ct mail warn'.split()
TOP = ['chk', 'late', 'log', 'groups', 'fields', 'rules', 'tracker', 'lost', 'skip', 'recs']
def day(s):
    try: return datetime.date.fromisoformat(s) if re.fullmatch(r'\d{4}-\d\d-\d\d', s) else None
    except (TypeError, ValueError): return None
url = lambda u: isinstance(u, str) and re.fullmatch(r'https?://[^\s/<>"]+\.[^\s<>"]+', u)
def words(where, s, most=400):
    if not isinstance(s, str) or not s.strip(): err.append(f'{where}：要有文字'); return
    if re.search(r'<[a-zA-Z/]|undefined|\bNone\b|\bnull\b|TODO|\ufffd', s): err.append(f'{where}：有不該出現的內容「{s[:60]}」')
    if len(s) > most: err.append(f'{where}：{len(s)} 字，太長（上限 {most}）')

if set(D) - set(TOP) or set(TOP) - {'late'} - set(D): err.append(f'最外層欄位不對：{sorted(set(D) ^ set(TOP))}')
FID = {f[0] for f in D['fields']}; ids = [r.get('id') for r in D['recs']]
for i in {i for i in ids if ids.count(i) > 1}: err.append(f'id 重複：{i}')
for r in D['recs']:
    w = f"{r.get('id')}（{r.get('s')}）"; est = r.get('t') == 'est'
    if not re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', str(r.get('id'))): err.append(f'{w}：id 只能用小寫英文、數字和 -')
    if r.get('t') not in ('open', 'est', 'abroad'): err.append(f'{w}：t 要是 open／est／abroad'); continue
    if set(r) - set(ALL): err.append(f'{w}：多了不認得的欄位 {sorted(set(r) - set(ALL))}')
    miss = [k for k in NEED + (['lev', 'ldl'] if est else ['ev']) if k not in r]
    if miss: err.append(f'{w}：少了 {miss}'); continue
    if est and set(r) & {'ev', 'dl', 'nf'}: err.append(f'{w}：還沒公告的場次不能有 ev／dl／nf，上屆資料放 lev／ldl')
    if not est and set(r) & {'lev', 'ldl', 'ann'}: err.append(f'{w}：已公告的場次要用 ev／dl，不能留 lev／ldl／ann')
    if not est and not r.get('dl') and not r.get('dlt'): err.append(f'{w}：沒有截稿日時，要在 dlt 說明')
    for k in TEXT:
        if k in r: words(f'{w}.{k}', r[k], {'s': 18, 'fs': 16, 'key': 80, 'n': 110, 'city': 12, 'warn': 140}.get(k, 400))
    for k, ok in (('fit', 'ABC'), ('area', ('north', 'central', 'south', 'east', 'online', '')), ('st', ('y', 'o', 'q', 'only')), ('rv', ('blind', 'yes', ''))):
        if k in r and r[k] not in ok and not (k == 'area' and r['t'] == 'abroad'): err.append(f'{w}.{k}：不能是「{r[k]}」')
    if not r['lg'] or set(r['lg']) - {'zh', 'en'}: err.append(f'{w}.lg：只能是 zh、en')
    if set(r.get('fm') or []) - {'oral', 'poster', 'online', 'onsite'}: err.append(f'{w}.fm：{r["fm"]}')
    if set(r['tp']) - FID: err.append(f'{w}.tp：沒有這個領域 {sorted(set(r["tp"]) - FID)}')
    for k in ('fin', 'usd', 'mbok', 'ext', 'weak'):
        if k in r and r[k] != 1: err.append(f'{w}.{k}：只能是 1，不需要就拿掉')
    if 'fee' in r and not (isinstance(r['fee'], (int, float)) and r['fee'] >= 0): err.append(f'{w}.fee：要是數字')
    E = [day(x) for x in r['lev' if est else 'ev']]
    if not 1 <= len(E) <= 2 or None in E or E != sorted(E) or (E[-1] - E[0]).days > 14: err.append(f"{w}：會期不對 {r['lev' if est else 'ev']}"); continue
    if not est and not -60 < (E[-1] - TODAY).days < 560: err.append(f'{w}：會期 {E[0]} 離今天太遠，請確認年份')
    if est and not -1200 < (E[-1] - TODAY).days < 0: (err if (E[-1] - TODAY).days > 0 else warn).append(f'{w}：上屆會期 {E[0]} 應該在過去')
    L = r.get('ldl' if est else 'dl') or []
    if sum(1 for x in L if len(x) > 3 and x[3]) > 1: err.append(f'{w}：主要截稿只能有一個')
    for x in L:
        if not 2 <= len(x) <= 5 or not day(x[1]): err.append(f'{w}：截稿寫法不對 {x}'); continue
        words(f'{w} 截稿名稱', x[0], 20); gap = (E[0] - day(x[1])).days
        if not -90 < gap < 420: err.append(f'{w}：{x[0]} {x[1]} 和會期 {E[0]} 差太多，請確認年份')
        elif gap < 0: warn.append(f'{w}：{x[0]} {x[1]} 在會期之後，確認一下')
        if len(x) > 2 and x[2] and not re.match(r'\d\d:\d\d', x[2]): err.append(f'{w}：時間要寫成 17:00')
        if len(x) > 4 and x[4] and (not day(x[4]) or x[4] <= x[1]): err.append(f'{w}：延長後的日期 {x[4]} 要比 {x[1]} 晚')
    for k in ('nf', 'ann'):
        if k in r and not day(r[k]): err.append(f'{w}.{k}：日期不對 {r[k]}')
    if not r['ln']: err.append(f'{w}：至少要一個官方連結')
    for x in r['ln']:
        if len(x) != 2 or not url(x[1]): err.append(f'{w}：連結不對 {x}')
        else: words(f'{w} 連結名稱', x[0], 24)
    if len({x[1] for x in r['ln']}) != len(r['ln']): err.append(f'{w}：連結重複')
    for x in r.get('nt') or []: words(f'{w}.nt', x, 200)
for x in D['tracker']:
    if len(x) != 4 or not day(x[2]): err.append(f'tracker：{x}')
for x in D['rules']:
    if x[0] not in ('people', 'twice', 'absent', 'clock', 'plane', 'gift', 'cert', 'flag', 'shield', 'coin', 'lang'): err.append(f'rules：沒有這個圖示 {x[0]}')
for x in D['skip'] + D['lost']: words('skip／lost', x[1], 200)

# ── 改了什麼 ──
old, new = {r['id']: r for r in B['recs']}, {r['id']: r for r in D['recs'] if r.get('id')}
NAME = {'t': '分類', 'ev': '會期', 'dl': '截稿', 'nf': '通知日', 'fee': '費用', 'feet': '費用', 'v': '地點', 'ln': '連結', 'fm': '形式', 'mb': '會員', 'st': '學生', 'stt': '學生', 'warn': '警示', 'dlt': '截稿', 'evn': '會期', 'pub': '證明出版', 'rv': '審查', 'lg': '語言'}
added, gone = [i for i in new if i not in old], [i for i in old if i not in new]; edits = {i: [k for k in ALL if old[i].get(k) != new[i].get(k)] for i in new if i in old}; edits = {i: k for i, k in edits.items() if k}
print(f'場次 {len(old)} → {len(new)}｜新增 {len(added)}、移除 {len(gone)}、修改 {len(edits)}')
short = lambda v: json.dumps(v, ensure_ascii=False)[:150] if v is not None else '（沒有）'
for i in added: print(f"  ＋ {new[i]['s']}〔{i}，{new[i]['t']}〕截稿 {short(new[i].get('dl') or new[i].get('ldl'))}，會期 {short(new[i].get('ev') or new[i].get('lev'))}")
for i in gone: print(f"  － {old[i]['s']}〔{i}〕")
for i, ks in edits.items():
    print(f"  ～ {new[i].get('s')}〔{i}〕")
    for k in ks: print(f'      {k}：{short(old[i].get(k))} → {short(new[i].get(k))}')
if (len(added) + len(edits) > 20 or len(gone) > 5) and '--many' not in sys.argv: err.append('這次改動特別多。逐場確認過官方公告之後，加上 --many 再執行')

# ── 更新紀錄：重要的改動一定要寫，讀者才看得到 ──
log = D['log']; todays = {x[1] for x in log if x[0] == T}
for x in log:
    if len(x) != 3 or not day(x[0]) or x[0] > T: err.append(f'log 寫法不對：{x}')
    else: words('log', x[2], 70 if x[1] else 160)
    if len(x) == 3 and x[1] and x[1] not in new and x[1] not in old: err.append(f'log 裡的 id 不存在：{x[1]}')
for i in added + [i for i, ks in edits.items() if set(ks) & set(NAME)]:
    if i not in todays: err.append(f"{new[i]['s']}〔{i}〕有重要改動，要在 log 最上面加一筆 [\"{T}\",\"{i}\",\"改了什麼\"]")
for i in gone:
    if not any(x[0] == T and (x[1] == i or old[i]['s'] in x[2]) for x in log): err.append(f"移除了 {old[i]['s']}，要在 log 寫一筆說明")
if W['day'] != T: err.append('work/watch.json 不是今天的，先執行 watch.py')
if W['read'] < 0.6 * W['total']: err.append(f"這次官方連結只讀到 {W['read']}／{W['total']} 個，網路可能有問題，不能更新查核日")
for i in SEARCHED:
    if i not in new: warn.append(f'--searched 裡的 {i} 不在清單')
if W['search'] and len(set(SEARCHED) & set(W['search'])) < len(W['search']) / 2: err.append('watch.py 第 4 段列的場次還沒搜尋過一半，搜尋完再用 --searched 列出 id')

for x in warn: print('注意：' + x)
if err: print('\n要修正（還沒寫檔）：'); [print('  ✗ ' + x) for x in err]; sys.exit(1)

# ── 寫檔 ──
D['chk'] = T; D['late'] = {i: d for i, d in W['late'].items() if i in new and i not in added and i not in REREAD}
D['log'] = [x if not x[1] or x[1] in new else [x[0], '', f"{old[x[1]]['s']}：{x[2]}"] for x in sorted(log, key=lambda x: x[0], reverse=True)][:80]
kind = {'open': 0, 'abroad': 1, 'est': 2}; D['recs'] = [{k: r[k] for k in ALL if k in r and (r[k] not in ('', None, []) or k == 'tp')} for r in sorted(D['recs'], key=lambda r: kind[r['t']])]
one = lambda x: json.dumps(x, ensure_ascii=False, separators=(',', ':')); block = lambda L: '[\n' + ',\n'.join(map(one, L)) + '\n]' if L else '[]'
rows = [f'"{k}":' + (one(D[k]) if k in ('chk', 'late', 'groups') else block(D[k])) for k in TOP]
def save(path, s):
    with open(path + '.tmp', 'w', encoding='utf-8') as f: f.write(s)
    os.replace(path + '.tmp', path)
save(os.path.join(ROOT, 'data.json'), '{\n' + ',\n'.join(rows) + '\n}\n')
NEXT['searched'] = {**{i: d for i, d in NEXT['searched'].items() if i in new}, **{i: T for i in SEARCHED if i in new}}
save(os.path.join(ROOT, 'tools', 'seen.json'), one(NEXT) + '\n')
print(f'\n完成：查核日 {T}，今天的紀錄 {sum(x[0] == T for x in D["log"])} 筆，查核日沒更新的 {len(D["late"])} 場。接著跑 node tools/page_test.js {ROOT}')
