; Video Studio setup: a step-by-step wizard that copies the app and installs what it needs
; (Python 3.13 + pywebview, ffmpeg, yt-dlp, Claude Code), then makes the shortcuts.
; Build: "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" installer\ShortsStudio.iss  ->  installer\Output\VideoStudioSetup.exe

#define AppVer "1.4.0"

; The app passes its own tests before it is packed: tests\check.py, tests\test_*.py and a first boot, on a clean copy of the tracked files.
; To work on the installer alone: ISCC /DNoSmoke installer\ShortsStudio.iss
#ifndef NoSmoke
  #if Exec("python", "installer\smoke.py", AddBackslash(SourcePath) + "..", 1, SW_HIDE) != 0
    #error The tests failed, so no installer was built. Run "python installer\smoke.py", fix what it shows, then build again.
  #endif
#endif

[Setup]
AppId={{8C3E52B4-6A1D-4F1E-9B9B-5D2F0C7A31E7}
AppName=Video Studio
AppVersion={#AppVer}
AppPublisher=GabrielVigioli
AppPublisherURL=https://github.com/GabrielVigioli/video-studio
DefaultDirName={%USERPROFILE}\ShortsStudio
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=Output
OutputBaseFilename=VideoStudioSetup
SetupIconFile=..\ui\icon.ico
UninstallDisplayIcon={app}\ui\icon.ico
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
ShowLanguageDialog=auto
ChangesAssociations=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Messages]
en.WelcomeLabel2=This installs Video Studio, a desktop studio for making YouTube videos, Shorts and long-form, with Claude Code.%n%nIt also installs what the app needs, skipping what this PC already has:%n  • Python 3.13 and pywebview%n  • ffmpeg (thumbnails, waveforms)%n  • yt-dlp (style references from YouTube)%n  • Claude Code%n%nInstallation requires internet access. You can choose your AI account in the app.
pt.WelcomeLabel2=Isto instala o Video Studio, um estúdio para fazer vídeos do YouTube, Shorts e longos, com o Claude Code.%n%nTambém instala o que o app precisa, pulando o que este PC já tem:%n  • Python 3.13 e pywebview%n  • ffmpeg (miniaturas, ondas de áudio)%n  • yt-dlp (referências de estilo do YouTube)%n  • Claude Code%n%nA instalação precisa de internet. Você pode escolher a conta de IA no app.
es.WelcomeLabel2=Esto instala Video Studio, un estudio para hacer vídeos de YouTube, Shorts y largos, con Claude Code.%n%nTambién instala lo que la app necesita, saltando lo que esta PC ya tiene:%n  • Python 3.13 y pywebview%n  • ffmpeg (miniaturas, ondas de audio)%n  • yt-dlp (referencias de estilo de YouTube)%n  • Claude Code%n%nLa instalación requiere internet. Puedes elegir tu cuenta de IA en la aplicación.

[CustomMessages]
en.StPython=Installing Python 3.13…
pt.StPython=Instalando o Python 3.13…
es.StPython=Instalando Python 3.13…
en.StWebview=Installing pywebview (the app window)…
pt.StWebview=Instalando o pywebview (a janela do app)…
es.StWebview=Instalando pywebview (la ventana de la app)…
en.StFfmpeg=Installing ffmpeg…
pt.StFfmpeg=Instalando o ffmpeg…
es.StFfmpeg=Instalando ffmpeg…
en.StYtdlp=Installing yt-dlp…
pt.StYtdlp=Instalando o yt-dlp…
es.StYtdlp=Instalando yt-dlp…
en.StClaude=Installing Claude Code…
pt.StClaude=Instalando o Claude Code…
es.StClaude=Instalando Claude Code…
en.StShortcuts=Creating the shortcuts…
pt.StShortcuts=Criando os atalhos…
es.StShortcuts=Creando los accesos directos…
en.Failed=Some parts did not install:%1%n%nThe app may not work until they do. Run this setup again, or see the log:%n%2
pt.Failed=Algumas partes não instalaram:%1%n%nO app pode não funcionar até elas instalarem. Rode este instalador de novo ou veja o log:%n%2
es.Failed=Algunas partes no se instalaron:%1%n%nLa app puede no funcionar hasta que se instalen. Ejecuta este instalador de nuevo o mira el registro:%n%2
en.Memo=Also installs (skips what this PC has): Python 3.13, pywebview, ffmpeg, yt-dlp, Claude Code. Shortcuts on the desktop and in the Start menu.
pt.Memo=Também instala (pula o que o PC já tem): Python 3.13, pywebview, ffmpeg, yt-dlp, Claude Code. Atalhos na área de trabalho e no menu Iniciar.
es.Memo=También instala (salta lo que la PC ya tiene): Python 3.13, pywebview, ffmpeg, yt-dlp, Claude Code. Accesos directos en el escritorio y el menú Inicio.
en.AuthTitle=Connect Claude (optional)
pt.AuthTitle=Conectar o Claude (opcional)
es.AuthTitle=Conectar Claude (opcional)
en.AuthSub=You can also set up ChatGPT (Codex) or Gemini CLI in Video Studio.
pt.AuthSub=Você também pode configurar ChatGPT (Codex) ou Gemini CLI no Video Studio.
es.AuthSub=También puedes configurar ChatGPT (Codex) o Gemini CLI en Video Studio.
en.AuthSteps=To use another assistant, click Next and choose AI accounts in Settings.%n%nTo use Claude Code, click Connect to Claude. Sign in in the browser and authorize the connection. Then return here, click Check and continue.
pt.AuthSteps=Para usar outra IA, clique em Avançar e depois abra Contas de IA em Configuração.%n%nPara usar o Claude Code, clique em Conectar ao Claude. Entre pelo navegador e autorize a conexão. Volte aqui, clique em Verificar e avance.
es.AuthSteps=Para usar otra IA, pulsa Siguiente y abre Cuentas de IA en Configuración.%n%nPara usar Claude Code, pulsa Conectar a Claude. Inicia sesión en el navegador y autoriza la conexión. Vuelve aquí, pulsa Verificar y continúa.
en.Connect=Connect to Claude
pt.Connect=Conectar ao Claude
es.Connect=Conectar a Claude
en.Check=Check
pt.Check=Verificar
es.Check=Verificar
en.StOk=Connected: %1
pt.StOk=Conectado: %1
es.StOk=Conectado: %1
en.StNo=Not connected yet.
pt.StNo=Ainda não conectado.
es.StNo=Todavía no conectado.
en.StWait=Waiting for the login in the browser… When you are done there, click Check.
pt.StWait=Esperando o login no navegador… Quando terminar lá, clique em Verificar.
es.StWait=Esperando el inicio de sesión en el navegador… Cuando termines allí, haz clic en Verificar.
en.Launch=Open Video Studio
pt.Launch=Abrir o Video Studio
es.Launch=Abrir Video Studio

[Files]
Source: "..\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion; \
  Excludes: ".git\*,.gitignore,\tests\*,\tools\*,docs\*,.superpowers\*,.github\*,installer\Output\*,videos\*,deliveries\*,entregas\*,logs\*,.claude\*,__pycache__\*,*.pyc,channels.json,prefs.json,HANDOFF.md,keys.json,remote.json,youtube.json,instagram.json,exports\*,my_channels.py,research\*,.serena\*,installer\smoke.py,installer\check_distribution.py,site\*,commerce\*,.wrangler\*,viral_engines\*,node_modules\*,.dev.vars*,.env*,*.env,*.pem,*.key,*.pfx,*.p12,*.zip,*.ssengine,.channels-*.tmp,.engine-install*.json,.engine-install*.tmp,.studio.lock,.ss-install-*\*"

[Run]
; Opened through the 64-bit cmd, not by Setup itself: Setup is a 32-bit program, and a 32-bit program reads a shortcut to
; "C:\Program Files\Python3xx\pythonw.exe" as "C:\Program Files (x86)\...", which is not there ("ShellExecuteEx failed; code 3").
Filename: "{sys}\cmd.exe"; Parameters: "/c start """" ""{userprograms}\Video Studio.lnk"""; Description: "{cm:Launch}"; Flags: postinstall nowait skipifsilent runhidden

; 1.4.0 and older kept the modules next to app.py. By name, never *.py: a user's own file is not ours to delete.
[InstallDelete]
Type: files; Name: "{app}\ai_accounts.py"
Type: files; Name: "{app}\analytics.py"
Type: files; Name: "{app}\automation.py"
Type: files; Name: "{app}\brands.py"
Type: files; Name: "{app}\brandscan.py"
Type: files; Name: "{app}\channels.py"
Type: files; Name: "{app}\config.py"
Type: files; Name: "{app}\connectors.py"
Type: files; Name: "{app}\editor.py"
Type: files; Name: "{app}\engine_install.py"
Type: files; Name: "{app}\engine_pack.py"
Type: files; Name: "{app}\engine_recovery.py"
Type: files; Name: "{app}\episodes.py"
Type: files; Name: "{app}\gallery_packs.py"
Type: files; Name: "{app}\library.py"
Type: files; Name: "{app}\native_chat.py"
Type: files; Name: "{app}\native_protocols.py"
Type: files; Name: "{app}\pcsetup.py"
Type: files; Name: "{app}\project.py"
Type: files; Name: "{app}\providers.py"
Type: files; Name: "{app}\render.py"
Type: files; Name: "{app}\routes.py"
Type: files; Name: "{app}\routes_brand.py"
Type: files; Name: "{app}\sessions.py"
Type: files; Name: "{app}\share.py"
Type: files; Name: "{app}\skills_store.py"
Type: files; Name: "{app}\strips.py"
Type: files; Name: "{app}\support.py"
Type: files; Name: "{app}\system.py"
Type: files; Name: "{app}\youtube.py"

[UninstallDelete]
Type: files; Name: "{userdesktop}\Video Studio.lnk"
Type: files; Name: "{userprograms}\Video Studio.lnk"
Type: filesandordirs; Name: "{app}\__pycache__"
Type: filesandordirs; Name: "{app}\studio\__pycache__"

[Registry]
; deps.ps1 writes these, because only it knows where Python is; here they are only taken out with the app
Root: HKCU; Subkey: "Software\Classes\.ssengine"; Flags: uninsdeletekey dontcreatekey
Root: HKCU; Subkey: "Software\Classes\VideoStudio.Style"; Flags: uninsdeletekey dontcreatekey

[Code]
var
  AuthPage: TWizardPage;
  AuthStatus: TNewStaticText;
  Connected: Boolean;

// runs one step of deps.ps1, hidden; Wait = False returns at once
function Deps(Step, Extra: String; Wait: Boolean): Integer;
var How: TExecWait;
begin
  Result := -1;
  if Wait then How := ewWaitUntilTerminated else How := ewNoWait;
  Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\installer\deps.ps1') + '" -Step ' + Step + Extra,
       ExpandConstant('{app}'), SW_HIDE, How, Result);
