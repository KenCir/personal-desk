# 本番前レビューの修復記録（2026-12-10）

**k3s 対応の設計・実装へ進める。本番デプロイは No-Go。** アプリケーションの修復と arm64 での隔離リハーサルが完了した。OS に更新可能な High が残り、今回の差分を含む成功 Publish と、k3s 上の復元・アクセス制限の受入結果もまだない。

基準は作業開始時にローカル・GitHub で一致した main `f1f03ca7868244dd78d7731511e73e5f3a14bc60`。修復内容はその上の未コミット差分。PR #38 の head `16bd6ca6a80532a77d4f8748ea30702908cfcc7c` の lockfile 更新を取り込んでから残りを解消した。本番は新規構築で、既存サービスの停止・データ移行は不要。[基準コミット](https://github.com/KenCir/personal-desk/commit/f1f03ca7868244dd78d7731511e73e5f3a14bc60)・[Renovate PR #38](https://github.com/KenCir/personal-desk/pull/38)

## Finding と修復判断

優先順位は P1 が公開前の必須対応、P2 が誤動作・運用事故を防ぐ対応、P3 が限定された残余リスク。Severity は影響を示す。パッケージスキャナーが付けた Severity は別表に記載する。

| Finding                             | Severity / 優先 | 状態          | 修復前 → 修復後・根拠                                                                                                                                                                                                                                 |
| ----------------------------------- | --------------- | ------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 依存監査の失敗                      | High / P1       | Fixed         | main で unexpected 11。Next.js と対象の推移依存を更新し 0 件。既知例外を 8 件から 1 件に削減。                                                                                                                                                        |
| Notion の不完全な取得を成功と判定   | High / P1       | Fixed         | 終端ページで打ち切りを見逃す可能性があった。全ページで状態を検査し、不完全なら収集全体を破棄する。失敗 Run と Health を保存し、ドメイン行・Activity・成功チェックポイントを保持する。定期 Worker は停止し、修正後の再実行で回復する。                 |
| Archive・Trash・再公開              | High / P1       | Fixed         | 旧フィールドと一覧取得だけでは現役表示が残った。明示的な状態と所属を確認して Soft Delete。Full で消えた既知 ID のみを個別照会し、403・404・単なる消失は別々の Warning で既存行を保持する。404 は共有解除の可能性を含む。初見 Archive は取り込まない。 |
| 手動削除・別 Scope の復元、履歴重複 | High / P1       | Fixed         | 同期由来の削除を区別できず自動復元できなかった。Scope ごとの削除記録・Provider・外部 ID・内部 ID・削除時刻を照合する。同じ行・Slug を復元し、再実行時も履歴は同一。証跡のない過去の削除は手動確認に残す。                                             |
| Worker / CLI の Migration preflight | High / P1       | Fixed         | 既知 hash が揃うだけでは未知の追加履歴を通した。適用順（履歴 ID）、件数、各 timestamp と hash を一致させる。開始時と保存トランザクション内で検査し、不一致の `--check-db` は非ゼロ。                                                                  |
| 不完全・混在した Release の利用     | High / P1       | Fixed         | SHA タグや個別 digest の手入力に依存。成功した upstream main の Publish run、artifact、3つの index、6つの child の内容を照合して digest を渡す。隔離用管理 CLI も通常経路で migrate・roles の前に再検証する。                                         |
| Activity Cursor ID                  | Medium / P2     | Fixed         | 36文字の不正 ID が DB 層へ到達して 503 になり得た。API と DB が同じ UUID 検証を使い、リクエストを 400 で拒否。正常な Cursor は従来通り。                                                                                                              |
| 配布ディレクトリでの Restore        | High / P2       | Fixed         | 開発ツリー内のファイル名に依存した検証では配布名の不整合を検出できなかった。配布した `compose.yaml` と管理 CLI を使い、別 Project の空 DB への復元と非空 DB の拒否を確認。                                                                            |
| イメージ内 OS の監査空白            | High / P1       | Fixed（調査） | 共通ベースと最終イメージを OS パッケージ単位で調査した。検出した脆弱性への対応は次節の通り。                                                                                                                                                          |
| OS パッケージの更新                 | High / P1       | Deferred      | 候補 arm64 各イメージに修正版が提示された High が16行ある。ベース更新後、両アーキテクチャで再ビルド・再検査し、残件を判定してから本番に昇格する。                                                                                                     |
| Drizzle 開発ツールの esbuild        | Moderate / P3   | Mitigated     | 通常の Web・Worker は該当 dev server を使わない。maintenance のツールチェーンには残る。上流互換版へ更新するまで、このイメージの用途を一時的な管理コマンドに限定する。                                                                                 |
| 1万件超の自動分割                   | Medium / P2     | Deferred      | 現時点は途中結果を破棄して停止するため、対象規模によって同期が完了しない。境界と同一タイムスタンプを扱う分割取得の設計を記録した。[Notion 同期設計](../architecture/notion-sync.md)                                                                   |
| GitHub 設定・本番配置               | High / P1       | Deferred      | main の branch API は `protected:false`。リリース元の required checks / レビュー設定、未公開差分の hosted CI、本番環境での運用受入は次フェーズの担当。                                                                                                |

