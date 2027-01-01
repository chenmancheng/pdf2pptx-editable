/* Run from repository root using Node, Edge and playwright-core. */
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require(require.resolve('playwright-core', {
  paths: [__dirname, path.resolve(__dirname, '../examples/rc3')]
}));

async function check(browser, width) {
  const page = await browser.newPage({viewport:{width, height:844}, offline:true});
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('request', req => {
    if (req.url().startsWith('http')) errors.push(req.url());
  });
  await page.goto(pathToFileURL(path.join(__dirname,'feedback.html')).href);
  await page.waitForFunction(()=>document.readyState==='complete');
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  assert.equal(await page.evaluate(()=>document.querySelector('form').checkValidity()),false);
  await page.evaluate(()=>{
    for(const select of document.querySelectorAll('select')) select.selectedIndex=1;
    const fields=document.querySelector('form').elements;
    fields.namedItem('版本').value='0.4.2';
    fields.namedItem('软件及版本').value='WPS 12.0';
    fields.namedItem('页数').value='12';
    fields.namedItem('操作及现象').value='  \u200b=1+2';
    fields.namedItem('建议').value='换行，"引号"\n下一行,测试';
  });
  const download=page.waitForEvent('download',{timeout:5000});
  await page.locator('[type=submit]').click();
  const file=await download;
  const raw=fs.readFileSync(await file.path());
  assert.equal(raw.subarray(0,3).toString('hex'),'efbbbf');
  const data=raw.toString('utf8').slice(1);
  const headers=fs.readFileSync(path.join(__dirname,'feedback.csv'),'utf8').trim().split(',');
  assert.equal(data.split('\r\n')[0],headers.map(s=>'"'+s+'"').join(','));
  assert.ok(data.includes('"\'  \u200b=1+2"'));
  assert.ok(data.endsWith('"换行，""引号""\n下一行,测试"\r\n'));
  for(const sample of ['=1',' +2','-3','@abc','\t1','\n4','\u200b=5','＝1']){
    assert.equal(await page.evaluate(s=>csvCell(s),sample),'"\''+sample+'"');
  }
  await file.delete();
  page.once('dialog', d=>d.accept());
  await page.click('#clear');
  assert.equal(await page.inputValue('[name=建议]'),'');
  await page.fill('[name=建议]','清空测试');
  await page.reload();
  assert.equal(await page.inputValue('[name=建议]'),'');
  assert.deepEqual(errors,[]);
  await page.close();
  console.log('Passed',width);
}
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true});
 try { for(const width of [320,390,1280]) await check(browser,width); }
 finally { await browser.close(); }
})().catch(err=>{console.error(err);process.exitCode=1;});
