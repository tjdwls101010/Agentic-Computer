const { app, BrowserWindow } = require('electron');
const fs = require('fs');
const log = line => fs.appendFileSync(process.env.TESTBED_LOG, line + '\n');
app.whenReady().then(() => {
  app.on('browser-window-focus', () => log('active'));
  const window = new BrowserWindow({ width: 420, height: 420, x: 60, y: 560, show: false, title: '일렉트론 시험' });
  window.webContents.on('console-message', event => { if (event.level === 'info') log(event.message); });
  window.once('ready-to-show', () => window.showInactive());
  window.loadFile('index.html');
});
