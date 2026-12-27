/**
 * Second screen of every start: checks that Ollama and the AI model are there.
 *
 * On Windows it offers to install what is missing. On Linux and macOS, Ollama
 * has to be installed by hand, but the model can be downloaded from here. There,
 * and after a failed installation, the screen can be skipped: only the AI
 * features need Ollama.
 */
import React, { useState, useEffect, useRef, useCallback } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { Command } from '@tauri-apps/plugin-shell';

const IS_WINDOWS = navigator.userAgent.toLowerCase().includes('windows') ||
  (typeof window !== 'undefined' && window.navigator.platform.toLowerCase().startsWith('win'));

const STATES = {
  CHECKING: 'checking',
  CONSENT: 'consent',               // Windows: install Ollama and the model
  CONSENT_MODEL: 'consent_model',   // Windows: only the model is missing
  INSTALLING: 'installing',
  MANUAL_REQUIRED: 'manual',        // Linux, macOS: show instructions
  READY: 'ready',
  ERROR: 'error'
};

// Must match MODEL in server/main.py, or the AI features ask for a model that
// was never installed (server/tests/test_model.py checks this)
export const MODEL_NAME = 'qwen2.5-coder:7b';
const MODEL_SIZE = '~4.7GB';

// Lines that the Windows install scripts print, and what to show for them
const PROGRESS_STAGES = {
  DOWNLOADING: { percent: 25, text: 'Downloading Ollama...' },
  INSTALLING:  { percent: 50, text: 'Installing Ollama...' },
  SERVING:     { percent: 70, text: 'Starting Ollama...' },
  PULLING_MODEL: { percent: 85, text: `Downloading AI model (${MODEL_SIZE})...` },
  MODEL_READY: { percent: 100, text: 'AI Engine Ready!' }
};

const MODEL_ONLY_STAGES = {
  SERVING:     { percent: 30, text: 'Starting Ollama...' },
  PULLING_MODEL: { percent: 60, text: `Downloading AI model (${MODEL_SIZE})...` },
  MODEL_READY: { percent: 100, text: 'AI Engine Ready!' }
};

const STORAGE_KEY = 'loom_ollama_installed';
const INSTALL_TIMEOUT_MS = 60 * 60 * 1000; // 1 hour, for slow connections

async function checkOllamaInstalledUnix() {
  try {
    const cmd = Command.create('sh', ['-c', 'which ollama || command -v ollama']);
    const output = await cmd.execute();
    console.log('Ollama (unix) check:', output.stdout.trim(), 'code:', output.code);
    return output.code === 0 && output.stdout.trim().length > 0;
  } catch (e) {
    console.error('Ollama unix check failed:', e);
    return false;
  }
}

async function checkOllamaInstalledWindows() {
  try {
    const checkScript = `
      $ollamaPath = Join-Path $env:LOCALAPPDATA 'Programs\\Ollama\\ollama.exe'
      if (Test-Path $ollamaPath) { Write-Output 'FOUND'; exit 0 }
      if (Get-Command ollama -ErrorAction SilentlyContinue) { Write-Output 'FOUND'; exit 0 }
      Write-Output 'NOT_FOUND'; exit 1
    `;
    const cmd = Command.create('powershell', [
      '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', checkScript
    ]);
    const output = await cmd.execute();
    return output.code === 0 || output.stdout.trim() === 'FOUND';
  } catch (e) {
    return false;
  }
}

/** Whether Ollama is installed. It does not have to be running. */
export async function checkOllamaInstalled() {
  return IS_WINDOWS ? checkOllamaInstalledWindows() : checkOllamaInstalledUnix();
}

async function checkModelInstalledUnix() {
  try {
    const cmd = Command.create('sh', ['-c', `ollama list 2>/dev/null | awk '{print $1}' | grep -qxF '${MODEL_NAME}' && echo FOUND || echo NOT_FOUND`]);
    const output = await cmd.execute();
    if (output.stdout.trim() === 'FOUND') return true;

    // `ollama list` needs a running server. Without one, look for the files.
    const [family, tag = 'latest'] = MODEL_NAME.split(':');
    const manifestCmd = Command.create('sh', [
      '-c',
      `test -f "$HOME/.ollama/models/manifests/registry.ollama.ai/library/${family}/${tag}" && echo FOUND || echo NOT_FOUND`
    ]);
    const manifestOutput = await manifestCmd.execute();
    return manifestOutput.stdout.trim() === 'FOUND';
  } catch (e) {
    return false;
  }
}

