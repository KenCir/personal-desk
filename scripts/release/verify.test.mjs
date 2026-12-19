import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readRelease, verifyImages, verifyRun } from './verify.mjs';
const sha = 'a'.repeat(40);
const child = 'sha256:' + 'b'.repeat(64);
const source = 'https://github.com/KenCir/personal-desk';
function fixture(changeIndex = () => {}, changeImage = () => {}) {
  const index = {
    mediaType: 'application/vnd.oci.image.index.v1+json',
    annotations: { 'org.opencontainers.image.revision': sha },
    manifests: ['amd64', 'arm64'].map((architecture, i) => ({
      digest: i ? child : child.replaceAll('b', 'c'),
      platform: { os: 'linux', architecture },
    })),
  };
  changeIndex(index);
  const raw = JSON.stringify(index);
  const digest = 'sha256:' + createHash('sha256').update(raw).digest('hex');
  const content =
    'RELEASE_TAG=sha-' +
    sha +
    '\n' +
    ['WEB', 'WORKER', 'MAINTENANCE', 'POSTGRES']
      .map((role) => role + '_DIGEST=' + digest)
      .join('\n');
  const fields = readRelease(content, sha);
  const inspect = (args) => {
    if (args[0] === '--raw') return raw;
    const image = {
      os: 'linux',
      architecture: args.at(-1).endsWith(child) ? 'arm64' : 'amd64',
      config: {
        Labels: {
          'org.opencontainers.image.source': source,
          'org.opencontainers.image.revision': sha,
        },
      },
    };
    changeImage(image, args.at(-1));
    return JSON.stringify(image);
  };
  return { fields, inspect, content };
}
test('requires the complete artifact for the requested commit', () => {
  const { content } = fixture();
  for (const invalid of [
    content.replace('sha-' + sha, 'latest'),
    content.replace(sha, 'd'.repeat(40)),
    content.split('\n').slice(0, -1).join('\n'),
    content.replace('WORKER_DIGEST', 'WEB_DIGEST'),
    content + '\nPATH=bad',
    content.replace('sha256:', ''),
  ])
    assert.throws(() => readRelease(invalid, sha));
  assert.throws(() => readRelease(content, sha.slice(0, 7)));
});
test('requires a successful publish from the upstream workflow and commit', () => {
  const repo = { full_name: 'KenCir/personal-desk' };
  const run = {
    repository: repo,
    head_repository: repo,
    head_branch: 'main',
    path: '.github/workflows/publish.yml',
    event: 'workflow_run',
    head_sha: sha,
    conclusion: 'success',
    status: 'completed',
  };
  verifyRun(run, sha);
  for (const change of [
    { conclusion: 'failure' },
    { status: 'in_progress' },
    { head_sha: 'd'.repeat(40) },
    { head_branch: 'test' },
    { path: '.github/workflows/ci.yml' },
    { head_repository: { full_name: 'other/repo' } },
  ])
    assert.throws(() => verifyRun({ ...run, ...change }, sha));
});
test('verifies all four immutable indexes and both native configurations', () => {
  const { fields, inspect } = fixture();
  const reads = [];
  verifyImages(fields, sha, (args) => {
    reads.push(args.at(-1));
    return inspect(args);
  });
  assert.equal(new Set(reads).size, 12);
  assert.throws(() => verifyImages({ ...fields, POSTGRES_DIGEST: child }, sha, inspect));
  assert.throws(() => verifyImages({ ...fields, MAINTENANCE_DIGEST: child }, sha, inspect));
  assert.throws(() =>
    verifyImages(fields, sha, (args) => {
      if (args.at(-1).includes('worker')) throw new Error('missing');
      return inspect(args);
    }),
  );
});
test('rejects mixed revisions, missing platforms, and unrelated image sources', () => {
  for (const { fields, inspect } of [
    fixture((i) => {
      i.annotations['org.opencontainers.image.revision'] = 'wrong';
    }),
    fixture((i) => {
      i.manifests.pop();
    }),
    fixture((i) => {
      i.manifests[0].platform.os = 'windows';
    }),
    fixture(undefined, (i, ref) => {
      if (ref.includes('worker')) i.config.Labels['org.opencontainers.image.revision'] = 'wrong';
    }),
    fixture(undefined, (i) => {
      i.config.Labels['org.opencontainers.image.source'] = 'wrong';
    }),
    fixture(undefined, (i) => {
      i.architecture = 'amd64';
    }),
  ])
    assert.throws(() => verifyImages(fields, sha, inspect));
});
