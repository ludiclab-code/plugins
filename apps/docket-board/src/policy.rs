//! 보드가 할 수 있는 일의 범위. 파일, git, Claude Code, 문서 열기의 허용 여부는 모두 여기서 정한다.
//! 화면(JS)이 무엇을 보내든 이 검사를 지나야 한다.

use std::path::{Component, Path, PathBuf};

pub type Res<T> = Result<T, String>;

pub fn fail<T>(code: &str, detail: impl std::fmt::Display) -> Res<T> {
    Err(format!("{code}: {detail}"))
}

pub fn io_err(e: std::io::Error) -> String {
    use std::io::ErrorKind::*;
    let code = match e.kind() {
        NotFound => "ENOENT",
        PermissionDenied => "EPERM",
        NotADirectory => "ENOTDIR",
        IsADirectory => "EISDIR",
        _ => "EIO",
    };
    format!("{code}: {e}")
}

/// 사용자가 확인 창에서 연 프로젝트. `spelled`는 보드가 부른 경로(바로 가기 폴더면 실제 경로와 다르다).
#[derive(Clone, Debug, serde::Serialize, serde::Deserialize)]
pub struct Project {
    pub path: PathBuf,
    pub spelled: String,
}

pub struct Policy {
    pub home: PathBuf,
    pub projects: Vec<Project>,
}

const MARKS: [&str; 2] = [".docket.json", ".ld.json"];
const PICTURES: [&str; 5] = ["png", "jpg", "jpeg", "webp", "gif"];
const PAGES: [&str; 3] = ["md", "html", "htm"];

impl Policy {
    /// 보드가 쓰는 표기(`~/x`, `C:/x`, 홈 기준 상대 경로)를 절대 경로로 바꾼다. 네트워크·장치 경로는 받지 않는다.
    pub fn absolute(&self, input: &str) -> Res<PathBuf> {
        if input.chars().any(|c| c.is_control()) {
            return fail("EINVAL", "경로에 쓸 수 없는 글자가 있습니다");
        }
        let s = input.replace('\\', "/");
        if s.starts_with('/') {
            return fail("EPERM", "네트워크나 장치 경로는 열지 않습니다");
        }
        let b = s.as_bytes();
        let (mut out, rest) = if b.len() >= 2 && b[0].is_ascii_alphabetic() && b[1] == b':' {
            if b.len() > 2 && b[2] != b'/' {
                return fail("EINVAL", "드라이브 기준 상대 경로는 쓸 수 없습니다");
            }
            (PathBuf::from(format!("{}:\\", b[0].to_ascii_uppercase() as char)), &s[2..])
        } else {
            (self.home.clone(), if s == "~" { "" } else { s.strip_prefix("~/").unwrap_or(&s) })
        };
        for part in rest.split('/') {
            match part {
                "" | "." => {}
                ".." => {
                    out.pop();
                }
                p if p.contains(':') || p.ends_with(['.', ' ']) => return fail("EINVAL", "쓸 수 없는 경로입니다"),
                p => out.push(p),
            }
        }
        Ok(out)
    }

    /// 링크를 모두 따라간 실제 경로. 끝부분이 없는 파일이면 있는 폴더까지만 따라간다.
    pub fn real(&self, input: &str) -> Res<PathBuf> {
        Ok(real_path(&self.absolute(input)?))
    }

    /// 프로젝트 안에 다른 프로젝트가 있으면 안쪽 것으로 본다.
    fn project_of(&self, real: &Path) -> Option<(&Project, Vec<String>)> {
        self.projects.iter().filter_map(|p| below(&p.path, real).map(|rest| (p, rest))).min_by_key(|(_, rest)| rest.len())
    }

    pub fn is_project(&self, real: &Path) -> bool {
        self.projects.iter().any(|p| below(&p.path, real).is_some_and(|r| r.is_empty()))
    }

