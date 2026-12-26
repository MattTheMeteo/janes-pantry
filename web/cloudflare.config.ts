import { bindings, defineConfig } from 'cf/config';

export default defineConfig({
	worker: {
		name: 'janes-pantry',
		compatibilityDate: '2026-12-24',
		env: {
			DB: bindings.d1({ name: 'janes-pantry-db' }),
			BUCKET: bindings.r2({ name: 'janes-pantry-uploads' }),
			WORKER_TOKEN: bindings.secret(),
			ACCESS_TEAM_DOMAIN: bindings.text('icy-sea-6c2e.cloudflareaccess.com'),
			ACCESS_AUD: bindings.text(
				'a12555362b272a4de2495b0e05d0dbabc5a8b27f0ed727bb9d1cbfa88a16d159'
			)
		}
	}
});
