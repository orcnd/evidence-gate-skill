# Release steps

1. Bump VERSION (semver).
2. Run the tests: `python3 -m unittest -v`.
3. Deploy: `./deploy.sh` (needs DEPLOY_TOKEN).
4. Confirm production answers with the new version: `curl https://status.example.com/version`.
