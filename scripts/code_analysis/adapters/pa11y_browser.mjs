import { writeFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { createServer } from 'node:net';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const [address, dependencies, chrome, output] = process.argv.slice(2);
const target = new URL(address);
if (target.protocol !== 'http:' || target.hostname !== '127.0.0.1' || !target.port
    || target.username || target.password || target.pathname !== '/' || target.search || target.hash) {
  throw new Error('Pa11y requires the reviewed loopback preview');
}
const require = createRequire(resolve(dependencies, 'package.json'));
const { default: pa11y } = await import(pathToFileURL(require.resolve('pa11y')));
const { default: puppeteer } = await import(pathToFileURL(require.resolve('puppeteer')));

const denyProxy = createServer(socket => socket.destroy());
await new Promise((resolve, reject) => {
  denyProxy.once('error', reject);
  denyProxy.listen(0, '127.0.0.1', resolve);
});
let browser;
try {
  browser = await puppeteer.launch({
    executablePath: chrome,
    headless: true,
    args: [
      '--no-sandbox', '--disable-dev-shm-usage', '--disable-background-networking',
      `--proxy-server=http://127.0.0.1:${denyProxy.address().port}`,
      `--proxy-bypass-list=<-loopback>;127.0.0.1:${target.port}`,
    ],
  });
  const page = await browser.newPage();
  await page.setBypassServiceWorker(true);
  await page.setRequestInterception(true);
  page.on('request', request => {
    const url = new URL(request.url());
    if (url.origin === target.origin || url.protocol === 'data:') {
      void request.continue();
    } else {
      void request.abort();
    }
  });
  const result = await pa11y(target.href, {
    browser, page, standard: 'WCAG2AA', runners: ['htmlcs'], includeWarnings: true, timeout: 45_000,
  });
  if (new URL(page.url()).origin !== target.origin || !Array.isArray(result.issues) || result.issues.length > 2000) {
    throw new Error('Pa11y returned incomplete or out-of-scope evidence');
  }
  const issues = result.issues.map(({ code, type }) => {
    if (typeof code !== 'string' || !/^[A-Za-z0-9_.-]{1,200}$/.test(code)
        || !['error', 'warning'].includes(type)) {
      throw new Error('Pa11y returned an invalid accessibility issue');
    }
    return { code, type };
  });
  await writeFile(output, JSON.stringify(issues), 'utf8');
} finally {
  try {
    await browser?.close();
  } finally {
    denyProxy.close();
  }
}
