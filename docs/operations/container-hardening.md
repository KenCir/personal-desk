# コンテナの更新とリリース判定（2026-12-10）

> **2026-12-19 更新**　以下は 12 月 10 日時点の検証記録。現在は [PostgreSQL の共通 Dockerfile](../../docker/postgres/Dockerfile) で公式イメージの digest を固定し、krb5-libs の修正版を要求する。BusyBox の修正版が両 CPU に揃わないため、BusyBox を削除し、起動に必要なシェルとコマンドを個別に導入する。開発・E2E とも同じ Dockerfile を使う。Publish は PostgreSQL を含む 4 イメージ、計 8 child を検査し、4 つの index digest を [リリース検証](production.md) の対象にする。

既存のアプリケーション修復を含むローカル候補を Node 26.15.0 と Debian 13 に更新した。修正版を配布している重大 OS 脆弱性は解消した。GHCR のリリース digest を確定するのは、別途承認された push 後に、同一コミットの CI と Publish が成功した時点となる。

開始時の main、HEAD、origin/main、リモート main はすべて `f1f03ca7868244dd78d7731511e73e5f3a14bc60`。PR #38 の Next.js 更新を含む前回の未コミット修復の上で作業した。[前回の修復と k3s 受入条件](review-remediation.md)

## 採用したイメージ

| 公式タグ                              | マルチアーキテクチャ index digest                                         | amd64 / arm64 圧縮レイヤー合計（MB） |
| ------------------------------------- | ------------------------------------------------------------------------- | ------------------------------------ |
| node:26.15.0-bookworm-slim（比較）    | `sha256:4a5807762790d6e489c993634938788d597859e636be4c5219f4f3690119ba2f` | 85.2 / 84.6                          |
| **node:26.15.0-trixie-slim**（3役割） | `sha256:d1bc497dd8ceb2b022365a924f667bca16d1cfe64079911ede70f426a8346818` | 89.8 / 90.0                          |
| **postgres:18.7-alpine3.25**          | `sha256:28d7b78a525431923d3d0131e6c35b0daea76c6f05d764fecfadc72f6203e607` | 123.0 / 120.8                        |

