import React from 'react';
import { act, fireEvent, render, screen } from '@testing-library/react';

jest.mock('@tauri-apps/api/core', () => ({ invoke: jest.fn(async () => {}) }), { virtual: true });

/** What the started programs do: called with the script, returns the exit code. */
const mockPrograms = { run: null, spawned: null };
jest.mock('@tauri-apps/plugin-shell', () => ({
  Command: {
    create: (program, args) => {
      const listeners = {};
      const on = (name) => (event, listener) => { listeners[name + event] = listener; };
      return {
        execute: async () => ({ code: mockPrograms.run(args.at(-1)), stdout: '', stderr: '' }),
        stdout: { on: on('stdout ') },
        stderr: { on: on('stderr ') },
        on: on(''),
        spawn: async () => { mockPrograms.spawned = { script: args.at(-1), listeners }; return { kill: () => {} }; },
      };
    },
  },
}), { virtual: true });

/** Opens the screen on a computer that has these: 'ollama', 'model'. */
async function open(system, ...has) {
  jest.spyOn(window.navigator, 'userAgent', 'get').mockReturnValue(system);
  mockPrograms.run = (script) => (has.includes(/manifest|ollama list/.test(script) ? 'model' : 'ollama') ? 0 : 1);
  // Loaded anew, as it looks at the system only once, but with the same React
  jest.doMock('react', () => React);
  let OllamaInstaller;
  jest.isolateModules(() => { OllamaInstaller = require('./OllamaInstaller').default; });
  const onReady = jest.fn();
  await act(async () => { render(<OllamaInstaller onReady={onReady} />); });
  return onReady;
}

const click = (name) => act(async () => { fireEvent.click(screen.getByText(name)); });
const emit = (event, value) => act(async () => { mockPrograms.spawned.listeners[event](value); });

beforeEach(() => localStorage.clear());

test.each([
  ['Windows without Ollama', 'Windows NT 10.0'],
  ['Windows without the model', 'Windows NT 10.0', 'ollama'],
  ['Linux without Ollama', 'X11; Linux x86_64'],
])('Loom can be used without AI: %s', async (_, system, ...has) => {
  const onReady = await open(system, ...has);
  await click('Skip (no AI)');
  expect(onReady).toHaveBeenCalled();
});

test('installing on Windows shows how far it is, and why it failed', async () => {
  const onReady = await open('Windows NT 10.0');
  expect(document.body).toHaveTextContent('2 GB');
  expect(document.body).toHaveTextContent('4.7 GB');
  await click('Install AI Engine');
  const bar = () => document.querySelector('.installer-progress-fill').style.width;
  await emit('stdout data', 'DOWNLOADING 43\r\n');
  expect(screen.getByText('Downloading Ollama...')).toBeInTheDocument();
  expect(bar()).toBe('43%');
  await emit('stdout data', 'PULLING_MODEL\r\n');
  await emit('stderr data', '\x1b[?25l\x1b[1Gpulling 60e05f210007:  12% ▕██      ▏ 560 MB/4.7 GB\x1b[K');
  expect(screen.getByText('pulling 60e05f210007: 12% 560 MB/4.7 GB')).toBeInTheDocument();
  await emit('stdout data', 'ERROR: The AI model could not be downloaded.\r\n');
  await emit('close', { code: 1 });
  expect(screen.getByText('The AI model could not be downloaded.')).toBeInTheDocument();
  expect(onReady).not.toHaveBeenCalled();
});
