//! 프로세스 실행: git과 Claude Code 터미널.

use crate::policy::{fail, io_err, ClaudeBin, ClaudeCall, Res};
use portable_pty::{native_pty_system, CommandBuilder, MasterPty, PtySize};
use std::collections::HashMap;
use std::io::{Read, Seek, SeekFrom, Write};
use std::os::windows::{io::{AsRawHandle, FromRawHandle, OwnedHandle}, process::CommandExt};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};
use tauri::ipc::{Channel, InvokeResponseBody};
use windows::Win32::{Foundation::HANDLE, System::{JobObjects::*, Threading::*}};

pub(crate) const CREATE_NO_WINDOW: u32 = 0x0800_0000;

/// PATH의 절대 경로 폴더에서만 찾는다. 프로젝트 폴더에 놓인 같은 이름의 파일은 실행하지 않는다.
pub fn on_path(names: &[&str]) -> Option<PathBuf> {
    find_in(&std::env::var_os("PATH")?, names)
}

fn find_in(path: &std::ffi::OsStr, names: &[&str]) -> Option<PathBuf> {
    std::env::split_paths(path).filter(|d| d.is_absolute()).flat_map(|d| names.iter().map(move |n| d.join(n))).find(|f| f.is_file())
}

pub fn git(args: &[&str], cwd: &Path) -> Res<(i32, String)> {
    let Some(exe) = on_path(&["git.exe"]) else { return fail("ENOENT", "git을 찾지 못했습니다") };
    let out = std::process::Command::new(exe)
        .args(["--no-optional-locks", "--literal-pathspecs", "-c", "core.quotepath=false"])
        .args(["-c", "core.fsmonitor=false"]) // 저장소 설정에 적힌 프로그램이 실행되지 않게 한다
        .args(args)
        .current_dir(cwd)
        .stdin(std::process::Stdio::null())
        .creation_flags(CREATE_NO_WINDOW)
        .output()
        .map_err(io_err)?;
    Ok((out.status.code().unwrap_or(-1), String::from_utf8_lossy(&out.stdout).into_owned()))
}

/// Docket 훅에 필요한 Python 3이 있는가. 확실히 없을 때만 거짓이다.
/// Microsoft Store로 보내는 빈 python.exe는 실행하면 실패하므로 exe는 실행해 보고, 배치 파일(pyenv 등)은 있으면 된 것으로 본다.
fn python(find: impl Fn(&[&str]) -> Option<PathBuf>, most: Duration) -> bool {
    find(&["python3.bat", "python3.cmd", "python.bat", "python.cmd"]).is_some()
        || [("python3.exe", ""), ("python.exe", ""), ("py.exe", "-3")].iter().any(|(name, version)| {
            let Some(exe) = find(&[name]) else { return false };
            let mut cmd = std::process::Command::new(exe);
            cmd.args([*version].iter().filter(|v| !v.is_empty())).args(["-I", "-c", "import sys; sys.exit(sys.version_info[0] != 3)"]);
            succeeds(&mut cmd, most) != Some(false)
        })
}

/// 성공했는가. 시간 안에 끝나지 않으면 끝내고 None(알 수 없음)을 준다.
fn succeeds(cmd: &mut std::process::Command, most: Duration) -> Option<bool> {
    let null = std::process::Stdio::null;
    let Ok(mut child) = cmd.stdin(null()).stdout(null()).stderr(null()).creation_flags(CREATE_NO_WINDOW).spawn() else { return Some(false) };
    let from = Instant::now();
    loop {
        match child.try_wait() {
            Ok(Some(s)) => return Some(s.success()),
            Ok(None) if from.elapsed() < most => std::thread::sleep(Duration::from_millis(20)),
            _ => {
                let _ = child.kill();
                let _ = child.wait();
                return None;
            }
        }
    }
}

/// 어느 OS인지와 필요한 프로그램이 있는지
#[derive(serde::Serialize)]
pub struct Kit {
    pub win: bool,
    pub mac: bool,
    pub claude: bool,
    pub git: bool,
    pub python: bool,
}

pub fn kit(claude: &Path) -> Kit {
    Kit {
        win: true,
        mac: false,
        claude: claude.is_file() || on_path(&["claude.exe", "claude.cmd"]).is_some(),
        git: on_path(&["git.exe"]).is_some(),
        python: python(on_path, Duration::from_secs(4)),
    }
}

