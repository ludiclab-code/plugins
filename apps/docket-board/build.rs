fn main() {
    // 여기 적은 명령만 권한이 생기고, capabilities/main.json이 보드 창에 그 권한을 준다.
    tauri_build::try_build(tauri_build::Attributes::new().app_manifest(
        tauri_build::AppManifest::new().commands(&[
            "fs_exists", "fs_read", "fs_readdir", "fs_realpath", "fs_stat", "fs_mkdir", "scan", "log_tail", "git", "pty_spawn", "pty_write",
            "pty_resize", "pty_kill", "open_path", "notify", "set_icon",
        ]),
    ))
    .expect("tauri build");
}
