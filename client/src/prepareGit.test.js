import { prepareGit } from './prepareGit';

/** Lets the backend answer with these pieces of text. */
function answer(...pieces) {
  const parts = pieces.map(p => Uint8Array.from(Buffer.from(p)));
  global.fetch = jest.fn(async () => ({
    ok: true,
    body: { getReader: () => ({ read: async () => (parts.length ? { value: parts.shift() } : { done: true }) }) },
  }));
}

beforeAll(() => { global.TextDecoder = require('util').TextDecoder; });

test('passes on the progress, also when an event arrives in two pieces', async () => {
  const progress = jest.fn();
  answer('data: {"progress": 4', '0}\n\ndata: {"progress": 100}\n\n', 'data: {"done": true}\n\n');
  await prepareGit(progress);
  expect(progress.mock.calls).toEqual([[40], [100]]);
});

test('fails with the reason, or if the answer just ends', async () => {
  answer('data: {"error": "No internet."}\n\n');
  await expect(prepareGit(() => {})).rejects.toThrow('No internet.');
  answer('data: {"progress": 40}\n\n');
  await expect(prepareGit(() => {})).rejects.toThrow('could not check for Git');
});
