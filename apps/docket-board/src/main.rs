#![windows_subsystem = "windows"]
//! Docket 보드를 여는 창. 보드 HTML은 그대로 두고, 보드의 연결 층이 찾는 `window.docketHost`만 bridge.js로 만들어 준다.

mod board;
mod policy;
mod run;

use board::{Choice, Question, Store};
use policy::{fail, io_err, mark_root, Opening, Policy, Project, Res};
use serde::Serialize;
use std::collections::HashSet;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex, RwLock};
use std::time::{Instant, SystemTime};
use tauri::http::{Response, StatusCode};
use tauri::ipc::{Channel, InvokeResponseBody};
use tauri::webview::{NewWindowResponse, PageLoadEvent};
use tauri::{AppHandle, Manager, State, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder, WindowEvent};
use windows::core::{w, HSTRING, PCWSTR};
use windows::Win32::Foundation::HWND;
use windows::Win32::System::Registry::{RegSetKeyValueW, HKEY_CURRENT_USER, REG_SZ};
use windows::Win32::UI::Shell::{SetCurrentProcessExplicitAppUserModelID, ShellExecuteW};
use windows::Win32::UI::WindowsAndMessaging::*;

const NAME: &str = "Docket 보드";
/// 원래 앱의 readFile과 같은 한도. 이보다 큰 대화 기록은 보드가 끝부분만 읽는다.
const BIGGEST: u64 = 10 << 20;

struct App {
    policy: RwLock<Policy>,
    store: Mutex<Store>,
    /// 확인 창에서 거절한 폴더. 폴더 고르기를 다시 열기 전까지는 또 묻지 않는다.
    refused: Mutex<HashSet<PathBuf>>,
    asking: Mutex<()>,
    page: Mutex<Option<Arc<Vec<u8>>>>,
    sessions: Arc<run::Sessions>,
    opened: Mutex<Option<Instant>>,
}

type Shared<'a> = State<'a, Arc<App>>;

/* ---------- 확인 창: 화면(JS)이 대신 누를 수 없는 Windows 창 ---------- */

fn confirm(owner: Option<&WebviewWindow>, text: &str) -> bool {
    let hwnd = owner.and_then(|w| w.hwnd().ok()).map(|h| HWND(h.0));
    let flags = MB_YESNO | MB_ICONQUESTION | MB_DEFBUTTON2 | MB_SETFOREGROUND;
    unsafe { MessageBoxW(hwnd, &HSTRING::from(text), &HSTRING::from(NAME), flags) == IDYES }
}

fn ask_board(q: Question) -> bool {
    let before = match &q.before {
        Some(v) => format!("지금 쓰는 보드: {v}\n아니요를 누르면 지금 쓰는 보드를 그대로 씁니다."),
        None => "아니요를 누르면 보드를 열지 않습니다.".into(),
    };
    confirm(None, &format!(
        "Docket 플러그인의 보드 화면이 새것입니다. 이 화면을 쓸까요?\n\n버전: {}\n내용 확인값: {}\n\n보드 화면은 연 프로젝트의 문서를 읽고 Claude Code에 일을 시킬 수 있습니다.\n\n{before}",
        q.version, &q.hash[..16]
    ))
}

impl App {
    /// 띄울 화면. 쓸 수 있는 보드가 없으면 안내를 준다.
    fn page(&self) -> Arc<Vec<u8>> {
        let mut page = self.page.lock().unwrap();
        if let Some(p) = &*page {
            return p.clone();
        }
        let home = self.policy.read().unwrap().home.clone();
        match board::choose(&mut self.store.lock().unwrap(), &home, board::picked(), ask_board) {
            Choice::Board(html) => page.insert(Arc::new(html)).clone(),
            Choice::None => Arc::new(board::guide(false).into()),
            Choice::Old => Arc::new(board::guide(true).into()),
        }
    }