    /// 읽거나 시각을 볼 수 있는 파일: 연 프로젝트의 `.md`, 그림, Docket 표시 파일, 그 프로젝트의 대화 기록, Claude Code의 계획.
    pub fn readable(&self, real: &Path) -> Res<()> {
        if let Some((_, rest)) = self.project_of(real) {
            let ext = ext(real);
            if ext == "md" || PICTURES.contains(&ext.as_str()) || is_mark(&rest) {
                return Ok(());
            }
        }
        if self.is_session_log(real) || self.is_plan(real) {
            return Ok(());
        }
        fail("EPERM", "보드가 읽을 수 있는 파일이 아닙니다")
    }

    /// 있는지만 물을 수 있는 파일: 읽을 수 있는 것, 이름을 볼 수 있는 연 프로젝트의 파일, 폴더 고르기에 쓰는 표시 파일, Claude Code.
    pub fn probeable(&self, real: &Path) -> Res<()> {
        if mark_root(real).is_some() || same(real, &self.claude()) || self.project_of(real).is_some() {
            return Ok(());
        }
        self.readable(real)
    }

    /// 폴더 안을 볼 때 파일 이름까지 보여도 되는가. 연 프로젝트 밖에서는 하위 폴더 이름만 보인다.
    pub fn lists_files(&self, real: &Path) -> bool {
        self.project_of(real).is_some()
    }

    pub fn claude(&self) -> PathBuf {
        real_path(&self.home.join(".local\\bin\\claude.exe"))
    }

    /// Claude Code 설정 파일. 토큰이 들어 있을 수 있어 `docket_enabled`로 거른 것만 화면으로 보낸다.
    pub fn is_settings(&self, real: &Path) -> bool {
        same(real, &real_path(&self.home.join(".claude\\settings.json")))
            || self.project_of(real).is_some_and(|(_, rest)| {
                matches!(rest.as_slice(), [dir, file] if dir == ".claude" && matches!(file.as_str(), "settings.json" | "settings.local.json"))
            })
    }

    /// Claude Code가 확인을 기다리며 적어 두는 계획: `plans/<이름>.md`, `plans/<대화>-drafts/plan-for-review.md`
    fn is_plan(&self, real: &Path) -> bool {
        let Some(rest) = below(&real_path(&self.home.join(".claude\\plans")), real) else { return false };
        match rest.as_slice() {
            [file] => file.strip_suffix(".md").is_some_and(|n| !n.is_empty() && n.bytes().all(|b| b.is_ascii_alphanumeric() || b"-_".contains(&b))),
            [dir, file] => dir.strip_suffix("-drafts").is_some_and(is_uuid) && file == "plan-for-review.md",
            _ => false,
        }
    }

    /// 보드가 PowerShell로 하려는 "대화 기록의 끝부분 읽기"를 알아본다. PowerShell은 실행하지 않고 앱이 직접 읽는다.
    pub fn log_tail(&self, args: &[String]) -> Res<(PathBuf, u64)> {
        let refuse = || fail("EPERM", "정해진 명령만 실행합니다");
        let Some([script]) = strip(args, &["-NoProfile", "-NonInteractive", "-Command"]) else { return refuse() };
        let found = script.strip_prefix(TAIL[0]).and_then(|s| s.split_once(TAIL[1])).and_then(|(file, s)| Some((file, s.strip_suffix(TAIL[2])?)));
        let Some((file, Ok(size))) = found.map(|(f, n)| (f, n.parse::<u64>())) else { return refuse() };
        let real = self.real(&format!("~/{file}"))?;
        if size > MOST_TAIL || !self.is_session_log(&real) {
            return refuse();
        }
        Ok((real, size))
    }

    fn is_session_log(&self, real: &Path) -> bool {
        let base = real_path(&self.home.join(".claude\\projects"));
        let Some(rest) = below(&base, real) else { return false };
        let [dir, file] = rest.as_slice() else { return false };
        file.strip_suffix(".jsonl").is_some_and(is_uuid)
            && self.projects.iter().any(|p| {
                [p.path.to_string_lossy().as_ref(), &p.spelled].iter().any(|s| slug(s).eq_ignore_ascii_case(dir))
            })
    }

