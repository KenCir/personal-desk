# 配布イメージの隔離検証

Personal Desk の本番配置先は KAGOYA VPS の既存 k3s クラスタで、現在は未配置。この手順は開発端末または使い捨てホスト上の Compose リハーサルに使用する。[k3s 引き継ぎ](review-remediation.md)

## ファイルと接続先

同じコミットから `compose.prod.yaml` を配布ディレクトリの `compose.yaml` にコピーする。`scripts/docker/{provision,operations}.mjs` と `scripts/release/verify.mjs` は相対配置を保つ。既存の開発用 Compose とは別のディレクトリ・Project・Volume を用いる。ホストで Node.js、Docker Compose、Buildx、読み取り可能な GitHub CLI を用意する。

隔離用の `compose.env` と Mapping を example から作成する。`provision.mjs` は新規ディレクトリに合成 DB 資格情報を生成する。fixture Worker の実行例は `scripts/ci/docker.mjs` を使用する。Web/Worker/maintenance の接続先は `postgres:5432/personal_desk`、Role は順に `desk_web`・`desk_worker`・`personal_desk`。Node コンテナの UID 1000 と PostgreSQL の UID にそれぞれ必要な Secret だけを読み取り可能なファイルで渡す。Web の公開はホスト loopback に限る。

Secret Loaderは`*_FILE`必須、空・複数行・通常ENVとの競合を拒否する。URLは認証情報付き、host=`postgres`、port=5432、DB=`personal_desk`、query/hashなしに限定。Web Roleは`desk_web`、Workerは`desk_worker`、maintenanceは`personal_desk`。特殊文字を含むpasswordはURL-encodeする。エラーは値やファイル内容を表示しない。

## 成功したリリースの照合

運用者が選んだ同一コミットの Publish run ID と40文字 SHA を指定する。検証器は GitHub の成功した Publish から5行の artifact を取得し、GHCR の4つの index digest と8つの child の OS、architecture、source、revision を確認する。成果物の期限切れや一部のタグだけが残ったリリースは拒否する。出力した digest は将来の GitOps PR でも再利用できる。

```sh
export DESK_COMPOSE_FILE="$PWD/compose.yaml"
export DESK_ENV_FILE="$PWD/compose.env"
export DESK_PROJECT=desk-test-rehearsal
export PROD_SECRET_DIR="$PWD/secrets"
# PUBLISH_RUN と COMMIT_SHA は対象リリースを選んで設定する。
release() { node scripts/release/verify.mjs "$PUBLISH_RUN" "$COMMIT_SHA" -- "$@"; }
dc() { release docker compose --env-file "$DESK_ENV_FILE" -p "$DESK_PROJECT" -f "$DESK_COMPOSE_FILE" "$@"; }

dc config -q
dc --profile worker pull
dc up -d --wait postgres
release node scripts/docker/operations.mjs migrate
release node scripts/docker/operations.mjs roles
dc up -d --wait web
```

管理 CLI も DB 変更前に照合する。CI は自ら作成した Project と一対一の `test-<id>` ローカルイメージを使う。Publish の各 native job では試験した同じイメージに SHA タグを付ける。

PostgreSQL も同じリリースの `POSTGRES_DIGEST` で固定する。既存環境で変更する場合はバックアップと隔離復元を先に確認する。旧形式のリリースを再現する場合は、そのコミットの検証器と Compose を組にして使う。

## 検証・復元・停止

Web は `/api/health/live` と `/api/health/ready` で確認する。Worker は既定で停止、restart は no。接続・Migration 履歴の検査には次を用いる。同期の受入試験は fixture で実行し、失敗 Run と最終成功時刻も確認する。

```sh
dc run --rm --no-deps --entrypoint node worker \
  --import /app/scripts/docker/preload.mjs --import tsx \
  /app/packages/integrations/src/notion/cli.ts --check-db
```

`--check-db` は履歴の件数・順序・時刻・hash が異なると非ゼロで終了する。切り戻し時は対象イメージのこのゲートで一致を確認する。厳密照合のない修復前イメージを同期用の切り戻し先から除く。更新前は Worker を停止して dump と manifest を確保する。隔離 Project での復元・権限再設定には[復元手順](backup-restore.md)を用いる。通常停止の `dc down` は Volume を保持する。

## Health・ログ・停止

- `/api/health/live`: HTTPプロセスの応答。`/api/health/ready`: DBと必要Schema/Enumの読取確認。失敗は503、詳細やSecretを返さない。Mockではreadyにならない。
- Workerは`/tmp/worker-heartbeat.json`を更新し、probeで更新時刻・状態・PIDを検査する。長いpoll/Retry-After待ちでも生存を示す。同期成功の保証ではない。
- 同期状態は`integrations`、`sync_runs`、Cursor metadataの最終Full成功・Retry情報を別に監視する。失敗Run継続や最終成功期限超過の通知先を配置時に設定する。heartbeatだけでNotion障害を見逃さない。
- ログはstdout/stderr、json-file 10MB×3。`dc logs --tail=100 web postgres`、Workerはprofile付きで確認する。完全なenv/config・dump・Provider payloadをチケットやCI成果物へ貼らない。
- SIGTERMでWorkerはAbortControllerを通して停止し、DB TransactionとLockを解放する。猶予60秒。WebはNext standalone既存のSIGTERM処理で接続受付を止めてリクエスト完了を待つ（30秒）。DBは60秒。Webの終了時にOSが残りのDBセッションを切断する。独自signal handlerでNextのdrain処理を置き換えない。
- `unhealthy`だけでComposeは再起動しない。Worker異常時は原因・失敗Run・Lockを確認し、人が明示的に再開する。

## 障害時

DB接続不可: postgres Health・Disk・Mount・Role権限を確認。Webは503となりMockへ切り替わらない。Volumeを削除して直そうとしない。

Worker disabled: 有効化を忘れたか確認し、必要な場合だけ明示操作する。Token/Mapping/Source ID不一致は正しい設定へ修正し、dry-runで確認する。

Lock競合: 同じProviderのCLI/Worker実行を確認。正常実行中のLockを強制解除しない。強制終了後は次Runのinterrupted_sync回復と履歴を確認する。

Disk不足: ログ・Backup保持を確認し、対象を特定する。`docker volume prune`、Productionの`down -v`、既存Volumeへの別major Image起動は禁止する。
