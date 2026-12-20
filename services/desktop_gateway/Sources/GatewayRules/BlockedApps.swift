// [gateway/rules] 허용 목록에 넣을 수 없는 앱.

/// 명령을 실행하거나, 비밀을 보이거나, 이 게이트웨이와 승인을 바꿀 수 있는 앱
private let blockedIDs: Set<String> = [
    "com.apple.terminal", "com.googlecode.iterm2", "com.mitchellh.ghostty", "net.kovidgoyal.kitty",
    "org.alacritty", "io.alacritty", "com.github.wez.wezterm", "co.zeit.hyper", "org.tabby",
    "com.apple.dt.xcode", "com.microsoft.vscode", "com.microsoft.vscodeinsiders", "com.vscodium", "dev.zed.zed",
    "com.apple.scripteditor2", "com.apple.automator", "com.apple.shortcuts",
    "com.apple.systempreferences", "com.apple.keychainaccess", "com.apple.passwords", "com.apple.securityagent",
    "com.apple.loginwindow", "com.apple.installer", "com.apple.diskutility", "com.apple.activitymonitor",
    "com.apple.console", "com.apple.migrateassistant", "com.apple.screensharing",
    "com.lastpass.lastpassmacdesktop", "com.lastpass.lastpass", "in.sinew.enpass-desktop", "org.keepassxc.keepassxc",
    "me.proton.pass.electron", "com.ashhun.ashindustry", "com.docker.docker",
]
private let blockedPrefixes = [
    "com.ash.", "com.trycua.", "com.jetbrains.", "com.sublimetext.", "com.1password.", "com.agilebits.",
    "com.bitwarden.", "com.dashlane.", "dev.warp.", "com.todesktop.",
]

public func isBlocked(_ bundleID: String) -> Bool {
    let id = bundleID.lowercased()
    return id.isEmpty || blockedIDs.contains(id) || blockedPrefixes.contains { id.hasPrefix($0) }
}