async function checkModelInstalledWindows() {
  try {
    const [family, tag = 'latest'] = MODEL_NAME.split(':');
    const checkScript = `
      $manifestPath = Join-Path $env:USERPROFILE '.ollama\\models\\manifests\\registry.ollama.ai\\library\\${family}\\${tag}'
      if (Test-Path $manifestPath) { Write-Output 'FOUND'; exit 0 }
      Write-Output 'NOT_FOUND'; exit 1
    `;
    const cmd = Command.create('powershell', [
      '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', checkScript
    ]);
    const output = await cmd.execute();
    return output.code === 0 || output.stdout.trim() === 'FOUND';
  } catch (e) {
    return false;
  }
}

async function checkModelInstalled() {
  return IS_WINDOWS ? checkModelInstalledWindows() : checkModelInstalledUnix();
}

export default function OllamaInstaller({ onReady }) {
  const [state, setState] = useState(STATES.CHECKING);
  const [progress, setProgress] = useState(0);
  const [statusText, setStatusText] = useState('Checking system...');
  const [errorMessage, setErrorMessage] = useState('');
  const [modelOnly, setModelOnly] = useState(false);

  const childProcessRef = useRef(null);
  const timeoutRef = useRef(null);

  /** Looks for Ollama and the model, and shows the screen that fits. */
  const checkStatus = useCallback(async () => {
    if (localStorage.getItem(STORAGE_KEY) === 'skipped') {
      onReady();
      return;
    }
    if (localStorage.getItem(STORAGE_KEY) === 'true') {
      const isOllamaInstalled = await checkOllamaInstalled();
      if (isOllamaInstalled) {
        const isModelInstalled = await checkModelInstalled();
        if (isModelInstalled) {
          setState(STATES.READY);
          setTimeout(() => onReady(), 500);
          return;
        }
        setModelOnly(true);
        setState(IS_WINDOWS ? STATES.CONSENT_MODEL : STATES.MANUAL_REQUIRED);
        return;
      }
      localStorage.removeItem(STORAGE_KEY);
    }

    const isOllamaInstalled = await checkOllamaInstalled();
    if (isOllamaInstalled) {
      const isModelInstalled = await checkModelInstalled();
      if (isModelInstalled) {
        localStorage.setItem(STORAGE_KEY, 'true');
        setState(STATES.READY);
        setTimeout(() => onReady(), 500);
      } else {
        setModelOnly(true);
        setState(IS_WINDOWS ? STATES.CONSENT_MODEL : STATES.MANUAL_REQUIRED);
      }
    } else {
      setState(IS_WINDOWS ? STATES.CONSENT : STATES.MANUAL_REQUIRED);
    }
  }, [onReady]);

  useEffect(() => { checkStatus(); }, [checkStatus]);

  useEffect(() => {
    return () => {
      if (timeoutRef.current) clearTimeout(timeoutRef.current);
      if (childProcessRef.current) {
        try { childProcessRef.current.kill(); } catch (e) {}
      }
    };
  }, []);

  /** Downloads the model on Linux and macOS, where Ollama is installed already. */
  const handlePullModelUnix = async () => {
    setState(STATES.INSTALLING);
    setProgress(30);
    setStatusText('Starting Ollama serve...');

    try {
      // Does nothing if a server is running already. Downloading needs one.
      await invoke('run_ollama_serve').catch(() => {});
      await Command.create('sh', [
        '-c', 'for i in $(seq 40); do ollama list >/dev/null 2>&1 && exit; sleep 0.5; done'
      ]).execute();

      setProgress(50);
      setStatusText(`Pulling model ${MODEL_NAME}... (${MODEL_SIZE}, may take several minutes)`);

      const pullCmd = Command.create('sh', ['-c', `ollama pull ${MODEL_NAME}`]);

      timeoutRef.current = setTimeout(() => {
        if (childProcessRef.current) {
          try { childProcessRef.current.kill(); } catch (e) {}
        }
        setErrorMessage('Model pull timed out. Check your internet connection and try again.');
        setState(STATES.ERROR);
      }, INSTALL_TIMEOUT_MS);

      // Ollama reports its progress on stderr, redrawing all of its lines with
      // terminal control codes. The one with a percentage says the most.
      let reason = '';
      pullCmd.stderr.on('data', (line) => {
        // eslint-disable-next-line no-control-regex
        const parts = line.split(/\x1b\[[0-9;?]*[a-zA-Z]|\r/).map(part => part.trim()).filter(Boolean);
        reason = parts.find(part => part.startsWith('Error:')) || reason;
        const download = parts.filter(part => /\d+%/.test(part)).pop();
        if (download) {
          setProgress(parseInt(download.match(/(\d+)%/)[1], 10));
          setStatusText(download.replace(/▕.*▏/, ' ').replace(/\s+/g, ' '));
        } else if (parts.length > 0 && !parts.includes('pulling manifest')) {
          setStatusText(parts.pop().slice(0, 80));
        }
      });

      pullCmd.on('close', (data) => {
        if (timeoutRef.current) { clearTimeout(timeoutRef.current); timeoutRef.current = null; }
        if (data.code === 0) {
          localStorage.setItem(STORAGE_KEY, 'true');
          setProgress(100);
          setStatusText('Model ready!');
          setState(STATES.READY);
          setTimeout(() => onReady(), 500);
        } else {
          setErrorMessage(`Model pull failed (${reason || `exit ${data.code}`}). Run: ollama pull ${MODEL_NAME}`);
          setState(STATES.ERROR);
        }
      });

      pullCmd.on('error', (err) => {
        if (timeoutRef.current) clearTimeout(timeoutRef.current);
        setErrorMessage(`Error pulling model: ${err}`);
        setState(STATES.ERROR);
      });

      const child = await pullCmd.spawn();
      childProcessRef.current = child;

    } catch (e) {
      if (timeoutRef.current) clearTimeout(timeoutRef.current);
      setErrorMessage(`Failed to pull model: ${e.message || e}`);
      setState(STATES.ERROR);
    }
  };

  /** Installs Ollama, unless only the model is missing, and downloads the model. */
  const handleInstallWindows = async () => {
    setState(STATES.INSTALLING);
    setProgress(5);
    setStatusText('Preparing installation...');

    const fullInstallScript = `
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try {
  $ollamaPath = Join-Path $env:LOCALAPPDATA 'Programs\\Ollama\\ollama.exe'
  if (-not (Test-Path $ollamaPath)) {
    $found = Get-Command ollama -ErrorAction SilentlyContinue
    if ($found) { $ollamaPath = $found.Source } else { $ollamaPath = $null }
  }
  if (-not $ollamaPath) {
    Write-Output "DOWNLOADING"; [Console]::Out.Flush()
    $p = "$env:TEMP\\OllamaSetup.exe"
    Invoke-WebRequest https://ollama.com/download/OllamaSetup.exe -OutFile $p
    Write-Output "INSTALLING"; [Console]::Out.Flush()
    Start-Process $p -ArgumentList '/S' -Wait
    $ollamaPath = Join-Path $env:LOCALAPPDATA 'Programs\\Ollama\\ollama.exe'
  }
  Write-Output "SERVING"; [Console]::Out.Flush()
  Start-Process $ollamaPath -ArgumentList 'serve' -WindowStyle Hidden
  Start-Sleep -Seconds 5
  Write-Output "PULLING_MODEL"; [Console]::Out.Flush()
  & $ollamaPath pull ${MODEL_NAME}
  Write-Output "MODEL_READY"; [Console]::Out.Flush()
} catch {
  Write-Output "ERROR: $_"; [Console]::Out.Flush()
  exit 1
}
`;

    const modelOnlyScript = `
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try {
  $ollamaPath = Join-Path $env:LOCALAPPDATA 'Programs\\Ollama\\ollama.exe'
  if (-not (Test-Path $ollamaPath)) {
    $found = Get-Command ollama -ErrorAction SilentlyContinue
    if ($found) { $ollamaPath = $found.Source } else { Write-Output 'ERROR: Ollama not found'; exit 1 }
  }
  Write-Output "SERVING"; [Console]::Out.Flush()
  Start-Process $ollamaPath -ArgumentList 'serve' -WindowStyle Hidden
  Start-Sleep -Seconds 5
  Write-Output "PULLING_MODEL"; [Console]::Out.Flush()
  & $ollamaPath pull ${MODEL_NAME}
  Write-Output "MODEL_READY"; [Console]::Out.Flush()
} catch {
  Write-Output "ERROR: $_"; [Console]::Out.Flush()
  exit 1
}
`;

    const script = modelOnly ? modelOnlyScript : fullInstallScript;
    const stages = modelOnly ? MODEL_ONLY_STAGES : PROGRESS_STAGES;

    try {
      const cmd = Command.create('powershell', [
        '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', script
      ]);

      timeoutRef.current = setTimeout(() => {
        if (childProcessRef.current) {
          try { childProcessRef.current.kill(); } catch (e) {}
        }
        setErrorMessage('Installation timed out.');
        setState(STATES.ERROR);
      }, INSTALL_TIMEOUT_MS);

      cmd.stdout.on('data', (line) => {
        const trimmed = line.trim();
        if (stages[trimmed]) {
          setProgress(stages[trimmed].percent);
          setStatusText(stages[trimmed].text);
        } else if (trimmed.startsWith('ERROR:')) {
          setErrorMessage(trimmed.replace('ERROR:', '').trim());
          setState(STATES.ERROR);
        }
      });

      cmd.on('close', (data) => {
        if (timeoutRef.current) { clearTimeout(timeoutRef.current); timeoutRef.current = null; }
        if (data.code === 0) {
          localStorage.setItem(STORAGE_KEY, 'true');
          setState(STATES.READY);
          setTimeout(() => onReady(), 500);
        } else if (state !== STATES.ERROR) {
          setErrorMessage(`Installation failed (code ${data.code}).`);
          setState(STATES.ERROR);
        }
      });

      cmd.on('error', (error) => {
        if (timeoutRef.current) clearTimeout(timeoutRef.current);
        setErrorMessage(`Installation error: ${error}`);
        setState(STATES.ERROR);
      });

      const child = await cmd.spawn();
      childProcessRef.current = child;
    } catch (e) {
      if (timeoutRef.current) clearTimeout(timeoutRef.current);
      setErrorMessage(`Installation failed: ${e.message || e}`);
      setState(STATES.ERROR);
    }
  };

  const handleInstall = () => {
    if (IS_WINDOWS) {
      handleInstallWindows();
    } else {
      handlePullModelUnix();
    }
  };

  const handleSkip = () => {
    localStorage.setItem(STORAGE_KEY, 'skipped');
    onReady();
  };

  const handleRetry = () => {
    setErrorMessage('');
    setProgress(0);
    handleInstall();
  };

  const handleDetect = () => {
    setModelOnly(false);
    setState(STATES.CHECKING);
    checkStatus();
  };

  const handleCancel = async () => {
    try {
      const { exit } = await import('@tauri-apps/plugin-process');
      await exit(0);
    } catch (e) {
      window.close();
    }
  };

  return (
    <div className="installer-overlay">
      <div className="installer-container">
        <div className="installer-logo">
          <svg width="48" height="48" viewBox="0 0 100 100" fill="none">
            <circle cx="50" cy="50" r="45" stroke="var(--accent-primary)" strokeWidth="3" fill="none" />
            <circle cx="50" cy="50" r="8" fill="var(--accent-primary)" />
            <line x1="50" y1="5" x2="50" y2="25" stroke="var(--accent-primary)" strokeWidth="3" />
            <line x1="50" y1="75" x2="50" y2="95" stroke="var(--accent-primary)" strokeWidth="3" />
            <line x1="5" y1="50" x2="25" y2="50" stroke="var(--accent-primary)" strokeWidth="3" />
            <line x1="75" y1="50" x2="95" y2="50" stroke="var(--accent-primary)" strokeWidth="3" />
          </svg>
        </div>

        {state === STATES.CHECKING && (
          <div className="installer-content">
            <div className="installer-spinner" />
            <p className="installer-status">Checking system...</p>
          </div>
        )}

        {/* Windows: full install consent */}
        {state === STATES.CONSENT && IS_WINDOWS && (
          <div className="installer-content">
            <h1 className="installer-title">Local AI Required</h1>
            <p className="installer-description">
              Loom uses a local AI engine (Ollama) for code analysis.<br /><br />
              This will download ~500MB and run fully offline after setup.
            </p>
            <div className="installer-buttons">
              <button className="installer-btn-primary" onClick={handleInstall}>Install AI Engine</button>
              <button className="installer-btn-secondary" onClick={handleCancel}>Cancel</button>
            </div>
          </div>
        )}

        {/* Windows: model-only consent */}
        {state === STATES.CONSENT_MODEL && IS_WINDOWS && (
          <div className="installer-content">
            <h1 className="installer-title">AI Model Required</h1>
            <p className="installer-description">
              Ollama is installed, but the AI model is missing.<br /><br />
              This will download {MODEL_SIZE} for the language model.
            </p>
            <div className="installer-buttons">
              <button className="installer-btn-primary" onClick={handleInstall}>Download AI Model</button>
              <button className="installer-btn-secondary" onClick={handleCancel}>Cancel</button>
            </div>
          </div>
        )}

        {/* Linux/macOS: manual install instructions */}
        {state === STATES.MANUAL_REQUIRED && !IS_WINDOWS && (
          <div className="installer-content">
            <h1 className="installer-title">{modelOnly ? 'AI Model Not Found' : 'Ollama Not Found'}</h1>
            <p className="installer-description" style={{ whiteSpace: 'pre-wrap', textAlign: 'left', fontSize: 12 }}>
              {modelOnly
                ? `Ollama is installed but the model (${MODEL_NAME}) is missing.\n\nTo download the model, run in a terminal:\n\n  ollama pull ${MODEL_NAME}\n\nThen click Retry Detection. Or let Loom download it: Pull Model Now.`
                : `Loom uses Ollama for AI-powered code analysis.\n\nInstall Ollama on Linux:\n\n  curl -fsSL https://ollama.com/install.sh | sh\n\nThen pull the model:\n\n  ollama pull ${MODEL_NAME}\n\nOr skip — graph visualization works without AI.`
              }
            </p>
            <div className="installer-buttons">
              {modelOnly && (
                <button className="installer-btn-primary" onClick={handlePullModelUnix}>
                  Pull Model Now
                </button>
              )}
              <button className="installer-btn-primary" onClick={handleDetect}>
                Retry Detection
              </button>
              <button className="installer-btn-secondary" onClick={handleSkip}>
                Skip (no AI)
              </button>
            </div>
          </div>
        )}

        {state === STATES.INSTALLING && (
          <div className="installer-content">
            <h1 className="installer-title">{modelOnly ? 'Downloading AI Model' : 'Preparing Local AI'}</h1>
            <p className="installer-description">
              {modelOnly ? `Pulling ${MODEL_NAME}...` : 'Downloading and installing Ollama...'}
            </p>
            <div className="installer-progress-container">
              <div className="installer-progress-bar">
                <div className="installer-progress-fill" style={{ width: `${progress}%` }} />
              </div>
              <p className="installer-status">{statusText}</p>
            </div>
            <div className="installer-spinner" />
          </div>
        )}

        {state === STATES.READY && (
          <div className="installer-content">
            <div className="installer-success-icon">✓</div>
            <h1 className="installer-title">Local AI Ready</h1>
            <p className="installer-status">Launching Loom...</p>
          </div>
        )}

        {state === STATES.ERROR && (
          <div className="installer-content">
            <div className="installer-error-icon">✕</div>
            <h1 className="installer-title">Setup Error</h1>
            <p className="installer-description installer-error-text" style={{ whiteSpace: 'pre-wrap' }}>
              {errorMessage || 'An error occurred. Please try again.'}
            </p>
            <div className="installer-buttons">
              <button className="installer-btn-primary" onClick={handleRetry}>Retry</button>
              <button className="installer-btn-secondary" onClick={handleSkip}>Skip (no AI)</button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
