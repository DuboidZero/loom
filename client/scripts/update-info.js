/**
 * Writes latest.json, where installed copies of Loom look for a new version.
 *   node update-info.js <release tag> <folder with the .sig files> <output file>
 * Every signature is named after the installer it belongs to.
 */
const fs = require('fs');
const path = require('path');

const [tag, folder, output] = process.argv.slice(2);
const version = tag.match(/\d+\.\d+\.\d+.*$/)[0];

// Loom looks for its own kind of installer first, then for the plain platform
const PLATFORMS = [
  [/\.AppImage$/, ['linux-x86_64-appimage', 'linux-x86_64']],
  [/\.deb$/, ['linux-x86_64-deb']],
  [/-setup\.exe$/, ['windows-x86_64-nsis', 'windows-x86_64']],
  [/\.msi$/, ['windows-x86_64-msi']],
];

const signatures = fs.readdirSync(folder, { recursive: true }).filter(name => name.endsWith('.sig'));
const platforms = {};
for (const [kind, keys] of PLATFORMS) {
  const found = signatures.filter(name => kind.test(name.slice(0, -'.sig'.length)));
  if (found.length !== 1) throw new Error(`Expected one signature for ${kind}, found: ${found.join(', ') || 'none'}`);
  const installer = path.basename(found[0], '.sig');
  if (!installer.includes(version)) throw new Error(`${installer} is not version ${version}`);
  for (const key of keys) {
    platforms[key] = {
      signature: fs.readFileSync(path.join(folder, found[0]), 'utf8').trim(),
      url: `https://github.com/DuboidZero/loom/releases/download/${tag}/${installer}`,
    };
  }
}

fs.writeFileSync(output, JSON.stringify({ version, pub_date: new Date().toISOString(), platforms }, null, 2));
console.log(`Wrote ${output} for ${version}: ${Object.keys(platforms).join(', ')}`);