    /// 프로젝트로 열 수 있는 폴더인가. 드라이브 전체나 홈 폴더 전체가 범위에 들어가는 것을 막는다.
    pub fn may_be_project(&self, root: &Path) -> Res<()> {
        if root.parent().is_none() || below(root, &real_path(&self.home)).is_some() {
            return fail("EPERM", "드라이브나 사용자 폴더 전체는 프로젝트로 열 수 없습니다");
        }
        Ok(())
    }

    /// 명령을 실행할 폴더. 연 프로젝트의 맨 위 폴더만 된다.
    pub fn workdir(&self, cwd: &str) -> Res<PathBuf> {
        let dir = self.absolute(cwd)?;
        if !self.is_project(&real_path(&dir)) {
            return fail("EPERM", "연 프로젝트 폴더가 아닙니다");
        }
        Ok(dir)
    }

    pub fn openable(&self, real: &Path) -> Res<()> {
        let ext = ext(real);
        if self.project_of(real).is_some() && (PAGES.contains(&ext.as_str()) || PICTURES.contains(&ext.as_str())) {
            return Ok(());
        }
        fail("EPERM", "프로젝트의 문서와 그림만 엽니다")
    }

    /// 터미널에서 실행할 것. Claude Code를 정해진 두 가지 방법으로 여는 것만 된다.
    pub fn claude_call(&self, file: &str, args: &[String]) -> Res<ClaudeCall> {
        let (how, tail) = if file.eq_ignore_ascii_case("cmd.exe") {
            match args {
                [a, b, c, tail @ ..] if a == "/d" && b == "/c" && c == "claude" => (ClaudeBin::OnPath, tail),
                _ => return fail("EPERM", "Claude Code만 실행합니다"),
            }
        } else if same(&self.real(file)?, &self.claude()) {
            (ClaudeBin::Home(self.claude()), args)
        } else {
            return fail("EPERM", "Claude Code만 실행합니다");
        };
        match tail {
            [flag, id] if (flag == "--resume" || flag == "--session-id") && is_uuid(id) => {
                Ok(ClaudeCall { bin: how, args: tail.to_vec() })
            }
            _ => fail("EPERM", "Claude Code에 줄 수 없는 옵션입니다"),
        }
    }
}

#[derive(Debug, PartialEq)]
pub enum ClaudeBin {
    Home(PathBuf),
    OnPath,
}

#[derive(Debug, PartialEq)]
pub struct ClaudeCall {
    pub bin: ClaudeBin,
    pub args: Vec<String>,
}

const GIT_HEAD: [&str; 4] = ["--no-optional-locks", "--literal-pathspecs", "-c", "core.quotepath=false"];
const GIT_DIFF: [&str; 11] = [
    "diff", "HEAD", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames", "--relative", "--src-prefix=a/",
    "--dst-prefix=b/", "-U0", "--",
];

/// 파일 이름과 줄 수만 나온다
const GIT_COUNT: [&str; 7] = ["diff", "HEAD", "--numstat", "--no-ext-diff", "--no-textconv", "--no-renames", "--relative"];
const GIT_NEW: [&str; 3] = ["ls-files", "--others", "--exclude-standard"];

/// 보드가 쓰는 읽기 전용 git 명령 네 가지만 받는다.
pub fn git_args(args: &[String]) -> Res<()> {
    let refuse = || fail("EPERM", "정해진 읽기 전용 git 명령만 실행합니다");
    let Some(rest) = strip(args, &GIT_HEAD) else { return refuse() };
    if rest == ["rev-parse", "HEAD"] || rest == GIT_COUNT || rest == GIT_NEW {
        return Ok(());
    }
    let Some(dirs) = strip(rest, &GIT_DIFF) else { return refuse() };
    let plain = |d: &String| {
        !d.contains([':', '\\'])
            && !d.chars().any(|c| c.is_control())
            && !d.starts_with(['/', '-'])
            && d.split('/').all(|p| !matches!(p, "" | "." | ".."))
    };
    if dirs.is_empty() || !dirs.iter().all(plain) {
        return refuse();
    }
    Ok(())
}

