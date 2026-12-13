// Updates GridSentry from GitHub releases.
//
// When the app opens it checks the latest release in the background, and
// Help > Check for updates checks on request. If a newer version is out, it
// asks "Update now?" and, on yes, downloads it, checks its signature against
// the public key in tauri.conf.json, installs it and opens the new version.
// Downloads with a missing or wrong signature are refused.

use tauri::{AppHandle, Manager, Runtime};
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons, MessageDialogKind};
use tauri_plugin_updater::UpdaterExt;

use crate::backend;

const TITLE: &str = "GridSentry update";
const RELEASES: &str = "github.com/PrahaladVK/GridSentry/releases";

/// Checks in the background when the app starts. Says nothing if there is no
/// update or the computer is offline.
pub fn check_on_start<R: Runtime>(app: &AppHandle<R>) {
    // Development builds aren't installed, so there is nothing to update.
    if cfg!(debug_assertions) {
        return;
    }
    let app = app.clone();
    std::thread::spawn(move || run_check(&app, false));
}

/// Help > Check for updates. Always tells the user the result.
pub fn check_now<R: Runtime>(app: &AppHandle<R>) {
    let app = app.clone();
    std::thread::spawn(move || run_check(&app, true));
}

fn run_check<R: Runtime>(app: &AppHandle<R>, asked: bool) {
    let current = app.package_info().version.to_string();
    let found = tauri::async_runtime::block_on(async {
        app.updater()
            .map_err(|e| e.to_string())?
            .check()
            .await
            .map_err(|e| e.to_string())
    });
    let update = match found {
        Ok(Some(update)) => update,
        Ok(None) => {
            if asked {
                tell(
                    app,
                    MessageDialogKind::Info,
                    &format!("You have the latest version of GridSentry ({current})."),
                );
            }
            return;
        }
        Err(e) => {
            eprintln!("Update check failed: {e}");
            if asked {
                tell(
                    app,
                    MessageDialogKind::Warning,
                    "GridSentry couldn't check for updates. Check your internet connection and try again.",
                );
            }
            return;
        }
    };

    let yes = app
        .dialog()
        .message(format!(
            "GridSentry {} is available. You have {current}.\n\n\
             Update now? GridSentry will close, update and open again. The new version \
             starts from its own freshly trained models and data.",
            update.version
        ))
        .title(TITLE)
        .kind(MessageDialogKind::Info)
        .buttons(MessageDialogButtons::OkCancelCustom(
            "Update now".into(),
            "Later".into(),
        ))
        .blocking_show();
    if !yes {
        return;
    }

    set_title(app, "GridSentry - downloading the update...");
    let installed =
        tauri::async_runtime::block_on(update.download(|_, _| {}, || {})).and_then(|bytes| {
            // Windows can't replace the API's files while it runs.
            backend::stop(app);
            update.install(bytes)
        });
    match installed {
        // On Windows the installer has already closed the app and will open the
        // new version. On macOS and Linux the new version is in place, so restart.
        Ok(()) => app.restart(),
        Err(e) => {
            eprintln!("Update failed: {e}");
            set_title(app, "GridSentry");
            tell(
                app,
                MessageDialogKind::Error,
                &format!(
                    "The update couldn't be installed. Try again later, or download the \
                     latest version from {RELEASES}. Restart GridSentry to keep using this version."
                ),
            );
        }
    }
}

fn tell<R: Runtime>(app: &AppHandle<R>, kind: MessageDialogKind, text: &str) {
    app.dialog()
        .message(text)
        .title(TITLE)
        .kind(kind)
        .buttons(MessageDialogButtons::Ok)
        .blocking_show();
}

fn set_title<R: Runtime>(app: &AppHandle<R>, title: &str) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.set_title(title);
    }
}
