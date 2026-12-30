# UniQnA web client

Next.js 16.2.12 App Router, React 19.2.4, Auth.js credentials sessions, Prisma 7.9.1 and SQLite. Use the [root quickstart](../README.md) to create both environment files and start the private API.

Run these in web/. PowerShell users can invoke `npm.cmd` if script execution is restricted. The database URL is a local file path relative to this directory, for example `file:./dev.db`. The container uses `file:/data/app.db`.

```sh
npm ci
npm run db:init
npm run build
npm start -- -H 127.0.0.1
```

The initializer generates Prisma, creates the parent directory and file if absent, then runs migrate deploy. A second start preserves existing rows. Back up an existing SQLite database before migrating. Use `npm run dev` during local development. No hosted database is required.

## Sessions and origins

Use the exact AUTH_URL including scheme and port. Local HTTP is allowed for localhost, 127.0.0.1 and IPv6 loopback. Other origins require HTTPS. Keep AUTH_SECRET private. The Next proxy checks Host, forwarded host if present, and the Origin of writes before Auth.js. At a reverse proxy preserve the configured Host, replace forwarded headers, enforce TLS and restrict direct server access. Leave TRUSTED_PROXY_DEPTH at zero without trusted hops. Rate limits are per process. Optional Google sign-in requires a registered OAuth client and separate testing.

## Storage and deletion

Signed-in conversations store the title, questions, responses and selected snapshot evidence, linked to the owner in SQLite. A completed turn stores both messages in a transaction. The browser reloads pages ordered by time and ID. Earlier messages without a validated result require a new question. The model receives one question at a time. Guests do not create conversation rows. Do not submit sensitive information. Routine generation and rewrite logs omit prompts. Operators still need to review access logs, backups, support exports and host-model logging.

History → Delete conversation removes the owner's thread and associated messages after server confirmation. It does not erase account, session, backup or prior index data. Sign out everywhere revokes sessions. Clearing the current question only clears the active view.

Set RETENTION_DAYS to a positive number, then run `npm run retention:preview` from this directory. The read-only preview counts conversations last updated before the cutoff. No purge or automatic expiry is enabled. Approve the policy, access controls, backup treatment and deletion verification before handling student data.

## Tests

`npm test` generates the client and migrates a unique test database. The production smoke after a build is `npx playwright install chromium` followed by `node itest/smoke.mjs`. It starts private loopback servers on 19763 and 19764, uses synthetic credentials, and injects upstream and storage failures in an isolated test database. See [verification](../remediation/VERIFICATION.md) for the real model run.