fn strip<'a>(args: &'a [String], head: &[&str]) -> Option<&'a [String]> {
    (args.len() >= head.len() && args.iter().zip(head).all(|(a, h)| a == h)).then(|| &args[head.len()..])
}

/// diff 결과에서 `.md` 파일 부분만 남긴다. 소스나 설정 파일의 내용은 화면으로 보내지 않는다.
pub fn only_documents(diff: &str) -> String {
    let (mut out, mut keep) = (String::new(), false);
    for line in diff.split_inclusive('\n') {
        if line.starts_with("diff --git ") {
            keep = line.trim_end().trim_end_matches('"').to_lowercase().ends_with(".md");
        }
        if keep {
            out.push_str(line);
        }
    }
    out
}

/// 보드 0.9.7이 대화 기록의 끝을 읽는 명령. 파일 경로와 바이트 수가 사이에 들어간다.
const TAIL: [&str; 3] = [
    "$s=[IO.File]::Open((Join-Path $env:USERPROFILE '",
    "'),'Open','Read','ReadWrite,Delete');$n=[Math]::Min($s.Length,",
    ");[void]$s.Seek(-$n,'End');$b=New-Object byte[] $n;$r=0;while($r -lt $n){$k=$s.Read($b,$r,$n-$r);if(!$k){break};$r+=$k};[Console]::Out.Write([Convert]::ToBase64String($b,0,$r)+'.')",
];
const MOST_TAIL: u64 = 16_000_000;

/// 보드 0.9.7이 필요한 프로그램이 있는지 묻는 명령. 이 글과 똑같을 때만 앱이 대신 찾아 답한다.
pub const SCAN: &str = "where claude >nul 2>nul && echo has:claude& where git >nul 2>nul && echo has:git& (python3 -c \"\" || python -c \"\" || py -3 -c \"\") >nul 2>nul && echo has:python3& echo has:end";

/// Claude Code 설정에서 Docket 플러그인을 켰는지만 남긴다. 읽을 수 없는 형식이면 보드도 그렇게 알도록 빈 글을 준다.
pub fn docket_enabled(settings: &[u8]) -> String {
    let text = String::from_utf8_lossy(settings);
    let Ok(all) = serde_json::from_str::<serde_json::Value>(text.trim_start_matches('\u{feff}')) else { return String::new() };
    let on: serde_json::Map<_, _> = all["enabledPlugins"].as_object().into_iter().flatten()
        .filter(|(k, _)| k.starts_with("docket@"))
        .map(|(k, v)| (k.clone(), (*v != false).into()))
        .collect();
    serde_json::json!({ "enabledPlugins": on }).to_string()
}

/// `…/docs/.docket.json`이면 프로젝트의 맨 위 폴더.
pub fn mark_root(real: &Path) -> Option<PathBuf> {
    let root = real.parent()?.parent()?;
    is_mark(&below(root, real)?).then(|| root.to_path_buf())
}

fn is_mark(rest: &[String]) -> bool {
    matches!(rest, [docs, file] if docs == "docs" && MARKS.contains(&file.as_str()))
}

pub fn is_uuid(s: &str) -> bool {
    s.len() == 36
        && s.bytes().enumerate().all(|(i, b)| {
            if matches!(i, 8 | 13 | 18 | 23) { b == b'-' } else { b.is_ascii_digit() || (b'a'..=b'f').contains(&b) }
        })
}

/// Claude Code가 대화 기록 폴더 이름을 짓는 방법(보드의 logFile과 같다). JS처럼 UTF-16 단위로 센다.
fn slug(root: &str) -> String {
    root.encode_utf16()
        .map(|u| char::from_u32(u as u32).filter(|c| c.is_ascii_alphanumeric()).unwrap_or('-'))
        .collect()
}

fn ext(p: &Path) -> String {
    p.extension().map(|e| e.to_string_lossy().to_lowercase()).unwrap_or_default()
}