    /// 폴더를 프로젝트로 처음 열 때 한 번 묻는다. `spelled`는 보드가 부른 폴더 경로, `new`는 아직 없어서 만들 폴더인지.
    fn open_project(&self, window: &WebviewWindow, spelled: &Path, root: PathBuf, new: bool) -> Res<()> {
        let _one = self.asking.lock().unwrap();
        let spelled = spelled.to_string_lossy().replace('\\', "/");
        let opening = {
            let policy = self.policy.read().unwrap();
            let opening = policy.opening(&root, &spelled, new);
            if opening != Opening::Known {
                policy.may_be_project(&root)?;
            }
            opening
        };
        if opening == Opening::Known {
            return Ok(());
        }
        if opening == Opening::Ask {
            if self.refused.lock().unwrap().contains(&root) {
                return fail("EPERM", "열지 않기로 한 폴더입니다");
            }
            let what = if new {
                "새 폴더를 만들고 Docket 프로젝트로 열까요?"
            } else if ["docs/.docket.json", "docs/.ld.json"].iter().any(|f| root.join(f).is_file()) {
                "이 폴더를 Docket 프로젝트로 열까요?"
            } else {
                "아직 Docket을 쓰지 않는 폴더입니다. 이 폴더에서 Docket을 시작할까요?"
            };
            let text = format!(
                "{what}\n\n{}\n\n이 폴더의 문서(.md)와 그림을 읽고, 보드에서 시킨 일을 이 폴더의 Claude Code가 하게 됩니다. 한 번 열면 기억합니다.",
                root.display()
            );
            if !confirm(Some(window), &text) {
                self.refused.lock().unwrap().insert(root);
                return fail("EPERM", "사용자가 열지 않았습니다");
            }
            if new {
                std::fs::create_dir(&root).map_err(io_err)?;
            }
        }
        if self.policy.read().unwrap().opening(&root, &spelled, false) == Opening::Known {
            return Ok(()); // 지웠던 프로젝트를 같은 이름으로 다시 만들었다
        }
        let project = Project { path: root, spelled };
        self.policy.write().unwrap().projects.push(project.clone());
        let mut store = self.store.lock().unwrap();
        store.config.projects.push(project);
        store.save().map_err(io_err)
    }

    fn readable(&self, input: &str) -> Res<PathBuf> {
        let policy = self.policy.read().unwrap();
        let real = policy.real(input)?;
        policy.readable(&real)?;
        Ok(real)
    }
}

/* ---------- 파일: 읽기만 ---------- */

/// 화면에 주는 답의 모양은 보드의 연결 층 주석과 같아야 한다 (test_board.py의 BoardApp이 맞춰 본다)
#[derive(Serialize)]
struct Entry {
    name: String,
    dir: bool,
}

#[derive(Serialize)]
struct Stats {
    time: f64,
    size: u64,
}

#[tauri::command(async)]
fn fs_exists(app: Shared, path: String) -> Res<bool> {
    let policy = app.policy.read().unwrap();
    let real = policy.real(&path)?;
    // 폴더는 이름이 이미 보이므로 답한다. 물을 수 없는 파일은 없다고만 해서 있는지 드러내지 않는다
    Ok(if policy.probeable(&real).is_ok() { real.exists() } else { real.is_dir() })
}

#[tauri::command(async)]
fn fs_read(app: Shared, window: WebviewWindow, path: String) -> Res<tauri::ipc::Response> {
    let (shown, real) = {
        let policy = app.policy.read().unwrap();
        (policy.absolute(&path)?, policy.real(&path)?)
    };
    if let Some(root) = mark_root(&real) {
        if !real.is_file() {
            return fail("ENOENT", "Docket 프로젝트가 아닙니다");
        }
        app.open_project(&window, &mark_root(&shown).unwrap_or(root.clone()), root, false)?;
    }
    let real = app.readable(&path)?;
    if std::fs::metadata(&real).map_err(io_err)?.len() > BIGGEST {
        return fail("EFBIG", "파일이 너무 큽니다");
    }
    std::fs::read(&real).map(tauri::ipc::Response::new).map_err(io_err)
}

#[tauri::command(async)]
fn fs_stat(app: Shared, path: String) -> Res<Stats> {
    let m = std::fs::metadata(app.readable(&path)?).map_err(io_err)?;
    let time = m.modified().ok().and_then(|t| t.duration_since(SystemTime::UNIX_EPOCH).ok()).map_or(0.0, |d| d.as_secs_f64() * 1000.0);
    Ok(Stats { time, size: m.len() })
}