/// 파일의 끝 `most`바이트. 다른 프로그램이 쓰는 중이어도 읽는다.
pub fn tail(file: &Path, most: u64) -> std::io::Result<Vec<u8>> {
    let mut f = std::fs::File::open(file)?;
    let size = f.metadata()?.len();
    f.seek(SeekFrom::Start(size.saturating_sub(most)))?;
    let mut out = Vec::new();
    f.take(most).read_to_end(&mut out)?;
    Ok(out)
}

/// 프로세스와 그 자식들. 닫히면(앱이 갑자기 꺼져도) Windows가 모두 끝낸다.
struct Job(OwnedHandle);

impl Job {
    fn around(pid: u32) -> windows::core::Result<Self> {
        unsafe {
            let job = Job(OwnedHandle::from_raw_handle(CreateJobObjectW(None, None)?.0));
            let mut info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION::default();
            info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
            SetInformationJobObject(job.raw(), JobObjectExtendedLimitInformation, &info as *const _ as _, size_of_val(&info) as u32)?;
            let process = OwnedHandle::from_raw_handle(OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, false, pid)?.0);
            AssignProcessToJobObject(job.raw(), HANDLE(process.as_raw_handle()))?;
            Ok(job)
        }
    }
    fn raw(&self) -> HANDLE {
        HANDLE(self.0.as_raw_handle())
    }
    fn end(&self) {
        unsafe { let _ = TerminateJobObject(self.raw(), 1); }
    }
}

struct Session {
    writer: Mutex<Box<dyn Write + Send>>,
    master: Mutex<Option<Box<dyn MasterPty + Send>>>,
    job: Job,
}

#[derive(Default)]
pub struct Sessions {
    map: Mutex<HashMap<u32, Arc<Session>>>,
}

const MOST: usize = 32;

impl Sessions {
    fn get(&self, id: u32) -> Res<Arc<Session>> {
        self.map.lock().unwrap().get(&id).cloned().ok_or_else(|| "ESRCH: 이미 끝난 터미널입니다".into())
    }

    pub fn spawn(self: &Arc<Self>, call: ClaudeCall, cwd: &Path, cols: u16, rows: u16, out: Channel<InvokeResponseBody>) -> Res<u32> {
        let mut cmd = match call.bin {
            ClaudeBin::Home(exe) => CommandBuilder::new(exe),
            ClaudeBin::OnPath => match on_path(&["claude.exe", "claude.cmd"]) {
                Some(f) if f.extension().is_some_and(|e| e.eq_ignore_ascii_case("exe")) => CommandBuilder::new(f),
                Some(f) => {
                    let root = std::env::var("SystemRoot").unwrap_or_else(|_| "C:\\Windows".into());
                    let mut c = CommandBuilder::new(format!("{root}\\System32\\cmd.exe"));
                    c.args(["/d", "/c"]);
                    c.arg(f);
                    c
                }
                None => return fail("ENOENT", "Claude Code를 찾지 못했습니다"),
            },
        };
        cmd.args(&call.args);
        self.start(cmd, cwd, cols, rows, move |b| { let _ = out.send(b); })
    }

    fn start(self: &Arc<Self>, mut cmd: CommandBuilder, cwd: &Path, cols: u16, rows: u16, out: impl Fn(InvokeResponseBody) + Send + Sync + 'static) -> Res<u32> {
        if self.map.lock().unwrap().len() >= MOST {
            return fail("EAGAIN", "터미널이 너무 많이 열려 있습니다");
        }
        cmd.cwd(cwd);
        cmd.env("TERM", "xterm-256color");
        cmd.env("COLORTERM", "truecolor");
        // 이 앱을 Claude Code 안에서 켰더라도 안쪽 세션으로 오인하지 않게 한다
        for k in ["CLAUDECODE", "CLAUDE_CODE_CHILD_SESSION", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SESSION_ID"] {
            cmd.env_remove(k);
        }
        let any = |e: &dyn std::fmt::Display| format!("EIO: {e}");
        let pair = native_pty_system().openpty(size(cols, rows)?).map_err(|e| any(&e))?;
        let mut reader = pair.master.try_clone_reader().map_err(|e| any(&e))?;
        let writer = pair.master.take_writer().map_err(|e| any(&e))?;
        let mut child = pair.slave.spawn_command(cmd).map_err(|e| any(&e))?;
        drop(pair.slave);
        let Some(id) = child.process_id() else { return fail("EIO", "프로세스를 시작하지 못했습니다") };
        let job = Job::around(id).map_err(|e| { let _ = child.kill(); any(&e) })?;
        let session = Arc::new(Session { writer: Mutex::new(writer), master: Mutex::new(Some(pair.master)), job });
        self.map.lock().unwrap().insert(id, session.clone());

        let out = Arc::new(out);
        let send = out.clone();
        let reading = std::thread::spawn(move || {
            let mut buf = [0u8; 16384];
            while let Ok(n) = reader.read(&mut buf) {
                if n == 0 { break; }
                send(InvokeResponseBody::Raw(buf[..n].to_vec()));
            }
        });
        let all = self.clone();
        std::thread::spawn(move || {
            let code = child.wait().map(|s| s.exit_code()).unwrap_or(1);
            std::thread::sleep(Duration::from_millis(150)); // 마지막 화면이 나올 시간
            all.map.lock().unwrap().remove(&id);
            let master = session.master.lock().unwrap().take();
            drop(master); // ConPTY는 닫아야 출력이 끝난다
            let _ = reading.join();
            out(InvokeResponseBody::Json(format!("{{\"exitCode\":{code}}}")));
        });
        Ok(id)
    }