fn parts(p: &Path) -> Vec<String> {
    p.components()
        .filter(|c| !matches!(c, Component::RootDir))
        .map(|c| c.as_os_str().to_string_lossy().to_lowercase())
        .collect()
}

/// `path`가 `root`이거나 그 안에 있으면 나머지 부분(소문자). Windows처럼 대소문자를 가리지 않는다.
fn below(root: &Path, path: &Path) -> Option<Vec<String>> {
    let (r, p) = (parts(root), parts(path));
    (p.len() >= r.len() && p[..r.len()] == r[..]).then(|| p[r.len()..].to_vec())
}

pub fn same(a: &Path, b: &Path) -> bool {
    parts(a) == parts(b)
}

fn real_path(path: &Path) -> PathBuf {
    let mut tail = Vec::new();
    let mut at = path;
    loop {
        if let Ok(found) = std::fs::canonicalize(at) {
            let mut out = plain_path(&found);
            out.extend(tail.iter().rev());
            return out;
        }
        match (at.parent(), at.file_name()) {
            (Some(up), Some(name)) => {
                tail.push(name);
                at = up;
            }
            _ => return path.to_path_buf(),
        }
    }
}

/// `\\?\C:\x`를 `C:\x`로 바꾼다.
fn plain_path(p: &Path) -> PathBuf {
    let s = p.to_string_lossy();
    match s.strip_prefix(r"\\?\") {
        Some(r) if r.starts_with(r"UNC\") => PathBuf::from(format!(r"\\{}", &r[4..])),
        Some(r) if r.as_bytes().get(1) == Some(&b':') => PathBuf::from(r),
        _ => p.to_path_buf(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;

    const ID: &str = "0a1b2c3d-1111-4222-8333-444455556666";

    struct Box {
        _dir: tempfile::TempDir,
        p: Policy,
        root: PathBuf,
        base: PathBuf,
    }

    fn put(p: PathBuf) {
        fs::create_dir_all(p.parent().unwrap()).unwrap();
        fs::write(p, "x").unwrap();
    }

    fn setup() -> Box {
        let dir = tempfile::tempdir().unwrap();
        let base = real_path(dir.path());
        let (home, root) = (base.join("home"), base.join("work\\앱"));
        for f in ["docs/.docket.json", "docs/STATUS.md", "docs/a.png", "docs/run.bat", ".env", "secret.key", "src/main.rs", "CLAUDE.md", ".git/config", ".claude/settings.local.json"] {
            put(root.join(f));
        }
        put(base.join("work/other/docs/.docket.json"));
        put(base.join("work/other/docs/STATUS.md"));
        put(base.join("work/other/.env"));
        put(home.join(".local/bin/claude.exe"));
        put(home.join(".local/bin/evil.exe"));
        put(home.join(".ssh/id_rsa"));
        let spelled = root.to_string_lossy().replace('\\', "/");
        for s in [slug(&spelled), "other".into()] {
            put(home.join(format!(".claude/projects/{s}/{ID}.jsonl")));
        }
        put(home.join(format!(".claude/projects/{}/notes.jsonl", slug(&spelled))));
        put(home.join(".claude/.credentials.json"));
        let p = Policy { home, projects: vec![Project { path: root.clone(), spelled }] };
        Box { _dir: dir, p, root, base }
    }

    fn read(b: &Box, p: &str) -> Res<()> {
        b.p.readable(&b.p.real(p)?)
    }
    fn inside(b: &Box, p: &str) -> String {
        format!("{}/{p}", b.root.display())
    }
    fn v(a: &[&str]) -> Vec<String> {
        a.iter().map(|s| s.to_string()).collect()
    }

    #[test]
    fn reads_documents_of_an_open_project_only() {
        let b = setup();
        for ok in ["docs/STATUS.md", "DOCS/status.MD", "docs/.docket.json", "CLAUDE.md", "docs/없음.md", "docs/a.png", "docs/ui/b.GIF"] {
            assert_eq!(read(&b, &inside(&b, ok)), Ok(()), "{ok}");
        }
        for no in [".env", "secret.key", "src/main.rs", ".git/config", ".claude/settings.local.json", "docs/a.svg", "../other/a.png", "../other/docs/STATUS.md", "docs/../../other/.env"] {
            assert!(read(&b, &inside(&b, no)).unwrap_err().starts_with("EPERM"), "{no}");
        }
        assert!(read(&b, &format!("{}/work/other/docs/.docket.json", b.base.display())).is_err());
        assert!(read(&b, "~/.ssh/id_rsa").is_err());
        assert!(read(&b, "~/.claude/.credentials.json").is_err());
    }

    #[test]
    fn a_sibling_with_the_same_prefix_is_outside() {
        let b = setup();
        put(b.base.join("work/앱2/a.md"));
        assert!(read(&b, &format!("{}/work/앱2/a.md", b.base.display())).is_err());
    }

    #[test]
    fn a_project_inside_another_is_its_own() {
        let mut b = setup();
        let inner = b.root.join("sub");
        put(inner.join("docs/.docket.json"));
        assert!(read(&b, &inside(&b, "sub/docs/.docket.json")).is_err());
        b.p.projects.push(Project { spelled: inner.to_string_lossy().into(), path: inner });
        assert_eq!(read(&b, &inside(&b, "sub/docs/.docket.json")), Ok(()));
    }

    #[test]
    fn links_are_judged_by_their_target() {
        let b = setup();
        // 정션은 관리자 권한 없이 만들 수 있다
        let link = b.root.join("docs\\link");
        let ok = std::process::Command::new("cmd").args(["/d", "/c", "mklink", "/J"]).arg(&link).arg(b.base.join("work\\other\\docs")).output().unwrap();
        assert!(ok.status.success());
        assert!(read(&b, &inside(&b, "docs/link/STATUS.md")).is_err());
        assert!(b.p.openable(&b.p.real(&inside(&b, "docs/link/STATUS.md")).unwrap()).is_err());
        // 정션으로 연 폴더는 실제 폴더가 프로젝트면 된다
        let alias = b.base.join("alias");
        std::process::Command::new("cmd").args(["/d", "/c", "mklink", "/J"]).arg(&alias).arg(&b.root).output().unwrap();
        assert_eq!(read(&b, &format!("{}/docs/STATUS.md", alias.display())), Ok(()));
    }

    #[test]
    fn session_logs_only_of_open_projects() {
        let b = setup();
        let s = slug(&b.p.projects[0].spelled);
        assert_eq!(read(&b, &format!("~/.claude/projects/{s}/{ID}.jsonl")), Ok(()));
        for no in [format!("other/{ID}.jsonl"), format!("{s}/notes.jsonl"), format!("{s}/../other/{ID}.jsonl"), format!("{s}/x/{ID}.jsonl")] {
            assert!(read(&b, &format!("~/.claude/projects/{no}")).is_err(), "{no}");
        }
    }

    #[test]
    fn plans_by_their_known_names_only() {
        let b = setup();
        for ok in ["calm-blue_fox.md".into(), format!("{ID}-drafts/plan-for-review.md")] {
            assert_eq!(read(&b, &format!("~/.claude/plans/{ok}")), Ok(()), "{ok}");
        }
        for no in ["a.json".into(), "x/a.md".into(), format!("{ID}-drafts/other.md"), "x-drafts/plan-for-review.md".into(), "../CLAUDE.md".into()] {
            assert!(read(&b, &format!("~/.claude/plans/{no}")).is_err(), "{no}");
        }
    }

    #[test]
    fn settings_show_the_docket_switch_only() {
        let b = setup();
        let is = |p: &str| b.p.is_settings(&b.p.real(p).unwrap());
        assert!(is("~/.claude/settings.json") && is(&inside(&b, ".claude/settings.json")) && is(&inside(&b, ".claude/settings.local.json")));
        assert!(!is("~/.claude/.credentials.json") && !is(&inside(&b, "settings.json")) && !is(&format!("{}/work/other/.claude/settings.json", b.base.display())));
        let out = docket_enabled("\u{feff}{\"env\":{\"TOKEN\":\"s3cret\"},\"enabledPlugins\":{\"docket@ludiclab\":true,\"other@x\":true}}".as_bytes());
        assert_eq!(out, r#"{"enabledPlugins":{"docket@ludiclab":true}}"#);
        assert_eq!(docket_enabled(b"{}"), r#"{"enabledPlugins":{}}"#);
        assert_eq!(docket_enabled(b"{ TOKEN"), "");
    }

    #[test]
    fn log_tail_of_open_projects_only() {
        let b = setup();
        let s = slug(&b.p.projects[0].spelled);
        let ask = |file: &str, n: &str| b.p.log_tail(&v(&["-NoProfile", "-NonInteractive", "-Command", &[TAIL[0], file, TAIL[1], n, TAIL[2]].concat()]));
        let good = format!(".claude/projects/{s}/{ID}.jsonl");
        assert_eq!(ask(&good, "2000000").unwrap().1, 2_000_000);
        for (f, n) in [
            (good.as_str(), "99000000"),
            (&good, "1);calc;("),
            (&good, "-1"),
            (&format!(".claude/projects/other/{ID}.jsonl"), "10"),
            (".ssh/id_rsa", "10"),
            (".claude/.credentials.json", "10"),
            ("x');calc;('", "10"),
        ] {
            assert!(ask(f, n).is_err(), "{f} {n}");
        }
        assert!(b.p.log_tail(&v(&["-NoProfile", "-NonInteractive", "-Command", "calc"])).is_err());
        assert!(b.p.log_tail(&v(&["-Command", "calc"])).is_err());
    }

    #[test]
    fn slug_matches_the_board() {
        assert_eq!(slug("D:/work/MyApp"), "D--work-MyApp");
        assert_eq!(slug("D:/작업 a_b"), "D-----a-b");
    }

    #[test]
    fn odd_paths_are_refused() {
        let b = setup();
        for p in ["//server/share/a.md", r"\\server\share\a.md", r"\\?\C:\a.md", r"\\.\pipe\x", "/etc/a.md", "C:a.md", "a\0.md"] {
            assert!(b.p.real(p).is_err(), "{p}");
        }
        for p in ["docs/STATUS.md:stream", "docs/STATUS.md.", "docs/STATUS.md ", ".env::$DATA"] {
            assert!(b.p.real(&inside(&b, p)).is_err(), "{p}");
        }
    }

    #[test]
    fn existence_is_told_for_known_files_only() {
        let b = setup();
        let ask = |p: &str| b.p.probeable(&b.p.real(p).unwrap());
        assert_eq!(ask(&format!("{}/work/other/docs/.docket.json", b.base.display())), Ok(()));
        assert_eq!(ask("~/.local/bin/claude.exe"), Ok(()));
        assert!(ask("~/.ssh/id_rsa").is_err());
        assert!(ask("~/.ssh/no_such_file").is_err());
        assert!(ask(&format!("{}/work/other/.env", b.base.display())).is_err());
        assert_eq!(ask(&inside(&b, "docs/ui/a.html")), Ok(()));
    }

    #[test]
    fn file_names_are_listed_inside_projects_only() {
        let b = setup();
        assert!(b.p.lists_files(&b.root.join("docs")));
        assert!(!b.p.lists_files(&b.p.home));
    }

    #[test]
    fn whole_drive_or_home_cannot_be_a_project() {
        let b = setup();
        assert!(b.p.may_be_project(Path::new("C:\\")).is_err());
        assert!(b.p.may_be_project(&b.p.home).is_err());
        assert!(b.p.may_be_project(&b.base).is_err());
        assert_eq!(b.p.may_be_project(&b.root), Ok(()));
    }

    #[test]
    fn commands_run_in_a_project_root_only() {
        let b = setup();
        assert!(b.p.workdir(&inside(&b, "")).is_ok());
        for no in [inside(&b, "docs"), "~".into(), format!("{}/work/other", b.base.display())] {
            assert!(b.p.workdir(&no).is_err(), "{no}");
        }
    }

    #[test]
    fn opens_documents_never_programs() {
        let b = setup();
        let open = |p: &str| b.p.openable(&b.p.real(&inside(&b, p)).unwrap());
        assert_eq!(open("docs/STATUS.md"), Ok(()));
        assert_eq!(open("docs/a.png"), Ok(()));
        assert_eq!(open("docs/ui/a.html"), Ok(()));
        for no in ["docs/run.bat", ".env", "docs", "src/main.rs", "x.exe", "x.lnk", "x.url", "x.hta", "x.md.exe"] {
            assert!(open(no).is_err(), "{no}");
        }
        assert!(b.p.openable(&b.base.join("work/other/docs/STATUS.md")).is_err());
    }

    #[test]
    fn only_claude_with_a_session_id() {
        let b = setup();
        let exe = b.p.claude().display().to_string();
        assert!(b.p.claude_call(&exe, &v(&["--resume", ID])).is_ok());
        assert!(b.p.claude_call("~/.local/bin/claude.exe", &v(&["--session-id", ID])).is_ok());
        assert_eq!(b.p.claude_call("cmd.exe", &v(&["/d", "/c", "claude", "--resume", ID])).unwrap().bin, ClaudeBin::OnPath);
        for (f, a) in [
            (exe.as_str(), v(&[])),
            (&exe, v(&["--resume", "x"])),
            (&exe, v(&["--resume", ID, "--dangerously-skip-permissions"])),
            (&exe, v(&["-p", ID])),
            ("~/.local/bin/evil.exe", v(&["--resume", ID])),
            ("powershell.exe", v(&["--resume", ID])),
            ("cmd.exe", v(&["/d", "/c", "calc"])),
            ("cmd.exe", v(&["/d", "/c", "claude", "--resume", "x&calc"])),
            ("cmd.exe", v(&["/d", "/c", "claude", "--resume", ID, "&calc"])),
            ("cmd.exe", v(&["/c", "claude", "--resume", ID])),
        ] {
            assert!(b.p.claude_call(f, &a).is_err(), "{f} {a:?}");
        }
    }

    #[test]
    fn only_the_known_read_only_git_commands() {
        let with = |rest: &[&str]| [v(&GIT_HEAD), v(rest)].concat();
        let diff = |dirs: &[&str]| [v(&GIT_HEAD), v(&GIT_DIFF), v(dirs)].concat();
        assert_eq!(git_args(&with(&["rev-parse", "HEAD"])), Ok(()));
        assert_eq!(git_args(&diff(&["docs/plan/phase-1", "docs/계획"])), Ok(()));
        assert_eq!(git_args(&with(&GIT_COUNT)), Ok(()));
        assert_eq!(git_args(&with(&GIT_NEW)), Ok(()));
        for no in [
            v(&["rev-parse", "HEAD"]),
            with(&["push"]),
            with(&["rev-parse", "HEAD", "--git-dir"]),
            with(&["diff", "HEAD", "--output=x"]),
            with(&["diff", "HEAD"]),
            [with(&GIT_COUNT), v(&["-p"])].concat(),
            [with(&GIT_NEW), v(&["../other"])].concat(),
            with(&["-c", "core.pager=calc", "rev-parse", "HEAD"]),
            with(&["commit", "-am", "x"]),
            diff(&[]),
            diff(&["../other"]),
            diff(&["."]),
            diff(&["C:/x"]),
            diff(&["/x"]),
            diff(&["--output=x"]),
        ] {
            assert!(git_args(&no).is_err(), "{no:?}");
        }
    }

    #[test]
    fn diff_keeps_documents_only() {
        let d = "diff --git a/docs/a.md b/docs/a.md\n-- 상태: 진행\ndiff --git a/.env b/.env\n-KEY=1\ndiff --git \"a/b\\\".md\" \"b/b\\\".md\"\n-z\n";
        let out = only_documents(d);
        assert!(out.contains("상태: 진행") && out.contains("-z") && !out.contains("KEY"));
    }
}
