; Custom NSIS hooks for the Nekko Agent installer/uninstaller.
;
; On uninstall, offer to also remove the user's data: the data folder
; (%USERPROFILE%\.nekko\nekko-agent: chats, settings, sign-ins, logs, downloaded
; models), the older profile folder (%APPDATA%\Nekko Agent), and the keys the
; app saved in Windows Credential Manager (every generic credential whose
; target holds "dev.nekkolabs.nekko-agent."). `/SD IDNO` makes silent
; uninstalls, including the one electron-updater runs during an auto-update,
; default to "No", so updates never wipe a user's data.

!macro restorePersonalLink source destination
  ${if} ${FileExists} "${source}"
    ClearErrors
    CreateShortCut "${destination}" "$appExe" "" "$LOCALAPPDATA\FeraVolt AIO\personal-v1\icon.ico" 0 "" "" "Nekko Agent"
    ${ifNot} ${Errors}
      WinShell::SetLnkAUMI "${destination}" "${APP_ID}"
      ${if} "${source}" != "${destination}"
        Delete "${source}"
      ${endIf}
      ${if} $launchLink == "${source}"
        StrCpy $launchLink "${destination}"
      ${endIf}
    ${endIf}
  ${endIf}
!macroend

; The updater installs the same public NSIS package on every PC. Honour only
; an existing, user-local choice. Never copy private artwork into the release.
!macro customInstall
  ${if} $installMode != "all"
  ${andIf} ${FileExists} "$LOCALAPPDATA\FeraVolt AIO\personal-v1\art.json"
  ${andIf} ${FileExists} "$LOCALAPPDATA\FeraVolt AIO\personal-v1\icon.ico"
  ${andIf} ${FileExists} "$LOCALAPPDATA\FeraVolt AIO\personal-v1\icon.png"
    !insertmacro restorePersonalLink "$newDesktopLink" "$DESKTOP\Nekko Agent.lnk"
    !ifdef MENU_FILENAME
      !insertmacro restorePersonalLink "$newStartMenuLink" "$SMPROGRAMS\${MENU_FILENAME}\Nekko Agent.lnk"
    !else
      !insertmacro restorePersonalLink "$newStartMenuLink" "$SMPROGRAMS\Nekko Agent.lnk"
    !endif
    WriteRegStr SHELL_CONTEXT "${INSTALL_REGISTRY_KEY}" ShortcutName "Nekko Agent"
    WriteRegStr SHELL_CONTEXT "${UNINSTALL_REGISTRY_KEY}" DisplayName "Nekko Agent"
    WriteRegStr SHELL_CONTEXT "${UNINSTALL_REGISTRY_KEY}" DisplayIcon "$LOCALAPPDATA\FeraVolt AIO\personal-v1\icon.ico"
  ${endIf}
!macroend

!macro customUnInstall
  MessageBox MB_YESNO|MB_ICONQUESTION "Also delete your Nekko Agent chats, settings, sign-ins, saved keys and downloaded models?$\n$\nChoose No to keep them for a future reinstall." /SD IDNO IDYES NekkoDeleteData
    Goto NekkoKeepData
  NekkoDeleteData:
    ; cmdkey /list prints "Target: LegacyGeneric:target=<name>"; delete each of ours by name.
    nsExec::Exec `"$SYSDIR\cmd.exe" /d /c for /f "tokens=1,* delims==" %a in ('"$SYSDIR\cmdkey.exe" /list ^| "$SYSDIR\findstr.exe" /c:"dev.nekkolabs.nekko-agent."') do @"$SYSDIR\cmdkey.exe" /delete:%b`
    Pop $0
    RMDir /r "$PROFILE\.nekko\nekko-agent"
    RMDir /r "$PROFILE\.nekko-agent"
    RMDir /r "$APPDATA\Nekko Agent"
  NekkoKeepData:
!macroend
