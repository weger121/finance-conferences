// 用真的瀏覽器打開頁面，確認新資料能正常顯示。用法：node tools/page_test.js <資料夾>
const { chromium } = require('playwright'), http = require('http'), fs = require('fs'), path = require('path');
const DIR = path.resolve(process.argv[2] || '.'), D = JSON.parse(fs.readFileSync(path.join(DIR, 'data.json'), 'utf8')); let bad = 0;
const ok = (name, v, info) => { if (!v) { bad++; console.log('✗ ' + name, info ?? ''); } };
(async () => {
  const s = http.createServer((q, r) => { const f = q.url.split(/[?#]/)[0] === '/data.json' ? 'data.json' : 'index.html'; r.writeHead(200, { 'content-type': f.endsWith('json') ? 'application/json' : 'text/html; charset=utf-8' }); fs.createReadStream(path.join(DIR, f)).pipe(r); });
  await new Promise(k => s.listen(0, '127.0.0.1', k)); const b = await chromium.launch();
  await Promise.all([1240, 390].map(async w => {
    const c = await b.newContext({ viewport: { width: w, height: 1000 }, timezoneId: 'Asia/Taipei', locale: 'zh-TW', reducedMotion: 'reduce' }), p = await c.newPage(); p.setDefaultTimeout(8000); const e = []; p.on('pageerror', x => e.push(x.message));
    await p.goto('http://127.0.0.1:' + s.address().port + '/'); await p.waitForSelector('.row,.none');
    for (const t of ['open', 'est', 'abroad']) {
      await p.click('#t-' + t); const want = D.recs.filter(r => r.t === t).map(r => r.id).sort(), got = await p.$$eval('.row', L => L.map(x => x.id.slice(2)).sort()); ok(t + ' 場次', want.join() === got.join(), got.length + '／' + want.length);
      for (const id of want) await p.$eval('#n-' + id, x => x.click()); // 每一場都打開看看
      for (const r of D.recs.filter(r => r.t === t)) { const m = (r.dl || []).find(x => x[3]); if (!m?.[2] || m[2].startsWith('23:59')) continue; const x = await p.textContent('#r-' + r.id + ' .w'); ok(r.s + ' 的截稿時間有顯示', x.includes('點'), x); }
      const wide = await p.evaluate(() => document.documentElement.scrollWidth - innerWidth); ok(t + ' 沒有超出螢幕', wide <= 0, wide);
      const odd = await p.$$eval('.row', L => L.filter(x => /undefined|NaN|null|\[object/.test(x.innerText)).map(x => x.id)); ok(t + ' 沒有怪字', !odd.length, odd);
    }
    ok('查核日', (await p.textContent('#upd')).includes(D.chk.replaceAll('-', '/')), await p.textContent('#upd')); ok('免責聲明', (await p.$$('#disclaimer li')).length >= 5); ok('建立人和協作工具在免責聲明最後一行', /建立人：Weger.*協作工具：Claude Code/.test(await p.evaluate(() => document.querySelector('#disclaimer').lastElementChild.textContent))); ok('程式錯誤', !e.length, e);
    await p.click('#t-open'); await p.evaluate(() => scrollTo(0, 0)); await p.screenshot({ path: path.join(DIR, 'work', w + '.png'), fullPage: w === 1240 }); await c.close();
  }));
  await b.close(); s.close(); console.log(bad ? '頁面測試沒過：' + bad + ' 項，不要更新線上頁面' : '頁面測試通過'); process.exit(bad ? 1 : 0);
})().catch(e => { console.log('頁面測試沒跑完：' + e.message.split('\n')[0]); process.exit(1); });
