import fs from 'node:fs';
import path from 'node:path';

const baseUrl = process.env.AK_OS_BASE_URL ?? 'http://127.0.0.1:3000';
const workspace = process.env.AK_OS_WORKSPACE ?? 'ak-world';
const navPath = path.join(process.cwd(), 'apps/web/lib/navigation.tsx');
const nav = fs.readFileSync(navPath, 'utf8');
const routeRegex = /\{\s*label:\s*"([^"]+)"\s*,\s*href:\s*"([^"]+)"/g;
const routes = [...nav.matchAll(routeRegex)].map((match) => ({ label: match[1], href: match[2] }));
const failures = [];

for (const [index, route] of routes.entries()) {
  const url = `${baseUrl}/app/${workspace}${route.href}`;
  try {
    const response = await fetch(url, { redirect: 'manual', signal: AbortSignal.timeout(30_000) });
    const ok = response.status === 200;
    console.log(`${String(index + 1).padStart(2, '0')} ${response.status} ${route.label} ${route.href}`);
    if (!ok) failures.push(`${route.label}: HTTP ${response.status}`);
  } catch (error) {
    failures.push(`${route.label}: ${error instanceof Error ? error.message : String(error)}`);
    console.log(`${String(index + 1).padStart(2, '0')} ERR ${route.label} ${route.href}`);
  }
}

if (failures.length) {
  console.error(`Route smoke test failed (${failures.length}/${routes.length}).`);
  for (const failure of failures) console.error(`FAIL: ${failure}`);
  process.exit(1);
}

console.log(`Route smoke test: PASS (${routes.length}/${routes.length})`);
