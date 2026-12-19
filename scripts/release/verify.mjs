// Host-side promotion gate shared by isolated Compose and future GitOps tooling.
import { execFileSync, spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const repository = 'KenCir/personal-desk';
const source = 'https://github.com/' + repository;
const roles = ['web', 'worker', 'maintenance', 'postgres'];
const digestPattern = /^sha256:[a-f0-9]{64}$/;
const execute = (cmd, args) =>
  execFileSync(cmd, args, { encoding: 'utf8', timeout: 60000, stdio: ['ignore', 'pipe', 'pipe'] });

export function readRelease(contents, sha) {
  if (!/^[a-f0-9]{40}$/.test(sha)) throw new Error('invalid_commit');
  const lines = contents.trimEnd().split(/\r?\n/);
  const fields = Object.fromEntries(lines.map((line) => line.split('=')));
  const expectedKeys = ['RELEASE_TAG', ...roles.map((role) => role.toUpperCase() + '_DIGEST')];
  if (
    lines.length !== expectedKeys.length ||
    fields.RELEASE_TAG !== 'sha-' + sha ||
    !lines.every((line) => expectedKeys.some((key) => line === key + '=' + fields[key])) ||
    !expectedKeys.slice(1).every((key) => digestPattern.test(fields[key] ?? ''))
  )
    throw new Error('invalid_release_artifact');
  return fields;
}

export function verifyRun(run, sha) {
  if (
    run.path !== '.github/workflows/publish.yml' ||
    run.event !== 'workflow_run' ||
    run.status !== 'completed' ||
    run.conclusion !== 'success' ||
    run.head_branch !== 'main' ||
    run.head_sha !== sha ||
    run.head_repository?.full_name !== repository ||
    run.repository?.full_name !== repository
  )
    throw new Error('successful_main_publish_required');
}

export function verifyImages(fields, sha, inspect) {
  for (const role of roles) {
    const repo = 'ghcr.io/kencir/personal-desk-' + role;
    const raw = inspect(['--raw', repo + ':' + fields.RELEASE_TAG]);
    if (
      'sha256:' + createHash('sha256').update(raw).digest('hex') !==
      fields[role.toUpperCase() + '_DIGEST']
    )
      throw new Error(role + '_digest_mismatch');
    const index = JSON.parse(raw);
    if (
      index.mediaType !== 'application/vnd.oci.image.index.v1+json' ||
      index.annotations?.['org.opencontainers.image.revision'] !== sha ||
      index.manifests?.length !== 2
    )
      throw new Error(role + '_invalid_index');
    for (const arch of ['amd64', 'arm64']) {
      const child = index.manifests.find(
        (item) => item.platform?.os === 'linux' && item.platform.architecture === arch,
      );
      if (!child || !digestPattern.test(child.digest)) throw new Error(role + '_invalid_platform');
      const image = JSON.parse(inspect(['--format', '{{json .Image}}', repo + '@' + child.digest]));
      if (
        image.os !== 'linux' ||
        image.architecture !== arch ||
        image.config?.Labels?.['org.opencontainers.image.revision'] !== sha ||
        image.config?.Labels?.['org.opencontainers.image.source'] !== source
      )
        throw new Error(role + '_invalid_image');
    }
  }
}

export function verifiedRelease(runId, sha) {
  if (!/^[1-9][0-9]*$/.test(runId ?? '') || !/^[a-f0-9]{40}$/.test(sha ?? ''))
    throw new Error('publish_run_and_commit_required');
  const run = JSON.parse(execute('gh', ['api', 'repos/' + repository + '/actions/runs/' + runId]));
  verifyRun(run, sha);
  const directory = mkdtempSync(join(tmpdir(), 'desk-release-'));
  try {
    execute('gh', [
      'run',
      'download',
      runId,
      '--repo',
      repository,
      '--name',
      'release-' + sha,
      '--dir',
      directory,
    ]);
    const fields = readRelease(readFileSync(join(directory, 'release.env'), 'utf8'), sha);
    verifyImages(fields, sha, (args) =>
      execute('docker', ['buildx', 'imagetools', 'inspect', ...args]),
    );
    return fields;
  } finally {
    rmSync(directory, { recursive: true, force: true });
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  try {
    const [run, sha, ...extra] = process.argv.slice(2);
    if (extra.length && (extra[0] !== '--' || !extra[1])) throw new Error('invalid_command');
    const fields = { ...verifiedRelease(run, sha), DESK_PUBLISH_RUN: run };
    if (extra.length) {
      const child = spawnSync(extra[1], extra.slice(2), {
        stdio: 'inherit',
        env: { ...process.env, ...fields },
      });
      process.exitCode = child.status ?? 1;
    } else {
      for (const [key, value] of Object.entries(fields)) console.log(key + '=' + value);
    }
  } catch (error) {
    console.error(
      'Release verification failed:',
      error.status !== undefined ? 'registry_or_github_lookup_failed' : error.message,
    );
    process.exitCode = 1;
  }
}
