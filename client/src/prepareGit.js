import { API } from './api';

/**
 * Makes sure that there is a Git to clone with. On Windows computers without
 * one, the backend fetches it; `onProgress` then gets the percentage.
 */
export async function prepareGit(onProgress) {
  const res = await fetch(`${API}/prepare-git`, { method: 'POST' });
  if (!res.ok) throw new Error(`Server returned ${res.status}`);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  while (true) {
    const { done, value } = await reader.read();
    if (done) throw new Error('Loom could not check for Git.'); // there was no last event
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split('\n');
    buffer = lines.pop();
    for (const line of lines) {
      if (!line.startsWith('data: ')) continue;
      const event = JSON.parse(line.slice(6));
      if (event.error) throw new Error(event.error);
      if (event.done) return;
      onProgress(event.progress);
    }
  }
}
