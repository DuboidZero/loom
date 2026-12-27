// Puts the source viewer's editor into the app, so it works without internet.
// By default @monaco-editor/react downloads it from a CDN.
const fs = require('fs');
const path = require('path');

const from = path.join(path.dirname(require.resolve('monaco-editor/package.json')), 'min', 'vs');
const to = path.join(__dirname, '..', 'public', 'monaco', 'vs');

fs.rmSync(to, { recursive: true, force: true });
fs.cpSync(from, to, { recursive: true });
console.log(`Copied the editor to ${to}`);
