# Compose 隔離環境の Backup・Restore

対象は検証専用 Compose Project の PostgreSQL 18。Volume は `<Project>_postgres18_data`、mount 先は `/var/lib/postgresql`。本番 k3s の PV・Backup CronJob の設計は [引き継ぎ](review-remediation.md) に記載する。

## Backup

[隔離起動手順](production.md)の`DESK_COMPOSE_FILE`、`DESK_ENV_FILE`、`DESK_PROJECT`、`PROD_SECRET_DIR` と、Publish run・SHA を照合する `release` 関数を設定してから実行する。

```sh
release node scripts/docker/operations.mjs backup /secure-backups/personal-desk-YYYYMMDD.dump
```

`pg_dump -Fc`で専用DBを取得し、`pg_restore --list`でarchiveを確認する。`.dump.json`に日時、Project、server version、release、サイズ、SHA-256、Migration hashを記録する。既存ファイルを上書きしない。失敗時の途中dumpは成功したBackupではなく、manifestが揃うまで使用しない。

dumpとmanifestは一組でVPS外へ暗号化転送する。URL・Token・Mappingの暗号化保管は別に行う。現スクリプトはDB内Roleのpasswordを含むglobalsを出力しない。専用Roleは新しい資格情報で`roles`を再実行する。追加の所有者やRoleを導入した場合のみ、必要性をレビューして`pg_dumpall --globals-only`を機密物として別保管する。

初期運用目標は日次・直近7日＋週次4世代、RPO 24時間、RTO 4時間。容量と復元時間で確定する。本番では k3s の CronJob と外部転送を構成し、失敗・最終成功期限超過・Disk不足を通知する。隔離 Compose ではこのコマンドを手動で実行する。

## 隔離Restoreリハーサル

Restoreは`desk-restore-...`形式の**別Projectと空DB**に限定される。Production Projectや既存テーブルがあるDBへのRestoreはスクリプトが拒否する。`--clean`は使用しない。

```sh
export DESK_PROJECT=desk-restore-20261210
release docker compose --env-file "$DESK_ENV_FILE" -p "$DESK_PROJECT" \
  -f "${DESK_COMPOSE_FILE:?Set the distributed compose.yaml path}" up -d --wait postgres
release node scripts/docker/operations.mjs restore /secure-backups/personal-desk-YYYYMMDD.dump
release node scripts/docker/operations.mjs roles
```

復元先の Network と Volume を元の検証 Project から独立させる。復元先用に合成した Secret セットと env ファイルを使用し、初期管理 password と admin URL を一致させる。復元の確認には DB のみを起動する。

Restoreはchecksumを確認し、`pg_restore --exit-on-error --single-transaction --no-owner --no-acl`を実行、Migration hashの一致まで検査する。その後、次を別途確認する。

- 件数、UUID/Slug、FK、Unique、Enum、時刻、Soft Delete、Activity Dedup。
- Integration、sync_runs、Cursor/BaselineとMapping fingerprint。
- Web RoleでRead Query、Worker RoleでMigration preflight・dry-run。リハーサルでは実NotionではなくFixtureを使用する。
- 必要な未適用Migrationをレビューして明示実行し、rolesを再適用する。
- 実際の復元所要時間をRTOと比較する。

自動検証は`node scripts/ci/docker.mjs`。一時ProjectでFixture同期→Backup→別Project Restoreを行い、そのrunのProjectラベルとVolume名を確認してから一時Volumeだけを削除する。本番Volumeを削除するコマンドはこのRunbookに含めない。

本番は新規構築予定で、既存 Personal Desk のデータ移行やサービス停止は発生しない。Raspberry Pi の DB は開発・テスト用とする。
