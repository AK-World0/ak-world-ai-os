import fs from 'node:fs';
import path from 'node:path';

const root = process.cwd();
const scanRoots = ['apps/web', 'packages/ui/src'];
const files = [];

function walk(dir) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.name === '.next' || entry.name === 'node_modules') continue;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(full);
    else if (entry.isFile() && /\.(tsx?|css)$/.test(entry.name)) files.push(full);
  }
}

for (const relative of scanRoots) walk(path.join(root, relative));

const failures = [];
for (const file of files) {
  const relative = path.relative(root, file);
  const source = fs.readFileSync(file, 'utf8');

  if (/console\.log\s*\(/.test(source)) failures.push(`${relative}: console.log is not allowed in committed frontend source.`);
  if (/href=["']#["']/.test(source)) failures.push(`${relative}: placeholder href="#" found.`);
  if (/<Link\b[^>]*>\s*<Button\b/s.test(source)) failures.push(`${relative}: Link must not wrap a Button interactive control.`);
  if (/target=["']_blank["'](?![^>]*rel=)/s.test(source)) failures.push(`${relative}: target="_blank" requires rel.`);

  for (const match of source.matchAll(/<button\b([\s\S]*?)>/g)) {
    const openingTag = match[0];
    if (!/\btype\s*=/.test(openingTag)) failures.push(`${relative}: native button is missing an explicit type.`);
  }
}

if (failures.length) {
  for (const failure of failures) console.error(`FAIL: ${failure}`);
  console.error(`Frontend static lint: FAIL (${failures.length} issue(s))`);
  process.exit(1);
}

console.log(`Frontend static lint: PASS (${files.length} source files scanned)`);
