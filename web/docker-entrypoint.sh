#!/bin/sh
set -eu
node scripts/database.mjs
exec node node_modules/next/dist/bin/next start -H 0.0.0.0 -p 3000
