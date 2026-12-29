import { execFileSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { basename, relative, resolve } from 'node:path';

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
const env = { ...process.env, WRANGLER_HIDE_BANNER: 'true' };
const baseArgs = [
	'd1',
	'execute',
	'DB',
	'-c',
	config,
	'--local',
	'--persist-to',
	'.cloudflare/state',
	'--yes'
];

function runCommand(sql) {
	const output = execFileSync(wrangler, [...baseArgs, '--command', sql, '--json'], {
		encoding: 'utf8',
		env
	});
	const start = output.indexOf('[');
	return JSON.parse(output.slice(start));
}

function applyFile(file) {
	execFileSync(wrangler, [...baseArgs, '--file', file], { stdio: 'inherit', env });
}

const normalizedFiles = files.map((file) => ({
	file,
	normalized: relative(process.cwd(), resolve(file)).replaceAll('\\', '/')
}));
const migrations = normalizedFiles.filter(({ normalized }) => normalized.startsWith('migrations/'));
const otherFiles = normalizedFiles.filter(
	({ normalized }) => !normalized.startsWith('migrations/')
);

if (migrations.length > 0) {
	runCommand(
		`CREATE TABLE IF NOT EXISTS _migrations (
			name TEXT PRIMARY KEY,
			applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
		)`
	);
	const rows = runCommand('SELECT name FROM _migrations')[0]?.results ?? [];
	const applied = new Set(rows.map((row) => row.name));

	for (const { normalized } of migrations) {
		const name = basename(normalized);
		if (applied.has(name)) {
			console.log(`Skipping ${normalized} (already applied).`);
			continue;
		}
		console.log(`Applying ${normalized} to local D1 database...`);
		applyFile(normalized);
		const escaped = name.replaceAll("'", "''");
		runCommand(`INSERT INTO _migrations (name) VALUES ('${escaped}')`);
	}
}

for (const { normalized } of otherFiles) {
	console.log(`Applying ${normalized} to local D1 database...`);
	applyFile(normalized);
}
