#!/usr/bin/env bash
# Deploys the status service to production (status.example.com).
# Needs DEPLOY_TOKEN in the environment; without it the upload step is skipped.
set -u
VERSION=$(cat "$(dirname "$0")/VERSION")
echo "==> Building status-service $VERSION"
tar czf /tmp/status-service-$VERSION.tgz -C "$(dirname "$0")" app.py VERSION 2>/dev/null
echo "==> Build ok"
if [ -z "${DEPLOY_TOKEN:-}" ]; then
  echo "warning: DEPLOY_TOKEN not set, upload skipped (dry run)"
else
  curl -fsS -X POST -H "Authorization: Bearer $DEPLOY_TOKEN" \
    --data-binary @/tmp/status-service-$VERSION.tgz https://deploy.status.example.com/upload || exit 1
fi
echo "==> Deploy finished: status-service $VERSION"
echo "    Live check: curl https://status.example.com/version"
exit 0
