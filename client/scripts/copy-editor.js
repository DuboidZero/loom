// Puts the source viewer's editor into the app, so it works without internet.
// By default @monaco-editor/react downloads it from a CDN.
const fs = require('fs');
const path = require('path');

const from = path.dirname(require.resolve('monaco-editor')); // its folder min/vs
const to = path.join(__dirname, '..', 'public', 'monaco', 'vs');

if (!fs.existsSync(path.join(from, 'loader.js'))) throw new Error(`There is no editor in ${from}`);
fs.rmSync(to, { recursive: true, force: true });
fs.cpSync(from, to, { recursive: true });
console.log(`Copied the editor to ${to}`);
