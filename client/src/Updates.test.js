import { act, fireEvent, render, screen } from '@testing-library/react';
import { invoke } from '@tauri-apps/api/core';
import { UpdateButton, UpdateSettings, useUpdates } from './Updates';

jest.mock('@tauri-apps/api/core', () => ({ invoke: jest.fn() }), { virtual: true });
jest.mock('@tauri-apps/api/app', () => ({ getVersion: () => Promise.resolve('5.3.0') }), { virtual: true });
jest.mock('@tauri-apps/api/event', () => ({ listen: () => Promise.resolve(() => {}) }), { virtual: true });
jest.mock('@tauri-apps/plugin-shell', () => ({ open: jest.fn() }), { virtual: true });

function Window() {
  const updates = useUpdates();
  return <><UpdateButton updates={updates} /><UpdateSettings updates={updates} styles={{}} /></>;
}

/** Opens the window, with `found` as GitHub's answer. Returns the commands it sent. */
async function open(found) {
  const sent = [];
  invoke.mockImplementation(async (command) => {
    sent.push(command);
    if (command !== 'check_update') return undefined;
    if (found instanceof Error) throw found;
    return found;
  });
  await act(async () => { render(<Window />); });
  return sent;
}

const click = (name) => act(async () => { fireEvent.click(screen.getByText(name)); });

beforeEach(() => localStorage.clear());

test('downloads by itself, and installs when Loom closes or on a click', async () => {
  const sent = await open({ version: '5.4.0', method: 'automatic' });
  expect(sent).toEqual(['check_update', 'download_update']);
  expect(screen.getByRole('status')).toHaveTextContent('installs when you close Loom');
  await click('Restart to update');
  expect(sent.slice(2)).toEqual(['install_update']);
});

test('waits for a click if the system asks for permission', async () => {
  const sent = await open({ version: '5.4.0', method: 'ask' });
  expect(sent).toEqual(['check_update']);
  await click('Update to 5.4.0');
  expect(sent.slice(1)).toEqual(['download_update', 'install_update']);
});

test('says nothing when offline, unless asked', async () => {
  jest.spyOn(console, 'warn').mockImplementation(() => {});
  await open(new Error('offline'));
  expect(screen.queryByRole('status')).toBeNull();
  await click('Check for updates');
  expect(screen.getByRole('status')).toHaveTextContent('offline');
});

test('does not contact GitHub when turned off, and forgets a download', async () => {
  const sent = await open({ version: '5.4.0', method: 'automatic' });
  await act(async () => { fireEvent.click(screen.getByLabelText('Update automatically')); });
  expect(sent.at(-1)).toBe('discard_update');
  expect(screen.getByText('Update to 5.4.0')).toBeInTheDocument();
  document.body.innerHTML = '';
  expect(await open({ version: '5.4.0', method: 'automatic' })).toEqual([]);
});

test('turning it off during a download also counts', async () => {
  let finish;
  const sent = [];
  invoke.mockImplementation((command) => {
    sent.push(command);
    if (command === 'check_update') return Promise.resolve({ version: '5.4.0', method: 'automatic' });
    return command === 'download_update' ? new Promise(resolve => { finish = resolve; }) : Promise.resolve();
  });
  await act(async () => { render(<Window />); });
  await act(async () => { fireEvent.click(screen.getByLabelText('Update automatically')); });
  await act(async () => { finish(); });
  expect(sent.at(-1)).toBe('discard_update');
  expect(screen.queryByText('Restart to update')).toBeNull();
});
