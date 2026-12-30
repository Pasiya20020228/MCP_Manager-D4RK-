Unicode true
RequestExecutionLevel user
Name "MCP Manager"
OutFile "release\MCP-Manager-Setup-x64.exe"
InstallDir "$LOCALAPPDATA\Programs\MCP Manager"
SetCompressor /SOLID lzma
SetCompressorDictSize 16
ShowInstDetails show
!include "MUI2.nsh"
!define MUI_WELCOMEPAGE_TEXT "Install MCP Manager for your Windows account.$\r$\n$\r$\nExit any previous version from the system tray first. Your existing preferences will be kept. Master access starts locked."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\MCP-Manager.exe"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
!define REGKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\MCPManagerD4RK"
Section
  SetOutPath "$INSTDIR"
  File /r "release\MCP-Manager\*.*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\MCP Manager.lnk" "$INSTDIR\MCP-Manager.exe"
  WriteRegStr HKCU "${REGKEY}" "DisplayName" "MCP Manager"
  WriteRegStr HKCU "${REGKEY}" "DisplayVersion" "2.1.0"
  WriteRegStr HKCU "${REGKEY}" "DisplayIcon" "$INSTDIR\MCP-Manager.exe"
  WriteRegStr HKCU "${REGKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd
Section "Uninstall"
  ReadRegStr $0 HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "MCP Manager"
  StrCmp $0 '"$INSTDIR\MCP-Manager.exe" --tray' 0 +2
  DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "MCP Manager"
  DeleteRegKey HKCU "${REGKEY}"
  Delete "$SMPROGRAMS\MCP Manager.lnk"
  !include "build\uninstall-files.nsh"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
