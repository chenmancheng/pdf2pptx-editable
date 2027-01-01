// Run with Node and playwright-core (Edge). All POSTs are intercepted.
// node verify_web040.cjs [http://127.0.0.1:8774/]
const assert = require('node:assert/strict');
const path = require('node:path');
const {chromium} = require(require.resolve('playwright-core', {
  paths: [__dirname, path.join(__dirname, 'examples', 'rc3')]
}));
const base = process.argv[2] || 'http://127.0.0.1:8774/';
const zipped = Buffer.from('PK\x03\x04sample');
const pdf = {name:'模拟测试.pdf', mimeType:'application/pdf', buffer:Buffer.from('%PDF-1.7')};
const deck = {name:'副本.pptx', mimeType:'application/octet-stream', buffer:zipped};
const pixel = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';

async function test(browser, width) {
  const p = await browser.newPage({viewport:{width, height:844}});
  p.setDefaultTimeout(7000);
  const errors = [];
  p.on('pageerror', err => errors.push(err.message));
  let attempts = 0, fits = 0, old = false;
  await p.route('**/*', async route => {
    const req = route.request();
    const url = new URL(req.url());
    if (url.origin !== new URL(base).origin) return route.abort();
    if (req.method() === 'GET') {
      if (url.pathname === '/openapi.json' && old) {
        return route.fulfill({json:{info:{version:'0.4.0-rc.2'},paths:{'/fit':{post:{}}}}});
      }
      if (url.pathname.startsWith('/preview/')) {
        if (url.pathname.endsWith('/3')) return route.fulfill({status:410});
        return route.fulfill({json:{image:pixel, warnings:['<strong>请核对</strong>']}});
      }
      return route.continue();
    }
    if (url.pathname === '/convert') {
      attempts++;
      if (attempts === 1) {
        await new Promise(resolve => setTimeout(resolve, 1800));
        return route.fulfill({status:503,json:{detail:'服务忙，请稍后重试。'}});
      }
      if (attempts === 2) return route.abort('connectionreset');
      if (attempts === 3) return route.fulfill({body:'invalid response'});
    } else if (url.pathname === '/fit') {
      fits++;
      if (fits === 1) return route.fulfill({status:422,json:{detail:'页码超出范围。'}});
    } else {
      return route.abort();
    }
    return route.fulfill({body:zipped, headers:{
      'X-Preview-Id':'test','X-Pages':'3','X-Text-Boxes':'10',
      'X-Pictures':'2','X-Engine':'native','X-Fitted':'1'
    }});
  });
  const visible = selector => p.waitForSelector(selector, {state:'visible'});
  const waitText = (selector, text) => p.waitForFunction(
    ([id, expected]) => document.querySelector(id)?.textContent.includes(expected), [selector,text]);
  const fitsWidth = async () => assert.equal(await p.evaluate(() => document.documentElement.scrollWidth),width);
  await p.goto(base);
  await waitText('#version','v0.4.10 · 本地版');
  await p.check('#editing');
  for (const [buffer, message] of [[Buffer.alloc(0),'文件为空'],[Buffer.from('oops'),'格式不符']]) {
    await p.setInputFiles('#file',{...pdf,buffer});
    await waitText('#error',message);
  }
  await p.setInputFiles('#file',pdf);
  await p.click('#convert');
  await visible('#convert-wait');
  assert.equal(await p.isDisabled('#convert'),true);
  await waitText('#convert-wait','已等待 1 秒');
  await waitText('#error','服务忙');
  assert.equal(await p.isVisible('#convert-wait'),false);
  for (const expected of ['连接中断','没有收到有效']) {
    await p.click('#convert');
    await waitText('#error',expected);
  }
  await p.click('#convert');
  await visible('#save');
  await visible('#convert-preview img');
  assert.equal(await p.innerText('#convert-preview li'),'<strong>请核对</strong>');
  await p.click('#convert-preview .next');
  await visible('#convert-preview img[alt^="第 2 页"]');
  await p.click('#convert-preview .next');
  await waitText('#convert-preview [role=status]','过期');
  assert.equal(await p.isVisible('#save'),true);
  await p.setInputFiles('#fit-file',{...deck,buffer:Buffer.from('not zip')});
  await waitText('#fit-error','格式不符');
  await p.setInputFiles('#fit-file',deck);
  await p.fill('#fit-pages','0');
  await p.click('#fit-start');
  await waitText('#fit-error','正整数');
  await p.fill('#fit-pages','5');
  await p.click('#fit-start');
  await waitText('#fit-error','页码超出范围');
  await p.fill('#fit-pages','2，2');
  await p.click('#fit-start');
  await visible('#fit-preview img[alt^="第 2 页"]');
  await p.setInputFiles('#fit-file',{...deck,buffer:Buffer.alloc(0)});
  await waitText('#fit-error','当前文件未更换');
  assert.equal(await p.isVisible('#fit-save'),true);
  await fitsWidth();
  assert.equal(attempts,4);
  assert.equal(fits,2);
  old = true;
  await p.reload();
  await visible('#legacy');
  await waitText('#version','RC2');
  assert.equal(await p.isVisible('#editing'),true);
  await fitsWidth();
  assert.deepEqual(errors,[]);
  await p.close();
  console.log('Passed',width,'px');
}

(async () => {
  const browser = await chromium.launch({channel:'msedge',headless:true});
  try {
    for (const width of [390,1280]) await test(browser,width);
  } finally { await browser.close(); }
})().catch(err => { console.error(err); process.exitCode=1; });
