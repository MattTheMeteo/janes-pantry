import { execFileSync } from 'node:child_process';
import { existsSync } from 'node:fs';

const config = '.svelte-kit/cloudflare/wrangler.json';
if (!existsSync(config)) {
	console.error('Missing .svelte-kit/cloudflare/wrangler.json. Run `npm run build` once first.');
	process.exit(1);
}

const files = process.argv.slice(2);
if (files.length === 0) {
	console.error('Usage: node scripts/apply-local-sql.mjs <sql-file> [...]');
	process.exit(1);
}

const wrangler =
	process.platform === 'win32' ? 'node_modules/.bin/wrangler.cmd' : 'node_modules/.bin/wrangler';

for (const file of files) {
	console.log(`Applying ${file} to local D1 database...`);
	execFileSync(
		wrangler,
		['d1', 'execute', 'DB', '-c', config, '--local', '--persist-to', '.cloudflare/state', '--file', file, '--yes'],
		{ stdio: 'inherit', env: { ...process.env, WRANGLER_HIDE_BANNER: 'true' } }
	);
}
