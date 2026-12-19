// @vitest-environment node
import { expect, it, vi } from 'vitest';
const getActivities = vi.hoisted(() => vi.fn(async () => ({ items: [], nextCursor: null })));
vi.mock('@/lib/data', () => ({
  getReadContext: () => ({ mode: 'database', source: { getActivities } }),
}));
import { GET } from './route';

it('rejects malformed database UUIDs before the query and accepts a valid cursor', async () => {
  const request = (id: string) =>
    new Request(
      'http://localhost/api/activity?' +
        new URLSearchParams({ cursor: JSON.stringify({ id, occurredAt: '2026-01-01T00:00:00Z' }) }),
    );
  const invalid = await GET(request('a'.repeat(36)));
  expect(invalid.status).toBe(400);
  expect(await invalid.json()).toEqual({ error: 'invalid_query' });
  expect(getActivities).not.toHaveBeenCalled();
  expect((await GET(request('00000000-0000-4000-8000-000000000001'))).status).toBe(200);
  expect(getActivities).toHaveBeenCalledTimes(1);
});
