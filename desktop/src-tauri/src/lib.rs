// The GridSentry desktop app: starts the bundled API, shows a loading screen
// until it answers, then opens the dashboard. Closing the window stops the API.

mod backend;
mod updater;

use tauri::menu::{Menu, MenuItem, Submenu};
use tauri::{AppHandle, Manager, RunEvent, Runtime, Url, WebviewUrl, WebviewWindowBuilder};
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons, MessageDialogKind};
use tauri_plugin_opener::OpenerExt;

use backend::{Backend, StartError};

const CHECK_UPDATES: &str = "check-updates";
const SHOW_LOG: &str = "show-log";

pub fn run() {
    tauri::Builder::default()
        // Must come first. Opening GridSentry again shows the open window instead
        // of starting a second copy, which would find port 8000 taken.
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            let window = app
                .get_webview_window("main")
                .or_else(|| app.get_webview_window("loading"));
            if let Some(window) = window {
                let _ = window.unminimize();
                let _ = window.show();
                let _ = window.set_focus();
            }
        }))
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .manage(Backend::default())
        .setup(|app| {
            let handle = app.handle().clone();
            app.set_menu(menu(&handle)?)?;
            app.on_menu_event(|app, event| match event.id().as_ref() {
                CHECK_UPDATES => updater::check_now(app),
                SHOW_LOG => {
                    let _ = app.opener().reveal_item_in_dir(backend::log_path(app));
                }
                _ => {}
            });
            WebviewWindowBuilder::new(app, "loading", WebviewUrl::App("loading.html".into()))
                .title("GridSentry")
                .inner_size(420.0, 260.0)
                .resizable(false)
                .center()
                .build()?;
            std::thread::spawn(move || launch(&handle));
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("failed to build the GridSentry app")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                backend::stop(app);
            }
        });
}

/// Starts the API, then swaps the loading screen for the dashboard.
fn launch<R: Runtime>(app: &AppHandle<R>) {
    let log = backend::log_path(app);
    match backend::start(app) {
        Ok(()) => {}
        Err(StartError::PortInUse) => {
            return fail(
                app,
                "GridSentry needs port 8000, but another program is using it. This is often \
                 another copy of GridSentry or its development server. Close it and open \
                 GridSentry again.",
            )
        }
        Err(StartError::Failed(e)) => {
            return fail(
                app,
                &format!("GridSentry couldn't start its forecasting engine.\n\n{e}"),
            )
        }
    }
    if !backend::wait_until_ready(app) {
        return fail(
            app,
            &format!(
                "GridSentry's forecasting engine didn't start. Its log is at:\n{}",
                log.display()
            ),
        );
    }
    if let Err(e) = open_dashboard(app) {
        return fail(app, &format!("GridSentry couldn't open its window.\n\n{e}"));
    }
    if let Some(loading) = app.get_webview_window("loading") {
        let _ = loading.close();
    }
    updater::check_on_start(app);
}

fn open_dashboard<R: Runtime>(app: &AppHandle<R>) -> tauri::Result<()> {
    let opener = app.clone();
    WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
        .title("GridSentry")
        .inner_size(1320.0, 860.0)
        .min_inner_size(1000.0, 660.0)
        .center()
        // Report downloads link straight to the API. Open those in the browser,
        // which saves the file, instead of replacing the dashboard with it.
        .on_navigation(move |url| {
            if is_api(url) {
                let _ = opener.opener().open_url(url.as_str(), None::<&str>);
                return false;
            }
            true
        })
        .build()?;
    Ok(())
}

fn is_api(url: &Url) -> bool {
    matches!(url.host_str(), Some("127.0.0.1" | "localhost")) && url.port() == Some(8000)
}

fn menu<R: Runtime>(app: &AppHandle<R>) -> tauri::Result<Menu<R>> {
    let help = Submenu::with_items(
        app,
        "Help",
        true,
        &[
            &MenuItem::with_id(app, CHECK_UPDATES, "Check for updates", true, None::<&str>)?,
            &MenuItem::with_id(app, SHOW_LOG, "Show engine log", true, None::<&str>)?,
        ],
    )?;
    // macOS expects its standard app and Edit menus, so keep those there.
    let menu = if cfg!(target_os = "macos") {
        Menu::default(app)?
    } else {
        Menu::new(app)?
    };
    menu.append(&help)?;
    Ok(menu)
}

fn fail<R: Runtime>(app: &AppHandle<R>, text: &str) {
    backend::stop(app);
    app.dialog()
        .message(text)
        .title("GridSentry")
        .kind(MessageDialogKind::Error)
        .buttons(MessageDialogButtons::Ok)
        .blocking_show();
    app.exit(1);
}
