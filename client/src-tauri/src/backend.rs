//! The Python backend, which runs as long as the window does.
//!
//! It is packed with PyInstaller: a small launcher unpacks the real backend and
//! starts it as a second process. Killing the launcher alone would leave that one
//! running, holding the port and its own file, so that Loom could not be updated.

use std::io::{Read, Write};
use std::net::TcpStream;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::time::{Duration, Instant};
use tauri::async_runtime;
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
use tauri_plugin_shell::ShellExt;

/// The port the backend listens on. It is set in server/main.py.
const PORT: u16 = 17845;

/// How long the backend may take to stop. Right after the start, it first has to
/// finish unpacking before it can be asked.
const PATIENCE: Duration = Duration::from_secs(20);

pub struct Backend {
    launcher: CommandChild,
    stopped: Arc<AtomicBool>,
    /// Ends whatever is left, also if Loom crashes.
    #[cfg(windows)]
    _job: Option<job::Job>,
}

impl Backend {
    pub fn start(app: &tauri::App) -> Self {
        let command = app.shell().sidecar("loom-backend").unwrap();
        let (mut events, launcher) = command.spawn().expect("Failed to spawn sidecar");
        let stopped = Arc::new(AtomicBool::new(false));
        let flag = stopped.clone();
        async_runtime::spawn(async move {
            while let Some(event) = events.recv().await {
                if matches!(event, CommandEvent::Terminated(_)) {
                    break;
                }
            }
            flag.store(true, Ordering::Release);
        });
        Self {
            stopped,
            #[cfg(windows)]
            _job: job::Job::with(launcher.pid()),
            launcher,
        }
    }

    /// Stops the backend, and returns once its launcher has deleted what it had
    /// unpacked.
    pub fn stop(self) {
        let deadline = Instant::now() + PATIENCE;
        while !self.is_stopped() && Instant::now() < deadline && !self.ask_to_stop() {
            std::thread::sleep(Duration::from_millis(200));
        }
        while !self.is_stopped() && Instant::now() < deadline {
            std::thread::sleep(Duration::from_millis(50));
        }
        if !self.is_stopped() {
            let _ = self.launcher.kill();
        }
    }

    fn is_stopped(&self) -> bool {
        self.stopped.load(Ordering::Acquire)
    }

    /// Asks the backend to stop, and returns whether it agreed.
    fn ask_to_stop(&self) -> bool {
        let ask = || -> std::io::Result<String> {
            let timeout = Duration::from_secs(1);
            let mut stream = TcpStream::connect_timeout(&([127, 0, 0, 1], PORT).into(), timeout)?;
            stream.set_read_timeout(Some(timeout))?;
            write!(
                stream,
                "POST /shutdown?parent={} HTTP/1.1\r\nHost: 127.0.0.1\r\n\
                 Origin: tauri://localhost\r\nContent-Length: 0\r\nConnection: close\r\n\r\n",
                self.launcher.pid()
            )?;
            let mut response = String::new();
            stream.read_to_string(&mut response)?;
            Ok(response)
        };
        ask().is_ok_and(|response| response.contains("\"ok\""))
    }
}

#[cfg(windows)]
mod job {
    use std::ptr::null;
    use windows_sys::Win32::Foundation::{CloseHandle, HANDLE};
    use windows_sys::Win32::System::JobObjects::{
        AssignProcessToJobObject, CreateJobObjectW, JobObjectExtendedLimitInformation, SetInformationJobObject,
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION, JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
    };
    use windows_sys::Win32::System::Threading::{OpenProcess, PROCESS_SET_QUOTA, PROCESS_TERMINATE};

    /// A group of processes that Windows ends together with the last handle to it.
    /// Processes that they start belong to it as well.
    pub struct Job(HANDLE);

    // The handle is only used to close it
    unsafe impl Send for Job {}

    impl Job {
        pub fn with(process_id: u32) -> Option<Self> {
            unsafe {
                let handle = CreateJobObjectW(null(), null());
                if handle.is_null() {
                    return None;
                }
                let job = Self(handle);
                let mut limits: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = std::mem::zeroed();
                limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
                let limited = SetInformationJobObject(
                    job.0,
                    JobObjectExtendedLimitInformation,
                    (&raw const limits).cast(),
                    size_of_val(&limits) as u32,
                );
                let process = OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, 0, process_id);
                if process.is_null() {
                    return None;
                }
                let assigned = AssignProcessToJobObject(job.0, process);
                CloseHandle(process);
                (limited != 0 && assigned != 0).then_some(job)
            }
        }
    }

    impl Drop for Job {
        fn drop(&mut self) {
            unsafe {
                CloseHandle(self.0);
            }
        }
    }
}
