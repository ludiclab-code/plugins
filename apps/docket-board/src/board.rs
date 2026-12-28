//! 보드 HTML을 찾고, 사용자가 승인한 내용만 화면에 올린다.
//! 승인한 파일은 앱 데이터 폴더에 사본을 두고 해시로 확인한다. 보드 파일 자체는 고치지 않는다.

use crate::policy::Project;
use base64::{engine::general_purpose::STANDARD, Engine};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

/// 앱이 기억하는 것. `config.json` 하나에 둔다.
#[derive(Default, Serialize, Deserialize)]
#[serde(default)]
pub struct Config {
    /// 승인한 보드: 해시 -> 플러그인 버전
    pub boards: BTreeMap<String, String>,
    /// 마지막으로 승인한 보드의 해시
    pub current: String,
    /// 확인 창에서 연 프로젝트
    pub projects: Vec<Project>,
    pub window: Option<(f64, f64, bool)>,
}

pub struct Store {
    dir: PathBuf,
    pub config: Config,
}

impl Store {
    pub fn open(dir: PathBuf) -> Self {
        let config = std::fs::read(dir.join("config.json")).ok().and_then(|b| serde_json::from_slice(&b).ok()).unwrap_or_default();
        Self { dir, config }
    }

    pub fn save(&self) -> std::io::Result<()> {
        std::fs::create_dir_all(&self.dir)?;
        let tmp = self.dir.join("config.json.tmp");
        std::fs::write(&tmp, serde_json::to_vec_pretty(&self.config)?)?;
        std::fs::rename(tmp, self.dir.join("config.json"))
    }

    fn copy_of(&self, hash: &str) -> PathBuf {
        self.dir.join("boards").join(format!("{hash}.html"))
    }

    fn approve(&mut self, hash: &str, version: &str, html: &[u8]) -> std::io::Result<()> {
        std::fs::create_dir_all(self.dir.join("boards"))?;
        std::fs::write(self.copy_of(hash), html)?;
        self.config.boards.insert(hash.into(), version.into());
        self.config.current = hash.into();
        self.save()
    }

    /// 마지막으로 승인한 사본. 내용이 승인한 것과 다르면 쓰지 않는다.
    fn last_approved(&self) -> Option<Vec<u8>> {
        let hash = &self.config.current;
        self.config.boards.get(hash)?;
        std::fs::read(self.copy_of(hash)).ok().filter(|html| sha256(html) == *hash)
    }
}

pub struct Question {
    pub version: String,
    pub before: Option<String>,
    pub hash: String,
}

/// 띄울 보드를 고른다. 처음 보는 내용이면 `ask`로 묻는다. 쓸 수 있는 것이 없으면 None.
pub fn choose(store: &mut Store, home: &Path, ask: impl FnOnce(Question) -> bool) -> Option<Vec<u8>> {
    if let Some((version, file)) = installed(home) {
        if let Ok(html) = std::fs::read(&file) {
            let hash = sha256(&html);
            let known = store.config.boards.contains_key(&hash);
            let before = store.config.boards.get(&store.config.current).cloned();
            if known || ask(Question { version: version.clone(), before, hash: hash.clone() }) {
                if !known || store.config.current != hash {
                    let _ = store.approve(&hash, &version, &html);
                }
                return Some(html);
            }
        }
    }
    store.last_approved()
}

/// 설치된 플러그인의 보드. 설치 목록에 적힌 폴더를 먼저 보고, 없으면 가장 높은 버전을 쓴다.
fn installed(home: &Path) -> Option<(String, PathBuf)> {
    let cache = home.join(".claude/plugins/cache/ludiclab/docket");
    let board = |dir: &Path| {
        let file = dir.join("board/index.html");
        // 플러그인 폴더 밖을 가리키는 기록이나 링크는 쓰지 않는다
        let inside = std::fs::canonicalize(&file).ok()?.starts_with(std::fs::canonicalize(&cache).ok()?);
        inside.then(|| (dir.file_name().unwrap_or_default().to_string_lossy().into_owned(), file))
    };
    let listed = std::fs::read(home.join(".claude/plugins/installed_plugins.json"))
        .ok()
        .and_then(|b| serde_json::from_slice::<serde_json::Value>(&b).ok())
        .and_then(|j| Some(PathBuf::from(j.get("plugins")?.get("docket@ludiclab")?.get(0)?.get("installPath")?.as_str()?)));
    if let Some(found) = listed.and_then(|p| board(&p)) {
        return Some(found);
    }
    let number = |v: &str| v.split('.').map(|n| n.parse::<u64>().ok()).collect::<Option<Vec<_>>>();
    std::fs::read_dir(&cache)
        .ok()?
        .flatten()
        .filter_map(|e| board(&e.path()))
        .filter_map(|(v, f)| Some((number(&v)?, v, f)))
        .max_by(|a, b| a.0.cmp(&b.0))
        .map(|(_, v, f)| (v, f))
}