#[tauri::command(async)]
fn fs_readdir(app: Shared, window: WebviewWindow, path: String) -> Res<Vec<Entry>> {
    // 보드는 프로젝트를 열 때 맨 위 폴더를 "폴더/"로, 폴더를 고르는 중에는 "폴더"로 부른다
    if path.ends_with('/') && !path.ends_with(":/") {
        let (shown, real) = {
            let policy = app.policy.read().unwrap();
            (policy.absolute(&path)?, policy.real(&path)?)
        };
        if real.is_dir() {
            app.open_project(&window, &shown, real, false)?;
        }
    }
    let (real, files) = {
        let policy = app.policy.read().unwrap();
        let real = policy.real(&path)?;
        let files = policy.lists_files(&real);
        (real, files)
    };
    let mut out = Vec::new();
    for e in std::fs::read_dir(real).map_err(io_err)?.flatten() {
        let Ok(t) = e.file_type() else { continue };
        if files || t.is_dir() {
            out.push(Entry { name: e.file_name().to_string_lossy().into_owned(), dir: t.is_dir() });
        }
    }
    Ok(out)
}

#[tauri::command(async)]
fn fs_realpath(app: Shared, path: String) -> Res<String> {
    let policy = app.policy.read().unwrap();
    let real = policy.real(&path)?;
    if real.is_dir() {
        if !policy.is_project(&real) {
            app.refused.lock().unwrap().clear(); // 폴더 고르기를 다시 열었다
        }
    } else {
        policy.probeable(&real)?;
        std::fs::metadata(&real).map_err(io_err)?;
    }
    // 네트워크 드라이브는 실제 경로가 \\서버 꼴이라 사용자가 쓴 드라이브 경로를 돌려준다
    let out = if real.to_string_lossy().starts_with(r"\\") { policy.absolute(&path)? } else { real };
    Ok(out.to_string_lossy().into_owned())
}

/// 새 프로젝트를 시작할 빈 폴더. 보드가 직접 쓰는 유일한 것이라 Windows 창으로 확인받고 만든다.
#[tauri::command(async)]
fn fs_mkdir(app: Shared, window: WebviewWindow, path: String) -> Res<()> {
    let (shown, real) = {
        let policy = app.policy.read().unwrap();
        (policy.absolute(&path)?, policy.real(&path)?)
    };
    if real.exists() {
        return fail("EEXIST", "같은 이름이 이미 있습니다");
    }
    if !real.parent().is_some_and(|p| p.is_dir()) {
        return fail("ENOENT", "위 폴더가 없습니다");
    }
    app.open_project(&window, &shown, real, true)
}

/* ---------- 실행 ---------- */

/// 필요한 프로그램이 있는가. 셸을 거치지 않고 앱이 찾는다.
#[tauri::command(async)]
fn kit(app: Shared) -> run::Kit {
    let claude = app.policy.read().unwrap().claude();
    run::kit(&claude)
}

/// Docket 플러그인이 켜져 있는가. 설정에는 토큰이 들어 있을 수 있어 이 답만 화면으로 보낸다. 껐으면 거짓, 없으면 빈 값.
#[tauri::command(async)]
fn plugin(app: Shared, root: String) -> Res<Option<bool>> {
    let files = app.policy.read().unwrap().settings(&root)?;
    Ok(policy::docket_enabled(files.iter().map(|f| std::fs::read(f).ok())))
}

/// 큰 대화 기록의 끝부분.
#[tauri::command(async)]
fn log_tail(app: Shared, path: String, size: u64) -> Res<tauri::ipc::Response> {
    let file = app.policy.read().unwrap().log_tail(&path, size)?;
    run::tail(&file, size).map(tauri::ipc::Response::new).map_err(io_err)
}

/// git은 정해진 네 가지로만, 연 프로젝트에서 읽기만 한다. git이 없거나 저장소가 아니면 빈 값.
fn git(app: &App, root: &str, args: &[&str]) -> Res<Option<String>> {
    let dir = app.policy.read().unwrap().workdir(root)?;
    Ok(run::git(args, &dir).ok().filter(|(code, _)| *code == 0).map(|(_, out)| out))
}

#[tauri::command(async)]
fn git_diff(app: Shared, root: String, dirs: Vec<String>) -> Res<Option<String>> {
    Ok(git(&app, &root, &policy::diff_args(&dirs)?)?.map(|out| policy::only_documents(&out)))
}

