/** Shown in the chat and the side panel when Ollama cannot answer, with what to do. */
import React from 'react';
import { MODEL_NAME } from './OllamaInstaller';

const TEXT = {
  stopped: 'Ollama is not running. Start Ollama?',
  starting: 'Starting Ollama...',
  ready: 'Ollama is running. Ask away.',
  failed: 'Ollama did not start. Try again, or run "ollama serve" in a terminal to see why.',
  missing: 'Ollama is not installed. Please install Ollama and pull the model to use AI features.',
  'no-model': 'The AI model is not installed. Please pull it to use AI features.',
  unreachable: 'Ollama cannot be reached. Check the Ollama host in Settings > Configuration.',
};

export default function OllamaNotice({ status, onStart, onDismiss }) {
  return (
    <div className="chat-message assistant" role="status">
      <div className="chat-bubble">
        {TEXT[status]}
        {(status === 'missing' || status === 'no-model') && (
          <ul className="chat-notice-steps">
            {status === 'missing' && <li>Install it from <code>https://ollama.com/download</code></li>}
            <li>Run <code>ollama pull {MODEL_NAME}</code></li>
          </ul>
        )}
        {(status === 'stopped' || status === 'failed') && (
          <div className="chat-notice-actions">
            <button className="chat-suggestion-btn" onClick={onStart}>
              {status === 'stopped' ? 'Yes' : 'Try again'}
            </button>
            <button className="chat-suggestion-btn" onClick={onDismiss}>
              {status === 'stopped' ? 'No' : 'Dismiss'}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