end;

procedure CheckAuth;
var F: String; Email: AnsiString;
begin
  F := ExpandConstant('{tmp}\auth.txt');
  DeleteFile(F);
  Connected := Deps('status', ' -Out "' + F + '"', True) = 0;
  if Connected then begin
    if not LoadStringFromFile(F, Email) then Email := 'Claude';
    AuthStatus.Font.Color := clGreen;
    AuthStatus.Caption := FmtMessage(CustomMessage('StOk'), [String(Email)]);
  end else begin
    AuthStatus.Font.Color := clWindowText;
    AuthStatus.Caption := CustomMessage('StNo');
  end;
end;

procedure ConnectClick(Sender: TObject);
begin
  Deps('login', '', False);
  AuthStatus.Font.Color := clWindowText;
  AuthStatus.Caption := CustomMessage('StWait');
end;

procedure CheckClick(Sender: TObject);
begin
  CheckAuth;
end;

// the guided page "Connect your Claude plan", after the install
procedure InitializeWizard;
var Steps: TNewStaticText; B1, B2: TNewButton;
begin
  AuthPage := CreateCustomPage(wpInfoAfter, CustomMessage('AuthTitle'), CustomMessage('AuthSub'));
  Steps := TNewStaticText.Create(AuthPage);
  Steps.Parent := AuthPage.Surface;
  Steps.Width := AuthPage.SurfaceWidth;
  Steps.WordWrap := True;
  Steps.AutoSize := True;
  Steps.Caption := CustomMessage('AuthSteps');
  B1 := TNewButton.Create(AuthPage);
  B1.Parent := AuthPage.Surface;
  B1.Top := Steps.Top + Steps.Height + ScaleY(18);
  B1.Width := ScaleX(170); B1.Height := ScaleY(30);
  B1.Caption := CustomMessage('Connect');
  B1.OnClick := @ConnectClick;
  B2 := TNewButton.Create(AuthPage);
  B2.Parent := AuthPage.Surface;
  B2.Top := B1.Top; B2.Left := B1.Left + B1.Width + ScaleX(8);
  B2.Width := ScaleX(110); B2.Height := ScaleY(30);
  B2.Caption := CustomMessage('Check');
  B2.OnClick := @CheckClick;
  AuthStatus := TNewStaticText.Create(AuthPage);
  AuthStatus.Parent := AuthPage.Surface;
  AuthStatus.Top := B1.Top + B1.Height + ScaleY(14);
  AuthStatus.Width := AuthPage.SurfaceWidth;
  AuthStatus.WordWrap := True;
  AuthStatus.AutoSize := True;
  AuthStatus.Font.Style := [fsBold];
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = AuthPage.ID then CheckAuth;
end;



