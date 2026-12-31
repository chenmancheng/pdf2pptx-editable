// Local Edge test with real requests. No POST interception or third-party traffic.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require(require.resolve('playwright-core', {
  paths: [__dirname, path.join(__dirname, 'examples', 'rc3')]
}));
const base = 'http://127.0.0.1:8772';
const root = 'examples/release040/';
async function run() {
  const browser = await chromium.launch({channel:'msedge',headless:true});
  try {
    const page = await browser.newPage({viewport:{width:390,height:844}});
    const errors = [];
    page.on('pageerror', err => errors.push(err.message));
    await page.route('**/*', route => {
      const url = new URL(route.request().url());
      if (url.origin === base || url.protocol === 'data:') return route.continue();
      errors.push(url.origin);
      return route.abort();
    });
    const download = async (selector,file) => {
      const [dl] = await Promise.all([page.waitForEvent('download'),page.click(selector)]);
      await dl.saveAs(root+file);
      assert.equal(await dl.failure(),null);
    };
    const show = async (area,n) => {
      await page.locator('#'+area+'-preview img[alt^="第 '+n+' 页"]').waitFor({timeout:30000});
    };
    await page.goto(base);
    await page.check('#editing');
    await page.setInputFiles('#file','../小红书虚拟资料项目/冬天的小秘密.pdf');
    const response = page.waitForResponse(r=>r.url().includes('/convert?editing=true'),{timeout:180000});
    await page.click('#convert');
    await page.waitForTimeout(1600);
    const busy = await page.request.post(base+'/convert',{multipart:{
      file:{name:'test.pdf',mimeType:'application/pdf',buffer:Buffer.from('bad')}
    }});
    assert.equal(busy.status(),503);
    assert.equal(busy.headers()['retry-after'],'5');
    console.log('Busy',busy.status(),await busy.text());
    const r = await response;
    assert.equal(r.status(),200);
    assert.equal(r.headers()['cache-control'],'no-store');
    assert.equal(r.headers()['x-pages'],'12');
    console.log('Converted',r.headers()['x-elapsed-ms'],r.headers()['x-text-boxes'],r.headers()['x-pictures']);
    await show('convert',1);
    await page.click('#convert-preview .next');
    await show('convert',2);
    await page.screenshot({path:root+'mobile.png',fullPage:true});
    await page.fill('#convert-preview input','12');
    await page.press('#convert-preview input','Enter');
    await show('convert',12);
    await download('#save','browser.pptx');
    await page.setViewportSize({width:1280,height:840});
    await page.setInputFiles('#fit-file',root+'browser.pptx');
    await page.fill('#fit-pages','2');
    await page.click('#fit-start');
    await show('fit',2);
    await download('#fit-save','fitted.pptx');
    await page.screenshot({path:root+'desktop.png',fullPage:true});
    await page.setInputFiles('#file',{name:'broken.pdf',mimeType:'application/pdf',buffer:Buffer.from('%PDF-broken')});
    await page.click('#convert');
    await page.locator('#error').filter({hasText:/损坏|有效/}).waitFor();
    assert.equal(await page.innerText('#convert'),'重新转换');
    console.log('Invalid PDF',await page.innerText('#error'));
    assert.deepEqual(errors,[]);
    console.log('Real browser flow passed');
  } finally {await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1});
