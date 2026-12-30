## MCP Manager 2.1.0 · Windows x64

- **Settings → Task approval**: choose **Approve one by one** (default) or **Approve all** per AI profile. The preference persists. Master starts locked. Approve all allows every enabled tool, including future permissions, to run without another local prompt.
- **Setup guide**: nine steps with direct links to OpenAI Tunnels, API Keys, ChatGPT Plugins and audio drivers. New users start here.
- Includes the local MCP server with 14 tools, STDIO bridge, OpenAI tunnel client, two-way audio routing and offline Whisper Tiny meeting transcription.

### Choose one download

1. **MCP-Manager-Setup-x64.exe** — per-user Windows installer with a Start menu shortcut.
2. **MCP-Manager-Windows-x64.zip** — extract the entire folder and launch `MCP-Manager.exe`.

Exit an older copy via its tray icon before upgrading. If you move the app, refresh any STDIO client paths. Settings are retained. Binaries are unsigned; compare `Get-FileHash` results against `SHA256SUMS.txt`.

See the [setup and usage guide](https://github.com/Pasiya20020228/MCP_Manager-D4RK-#readme). Cloud access requires a supported workspace and credentials. Virtual cable drivers are separate. Local tests covered the tunnel handshake, approval modes, packaged tools, tray behavior, simulated audio and transcription. A real Dot account and live WhatsApp call were not tested.