function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo, MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  Result := MemoDirInfo + NewLine + NewLine + CustomMessage('Memo');
end;

function RunStep(Step, Msg: String): Boolean;
var Code: Integer;
begin
  WizardForm.StatusLabel.Caption := Msg;
  WizardForm.FilenameLabel.Caption := '';
  Result := Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\installer\deps.ps1') + '" -Step ' + Step,
                 ExpandConstant('{app}'), SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var Failed, Prefs: String;
begin
  if CurStep <> ssPostInstall then exit;
  Prefs := ExpandConstant('{app}\prefs.json');  // the app starts in the language picked for the setup
  if not FileExists(Prefs) then SaveStringToFile(Prefs, '{"lang": "' + ActiveLanguage + '"}', False);
  WizardForm.ProgressGauge.Style := npbstMarquee;
  if not RunStep('python', CustomMessage('StPython')) then Failed := Failed + #13#10 + '  • Python';
  if not RunStep('webview', CustomMessage('StWebview')) then Failed := Failed + #13#10 + '  • pywebview';
  if not RunStep('ffmpeg', CustomMessage('StFfmpeg')) then Failed := Failed + #13#10 + '  • ffmpeg';
  if not RunStep('ytdlp', CustomMessage('StYtdlp')) then Failed := Failed + #13#10 + '  • yt-dlp';
  if not RunStep('claude', CustomMessage('StClaude')) then Failed := Failed + #13#10 + '  • Claude Code';
  if not RunStep('shortcuts', CustomMessage('StShortcuts')) then Failed := Failed + #13#10 + '  • Shortcuts';
  WizardForm.ProgressGauge.Style := npbstNormal;
  if Failed <> '' then
    SuppressibleMsgBox(FmtMessage(CustomMessage('Failed'), [Failed, ExpandConstant('{app}\logs\install.log')]), mbError, MB_OK, IDOK);
end;
