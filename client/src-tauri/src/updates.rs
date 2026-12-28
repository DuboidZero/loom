//! Updates from GitHub releases. The window decides when to look and download
//! (see Updates.js). Only files signed with Loom's private key are installed;
//! the matching public key is in tauri.conf.json.

use serde::Serialize;
use std::sync::Mutex;
use std::time::Duration;
use tauri::utils::{config::BundleType, platform::bundle_type};
use tauri::{AppHandle, Emitter, Manager};
use tauri_plugin_updater::{Update, UpdaterExt};

/// The newest version, and its installer once that is downloaded.
#[derive(Default)]
pub struct UpdateState(Mutex<Option<(Update, Option<Vec<u8>>)>>);

/// How this copy of Loom can be updated.
#[derive(Clone, Copy, PartialEq, Serialize)]
#[serde(rename_all = "lowercase")]
enum Method {
    /// Without asking anything, so it can happen while Loom closes.
    Automatic,
    /// The system asks for permission, so only when the user wants it.
    Ask,
    /// Not installed from one of our installers: only a link can be shown.
    Manual,
}

fn method() -> Method {
    match bundle_type() {
        Some(BundleType::Nsis) => Method::Automatic,
        Some(BundleType::AppImage) if can_replace_appimage() => Method::Automatic,
        Some(BundleType::Msi | BundleType::Deb) => Method::Ask,
        _ => Method::Manual,
    }
}

/// Whether the folder with the AppImage can be written to. Its file is replaced
/// as a whole, which needs no permission for the file itself.
fn can_replace_appimage() -> bool {
    let Some(image) = std::env::var_os("APPIMAGE") else { return false };
    let probe = std::path::Path::new(&image).with_extension("update-check");
    let writable = std::fs::write(&probe, "").is_ok();
    let _ = std::fs::remove_file(&probe);
    writable
}

#[derive(Serialize)]
pub struct Available {
    version: String,
    method: Method,
}

/// Asks GitHub for a newer version. There never is one during development.
#[tauri::command]
pub async fn check_update(app: AppHandle) -> Result<Option<Available>, String> {
    if tauri::is_dev() {
        return Ok(None);
    }
    let handle = app.clone();
    let updater = app
        .updater_builder()
        .timeout(Duration::from_secs(15))
        // On Windows the installer ends Loom without the usual exit event, and
        // cannot replace a backend that is still running
        .on_before_exit(move || crate::stop_everything(&handle))
        .build()
        .map_err(|e| e.to_string())?;
    let Some(mut update) = updater.check().await.map_err(|e| e.to_string())? else {
        return Ok(None);
    };
    update.timeout = None; // a download may take longer than a check
    let available = Available { version: update.version.clone(), method: method() };
    let state = app.state::<UpdateState>();
    let mut known = state.0.lock().unwrap();
    // Keep the installer if this version was downloaded before
    if known.as_ref().map(|(known, _)| &known.version) != Some(&update.version) {
        *known = Some((update, None));
    }
    Ok(Some(available))
}

/// Downloads the version that check_update() found, and reports how far it is
/// as `update-progress` events, in percent.
#[tauri::command]
pub async fn download_update(app: AppHandle) -> Result<(), String> {
    let update = match app.state::<UpdateState>().0.lock().unwrap().as_ref() {
        Some((_, Some(_))) => return Ok(()), // downloaded before
        Some((update, None)) => update.clone(),
        None => return Err("There is no update.".into()),
    };
    let (mut received, mut shown) = (0, 0);
    let file = update
        .download(
            |size, total| {
                received += size as u64;
                let percent = total.map_or(0, |total| received * 100 / total.max(1));
                if percent != shown {
                    shown = percent;
                    let _ = app.emit("update-progress", percent);
                }
            },
            || {},
        )
        .await
        .map_err(|e| e.to_string())?;
    *app.state::<UpdateState>().0.lock().unwrap() = Some((update, Some(file)));
    Ok(())
}

/// Forgets a downloaded update, so that closing Loom does not install it.
#[tauri::command]
pub fn discard_update(app: AppHandle) {
    if let Some((_, file)) = app.state::<UpdateState>().0.lock().unwrap().as_mut() {
        *file = None;
    }
}

/// Installs the downloaded update now, and opens Loom again.
#[tauri::command]
pub async fn install_update(app: AppHandle) -> Result<(), String> {
    let Some((update, Some(file))) = app.state::<UpdateState>().0.lock().unwrap().take() else {
        return Err("The update is not downloaded.".into());
    };
    // On Windows, this ends Loom and the installer opens it again
    if let Err(e) = update.clone().restart_after_install(true).install(&file) {
        *app.state::<UpdateState>().0.lock().unwrap() = Some((update, Some(file)));
        return Err(e.to_string());
    }
    crate::stop_everything(&app);
    app.restart();
}

/// Installs a downloaded update while Loom closes, if nobody has to be asked.
pub fn install_on_exit(app: &AppHandle) {
    let Some((update, Some(file))) = app.state::<UpdateState>().0.lock().unwrap().take() else { return };
    if method() == Method::Automatic {
        if let Err(e) = update.restart_after_install(false).install(file) {
            eprintln!("Loom: could not install the update: {e}");
        }
    }
}
