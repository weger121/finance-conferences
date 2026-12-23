// 給 watch.py 用：curl 只讀到空白的網頁，改用瀏覽器打開。每行輸出一筆 JSON。
const { chromium } = require('playwright'), urls = process.argv.slice(2);
(async () => {
  const b = await chromium.launch(), next = async () => {
    for (let u; (u = urls.shift());) {
      const c = await b.newContext({ locale: 'zh-TW', timezoneId: 'Asia/Taipei' }), p = await c.newPage();
      await p.route('**/*', r => ['image', 'font', 'media'].includes(r.request().resourceType()) ? r.abort() : r.continue());
      try {
        await p.goto(u, { waitUntil: 'domcontentloaded', timeout: 20000 }); await p.waitForLoadState('networkidle', { timeout: 8000 }).catch(() => {});
        const out = { url: u, text: '', links: [] };
        for (const f of p.frames()) { const x = await f.evaluate(() => [document.body?.innerText || '', [...document.links].map(a => [a.innerText.trim() || a.title, a.href]).filter(a => a[0] && /^http/.test(a[1]))]).catch(() => ['', []]); out.text += x[0] + '\n'; out.links.push(...x[1]); }
        console.log(JSON.stringify(out));
      } catch {}
      await c.close();
    }
  };
  await Promise.all(Array.from({ length: 6 }, next)); await b.close();
})();
