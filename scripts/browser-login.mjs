#!/usr/bin/env node
// Opens a VISIBLE browser window so the OWNER can log in by hand, then saves the session (cookies and local storage).
// Gregario never sees or types a password: you do, in the window. Started by `scripts/gregario.sh browser-session login <site>`,
// which has already checked the site name, asked for confirmation and will filter the saved file down to that one site.
//
//   node scripts/browser-login.mjs --host www.example.org --out .local/browser-sessions/login-raw.json
//
// Exit codes: 0 saved, 2 wrong use, 3 the window was closed before Enter (nothing saved), 4 the browser is not installed.
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';
import readline from 'node:readline';

const args = process.argv.slice(2);
const option = (name) => {
  const i = args.indexOf(name);
  return i >= 0 ? args[i + 1] : undefined;
};
const host = option('--host');
const out = option('--out');

if (!host || !out || !/^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$/.test(host)) {
  console.error('Usage: browser-login.mjs --host <site name> --out <file>');
  process.exit(2);
}
if (!process.stdin.isTTY || !process.stdout.isTTY) {
  console.error('This needs a real terminal, where you can see the window and press Enter. The bot cannot do it.');
  process.exit(2);
}

// playwright-core comes with @playwright/mcp (same folder tree, same browser version); the browser lives in .local/browsers
const require = createRequire(path.join(process.cwd(), 'noop.js'));
let chromium;
try {
  ({ chromium } = require('playwright-core'));
} catch {
  console.error('The browser is not installed: run scripts/setup.sh first.');
  process.exit(4);
}

let browser;
try {
  browser = await chromium.launch({ headless: false });
} catch (error) {
  console.error('Could not open the browser window: ' + String(error.message || error).split('\n')[0]);
  console.error('If the browser is missing, run scripts/setup.sh.');
  process.exit(4);
}

let closed = false;
browser.on('disconnected', () => {
  closed = true;
});

const context = await browser.newContext();
const page = await context.newPage();
await page.goto('https://' + host + '/').catch(() => {
  /* the owner can type the address by hand in the window */
});

console.log('');
console.log('A browser window is open on ' + host + '.');
console.log('1. Log in there, as you always do (password, two-step code...). Do not close the window.');
console.log('2. When you see you are logged in, come back to this terminal and press Enter.');
console.log('(Ctrl+C cancels and saves nothing.)');

const rl = readline.createInterface({ input: process.stdin, output: process.stdout });
const outcome = await new Promise((resolve) => {
  rl.once('line', () => resolve('enter'));
  rl.once('close', () => resolve('cancelled'));      // Ctrl+D: nobody confirmed, so nothing is saved
  rl.once('SIGINT', () => resolve('cancelled'));     // Ctrl+C in a terminal arrives here, not as a process signal
  process.once('SIGINT', () => resolve('cancelled'));
  browser.once('disconnected', () => resolve('window-closed'));
});
rl.close();

if (outcome === 'cancelled') {
  console.error('Cancelled: nothing was saved.');
  await browser.close().catch(() => {});
  process.exit(3);
}
if (closed || outcome === 'window-closed') {
  console.error('The window was closed before you pressed Enter: nothing was saved. Run the command again.');
  process.exit(3);
}

try {
  await context.storageState({ path: out });
  fs.chmodSync(out, 0o600);
} catch (error) {
  console.error('Could not save the session: ' + String(error.message || error).split('\n')[0]);
  await browser.close().catch(() => {});
  process.exit(3);
}
await browser.close().catch(() => {});
console.log('Session captured.');