    pub fn write(&self, id: u32, data: &str) -> Res<()> {
        let s = self.get(id)?;
        let mut w = s.writer.lock().unwrap();
        w.write_all(data.as_bytes()).and_then(|_| w.flush()).map_err(io_err)
    }

    pub fn resize(&self, id: u32, cols: u16, rows: u16) -> Res<()> {
        let size = size(cols, rows)?;
        let s = self.get(id)?;
        let master = s.master.lock().unwrap();
        master.as_ref().map_or(Ok(()), |m| m.resize(size).map_err(|e| format!("EIO: {e}")))
    }

    pub fn kill(&self, id: u32) -> Res<()> {
        self.get(id)?.job.end();
        Ok(())
    }

    /// 화면을 다시 읽으면 터미널을 붙잡고 있던 쪽이 사라지므로 모두 끝낸다.
    pub fn end_all(&self) {
        for s in self.map.lock().unwrap().values() {
            s.job.end();
        }
    }
}

fn size(cols: u16, rows: u16) -> Res<PtySize> {
    if !(2..=500).contains(&cols) || !(1..=300).contains(&rows) {
        return fail("EINVAL", "터미널 크기가 잘못되었습니다");
    }
    Ok(PtySize { rows, cols, pixel_width: 0, pixel_height: 0 })
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::mpsc;

    fn cmd(line: &[&str]) -> CommandBuilder {
        let mut c = CommandBuilder::new("C:\\Windows\\System32\\cmd.exe");
        c.args(line);
        c
    }

    /// 끝날 때까지 받은 글과 종료 코드. ConPTY가 묻는 커서 위치에는 xterm.js처럼 답한다.
    fn drain(all: &Arc<Sessions>, id: u32, rx: mpsc::Receiver<InvokeResponseBody>, mut on: impl FnMut(&str)) -> (String, String) {
        let mut text = String::new();
        loop {
            match rx.recv_timeout(Duration::from_secs(20)).expect("응답 없음") {
                InvokeResponseBody::Raw(b) => {
                    let s = String::from_utf8_lossy(&b).into_owned();
                    if s.contains("\x1b[6n") { let _ = all.write(id, "\x1b[1;1R"); }
                    text += &s;
                    on(&text);
                }
                InvokeResponseBody::Json(j) => return (text, j),
            }
        }
    }

    #[test]
    fn terminal_reports_output_input_and_exit_code() {
        let all = Arc::new(Sessions::default());
        let (tx, rx) = mpsc::channel();
        let tx = Mutex::new(tx);
        let id = all.start(cmd(&["/d", "/q"]), Path::new("C:\\"), 80, 24, move |b| { let _ = tx.lock().unwrap().send(b); }).unwrap();
        all.resize(id, 100, 30).unwrap();
        let mut sent = false;
        let a = all.clone();
        let (text, end) = drain(&all, id, rx, |t| if !sent && t.contains("C:\\>") { sent = true; a.write(id, "echo 한글-%CD%& exit 3\r").unwrap(); });
        assert!(text.contains("한글-C:\\"), "{text}");
        assert_eq!(end, "{\"exitCode\":3}");
        assert!(all.write(id, "x").unwrap_err().starts_with("ESRCH"));
    }

    #[test]
    fn kill_ends_the_whole_tree() {
        let all = Arc::new(Sessions::default());
        let (tx, rx) = mpsc::channel();
        let tx = Mutex::new(tx);
        let id = all.start(cmd(&["/d", "/c", "echo up & ping -n 60 127.0.0.1"]), Path::new("C:\\"), 80, 24, move |b| { let _ = tx.lock().unwrap().send(b); }).unwrap();
        let from = std::time::Instant::now();
        let a = all.clone();
        let mut done = false;
        drain(&all, id, rx, |t| if !done && t.contains("up") { done = true; a.kill(id).unwrap(); });
        assert!(from.elapsed() < Duration::from_secs(15));
    }

    #[test]
    fn programs_are_found_in_absolute_path_folders_only() {
        let t = tempfile::tempdir().unwrap();
        std::fs::write(t.path().join("git.exe"), "").unwrap();
        let p = std::env::join_paths([Path::new("."), Path::new("bin"), t.path()]).unwrap();
        assert_eq!(find_in(&p, &["git.exe"]), Some(t.path().join("git.exe")));
        assert_eq!(find_in(std::ffi::OsStr::new(".;bin"), &["Cargo.toml"]), None);
    }

    #[test]
    fn tail_reads_the_end() {
        let t = tempfile::NamedTempFile::new().unwrap();
        std::fs::write(t.path(), "처음\n끝").unwrap();
        assert_eq!(tail(t.path(), 3).unwrap(), "끝".as_bytes());
        assert_eq!(tail(t.path(), 1000).unwrap(), "처음\n끝".as_bytes());
    }

    #[test]
    fn a_check_that_hangs_is_cut_off() {
        let from = Instant::now();
        let run = |line: &str| succeeds(std::process::Command::new("cmd").args(["/d", "/c", line]), Duration::from_millis(1500));
        assert_eq!((run("exit 0"), run("exit 1"), run("ping -n 20 127.0.0.1")), (Some(true), Some(false), None));
        assert!(from.elapsed() < Duration::from_secs(10));
        let own = std::env::current_exe().unwrap();
        assert!(kit(&own).claude && kit(&own).win);
    }

    #[test]
    fn python_is_missing_only_when_that_is_certain() {
        let system = |name: &str| PathBuf::from("C:\\Windows\\System32").join(name);
        let has = |only: &'static str, file: PathBuf, most| python(move |names| names.contains(&only).then(|| file.clone()), Duration::from_millis(most));
        assert!(!python(|_| None, Duration::from_secs(1)));
        assert!(!has("python.exe", system("where.exe"), 4000)); // 실행하면 실패한다 (Microsoft Store로 보내는 빈 파일처럼)
        assert!(has("python.exe", system("where.exe"), 0)); // 끝나기를 기다리지 못했다
        assert!(has("python.bat", PathBuf::from("python.bat"), 0));
    }

    #[test]
    fn git_reads_a_repository() {
        let t = tempfile::tempdir().unwrap();
        let g = |a: &[&str]| git(a, t.path()).unwrap();
        g(&["init", "-q"]);
        assert_ne!(g(&["rev-parse", "HEAD"]).0, 0);
        assert_eq!(g(&["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", "x"]).0, 0);
        let (code, out) = g(&["rev-parse", "HEAD"]);
        assert!(code == 0 && out.trim().len() == 40);
    }

    #[test]
    fn git_does_not_run_programs_named_in_the_repository() {
        let t = tempfile::tempdir().unwrap();
        let plain = |a: &[&str]| assert!(std::process::Command::new("git").args(a).current_dir(t.path()).creation_flags(CREATE_NO_WINDOW).output().unwrap().status.success());
        std::fs::write(t.path().join("a.md"), "x").unwrap();
        plain(&["init", "-q"]);
        plain(&["add", "a.md"]);
        plain(&["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "x"]);
        plain(&["config", "core.fsmonitor", "echo ran > ran.txt; false"]);
        for a in [&crate::policy::GIT_COUNT[..], &crate::policy::GIT_NEW, &crate::policy::GIT_LAST, &crate::policy::diff_args(&["docs".into()]).unwrap()] {
            assert_eq!(git(a, t.path()).unwrap().0, 0);
        }
        assert!(!t.path().join("ran.txt").exists());
        plain(&["status"]); // 막지 않으면 실제로 실행되는 설정이다
        assert!(t.path().join("ran.txt").exists());
    }
}