### 依存関係と監査

| パッケージ・主な経路                                          | 変更                         | 根拠・範囲                                                                                                                                                                                                                                              |
| ------------------------------------------------------------- | ---------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| next（Web 本番）                                              | 16.4.3 → 16.4.5              | PR #38 の差分で Next の新規7件を解消した。[Next.js Advisory](https://github.com/advisories/GHSA-7qx7-33qx-rqx2)                                                                                                                                         |
| cross-spawn（ESLint 等、管理イメージにも収載）                | 7.0.6 → 7.1.1                | Windows のプロセス起動に関する3件。Linux のイメージで当該 Windows 経路は使わないが、開発環境も考慮して 7 系を修正。[7.1.0 の修正](https://github.com/advisories/GHSA-ghv9-86vm-4v8m)・[7.1.1 の修正](https://github.com/advisories/GHSA-w3gc-668g-rf8f) |
| minimatch（TypeScript ESLint）                                | 10.2.6 → 11.0.10             | parser の対象経路だけに override。新規・既知の両方と後続の修正を反映し、従来の 3 系利用側は維持した。[修正範囲](https://github.com/advisories/GHSA-c859-jr93-m5j4)・[後続修正](https://github.com/advisories/GHSA-3924-r96c-gp9w)                       |
| vite（Vitest）、zod（開発ツール）                             | 7.3.6 → 7.3.7、4.6.5 → 4.6.6 | 既存 Baseline の Vite 5件・Zod 1件をパッチ更新で解消。[Vite](https://github.com/advisories/GHSA-587h-7wmj-h5pm)・[Zod](https://github.com/advisories/GHSA-mrhx-c7xc-m3w5)                                                                               |
| esbuild（drizzle-kit → @esbuild-kit/esm-loader → core-utils） | 0.18.20 が残存               | 修正は 0.25.0 以降。drizzle-kit 0.31.11 の旧 loader が対象で、変換に利用する。dev server に関する Moderate。互換性未確認の一律 override は適用していない。[esbuild](https://github.com/advisories/GHSA-67mh-4wv8-2f99)                                  |

`node scripts/ci/audit.mjs` は known 1 / unexpected 0、`pnpm audit --prod --json` は全 severity 0。Baseline の追加・許容範囲拡張は行わず、解消した7件を削除した。各 Actions の commit SHA、Publish workflow、Migration SQL は変更していない。詳細は [監査ポリシー](../ci.md) と [Baseline](../../.github/security-audit-baseline.json)。

## コンテナ OS の検査

以下は更新前の測定値。後続の両アーキテクチャの結果とリリース判定は[コンテナの更新記録](container-hardening.md)に記載した。

pnpm 監査の対象外である Debian パッケージを、公式配布の Trivy 0.77.0（macOS arm64、配布物 SHA-256 `83a0ed9b360e31c07b9bdfed3dadea01136f83fbe3b7f6f57112b2aa033783c5`）で検査した。脆弱性 DB は 2026-12-10 01:14:34 UTC 版に揃え、`--scanners vuln --pkg-types os --offline-scan --skip-db-update` を指定。手元で一度だけ使ったため CI 実行時間・外部権限の追加はない。継続化する場合は scanner の版・checksum と DB 更新日時を記録し、両 platform のレイヤー取得・DB キャッシュ・実行時間を計測する。[Trivy 公式配布](https://github.com/aquasecurity/trivy/releases/tag/v0.77.0)

いずれも Debian 12.15。件数は1イメージ内の **バイナリパッケージ × CVE**。同じ CVE が複数パッケージに対応する。各役割・各 platform 間でも合算しない。ネットワーク経由でレイヤーを読み切れない場合は、検証済み index の該当 child digest を pull し、保存したイメージを同じ DB・同じ scanner の `image --input` で検査する。

| 検査対象（各イメージあたり）               | 行数 | CVE 数 | Critical | High | Medium | Low | Unknown | 修正版あり | うち High |
| ------------------------------------------ | ---: | -----: | -------: | ---: | -----: | --: | ------: | ---------: | --------: |
| 共通 Node ベース arm64                     |  262 |    127 |        1 |   24 |    120 | 101 |      16 |         51 |        16 |
| 修復候補 arm64（Web、Worker、Maintenance） |  262 |    127 |        1 |   24 |    120 | 101 |      16 |         51 |        16 |
| 公開済み amd64（Web、Worker、Maintenance） |  265 |    129 |        1 |   26 |    120 | 101 |      17 |         54 |        18 |
| 公開済み arm64（Web、Worker、Maintenance） |  265 |    129 |        1 |   26 |    120 | 101 |      17 |         54 |        18 |

ローカル候補は `test-mxh6ysw7-d2c20d`、ベースは `node:26.13.0-bookworm-slim`（照会時の index `sha256:add5c17c14752c54d2f3d519ec46a3815684d41c33f198bcb09fb998f7dcbf68`）。旧公開3イメージは下記の成功 Publish の各 digest を使用した。生の JSON はローカルの `test-results/os-audit/` に出力した。

| 旧公開イメージ | 確認した index digest                                                     |
| -------------- | ------------------------------------------------------------------------- |
| Web            | `sha256:e43824430efe7028cd4ac11b7705bcdf859dee6661324d7fa2bad6e1f55da5f9` |
| Worker         | `sha256:0af0e1958096a6084b24d0ac98197033932006cec579a586e9e23a95ea9c1a40` |
| Maintenance    | `sha256:a8a60c0cebb05c71cc1352f0449ad9e28200015ed7bb35bafe5fa9878196d736` |

- Critical の CVE-2023-45853 は `zlib1g` を指す。Debian は Bookworm の zlib から該当 MiniZip をビルドしないと注記しており、候補 maintenance の dpkg 一覧にも minizip はなかった。このパッケージ経路での到達性は裏付けられず、件数は原票通り残した。同梱ライブラリ全般への除外には使わない。[Debian の判定](https://security-tracker.debian.org/tracker/CVE-2023-45853)
- High の例では、候補の libc6 が `2.36-9+deb12u14` で、Debian は CVE-2026-136270 を `2.36-9+deb12u15` で修正済み。util-linux・PAM 等の修正候補もある。各 finding を Debian のバイナリ名・版・backport・起動権限と照合し、有効期限付きの個別判断を記録する。非 root のみを理由に一括除外しない。[Debian の修正版](https://security-tracker.debian.org/tracker/CVE-2026-136270)
- Node 26.13.0 の後に 26.13.1 と 26.15.0 が security release として公開された。次のベース更新で Node の修正を含む版を選び、ネイティブ依存と両アーキテクチャを再検証する。[Node.js リリース一覧](https://nodejs.org/dist/index.json)・[26.15.0 リリースノート](https://nodejs.org/en/blog/release/v26.15.0)
- この検査で判定できるのは OS のパッケージ DB に対応する既知脆弱性。Node 本体のバイナリやネイティブモジュールに静的同梱されたライブラリ、ホストカーネル、PostgreSQL 用イメージ、k3s ノード、実際の攻撃到達性は別評価とする。

## 隔離環境での検証結果

| 検証                     | 結果・観測点                                                                                                                                                                                                                                                                                                                             |
| ------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Install・静的検査・Build | pnpm 12.16.1 で frozen/strict install と非 frozen の strict peer 再解決 dry-run が成功。Lint・Type Check・Format Check・Web production build 成功。ホスト Node 26.13.1、Docker/CI 定義は 26.13.0。                                                                                                                                       |
| Unit / Integration       | 使い捨て PostgreSQL 18 を指定した最終の Vitest 全体実行で 17 ファイル・129/129 件成功（専用 PostgreSQL テスト7件を含む）。Node テスト18件成功（監査・Secret・運用・probe・Release）。                                                                                                                                                    |
| Notion・Worker の回帰    | 初回 Full と確立後 Incremental の2ページ目で incomplete、終端の incomplete、直前のデータ・Activity・Cursor の保持、失敗 Health、再実行の回復を Fixture / PGlite で確認。Archive・Trash の削除と復元、初見・別 Scope、403/404、古い/矛盾した観測、Scheduler の打ち切りも確認。                                                            |
| PostgreSQL 18            | Migration・read smoke が成功。別接続の排他、切断・原子性・再実行時の Dedup を検証。未知の追加 Migration がある DB には CLI・Worker とも API 呼出し前に書き込みを拒否し、実 CLI の `--check-db` が非ゼロ。件数・順序・時刻・hash の異常系も回帰試験の対象。                                                                               |
| Frontend E2E             | Mock 4/4（画面遷移・Activity の絞り込みとページングを含む）、Database 2/2（空 DB・接続エラー）成功。HTTP 単体で不正 Cursor は 400、DB 呼出し0回、正常値は 200。                                                                                                                                                                          |
| Docker lifecycle         | ローカル linux/arm64 の3イメージをビルド。非 root・合成 Secret の露出検査、Worker 既定停止、Role 権限、SIGTERM/SIGKILL 中の整合性・ロック解放、停止復帰、DB 障害・Volume の保持を確認。                                                                                                                                                  |
| Backup / Restore         | 配布構成で合成データを同期し、状態変更を再送して Activity 1件のまま dump。別 Project の空 DB に復元し、13テーブル全行、非空の Activity/Dedup・Cursor、Migration 履歴を比較。二度目の非空復元を拒否。                                                                                                                                     |
| Release                  | 4件の専用 Node テストで欠落・latest・混在・不正 revision/source/platform 等を拒否。実際の成功 run で3 index・6 child を検証し、失敗 run は artifact 利用前に拒否。[成功 run](https://github.com/KenCir/personal-desk/actions/runs/41992844783)・[部分公開時の失敗 run](https://github.com/KenCir/personal-desk/actions/runs/41991565134) |

ローカルの実行記録は `test-results/review-remediation/`（129件の Vitest・Node テスト・install・本番依存監査・照合済み digest）、`test-results/docker/result.json`（lifecycle と復元）、`test-results/security-audit.json` にある。

変更箇所は [同期処理・回帰試験](../../packages/integrations/src/notion)、[定期 Worker](../../apps/worker/src)、[Activity API・入口テスト](../../apps/web/src/app/api/activity)、[共有 UUID 検査](../../packages/core/src/reader.ts)、[DB 読み取り](../../packages/database/src/queries.ts)、[release verifier とテスト](../../scripts/release)、[管理 CLI](../../scripts/docker/operations.mjs)、[配布リハーサルと Fixture](../../scripts/ci)、[Compose 定義](../../compose.prod.yaml) と env example。依存定義・lockfile・Baseline、CI のテスト呼び出し、README・設計・運用文書も更新した。

## 次フェーズの責務と本番受入条件

| 項目                       | 引き継ぐ実装・受入条件                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| -------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Release と GitOps          | アプリ repo で CI、native amd64/arm64 の lifecycle、GHCR Publish を行い、3 digest を同一成功 run に結び付ける。保護された `KenCir/k3s-infrastructure` の変更審査で verifier を実行し、承認する SHA・run ID・3つの `image@sha256:…` を一緒に記録。Argo CD はこの宣言を反映する。古い公開物やローカル候補への tag 差し替えを許可しない。                                                                                                                                 |
| 再利用するアプリ資材       | Web standalone、Worker、maintenance の OCI イメージと既存 entrypoint、migrate・roles、readiness・heartbeat を再利用する。Compose Project 名・ラベル、`docker exec/run`、ホスト bind mount・Volume の確認はホスト用管理処理。k3s 側では Job・Pod・PVC の同定と権限境界に置き換える。                                                                                                                                                                                    |
| Secret / DB 接続先         | 役割別の読み取り専用 Secret volume と `*_FILE` を使う。UID 1000、fsGroup・file mode・ローテーション後の再起動を検証する。Web は読取 URL、Worker は専用 URL と Token、maintenance Job は必要な管理資格情報だけを受け取る。現在の loader と Worker の guard は `postgres:5432/personal_desk` と固定 role を要求する。専用 namespace の Service をこの名前にするか、許可したクラスタ FQDN を両方で厳密に検証する。外部・Raspberry Pi の接続先を拒否するテストを維持する。 |
| PostgreSQL 18 / Storage    | 既存 KAGOYA k3s Master/Worker 上の適切な Worker に単一 writer の StatefulSet と専用 PVC を用意する。StorageClass・ノード制約・PV の保持方針・容量監視・ノード喪失時の復元先を確認する。Raspberry Pi DB は開発・テスト専用。                                                                                                                                                                                                                                            |
| Migration / Role Job       | Worker replicas=0 で開始。DB の readiness、検証済み maintenance digest、バックアップを確認して migrate → roles を直列 Job で実行。失敗時は後続の Argo 同期・Worker 開始を止める。修復版 Worker の `--check-db`、dry-run、単発同期を順に確認してから1 replica にする。旧スキーマへ戻す場合は別 PVC への復元リハーサルを要する。修復前イメージ自体には今回の guard が存在しないため、これ以前の digest を同期 writer の rollback 候補から除く。                          |
| Worker / Web / 通知        | Worker の incomplete 検出はプロセスを終了させる。Kubernetes の自動再起動下でも再収集を繰り返さないよう、永続的な停止状態または運用コントローラーによる停止と通知を実装・検証する。監視は最終成功・失敗 Run・水位・heartbeat を分ける。Web は Tailscale 限定 ingress とし、Tailnet 内の接続と外部からの拒否を検証する。                                                                                                                                                 |
| Resource requests / limits | Compose の上限は DB 1 CPU/768 MiB、Web 0.75 CPU/512 MiB、Worker 0.5 CPU/512 MiB。k3s ステージングで常時・ピーク使用量、maintenance / backup 並行時の空き容量、OOM・再配置を計測して requests / limits を決める。                                                                                                                                                                                                                                                       |
| Backup / 災害復旧          | pg_dump と manifest・checksum を使う非重複の Backup CronJob、暗号化したクラスタ外保管、失敗・期限超過通知を設ける。新規 PVC に restore、role 再設定、13テーブルと Migration・Watermark・Activity、Web 読み取りを確認。暫定 RPO 24h / RTO 4h を実データ相当の容量・復元時間で判定する。                                                                                                                                                                                 |

今回の検証対象はソース、fixture、使い捨て DB・Docker と読み取り専用の公開情報。実 Notion・実データ・実 Secret の取得、本番クラスタへの接続・変更、Manifest 作成、コミット・push・新規 Publish は行っていない。
