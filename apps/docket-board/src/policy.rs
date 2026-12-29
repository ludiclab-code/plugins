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
        PermissionDenied => "EACCES", // EPERM은 이 앱이 거절한 것에만 쓴다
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

    /// Docket 플러그인을 켰는지 볼 Claude Code 설정 파일들. 토큰이 들어 있을 수 있어 화면에서는 읽을 수 없다.
    pub fn settings(&self, root: &str) -> Res<[PathBuf; 3]> {
        let dir = self.workdir(root)?.join(".claude");
        Ok([self.home.join(".claude\\settings.json"), dir.join("settings.json"), dir.join("settings.local.json")])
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

    /// 끝부분을 읽을 대화 기록. 연 프로젝트의 것만, 정해진 크기까지만 된다.
    pub fn log_tail(&self, path: &str, size: u64) -> Res<PathBuf> {
        let real = self.real(path)?;
        if size > MOST_TAIL || !self.is_session_log(&real) {
            return fail("EPERM", "연 프로젝트의 대화 기록만 읽습니다");
        }
        Ok(real)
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

    /// 폴더를 프로젝트로 열 때 할 일. 새로 만드는 폴더는 전에 연 적이 있어도 다시 묻는다.
    pub fn opening(&self, root: &Path, spelled: &str, new: bool) -> Opening {
        if new {
            Opening::Ask
        } else if self.projects.iter().any(|p| same(&p.path, root) && p.spelled.eq_ignore_ascii_case(spelled)) {
            Opening::Known
        } else if self.is_project(root) {
            Opening::Remember
        } else {
            Opening::Ask
        }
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

    /// 터미널에서 실행할 것. Claude Code를 대화 번호로 열거나 이어서 여는 것만 된다. 어떤 파일을 실행할지는 앱이 정한다.
    pub fn claude_call(&self, id: &str, again: bool) -> Res<ClaudeCall> {
        if !is_uuid(id) {
            return fail("EINVAL", "대화 번호가 아닙니다");
        }
        let exe = self.claude();
        let bin = if exe.is_file() { ClaudeBin::Home(exe) } else { ClaudeBin::OnPath };
        Ok(ClaudeCall { bin, args: vec![if again { "--resume" } else { "--session-id" }.into(), id.into()] })
    }
}

/// `Known`: 이미 연 폴더. `Remember`: 연 폴더를 다른 표기로 부른 것이라 묻지 않고 표기만 기억한다.
#[derive(Debug, PartialEq)]
pub enum Opening {
    Known,
    Remember,
    Ask,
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

const GIT_DIFF: [&str; 11] = [
    "diff", "HEAD", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames", "--relative", "--src-prefix=a/",
    "--dst-prefix=b/", "-U0", "--",
];
/// 파일 이름과 줄 수만 나온다
pub const GIT_COUNT: [&str; 7] = ["diff", "HEAD", "--numstat", "--no-ext-diff", "--no-textconv", "--no-renames", "--relative"];
pub const GIT_NEW: [&str; 3] = ["ls-files", "--others", "--exclude-standard"];
pub const GIT_LAST: [&str; 2] = ["rev-parse", "HEAD"];

/// 문서 폴더의 커밋하지 않은 변경을 보는 git 인자. 폴더는 프로젝트 안의 상대 경로만 된다.
pub fn diff_args(dirs: &[String]) -> Res<Vec<&str>> {
    let plain = |d: &String| {
        !d.contains([':', '\\'])
            && !d.chars().any(|c| c.is_control())
            && !d.starts_with(['/', '-'])
            && d.split('/').all(|p| !matches!(p, "" | "." | ".."))
    };
    if dirs.is_empty() || !dirs.iter().all(plain) {
        return fail("EPERM", "프로젝트 안의 폴더만 봅니다");
    }
    Ok(GIT_DIFF.into_iter().chain(dirs.iter().map(String::as_str)).collect())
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

const MOST_TAIL: u64 = 16_000_000;

/// 설정 파일들에서 Docket 플러그인을 켰는가. 껐으면 `Some(false)`, 적혀 있지 않으면 `None`. 형식을 알 수 없는 파일이 있으면 켠 것으로 본다.
pub fn docket_enabled(files: impl Iterator<Item = Option<Vec<u8>>>) -> Option<bool> {
    let mut on = std::collections::HashMap::new();
    for text in files.flatten() {
        let text = String::from_utf8_lossy(&text).into_owned();
        let Ok(all) = serde_json::from_str::<serde_json::Value>(text.trim_start_matches('\u{feff}')) else { return Some(true) };
        for (k, v) in all["enabledPlugins"].as_object().into_iter().flatten().filter(|(k, _)| k.starts_with("docket@")) {
            on.insert(k.clone(), *v != false);
        }
    }
    (!on.is_empty()).then(|| on.values().any(|v| *v))
}

/// `…/docs/.docket.json`이면 프로젝트의 맨 위 폴더.
pub fn mark_root(real: &Path) -> Option<PathBuf> {
    let root = real.parent()?.parent()?;
    is_mark(&below(root, real)?).then(|| root.to_path_buf())
}

fn is_mark(rest: &[String]) -> bool {
    matches!(rest, [docs, file] if docs == "docs" && MARKS.contains(&file.as_str()))
}

/// Docket을 쓰는 폴더인지: `docs/`에 표시 파일이 있다.
pub fn has_mark(root: &Path) -> bool {
    MARKS.iter().any(|m| root.join("docs").join(m).is_file())
}

pub fn is_uuid(s: &str) -> bool {
    s.len() == 36
        && s.bytes().enumerate().all(|(i, b)| {
            if matches!(i, 8 | 13 | 18 | 23) { b == b'-' } else { b.is_ascii_digit() || (b'a'..=b'f').contains(&b) }
        })
}

/// Claude Code가 대화 기록 폴더 이름을 짓는 방법(보드의 logNames와 같다). JS처럼 UTF-16 단위로 센다.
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
    use std::os::windows::process::CommandExt;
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

    #[test]
    fn marks() {
        let b = setup();
        assert!(has_mark(&b.root) && !has_mark(&b.base));
        for (name, docket) in [(".ld.json", true), ("STATUS.md", false)] {
            let dir = b.base.join(name);
            put(dir.join("docs").join(name));
            assert_eq!(has_mark(&dir), docket, "{name}");
        }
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
        let ok = std::process::Command::new("cmd").creation_flags(crate::run::CREATE_NO_WINDOW).args(["/d", "/c", "mklink", "/J"]).arg(&link).arg(b.base.join("work\\other\\docs")).output().unwrap();
        assert!(ok.status.success());
        assert!(read(&b, &inside(&b, "docs/link/STATUS.md")).is_err());
        assert!(b.p.openable(&b.p.real(&inside(&b, "docs/link/STATUS.md")).unwrap()).is_err());
        // 정션으로 연 폴더는 실제 폴더가 프로젝트면 된다
        let alias = b.base.join("alias");
        std::process::Command::new("cmd").creation_flags(crate::run::CREATE_NO_WINDOW).args(["/d", "/c", "mklink", "/J"]).arg(&alias).arg(&b.root).output().unwrap();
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
        for no in ["~/.claude/settings.json".into(), inside(&b, ".claude/settings.json"), inside(&b, ".claude/settings.local.json")] {
            assert!(read(&b, &no).is_err(), "{no}");
        }
        assert!(b.p.settings(&inside(&b, "")).unwrap().iter().all(|f| f.parent().unwrap().ends_with(".claude")));
        assert!(b.p.settings(&format!("{}/work/other", b.base.display())).is_err());
        let on = |l: &[&str]| docket_enabled(l.iter().map(|s| (*s != "없음").then(|| s.as_bytes().to_vec())));
        assert_eq!(on(&["\u{feff}{\"env\":{\"TOKEN\":\"s3cret\"},\"enabledPlugins\":{\"docket@ludiclab\":true}}", "없음", "{}"]), Some(true));
        assert_eq!(on(&["{\"enabledPlugins\":{\"docket@ludiclab\":true}}", "{\"enabledPlugins\":{\"docket@ludiclab\":false}}"]), Some(false));
        assert_eq!(on(&["{\"enabledPlugins\":{\"other@x\":true}}", "없음"]), None);
        assert_eq!(on(&["{ TOKEN"]), Some(true));
    }

    #[test]
    fn a_new_folder_is_always_asked() {
        let b = setup();
        let s = b.p.projects[0].spelled.clone();
        assert_eq!(b.p.opening(&b.root, &s, false), Opening::Known);
        assert_eq!(b.p.opening(&b.root, "D:/다른 표기", false), Opening::Remember);
        assert_eq!(b.p.opening(&b.base.join("work/other"), "x", false), Opening::Ask);
        assert_eq!(b.p.opening(&b.root, &s, true), Opening::Ask);
    }

    #[test]
    fn log_tail_of_open_projects_only() {
        let b = setup();
        let s = slug(&b.p.projects[0].spelled);
        let good = format!("~/.claude/projects/{s}/{ID}.jsonl");
        assert!(b.p.log_tail(&good, 2_000_000).is_ok());
        for (f, n) in [
            (good.as_str(), 99_000_000),
            (&format!("~/.claude/projects/other/{ID}.jsonl"), 10),
            (&format!("~/.claude/projects/{s}/../other/{ID}.jsonl"), 10),
            ("~/.ssh/id_rsa", 10),
            ("~/.claude/.credentials.json", 10),
            ("//server/share/a.jsonl", 10),
        ] {
            assert!(b.p.log_tail(f, n).is_err(), "{f} {n}");
        }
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
        let with = |id: &str, again| b.p.claude_call(id, again);
        assert_eq!(with(ID, true).unwrap(), ClaudeCall { bin: ClaudeBin::Home(b.p.claude()), args: v(&["--resume", ID]) });
        assert_eq!(with(ID, false).unwrap().args, v(&["--session-id", ID]));
        for no in ["", "x", "--dangerously-skip-permissions", &format!("{ID} -p"), &format!("{ID}&calc"), &ID.to_uppercase()] {
            assert!(with(no, true).is_err(), "{no}");
        }
        fs::remove_file(b.p.claude()).unwrap();
        assert_eq!(with(ID, true).unwrap().bin, ClaudeBin::OnPath);
    }

    #[test]
    fn diff_looks_inside_the_project_only() {
        assert_eq!(diff_args(&v(&["docs/plan/phase-1", "docs/계획"])).unwrap()[9..], ["-U0", "--", "docs/plan/phase-1", "docs/계획"]);
        for no in [&[][..], &["../other"], &["docs/../../x"], &["."], &["C:/x"], &["/x"], &["--output=x"], &["docs", "a\\b"]] {
            assert!(diff_args(&v(no)).is_err(), "{no:?}");
        }
    }

    #[test]
    fn diff_keeps_documents_only() {
        let d = "diff --git a/docs/a.md b/docs/a.md\n-- 상태: 진행\ndiff --git a/.env b/.env\n-KEY=1\ndiff --git \"a/b\\\".md\" \"b/b\\\".md\"\n-z\n";
        let out = only_documents(d);
        assert!(out.contains("상태: 진행") && out.contains("-z") && !out.contains("KEY"));
    }
}
