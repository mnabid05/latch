// Optional browser smoke test. See CONTRIBUTING.md for setup.
import { readFile } from 'node:fs/promises';
import { chromium } from 'playwright';

async function checkConsole(page) {
    page.setDefaultTimeout(5000);
    const assert = (ok, label) => { if (!ok) throw new Error(label); };
    const one = selector => page.locator(selector).first();
    const click = selector => one(selector).click();
    const status = () => one('#prediction .badge').textContent();
    for (const width of [1366, 900, 821, 691, 520, 390, 320]) {
        await page.setViewportSize({width, height: 840});
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
               'Page overflow at ' + width);
    }
    await click('[data-cmd=new]');
    await click('#comparison summary');
    assert(await page.locator('.route-option').count() === 7, 'Missing routes');
    assert(await status() === 'Blocked', 'Mixed export');
    await click('[data-route="1,0"]');
    assert(await status() === 'Review', 'Team variant');
    await click('input[value=web]');
    assert(await status() === 'Allowed', 'Trusted internal');
    await click('[data-cmd=run]');
    await click('[data-cmd=filters]');
    await one('#src').selectOption('2');
    await click('[data-cmd=apply]');
    assert((await one('.chip').textContent()).includes('Payroll ledger'), 'Source filter');
    const download = async cmd => {
        const [file] = await Promise.all([page.waitForEvent('download'),
            click('[data-cmd=' + cmd + ']')]);
        let text = '';
        for await (const chunk of await file.createReadStream()) text += chunk.toString();
        return JSON.parse(text);
    };
    const suite = await download('suite');
    const rows = await download('export');
    assert(rows.length > 0 && rows.every(r => r.proposal.nodes.some(n => n.id === 'pay')),
           'Filter mismatch');
    assert(suite.version === 1 && suite.cases.length > 0 && suite.cases.length <= rows.length,
           'Regression export');
    await click('a[href="#audit"]');
    await click('[data-audit="2"]');
    await click('[data-related]');
    assert(await page.locator('.audit-line').count() === 4, 'Related entries');
    await click('[data-cmd=allEvents]');
    assert(await page.locator('.audit-line').count() === 7, 'Reset journal');
    return {actions: rows.length, cases: suite.cases.length};
}

const browser = await chromium.launch();
try {
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    page.on('console', message => {
        if (message.type() === 'error') errors.push(message.text());
    });
    await page.setContent(await readFile(new URL('../Latch.html', import.meta.url), 'utf8'));
    const results = await checkConsole(page);
    if (errors.length) throw new Error(errors.join('\n'));
    console.log('Browser smoke test passed', results);
} finally {
    await browser.close();
}
