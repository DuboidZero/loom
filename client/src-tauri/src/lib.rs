use tauri_plugin_shell::ShellExt;
use tauri_plugin_shell::process::CommandChild;
use tauri::{Manager, RunEvent};
use std::io::{Read, Write};
use std::net::TcpStream;
use std::sync::Mutex;
use std::time::Duration;

/// Set in server/main.py.
const BACKEND_PORT: u16 = 17845;

/// Managed state wrapper for the Python sidecar child process.
struct SidecarState(Mutex<Option<CommandChild>>);

/// Managed state wrapper for the `ollama serve` child process.
/// Stored separately so the Ollama process can be killed independently
/// of the Python sidecar on exit — previously this handle was dropped
/// immediately after `spawn()`, causing an orphaned `ollama` process on
/// every application close (H-9).
struct OllamaState(Mutex<Option<CommandChild>>);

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
        .command("ollama")
        .args(["serve"])
        .spawn()
        .map_err(|e| e.to_string())?;
    // Kept so it can be stopped when Loom closes
    *state.0.lock().map_err(|e| e.to_string())? = Some(child);
    Ok(())
}

/// Asks the Python backend to stop, and returns whether it agreed.
/// Killing the sidecar only ends PyInstaller's launcher: the backend itself
/// would keep running, and the launcher could not delete its temporary files.
fn stop_backend(launcher_pid: u32) -> bool {
    let ask = || -> std::io::Result<String> {
        let timeout = Duration::from_secs(1);
        let mut stream = TcpStream::connect_timeout(&([127, 0, 0, 1], BACKEND_PORT).into(), timeout)?;
        stream.set_read_timeout(Some(timeout))?;
        write!(
            stream,
            "POST /shutdown?parent={launcher_pid} HTTP/1.1\r\nHost: 127.0.0.1\r\n\
             Origin: tauri://localhost\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
        )?;
        let mut response = String::new();
        stream.read_to_string(&mut response)?;
        Ok(response)
    };
    ask().is_ok_and(|response| response.contains("\"ok\""))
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

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_fs::init())  // saves exports
        .invoke_handler(tauri::generate_handler![run_ollama_serve])
        .setup(|app| {
            // Register OllamaState early so run_ollama_serve can store its handle.
            app.manage(OllamaState(Mutex::new(None)));

            let sidecar_command = app.shell().sidecar("loom-backend").unwrap();
            let (_, child) = sidecar_command.spawn().expect("Failed to spawn sidecar");
            app.manage(SidecarState(Mutex::new(Some(child))));
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building tauri application")
        .run(|app_handle, event| match event {
            RunEvent::Exit => {
                if let Some(state) = app_handle.try_state::<SidecarState>() {
                    if let Ok(mut lock) = state.0.lock() {
                        if let Some(child) = lock.take() {
                            if !stop_backend(child.pid()) {
                                let _ = child.kill();
                            }
                        }
                    }
                }
                // Stop the Ollama that Loom started, if any
                if let Some(state) = app_handle.try_state::<OllamaState>() {
                    if let Ok(mut lock) = state.0.lock() {
                        if let Some(child) = lock.take() {
                            stop_ollama(child);
                        }
                    }
                }
            }
            _ => {}
        });
}
