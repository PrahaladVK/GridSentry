// Starts and stops the bundled API (desktop/server.py, frozen with PyInstaller).
//
// The installer puts it in the app's resources next to the starting data. It
// keeps its database, models and reports in the user's app data folder and its
// output in server.log there.

use std::fs::File;
use std::net::{SocketAddr, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use tauri::{AppHandle, Manager, Runtime};

const ADDRESS: ([u8; 4], u16) = ([127, 0, 0, 1], 8000);
/// Loading PyTorch and the models takes a while on a slow disk.
const START_TIMEOUT: Duration = Duration::from_secs(180);
const POLL_EVERY: Duration = Duration::from_millis(300);

#[cfg(windows)]
const SERVER_EXE: &str = "gridsentry-server.exe";
#[cfg(not(windows))]
const SERVER_EXE: &str = "gridsentry-server";

/// The running API, kept so it can be stopped when the app closes or updates.
#[derive(Default)]
pub struct Backend(Mutex<Option<Child>>);

pub enum StartError {
    PortInUse,
    Failed(String),
}

pub fn log_path<R: Runtime>(app: &AppHandle<R>) -> PathBuf {
    app.path()
        .app_log_dir()
        .unwrap_or_else(|_| std::env::temp_dir())
        .join("server.log")
}

fn port_open() -> bool {
    TcpStream::connect_timeout(&SocketAddr::from(ADDRESS), Duration::from_millis(250)).is_ok()
}

pub fn start<R: Runtime>(app: &AppHandle<R>) -> Result<(), StartError> {
    if port_open() {
        return Err(StartError::PortInUse);
    }
    let failed = |e: &dyn std::fmt::Display| StartError::Failed(e.to_string());
    let resources = app.path().resource_dir().map_err(|e| failed(&e))?;
    let data = app
        .path()
        .app_data_dir()
        .map_err(|e| failed(&e))?
        .join("data");
    let server_dir = resources.join("server");
    let exe = server_dir.join(SERVER_EXE);

    let log = log_path(app);
    if let Some(dir) = log.parent() {
        std::fs::create_dir_all(dir).map_err(|e| failed(&e))?;
    }
    let out = File::create(&log).map_err(|e| failed(&e))?;
    let err = out.try_clone().map_err(|e| failed(&e))?;

    let mut command = Command::new(&exe);
    command
        .current_dir(&server_dir)
        .env("GRIDSENTRY_DATA_DIR", &data)
        .env("GRIDSENTRY_BUNDLED_DATA", resources.join("seed"))
        .env("GRIDSENTRY_VERSION", app.package_info().version.to_string())
        .stdin(Stdio::null())
        .stdout(out)
        .stderr(err);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        command.creation_flags(CREATE_NO_WINDOW);
    }
    let child = command
        .spawn()
        .map_err(|e| StartError::Failed(format!("{}: {e}", exe.display())))?;
    *app.state::<Backend>().0.lock().unwrap() = Some(child);
    Ok(())
}

/// Waits until the API accepts connections. False if it stopped or took too long.
pub fn wait_until_ready<R: Runtime>(app: &AppHandle<R>) -> bool {
    let started = Instant::now();
    while started.elapsed() < START_TIMEOUT {
        if port_open() {
            return true;
        }
        let exited = match app.state::<Backend>().0.lock().unwrap().as_mut() {
            Some(child) => !matches!(child.try_wait(), Ok(None)),
            None => true,
        };
        if exited {
            return false;
        }
        std::thread::sleep(POLL_EVERY);
    }
    false
}

pub fn stop<R: Runtime>(app: &AppHandle<R>) {
    if let Some(mut child) = app.state::<Backend>().0.lock().unwrap().take() {
        let _ = child.kill();
        let _ = child.wait();
    }
}
