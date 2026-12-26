# Backup, Restore & Deployment Rollback Runbook — Twiggy Genie V3.0

## 1. Reproducible PostgreSQL Backup & Isolated Restore Verification

The repository includes [scripts/backup_restore.sh](../scripts/backup_restore.sh), which creates a custom-format `pg_dump` backup (`backups/twiggy_<UTC>.dump`, gitignored) and optionally verifies restoration into an isolated database (or an isolated temporary schema when running under a least-privilege DB role without `CREATEDB`), **never modifying the active `public` schema**.

```bash
# Create backup only
./scripts/backup_restore.sh

# Create backup AND verify isolated restoration + row/schema integrity
VERIFY_RESTORE=1 ./scripts/backup_restore.sh
```

### Verified Local Execution Evidence (26 Dec 2026)

- Custom dump generated cleanly (`147 KB`).
- Caught and resolved a real PostgreSQL client/server compatibility issue (`pg_dump` 17 client emitting `SET transaction_timeout = 0;` rejected by PostgreSQL 16 server during restore).
- Restored cleanly into an isolated verification schema (`public` untouched):
  - `restaurants=120`
  - `dishes=3000`
  - `alembic_version=0004_v3_0_production`
  - `users=92`
  - `orders=7`
- After restoration or process restart, active checkout previews are reconciled via `POST /api/rescue/reconcile` (Genie Rescue), automatically invalidating any expired or drifted `Confirmation` records.

## 2. Hosting Provider Managed Backups Disclosure

No managed cloud database is provisioned yet from this workspace. When deploying via `render.yaml` (`basic-256mb`) or an equivalent managed PostgreSQL provider, confirm the provider's actual configured retention schedule in its dashboard rather than assuming automated backups are enabled by default.

## 3. Deployment Rollback Procedure

Recoverable Git checkpoints are preserved as annotated tags:
- `v1.1-baseline` (`6711d34`)
- `v2.0-baseline` (`7ab40a8`)

To roll back cleanly without data loss:
1. Take a fresh `pg_dump` backup (`./scripts/backup_restore.sh`).
2. If rolling back schema from `0004_v3_0_production` to `0003_v2_0_intelligence`:
   ```bash
   .venv/bin/alembic downgrade 0003_v2_0_intelligence
   ```
3. Checkout the previous verified tag (`git checkout v2.0-baseline`) and redeploy backend + frontend containers.
4. Verify `/health` (or `/readyz`), `scripts/smoke_mcp.py`, and dataset integrity (`120` restaurants, `3,000` dishes).
