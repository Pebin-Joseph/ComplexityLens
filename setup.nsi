Unicode true
!include "MUI2.nsh"
!include "x64.nsh"
!include "WinVer.nsh"
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\ComplexityLens"
!define EDGE "Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
Name "ComplexityLens Studio"
OutFile "dist\ComplexityLens-Setup-x64.exe"
InstallDir "$LOCALAPPDATA\Programs\ComplexityLens"
RequestExecutionLevel user
SetCompressor zlib
ManifestDPIAware true
VIProductVersion "2.0.2.0"
VIAddVersionKey "ProductName" "ComplexityLens Studio"
VIAddVersionKey "FileDescription" "ComplexityLens Studio Setup"
VIAddVersionKey "FileVersion" "2.0.2"
VIAddVersionKey "LegalCopyright" "ComplexityLens contributors"
!define MUI_WELCOMEPAGE_TEXT "Install ComplexityLens Studio for your Windows account. Python and the local analysis model are included.$\r$\n$\r$\nSetup will download Microsoft WebView2 if it is missing. Close ComplexityLens before continuing."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\ComplexityLens.exe"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Function .onInit
  ${IfNot} ${RunningX64}
  ${OrIfNot} ${AtLeastWin10}
    MessageBox MB_OK|MB_ICONSTOP "Windows 10 or 11 x64 is required."
    Abort
  ${EndIf}
FunctionEnd

Function CheckRuntime
  ReadRegStr $0 HKCU "${EDGE}" "pv"
  ${If} $0 == ""
  ${OrIf} $0 == "0.0.0.0"
    ReadRegStr $0 HKLM "${EDGE}" "pv"
  ${EndIf}
FunctionEnd

Section
  Call CheckRuntime
  ${If} $0 == ""
  ${OrIf} $0 == "0.0.0.0"
    InitPluginsDir
    SetOutPath "$PLUGINSDIR"
    File "build\MicrosoftEdgeWebview2Setup.exe"
    DetailPrint "Installing Microsoft Edge WebView2..."
    ExecWait '"$PLUGINSDIR\MicrosoftEdgeWebview2Setup.exe" /silent /install' $1
    Call CheckRuntime
    ${If} $0 == ""
    ${OrIf} $0 == "0.0.0.0"
      MessageBox MB_OK|MB_ICONSTOP "WebView2 setup failed. Connect to the internet or install the Microsoft WebView2 Runtime and try again." /SD IDOK
      Abort
    ${EndIf}
  ${EndIf}
  SetOutPath "$INSTDIR"
  File /r "dist\ComplexityLens\*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\ComplexityLens Studio.lnk" "$INSTDIR\ComplexityLens.exe"
  CreateShortcut "$DESKTOP\ComplexityLens Studio.lnk" "$INSTDIR\ComplexityLens.exe"
  WriteRegStr HKCU "${KEY}" "DisplayName" "ComplexityLens Studio"
  WriteRegStr HKCU "${KEY}" "DisplayVersion" "2.0.2"
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\ComplexityLens.exe"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  !include "build\uninstall-files.nsh"
  Delete "$SMPROGRAMS\ComplexityLens Studio.lnk"
  Delete "$DESKTOP\ComplexityLens Studio.lnk"
  DeleteRegKey HKCU "${KEY}"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
