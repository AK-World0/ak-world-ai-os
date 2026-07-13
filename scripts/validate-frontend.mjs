import fs from 'node:fs';
import path from 'node:path';

const root = process.cwd();
const navPath = path.join(root, 'apps/web/lib/navigation.tsx');
const workspaceRoot = path.join(root, 'apps/web/app/(workspace)/app/[workspace]');
const nav = fs.readFileSync(navPath, 'utf8');

const itemRegex = /\{\s*label:\s*"([^"]+)"\s*,\s*href:\s*"([^"]+)"\s*,\s*icon:\s*[A-Za-z0-9_]+(?:\s*,\s*module:\s*(\d+))?\s*\}/g;
const items = [];
for (const match of nav.matchAll(itemRegex)) {
  items.push({ label: match[1], href: match[2], module: match[3] ? Number(match[3]) : undefined });
}

const failures = [];
const warnings = [];

if (!items.length) failures.push('No navigation items could be parsed.');

const hrefCounts = new Map();
for (const item of items) hrefCounts.set(item.href, (hrefCounts.get(item.href) ?? 0) + 1);
for (const [href, count] of hrefCounts) if (count > 1) failures.push(`Duplicate navigation href: ${href}`);

const modules = items.filter((item) => item.module).map((item) => item.module);
for (let moduleNumber = 1; moduleNumber <= 24; moduleNumber += 1) {
  const count = modules.filter((number) => number === moduleNumber).length;
  if (count !== 1) failures.push(`Module ${moduleNumber} appears ${count} times in navigation; expected exactly 1.`);
}

for (const item of items) {
  const route = item.href.replace(/^\//, '');
  const page = path.join(workspaceRoot, route, 'page.tsx');
  if (!fs.existsSync(page)) failures.push(`Missing page for ${item.label}: ${item.href}`);
}

const pageFiles = [];
function walk(dir) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(full);
    else if (entry.isFile() && entry.name === 'page.tsx') pageFiles.push(full);
  }
}
walk(workspaceRoot);

for (const page of pageFiles) {
  const source = fs.readFileSync(page, 'utf8');
  if (source.includes('ModulePlaceholder')) failures.push(`Placeholder component still used: ${path.relative(root, page)}`);
  if (/<Link\b[^>]*>\s*<Button\b/s.test(source)) failures.push(`Invalid nested interactive controls: ${path.relative(root, page)}`);
  if (!source.includes('<h1') && !source.includes('<PageHeader')) warnings.push(`No obvious h1/PageHeader in source: ${path.relative(root, page)}`);
}

const requiredBoundaries = [
  'apps/web/app/(workspace)/app/[workspace]/loading.tsx',
  'apps/web/app/(workspace)/app/[workspace]/error.tsx',
  'apps/web/app/(workspace)/app/[workspace]/not-found.tsx',
  'apps/web/app/global-error.tsx'
];
for (const relative of requiredBoundaries) {
  if (!fs.existsSync(path.join(root, relative))) failures.push(`Missing resilience boundary: ${relative}`);
}

console.log(`Navigation items: ${items.length}`);
console.log(`Core numbered modules: ${modules.length}`);
console.log(`Workspace page files: ${pageFiles.length}`);
console.log(`Warnings: ${warnings.length}`);
for (const warning of warnings) console.log(`WARN: ${warning}`);

if (failures.length) {
  console.error(`Failures: ${failures.length}`);
  for (const failure of failures) console.error(`FAIL: ${failure}`);
  process.exit(1);
}

console.log('Frontend architecture validation: PASS');