#[tauri::command(async)]
fn git_changes(app: Shared, root: String) -> Res<(Option<String>, Option<String>)> {
    Ok((git(&app, &root, &policy::GIT_COUNT)?, git(&app, &root, &policy::GIT_NEW)?))
}

#[tauri::command(async)]
fn git_head(app: Shared, root: String) -> Res<Option<String>> {
    git(&app, &root, &policy::GIT_LAST)
}

#[tauri::command(async)]
fn claude_open(app: Shared, root: String, id: String, again: bool, cols: u16, rows: u16, out: Channel<InvokeResponseBody>) -> Res<u32> {
    let (call, dir) = {
        let policy = app.policy.read().unwrap();
        (policy.claude_call(&id, again)?, policy.workdir(&root)?)
    };
    app.sessions.spawn(call, &dir, cols, rows, out)
}

#[tauri::command(async)]
fn pty_write(app: Shared, id: u32, data: String) -> Res<()> {
    app.sessions.write(id, &data)
}

#[tauri::command(async)]
fn pty_resize(app: Shared, id: u32, cols: u16, rows: u16) -> Res<()> {
    app.sessions.resize(id, cols, rows)
}

#[tauri::command(async)]
fn pty_kill(app: Shared, id: u32) -> Res<()> {
    app.sessions.kill(id)
}

fn shell_open(target: &str) -> Res<()> {
    let run = |verb: PCWSTR| unsafe { ShellExecuteW(None, verb, &HSTRING::from(target), None, None, SW_SHOWNORMAL).0 as usize };
    const NO_ASSOCIATION: usize = 31;
    let mut code = run(w!("open"));
    if code == NO_ASSOCIATION {
        code = run(w!("openas")); // 연결된 프로그램이 없으면 고르게 한다
    }
    if code > 32 { Ok(()) } else { fail("EIO", format!("열지 못했습니다 ({code})")) }
}

#[tauri::command(async)]
fn open_path(app: Shared, path: String) -> Res<()> {
    let real = {
        let policy = app.policy.read().unwrap();
        let real = policy.real(&path)?;
        policy.openable(&real)?;
        real
    };
    if !real.is_file() {
        return fail("ENOENT", "파일이 없습니다");
    }
    let mut last = app.opened.lock().unwrap();
    if last.is_some_and(|t| t.elapsed().as_millis() < 1000) {
        return fail("EBUSY", "방금 다른 파일을 열었습니다");
    }
    *last = Some(Instant::now());
    shell_open(&real.to_string_lossy())
}

/* ---------- 알림과 아이콘 ---------- */

#[tauri::command(async)]
fn notify(window: WebviewWindow, body: String) -> Res<()> {
    if body.is_empty() || body.encode_utf16().count() > 300 {
        return fail("EINVAL", "알림은 1~300자여야 합니다");
    }
    tauri_winrt_notification::Toast::new(&window.app_handle().config().identifier.clone())
        .title(NAME)
        .text1(&body)
        .on_activated(move |_| {
            show(&window);
            Ok(())
        })
        .show()
        .map_err(|e| format!("EIO: {e}"))
}

#[tauri::command(async)]
fn set_icon(window: WebviewWindow, png: String) -> Res<()> {
    use base64::{engine::general_purpose::STANDARD, Engine};
    let bad = || "EINVAL: PNG 아이콘이 아닙니다".to_string();
    let data = png.strip_prefix("data:image/png;base64,").filter(|d| d.len() < 350_000).ok_or_else(bad)?;
    let bytes = STANDARD.decode(data).map_err(|_| bad())?;
    window.set_icon(tauri::image::Image::from_bytes(&bytes).map_err(|_| bad())?).map_err(|e| format!("EIO: {e}"))
}

fn show(window: &WebviewWindow) {
    let _ = window.unminimize();
    let _ = window.show();
    let _ = window.set_focus();
}