fn sha256(data: &[u8]) -> String {
    Sha256::digest(data).iter().map(|b| format!("{b:02x}")).collect()
}

/// 페이지에 원래 들어 있던 스크립트만 해시로 허용한다. 문서에서 온 글이 스크립트로 바뀌어도 실행되지 않는다.
pub fn csp(html: &[u8]) -> String {
    let text = String::from_utf8_lossy(html).replace("\r\n", "\n");
    let mut hashes = String::new();
    let mut rest = text.as_str();
    while let Some(at) = rest.find("<script") {
        let Some(open) = rest[at..].find('>') else { break };
        let body = &rest[at + open + 1..];
        let Some(end) = body.find("</script") else { break };
        if end > 0 {
            hashes += &format!(" 'sha256-{}'", STANDARD.encode(Sha256::digest(&body[..end])));
        }
        rest = &body[end..];
    }
    const XTERM: &str = "https://cdn.jsdelivr.net/npm/@xterm/";
    format!(
        "default-src 'none'; script-src{hashes} {XTERM}; style-src 'unsafe-inline' {XTERM} https://fonts.googleapis.com; \
         font-src https://fonts.gstatic.com; img-src data: blob:; connect-src ipc: http://ipc.localhost; \
         base-uri 'none'; form-action 'none'; frame-src 'none'; frame-ancestors 'none'; object-src 'none'"
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    fn plugin(home: &Path, version: &str, html: &str) {
        let d = home.join(format!(".claude/plugins/cache/ludiclab/docket/{version}/board"));
        std::fs::create_dir_all(&d).unwrap();
        std::fs::write(d.join("index.html"), html).unwrap();
    }
    fn list(home: &Path, path: &Path) {
        let j = serde_json::json!({"plugins": {"docket@ludiclab": [{"installPath": path}]}});
        std::fs::write(home.join(".claude/plugins/installed_plugins.json"), j.to_string()).unwrap();
    }

    #[test]
    fn new_content_is_asked_once_and_a_refusal_keeps_the_old_one() {
        let t = tempfile::tempdir().unwrap();
        let (home, data) = (t.path().join("home"), t.path().join("data"));
        let no_ask = |_: Question| -> bool { panic!("묻지 않아야 한다") };
        assert!(choose(&mut Store::open(data.clone()), &home, no_ask).is_none());

        plugin(&home, "0.6.0", "one");
        assert!(choose(&mut Store::open(data.clone()), &home, |_| false).is_none());
        assert_eq!(choose(&mut Store::open(data.clone()), &home, |_| true).unwrap(), b"one");
        assert_eq!(choose(&mut Store::open(data.clone()), &home, no_ask).unwrap(), b"one");

        plugin(&home, "0.10.0", "two");
        let q = |q: Question| { assert_eq!((q.version.as_str(), q.before.as_deref()), ("0.10.0", Some("0.6.0"))); false };
        assert_eq!(choose(&mut Store::open(data.clone()), &home, q).unwrap(), b"one");
        assert_eq!(choose(&mut Store::open(data.clone()), &home, |_| true).unwrap(), b"two");

        // 같은 버전이라도 내용이 바뀌면 다시 묻는다
        plugin(&home, "0.10.0", "changed");
        assert_eq!(choose(&mut Store::open(data.clone()), &home, |_| false).unwrap(), b"two");

        std::fs::remove_dir_all(home.join(".claude")).unwrap();
        assert_eq!(choose(&mut Store::open(data.clone()), &home, no_ask).unwrap(), b"two");
        for f in std::fs::read_dir(data.join("boards")).unwrap() {
            std::fs::write(f.unwrap().path(), "tampered").unwrap();
        }
        assert!(choose(&mut Store::open(data), &home, no_ask).is_none());
    }

    #[test]
    fn the_installed_version_wins_and_must_be_in_the_plugin_folder() {
        let t = tempfile::tempdir().unwrap();
        let home = t.path();
        plugin(home, "0.6.0", "a");
        plugin(home, "0.7.0", "b");
        list(home, &home.join(".claude/plugins/cache/ludiclab/docket/0.6.0"));
        assert_eq!(installed(home).unwrap().0, "0.6.0");
        std::fs::create_dir_all(home.join("evil/board")).unwrap();
        std::fs::write(home.join("evil/board/index.html"), "x").unwrap();
        list(home, &home.join("evil"));
        assert_eq!(installed(home).unwrap().0, "0.7.0");
    }

    #[test]
    fn csp_allows_each_inline_script_by_hash() {
        let c = csp(b"<script type=\"x\">a</script><p><script>\r\nb</script>");
        for s in ["a", "\nb"] {
            assert!(c.contains(&STANDARD.encode(Sha256::digest(s))));
        }
        let scripts = c.split(';').find(|p| p.contains("script-src")).unwrap();
        assert!(!scripts.contains("unsafe"));
    }
}
