//! The desktop shell around the interface: starts the Python backend together
//! with the window, and stops everything that Loom started when it closes.

use tauri_plugin_shell::ShellExt;
use tauri_plugin_shell::process::CommandChild;
use tauri::{Manager, RunEvent};
use std::io::{Read, Write};
use std::net::TcpStream;
use std::sync::Mutex;
use std::time::{Duration, Instant};

mod updates;

/// The port the backend listens on. It is set in server/main.py.
const BACKEND_PORT: u16 = 17845;

/// The running Python backend.
struct SidecarState(Mutex<Option<CommandChild>>);

/// The Ollama server, if Loom started one. One that was running already is not
/// here, so it keeps running when Loom closes.
struct OllamaState(Mutex<Option<CommandChild>>);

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
        .command("ollama")
        .args(["serve"])
        .spawn()
        .map_err(|e| e.to_string())?;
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

/// Waits until the backend is gone, at most a few seconds. The next Loom needs
/// its port, and an installer has to replace its file.
fn wait_for_backend_exit() {
    let deadline = Instant::now() + Duration::from_secs(5);
    let address = ([127, 0, 0, 1], BACKEND_PORT).into();
    while Instant::now() < deadline
        && TcpStream::connect_timeout(&address, Duration::from_millis(200)).is_ok()
    {
        std::thread::sleep(Duration::from_millis(100));
    }
}

/// Stops what Loom started: the backend, and Ollama if it was not running
/// before. Does nothing the second time.
fn stop_everything(app: &tauri::AppHandle) {
    let backend = app.try_state::<SidecarState>().and_then(|state| state.0.lock().ok()?.take());
    if let Some(child) = backend {
        if !stop_backend(child.pid()) {
            let _ = child.kill();
        }
        wait_for_backend_exit();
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
                let sidecar_command = app.shell().sidecar("loom-backend").unwrap();
                let (_, child) = sidecar_command.spawn().expect("Failed to spawn sidecar");
                app.manage(SidecarState(Mutex::new(Some(child))));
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
