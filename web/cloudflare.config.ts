import { bindings, defineConfig } from 'cf/config';

export default defineConfig({
	worker: {
		name: 'janes-pantry',
		compatibilityDate: '2026-12-24',
		env: {
			DB: bindings.d1({ name: 'janes-pantry-db' }),
			BUCKET: bindings.r2({ name: 'janes-pantry-uploads' }),
			WORKER_TOKEN: bindings.secret()
		}
	}
});
