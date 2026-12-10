Unicode true
!include "MUI2.nsh"
!include "FileFunc.nsh"

!define APP_NAME "Music Searcher"
!define APP_EXE "MusicSearcher.exe"
!define APP_VERSION "2.9.2"
!define APP_PUBLISHER "Jovad-T"
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\MusicSearcher"

Name "${APP_NAME} ${APP_VERSION}"
OutFile "..\release\MusicSearcher-Setup-${APP_VERSION}.exe"
InstallDir "$LOCALAPPDATA\Programs\MusicSearcher"
InstallDirRegKey HKCU "${UNINST_KEY}" "InstallLocation"
RequestExecutionLevel user

SetCompressor /SOLID zlib

!define MUI_ABORTWARNING
!define MUI_ICON "MusicSearcher.ico"
!define MUI_UNICON "MusicSearcher.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "${APP_NAME} 바로 실행"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES

!insertmacro MUI_LANGUAGE "Korean"
!insertmacro MUI_LANGUAGE "English"

Section "Install" SecMain
    SetShellVarContext current

    ; Close running instance before upgrading/installing
    nsExec::ExecToLog 'taskkill /F /IM "${APP_EXE}" /T'

    SetOutPath "$INSTDIR"
    File /r "..\build\stage\*.*"

    ; Create Start Menu shortcuts
    CreateDirectory "$SMPROGRAMS\${APP_NAME}"
    CreateShortcut "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\desktop\MusicSearcher.ico" 0
    CreateShortcut "$SMPROGRAMS\${APP_NAME}\${APP_NAME} 제거.lnk" "$INSTDIR\Uninstall.exe" "" "$INSTDIR\desktop\MusicSearcher.ico" 0

    ; Create Desktop shortcut
    CreateShortcut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\desktop\MusicSearcher.ico" 0

    ; Write Uninstaller & Add/Remove Programs registry entries
    WriteUninstaller "$INSTDIR\Uninstall.exe"

    WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "${APP_NAME}"
    WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${APP_VERSION}"
    WriteRegStr HKCU "${UNINST_KEY}" "Publisher" "${APP_PUBLISHER}"
    WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
    WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE},0"
    WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
    WriteRegStr HKCU "${UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
    WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
    WriteRegDWORD HKCU "${UNINST_KEY}" "NoRepair" 1

    ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
    IntFmt $0 "0x%08X" $0
    WriteRegDWORD HKCU "${UNINST_KEY}" "EstimatedSize" "$0"
SectionEnd

Section "Uninstall"
    SetShellVarContext current

    nsExec::ExecToLog 'taskkill /F /IM "${APP_EXE}" /T'

    ; Remove shortcuts
    Delete "$DESKTOP\${APP_NAME}.lnk"
    Delete "$SMPROGRAMS\${APP_NAME}\${APP_NAME}.lnk"
    Delete "$SMPROGRAMS\${APP_NAME}\${APP_NAME} 제거.lnk"
    RMDir "$SMPROGRAMS\${APP_NAME}"

    ; Remove installed files (preserve user data in %LOCALAPPDATA%\MusicSearcher\data)
    RMDir /r "$INSTDIR\runtime"
    RMDir /r "$INSTDIR\bin"
    RMDir /r "$INSTDIR\desktop"
    RMDir /r "$INSTDIR\modules"
    RMDir /r "$INSTDIR\models"
    RMDir /r "$INSTDIR\mobile_app"
    Delete "$INSTDIR\${APP_EXE}"
    Delete "$INSTDIR\app.py"
    Delete "$INSTDIR\Uninstall.exe"
    RMDir "$INSTDIR"

    ; Remove browser profile cache
    RMDir /r "$LOCALAPPDATA\MusicSearcher\AppWindowProfile"

    DeleteRegKey HKCU "${UNINST_KEY}"
SectionEnd
