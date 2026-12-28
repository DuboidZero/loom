/**
 * Keeps Loom up to date: looks for a new version when Loom starts, downloads it
 * in the background, and leaves the installing to the moment Loom closes. The
 * work itself is in src-tauri/src/updates.rs.
 */
import React, { useCallback, useEffect, useState } from 'react';
import { getVersion } from '@tauri-apps/api/app';
import { invoke } from '@tauri-apps/api/core';
import { listen } from '@tauri-apps/api/event';
import { open } from '@tauri-apps/plugin-shell';

const AUTOMATIC_KEY = 'loom_automatic_updates'; // 'off', or missing for on
const isAutomatic = () => localStorage.getItem(AUTOMATIC_KEY) !== 'off';
const RELEASES = 'https://github.com/DuboidZero/loom/releases/latest';

/**
 * What the updater is doing. `state.step` is one of:
 * - 'idle', 'checking', 'current' (there is nothing newer)
 * - 'available': `version` was found. `method` says how it gets installed:
 *   'automatic', 'ask' (the system wants permission) or 'manual' (a link)
 * - 'downloading' (`percent`), 'ready' (installs when Loom closes), 'installing'
 * - 'failed' (`error`)
 * `asked` is true once the user started it, and then expects to see progress.
 */
export function useUpdates() {
  const [automatic, setAutomatic] = useState(isAutomatic);
  const [state, setState] = useState({ step: 'idle' });

  const download = useCallback(async (found, asked) => {
    setState({ ...found, step: 'downloading', percent: 0, asked });
    await invoke('download_update');
    if (!asked && !isAutomatic()) { // turned off in the meantime
      invoke('discard_update');
      setState({ ...found, step: 'available' });
      return;
    }
    setState({ ...found, step: 'ready', asked });
  }, []);

  /** Looks for a new version. Unless the user asked, problems such as being offline stay quiet. */
  const check = useCallback(async ({ asked = false, mayDownload = automatic } = {}) => {
    if (asked) setState({ step: 'checking', asked });
    try {
      const found = await invoke('check_update');
      if (!found) {
        setState({ step: asked ? 'current' : 'idle' });
        return;
      }
      setState({ ...found, step: 'available', asked });
      if (mayDownload && found.method === 'automatic') await download(found, asked);
    } catch (e) {
      console.warn('Looking for an update failed:', e);
      setState(asked ? { step: 'failed', error: String(e), asked } : { step: 'idle' });
    }
  }, [automatic, download]);

  /** Installs the new version now, and opens Loom again. */
  const install = useCallback(async () => {
    const { version, method, step } = state;
    if (method === 'manual') {
      open(RELEASES);
      return;
    }
    try {
      if (step !== 'ready') await download({ version, method }, true);
      setState({ version, method, step: 'installing', asked: true });
      await invoke('install_update');
    } catch (e) {
      setState({ version, method, step: 'failed', error: String(e), asked: true });
    }
  }, [state, download]);

  const changeAutomatic = (on) => {
    setAutomatic(on);
    if (on) {
      localStorage.removeItem(AUTOMATIC_KEY);
      if (state.step === 'idle' || state.step === 'available') check({ mayDownload: true });
    } else {
      localStorage.setItem(AUTOMATIC_KEY, 'off');
      if (state.step === 'ready') {
        invoke('discard_update');
        setState({ ...state, step: 'available' });
      }
    }
  };

  useEffect(() => {
    if (automatic) check();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const stop = listen('update-progress', ({ payload }) => {
      setState(s => s.step === 'downloading' ? { ...s, percent: payload } : s);
    }).catch(() => () => {});
    return () => { stop.then(unlisten => unlisten()); };
  }, []);

  return { state, automatic, changeAutomatic, check, install };
}

/** The menu bar's note about a new version. Not there if there is nothing to say. */
export function UpdateButton({ updates: { state, install } }) {
  const { step, version, method, percent, asked, error } = state;
  if (!version || (step === 'downloading' && !asked)) return null;
  const [text, title] = {
    available: method === 'manual'
      ? [`Loom ${version} is out`, 'Opens the download page']
      : [`Update to ${version}`, 'Downloads and installs it, then opens Loom again'],
    downloading: [`Downloading ${version} · ${percent}%`, ''],
    ready: ['Restart to update', `Loom ${version} is ready. It installs when you close Loom, or now if you click.`],
    installing: ['Installing...', ''],
    failed: ['Update failed', `${error}\nClick to try again.`],
  }[step];
  return (
    <button
      className="top-menubar__btn top-menubar__update" title={title}
      disabled={step === 'downloading' || step === 'installing'} onClick={install}
    >
      {text}
    </button>
  );
}

/** The part of the settings about updates. */
export function UpdateSettings({ updates, styles }) {
  const { state, automatic, changeAutomatic, check } = updates;
  const [version, setVersion] = useState('');
  useEffect(() => {
    getVersion().then(setVersion, () => {});
  }, []);

  const status = {
    checking: 'Looking for a new version...',
    current: 'This is the newest version.',
    available: `Loom ${state.version} is available. Use the button in the menu bar.`,
    downloading: `Downloading Loom ${state.version}: ${state.percent}%`,
    ready: `Loom ${state.version} is ready and installs when you close Loom.`,
    installing: 'Installing...',
    failed: `That did not work: ${state.error}`,
  }[state.step];

  return (
    <div style={styles.formGroup}>
      <label style={styles.label}>UPDATES</label>
      <p style={{ fontSize: '12px', color: 'var(--text-secondary)', margin: '0 0 var(--space-md) 0', lineHeight: 1.6 }}>
        {version && `This is Loom ${version}. `}
        With automatic updates, Loom asks GitHub for a new version when it starts, and installs it when you close Loom.
        {state.method === 'ask' && ' Your system asks for permission to install it, so Loom only does that when you click.'}
      </p>
      <label style={{ display: 'flex', gap: 'var(--space-sm)', alignItems: 'center', fontSize: '12px', cursor: 'pointer' }}>
        <input type="checkbox" checked={automatic} onChange={e => changeAutomatic(e.target.checked)} />
        Update automatically
      </label>
      <button
        style={styles.btnTertiary}
        disabled={['checking', 'downloading', 'installing'].includes(state.step)}
        onClick={() => check({ asked: true })}
      >
        Check for updates
      </button>
      {status && <p role="status" style={{ fontSize: '12px', color: 'var(--text-tertiary)' }}>{status}</p>}
    </div>
  );
}