/// 알림에 앱 이름과 아이콘이 나오도록 현재 사용자에게만 등록한다.
fn register_name(id: &str, data: &Path) {
    let icon = data.join("icon.png");
    let _ = std::fs::create_dir_all(data).and_then(|_| std::fs::write(&icon, include_bytes!("../icons/icon.png")));
    let key = HSTRING::from(format!("Software\\Classes\\AppUserModelId\\{id}"));
    for (name, value) in [("DisplayName", NAME.to_string()), ("IconUri", icon.to_string_lossy().into_owned())] {
        let v: Vec<u16> = value.encode_utf16().chain([0]).collect();
        unsafe { let _ = RegSetKeyValueW(HKEY_CURRENT_USER, &key, &HSTRING::from(name), REG_SZ.0, Some(v.as_ptr() as _), (v.len() * 2) as u32); }
    }
    unsafe { let _ = SetCurrentProcessExplicitAppUserModelID(&HSTRING::from(id)); }
}

/* ---------- 창 ---------- */

fn respond(app: &App, path: &str) -> Response<Vec<u8>> {
    if path != "/" {
        return Response::builder().status(StatusCode::NOT_FOUND).body(Vec::new()).unwrap();
    }
    let html = app.page().to_vec();
    Response::builder()
        .header("Content-Type", "text/html; charset=utf-8")
        .header("Content-Security-Policy", board::csp(&html))
        .header("X-Content-Type-Options", "nosniff")
        .header("Referrer-Policy", "no-referrer")
        .header("Cache-Control", "no-store")
        .body(html)
        .unwrap()
}

fn ours(url: &Url) -> bool {
    url.scheme() == "http" && url.host_str() == Some("docket.localhost") && url.port().is_none()
}

fn open_window(handle: &AppHandle, app: Arc<App>) -> tauri::Result<()> {
    let (w, h, max) = app.store.lock().unwrap().config.window.unwrap_or((1360.0, 900.0, false));
    let sessions = app.sessions.clone();
    let window = WebviewWindowBuilder::new(handle, "main", WebviewUrl::CustomProtocol("docket://localhost/".parse().unwrap()))
        .title(NAME)
        .inner_size(w.clamp(400.0, 8000.0), h.clamp(300.0, 8000.0))
        .maximized(max)
        .disable_drag_drop_handler()
        .initialization_script(include_str!("bridge.js"))
        .on_navigation(ours)
        .on_new_window(|url, _| {
            if url.scheme() == "https" {
                let _ = shell_open(url.as_str());
            }
            NewWindowResponse::Deny
        })
        .on_page_load(move |_, e| {
            if e.event() == PageLoadEvent::Started {
                sessions.end_all();
            }
        })
        .build()?;
    let w = window.clone();
    window.on_window_event(move |e| {
        if let WindowEvent::CloseRequested { .. } = e {
            let (Ok(size), Ok(scale), Ok(max)) = (w.inner_size(), w.scale_factor(), w.is_maximized()) else { return };
            let mut store = app.store.lock().unwrap();
            let (sw, sh) = match store.config.window {
                Some((a, b, _)) if max || w.is_minimized().unwrap_or(false) => (a, b),
                _ => { let s = size.to_logical::<f64>(scale); (s.width, s.height) }
            };
            store.config.window = Some((sw, sh, max));
            let _ = store.save();
        }
    });
    Ok(())
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            if let Some(w) = app.get_webview_window("main") {
                show(&w);
            }
        }))
        .register_asynchronous_uri_scheme_protocol("docket", |ctx, request, reply| {
            let app = ctx.app_handle().state::<Arc<App>>().inner().clone();
            // 확인 창이 뜰 수 있어 화면 스레드를 막지 않게 따로 돌린다
            std::thread::spawn(move || reply.respond(respond(&app, request.uri().path())));
        })
        .invoke_handler(tauri::generate_handler![
            fs_exists, fs_read, fs_stat, fs_readdir, fs_realpath, fs_mkdir, kit, plugin, log_tail, git_diff, git_changes, git_head, claude_open, pty_write, pty_resize, pty_kill, open_path, notify,
            set_icon
        ])
        .setup(|tauri| {
            let data = tauri.path().app_config_dir()?;
            register_name(&tauri.config().identifier, &data);
            let store = Store::open(data);
            let policy = Policy { home: tauri.path().home_dir()?, projects: store.config.projects.clone() };
            let app = Arc::new(App {
                policy: RwLock::new(policy),
                store: Mutex::new(store),
                refused: Default::default(),
                asking: Default::default(),
                page: Default::default(),
                sessions: Default::default(),
                opened: Default::default(),
            });
            tauri.manage(app.clone());
            open_window(tauri.handle(), app)?;
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("앱을 시작하지 못했습니다");
}
