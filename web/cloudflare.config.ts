import { bindings, defineConfig } from 'cf/config';

export default defineConfig({
	worker: {
		name: 'janes-pantry',
		domains: ['janes-pantry.com'],
		compatibilityDate: '2026-12-24',
		workersDev: false,
		previewUrls: false,
		observability: {
			enabled: true
		},
		env: {
			DB: bindings.d1({ name: 'janes-pantry-db' }),
			BUCKET: bindings.r2({ name: 'janes-pantry-uploads' }),
			WORKER_TOKEN: bindings.secret(),
			CLERK_PUBLISHABLE_KEY: bindings.secret(),
			CLERK_SECRET_KEY: bindings.secret()
		}
	}
});