Docker Hub API から index と両 child の manifest を取得し、応答ヘッダーと本文の SHA-256 を照合した。Node 26.15.0 は 12月7日のセキュリティリリース。26 系は Active LTS で、サポート終了予定は 2029年4月30日。[Node 公式リリース](https://nodejs.org/en/blog/release/v26.15.0)・[サポート日程](https://github.com/nodejs/Release/blob/main/schedule.json)・[Node 公式イメージ](https://github.com/docker-library/official-images/blob/master/library/node)・[PostgreSQL 公式イメージ](https://github.com/docker-library/official-images/blob/master/library/postgres)

Bookworm は LTS 期間で、amd64 と arm64 は 2028年6月まで対象。Trixie は 2028年8月まで通常のセキュリティサポート、その後 2030年6月まで LTS 予定。Trixie には util-linux と SQLite の未修正 High が多い。後述の起動経路を確認した上で、Node 26 の保守期間をカバーできる Debian 系列と、両 CPU の GNU 版 SWC・Sharp を従来どおり使えることを優先した。Alpine への Node 移行は musl 用バイナリの別検証を伴う。Maintenance は同じ glibc ベースで Drizzle CLI を実行する。[Bookworm](https://www.debian.org/releases/bookworm/)・[Trixie](https://www.debian.org/releases/trixie/)・[公式 Node イメージのバリアント](https://github.com/nodejs/docker-node#image-variants)

## 修復前後の OS 監査

Trivy 0.77.0、DB 更新 **2026-12-10 01:14:34 UTC**。1行は1イメージ内のバイナリパッケージと Advisory の組。Medium は Moderate 相当。同一 CVE が複数の Debian バイナリに現れる。比較対象の公式ベースはタグ取得直後、最終候補は apt 更新と不要パッケージの削除後。旧公開と修復直前は同じ版・同じ DB の保存原票を用いた。[全件の版・修正版・ディストリビューション判定・検出対象](container-advisories.tsv)

| 対象（各イメージあたり）                          | CPU      | Critical |   High | Medium |    Low | Unknown | 修正版あり（うち High） |
| ------------------------------------------------- | -------- | -------: | -----: | -----: | -----: | ------: | ----------------------: |
| 旧公開の3役割                                     | 両方     |        1 |     26 |    120 |    101 |      17 |                54（18） |
| 修復直前の3役割                                   | arm64    |        1 |     24 |    120 |    101 |      16 |                51（16） |
| 26.15.0 Bookworm Slim                             | 両方     |        1 |     24 |    120 |    101 |      16 |                51（16） |
| 26.15.0 Trixie Slim                               | 両方     |        0 |     49 |     70 |     73 |      17 |                 19（3） |
| **最終 Web・Worker・Maintenance**                 | **両方** |    **0** | **46** | **60** | **64** |  **17** |                   **0** |
| ローカルに残っていた旧 postgres:18-alpine（18.1） | arm64    |        2 |     58 |     44 |     45 |       0 |               149（58） |
| **公式 PostgreSQL 18.7**                          | **両方** |    **0** |  **0** |  **0** |  **0** |   **0** |                   **0** |

Trixie の High 3行は libc6・libc-bin の CVE-2026-136270（2.41-12+deb13u5 → u6）と libzstd1 の CVE-2026-124851（1.5.7+dfsg-1 → +deb13u1）。Bookworm 候補で修正可能だった High はこの2件と CVE-2025-6020、CVE-2026-53613、CVE-2026-85091。旧 Critical の CVE-2023-45853 は Debian によれば Bookworm の zlib から脆弱な contrib/minizip をビルドしていない。Trixie の zlib は修正済み。Trivy 原票を保持し、例外を追加していない。[glibc](https://security-tracker.debian.org/tracker/CVE-2026-136270)・[zstd](https://security-tracker.debian.org/tracker/CVE-2026-124851)・[MiniZip のパッケージ別判定](https://security-tracker.debian.org/tracker/CVE-2023-45853)

残存 High は **11 CVE・46行**。すべて Trixie の修正版欄が空欄で、Debian Tracker は open。影響評価は配布イメージの通常の起動経路と fixture 検証を対象にした。

| CVE                                                      | 機能と影響範囲                                                                                                                                                                                                              | 対応                                                                                                                                                                                              |
| -------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| CVE-2026-76642、78408、78409、78410（いずれも CVE-2026） | util-linux の mount helper・bind mount・nsenter の cgroup 操作。mount と nsenter はイメージに存在する。通常の3役割はどちらも起動せず、fstab にアプリ用エントリもない。特権での保守シェルや mount 権限の追加は前提を変える。 | Debian が point update 対象として追跡。k3s でも特権コンテナ、ホストの名前空間、SYS_ADMIN を避け、権限昇格禁止を受入時に確認。[Debian](https://security-tracker.debian.org/tracker/CVE-2026-78408) |
| CVE-2026-119373、119374、119379（いずれも CVE-2026）     | SQLite の FTS5 と session changeset の処理。libsqlite3-0 は liblastlog2-2 の依存。Web・Worker・Migration の DB は PostgreSQL。外部から SQLite ファイルや changeset を受け付ける機能は見当たらない。                         | OS ライブラリを使う機能の追加時に再評価。Node や外部モジュールに静的に同梱された SQLite は OS 監査の範囲外。[Debian](https://security-tracker.debian.org/tracker/CVE-2026-119374)                 |
| CVE-2025-69720                                           | ncurses の infocmp は存在する。端末定義を外部入力から解析するアプリ経路は見当たらない。                                                                                                                                     | 端末保守ツールの利用時に入力元を限定し、Debian 更新を追跡。[Debian](https://security-tracker.debian.org/tracker/CVE-2025-69720)                                                                   |
| CVE-2026-16742                                           | libsystemd0 が検出対象。対象機能は systemd-homed のログインユーザー管理。3役割に homed デーモンはない。                                                                                                                     | デーモン追加時に再評価。[Debian](https://security-tracker.debian.org/tracker/CVE-2026-16742)                                                                                                      |
| CVE-2026-54369                                           | libacl の pathname API によるシンボリックリンク追跡。外部入力で ACL を操作する機能は見当たらない。共有書込 mount を使う特権処理では影響が変わる。                                                                           | k3s の Secret は役割別の読取専用 mount とし、ACL を扱う Job を追加する際は再評価。[Debian](https://security-tracker.debian.org/tracker/CVE-2026-54369)                                            |
| CVE-2026-9538                                            | perl-base に対応する報告。対象の Archive::Tar は候補の標準 Perl でロードできず、Backup / Restore は pg_dump / pg_restore を使う。                                                                                           | Debian は修正を延期。Perl モジュールを追加した際は再評価。[Debian](https://security-tracker.debian.org/tracker/CVE-2026-9538)                                                                     |

Medium 以下を含む187行・89 Advisoryには Debian の backport、延期、他ベンダー由来の severity が混在する。明細の空の修正版はその系列で Trivy が示す配布版がないことを表す。個別に未到達を立証していない項目は未解決として再監査する。[Debian Security Tracker](https://security-tracker.debian.org/tracker/)・[Trivy の severity 選択](https://trivy.dev/docs/v0.77/guide/scanner/vulnerability/#severity-selection)

旧ローカルタグの PostgreSQL 18.1 / Alpine 3.23.3（index `sha256:4eb15de8e7b692c02427a2df278d18eb89422a534e428efb6d43c968250334d4`）も今回の DB で実測した。この値は手元に残っていた arm64 の観測であり、他環境の配備履歴は不明。PostgreSQL は公式 Alpine 系列を維持した。両 CPU で apk 53パッケージを識別。Trivy には Alpine 3.25 の EOL 表がない旨の警告が出たため、公式 main/community SecDB の修正版とインストール版を各 CPU の apk で232組比較し、修正版より古い組は0だった。公式 3.25 のサポート期限は 2028年11月1日。ソースから組み込まれた PostgreSQL 本体の更新は公式18系タグとリリースノートでも追跡する。[Alpine サポート](https://alpinelinux.org/releases/)・[Alpine SecDB](https://secdb.alpinelinux.org/v3.25/)・[PostgreSQL セキュリティ](https://www.postgresql.org/support/security/)

## ビルドと依存

- すべての target は digest 固定の os-base を継承する。apt の取得エラーで停止し、UID 1000 作成済みのベースから passwd と不要な自動依存を外し、更新後に apt リストを削除する。CI と Publish のビルドは `--no-cache-filter os-base` でこの処理を毎回実行する。再ビルド時に Debian の最新版は変わり得るため、配布単位は試験済み digest とする。
- Web は standalone、Worker は本番依存と tsx、Maintenance は pnpm deploy で取り出した database パッケージ・migration とその依存を使う。最終段から npm/npx を除去。Maintenance は root のテスト依存や pnpm store を配布せず、migrate のときだけパッケージ内の `drizzle-kit migrate` を起動する。roles の SQL、Secret file loader、health probe、停止シグナル処理は既存の実装を使う。
- drizzle-kit の安定版は 0.31.11。旧 @esbuild-kit/core-utils 3.3.2 の esbuild だけを 0.18.20 から、同じ lockfile で Drizzle が既に使う 0.25.12 に更新した。対象は開発サーバーで、修正は 0.25.0 以降。旧ローダーの sync/async TypeScript 変換、同じ SQL による migration の二度実行、復元後の履歴を確認した。依存監査は known 0 / unexpected 0、本番依存も全 severity 0。旧例外を削除した。上流が旧ローダーを置き換えた際は限定 override を見直す。[esbuild Advisory](https://github.com/advisories/GHSA-67mh-4wv8-2f99)
- Renovate 45.25.3 のローカル抽出で両 Dockerfile の Node タグと index digest、両 Compose の PostgreSQL、CI のサービスイメージ、.node-version を確認した。CI と Publish は .node-version を読み、Node Dockerfile と同じ 26 系列の更新をグループ化する。@types/node は26系（lockfile 26.6.6）。CI テストが Node の実行版・型の major と PostgreSQL の3箇所の固定値を照合する。Alpine 系列の suffix 変更は別途レビューする。

## 再現と継続監査

リポジトリ直下で実行する。Docker Buildx、Compose、Python 3.11 以降、.node-version の Node、公式 Trivy 0.77.0 が必要。CI 用の Linux インストーラーは CPU ごとに配布 tar の SHA-256 を照合する。ローカル macOS arm64 tar の SHA-256 は `83a0ed9b360e31c07b9bdfed3dadea01136f83fbe3b7f6f57112b2aa033783c5`。[Trivy 配布物](https://github.com/aquasecurity/trivy/releases/tag/v0.77.0)

```sh
arch=arm64 # amd64 の場合は amd64
DOCKER_DEFAULT_PLATFORM="linux/$arch" node scripts/ci/docker.mjs
python3 -B -m unittest discover -s scripts/ci/container
python3 scripts/ci/container/scan.py "$arch" test-results/docker/images.json
```

スキャンは各 local config digest を検査して Docker save し、各 OS の全パッケージと全 severity を JSON に保存する。レジストリ入力は index の対象 child とその config のハッシュを照合する。DB は実行時に更新確認し、48時間より古い版を拒否。DB 取得失敗、OS inventory 欠落、CPU・digest・scanner 版不一致は失敗になる。全 Critical および修正版のある High が昇格を止める。例外リストは空。将来の個別審査には CVE、役割、パッケージ、導入版、理由、公式の当該 CVE ページ、期限が必要で、期限切れは検査失敗となる。[判定実装](../../scripts/ci/container/scan.py)・[例外台帳](../../.github/container-audit-exceptions.json)

PR の amd64・arm64 ネイティブ runner は4イメージを検査し、結果を7日保持する。main の Publish は検証用 stage を作り、その時点の **6 child digest と2つの PostgreSQL child** を読み直す。全件通過してから、検査済み child を使って3つの OCI index を組み立てる。成否を問わず検査原票を30日保持し、最終的な3 digest は成功 run の release.env で照合する。既存の full SHA 固定 Action、PR の contents:read、生成 fixture での検証を維持した。[CI](../../.github/workflows/ci.yml)・[Publish](../../.github/workflows/publish.yml)

公開後は稼働中とロールバック用の成功 run・revision・3 index digest と利用する PostgreSQL digest を保持し、週1回と緊急 Advisory 公表時に新しい DB で両 CPU を再監査する運用を提案する。各入力を web / worker / maintenance / postgres の4キーの JSON にまとめ、同じ scan.py に `--release-revision <40桁SHA>` を渡す。失敗時は該当 digest の新規昇格を止め、修正イメージを CI から再発行する。この定期ジョブの有効化は今後の運用作業となる。

## イメージサイズと検証済み digest

10進 MB。修復直前と最終の arm64、および最終 amd64 のサイズは Docker inspect の Size。amd64 の旧未コミット候補は未作成だったため、別に旧公開 amd64 と今回の amd64 の Trivy archive サイズを同じ指標で併記する。

| 役割        | 修復直前 arm64 → 最終 arm64（差） | 最終 amd64 | 旧公開 → 最終 amd64（archive MB） |
| ----------- | --------------------------------: | ---------: | --------------------------------: |
| web         |            307.2 → 350.6（+43.4） |      318.0 |                     291.6 → 324.3 |
| worker      |            294.4 → 337.8（+43.4） |      306.1 |                     281.0 → 313.8 |
| maintenance |          1110.0 → 381.3（-728.8） |      350.2 |                    1195.5 → 358.0 |
| postgres    |            276.6 → 310.2（+33.6） |      316.4 |                                 — |

PostgreSQL の比較元は上記の旧ローカルタグ。Web と Worker はベースの拡大と apt の更新レイヤーで増加し、Maintenance は専用の依存ツリーに絞って縮小した。

| 役割        | CPU   | 検査済み digest（アプリは local config、PostgreSQL は registry child）    |
| ----------- | ----- | ------------------------------------------------------------------------- |
| web         | amd64 | `sha256:4211096c312e68c42ac5aef6628c7f075e371236971309b9aa84dda32bd51475` |
| web         | arm64 | `sha256:bd8e4df0be948362dba6fd80f09d5a39b1d34da240e5fbd6f5e3191faa3cb133` |
| worker      | amd64 | `sha256:6e9c29fed87b4971311000010cc1325e71a157d024287959e22c28e4b1707ef1` |
| worker      | arm64 | `sha256:64308de5505786f10d431d8fd809682f58ac15ab7136a321dfd2af3eea4961c7` |
| maintenance | amd64 | `sha256:45bc4a28418b0aaf8b39d389a2b7dc2dd577bf9014f5f19bf11f81087ab31c26` |
| maintenance | arm64 | `sha256:2e3268852b7c73ee2b6e4ceb07497ed9be7c94ea86cef95861d2837471767559` |
| postgres    | amd64 | `sha256:21972f924ebcc8ab732377382b38f1c8e192ec060c4a6e52fe6f593ee9b52272` |
| postgres    | arm64 | `sha256:529fa6f100dd3362fc5b69b5202def03967083406037ab20033ad0748ac70d0a` |

## 回帰試験と引き継ぎ

| 検証                        | この作業での結果                                                                                                                                                                                                                                                      |
| --------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Node 26.15.0 / pnpm 12.16.1 | Frozen + strict peer install、strict peer 再解決 dry-run、lint、typecheck、format、production build 成功                                                                                                                                                              |
| アプリと依存                | 使い捨て PostgreSQL 18.7 を含む Vitest 129/129、Node 18/18。Mock E2E 4/4、Database E2E 2/2。Chrome を使い、空 DB と接続不能の両方を確認                                                                                                                               |
| Notion 同期・Migration      | fixture と実 PostgreSQL プロセスで incomplete 取得時の rollback、cursor 保持、archive/trash/restore、migration preflight と不正履歴の拒否、再実行時の重複防止を確認                                                                                                   |
| コンテナ                    | macOS 上の Docker Desktop で linux/arm64 ネイティブ、linux/amd64 エミュレーションの全ライフサイクル成功。SWC のロード、Sharp の PNG 処理、standalone の静的ファイル、Worker/tsx・health・SIGTERM/SIGKILL、Secret mount とログ検査、明示的な migration と roles を確認 |
| 復元                        | 両 CPU で別 Project の空 DB に復元。13テーブル、Activity/Dedup・cursor・migration 履歴の比較と非空 DB への再復元拒否が成功                                                                                                                                            |
| CI / Release                | OS policy・版整合テスト4件、2 workflow の actionlint 成功（既存 ubuntu-26.04 ラベルをツールに明示）。既存成功 run 41992844783 の3 index・6 child の照合も再実行した。今回の候補は8イメージすべて OS ゲート通過                                                        |

ローカルの Trivy 原票と DB 更新時刻は `test-results/container-scan/{amd64,arm64}/`、公式ベースの index・child とサイズ、旧 PostgreSQL の原票、回帰ログ、両 architecture の lifecycle JSON は `test-results/container-hardening/` にある。更新前のアプリ原票は `test-results/os-audit/`。これらは Git 除外で、Git に含める明細は上記の TSV にまとめた。

**次の判断** は、既存修復と今回の変更を一緒にレビューして commit / push へ進めること。Publish の条件は、そのコミットでの hosted CI、両 native runner と公開直前の全 digest の再監査が成功すること。amd64 実機、今回の GitHub Actions 実行、今回の GHCR への書き込みと registry digest の確定、本番 k3s 上の受入は未検証。k3s には3役割の同一 revision・OCI source と3 index digest を成功 run 単位で引き渡す。Web の readiness、Worker heartbeat、UID 1000 のファイル Secret、明示的な migration Job、graceful shutdown と復元試験を引き継ぐ。[k3s 受入条件](review-remediation.md)
