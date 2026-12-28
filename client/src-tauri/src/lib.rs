//! The desktop shell around the interface: starts the Python backend together
//! with the window, and stops everything that Loom started when it closes.

use tauri_plugin_shell::ShellExt;
use tauri_plugin_shell::process::CommandChild;
use tauri::{Manager, RunEvent};
use std::sync::Mutex;
use std::time::Duration;

mod backend;
mod updates;

use backend::Backend;

/// The running Python backend.
struct BackendState(Mutex<Option<Backend>>);

/// The Ollama server, if Loom started one. One that was running already is not
/// here, so it keeps running when Loom closes.
struct OllamaState(Mutex<Option<CommandChild>>);

/// How to call Ollama. On Windows a running program does not learn about a new
/// PATH, so if Ollama was installed since Loom started, only its folder helps.
fn ollama_program() -> std::ffi::OsString {
    #[cfg(windows)]
    if let Some(folder) = std::env::var_os("LOCALAPPDATA") {
        let program = std::path::Path::new(&folder).join("Programs\\Ollama\\ollama.exe");
        if program.is_file() {
            return program.into();
        }
    }
    "ollama".into()
}

/// Starts an Ollama server, replacing the one that Loom started before.
#[tauri::command]
async fn run_ollama_serve(app: tauri::AppHandle) -> Result<(), String> {
    let state = app.state::<OllamaState>();
    let old = state.0.lock().map_err(|e| e.to_string())?.take();
    if let Some(old) = old {
        // The new server needs the port that this one is about to give up
        stop_ollama(old);
        std::thread::sleep(Duration::from_secs(2));
    }

    let (_, child) = app
        .shell()
        .command(ollama_program())
        .args(["serve"])
        .spawn()
        .map_err(|e| e.to_string())?;
    *state.0.lock().map_err(|e| e.to_string())? = Some(child);
    Ok(())
}

/// Stops an Ollama server together with the process that runs the model.
/// A forced kill would leave that one behind, holding the graphics memory.
fn stop_ollama(child: CommandChild) {
    let pid = child.pid().to_string();
    #[cfg(windows)]
    let stopped = {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        std::process::Command::new("taskkill")
            .args(["/PID", &pid, "/T", "/F"])
            .creation_flags(CREATE_NO_WINDOW)
            .status()
    };
    #[cfg(not(windows))]
    let stopped = std::process::Command::new("kill").arg(&pid).status();

    if !stopped.is_ok_and(|status| status.success()) {
        let _ = child.kill();
    }
}

/// Stops what Loom started: the backend, and Ollama if it was not running
/// before. Does nothing the second time.
fn stop_everything(app: &tauri::AppHandle) {
    let backend = app.try_state::<BackendState>().and_then(|state| state.0.lock().ok()?.take());
    if let Some(backend) = backend {
        backend.stop();
    }
    let ollama = app.try_state::<OllamaState>().and_then(|state| state.0.lock().ok()?.take());
    if let Some(child) = ollama {
        stop_ollama(child);
    }
}

/// Opens the window, and returns once it is closed.
#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_fs::init())  // saves exports
        .plugin(tauri_plugin_updater::Builder::new().build())
        .invoke_handler(tauri::generate_handler![
            run_ollama_serve,
            updates::check_update,
            updates::download_update,
            updates::discard_update,
            updates::install_update
        ])
        .setup(|app| {
            app.manage(OllamaState(Mutex::new(None)));
            app.manage(updates::UpdateState::default());

            // During development, server/main.py runs on its own (see dev.fish)
            if !tauri::is_dev() {
                app.manage(BackendState(Mutex::new(Some(Backend::start(app)))));
            }
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building tauri application")
        .run(|app_handle, event| match event {
            RunEvent::Exit => {
                stop_everything(app_handle);
                updates::install_on_exit(app_handle);
            }
            _ => {}
        });
}
