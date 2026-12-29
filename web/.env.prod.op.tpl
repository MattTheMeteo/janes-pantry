# 1Password secret references for production Cloudflare Worker deploy.
# Safe to commit (contains no secrets). Used by `npm run deploy:op` via `op inject`.
WORKER_TOKEN={{ op://Green Shoots/janes-pantry-ocr-worker/worker_token }}
CLERK_PUBLISHABLE_KEY={{ op://Green Shoots/janes-pantry-prod-clerk/clerk_publishable_key }}
CLERK_SECRET_KEY={{ op://Green Shoots/janes-pantry-prod-clerk/clerk_secret_key }}
