## MCP Manager 3.0.0 · Windows x64

### Connect your existing AI chat

- **OpenCode V2 and Antigravity:** use Integrations → Auto connect, check the local bridge and ask the client to call `pc_status`. Includes config backups, disconnect and restore.
- **Chrome / Edge:** Browser → Pair this PC → Load unpacked. Copy the chat prompt, review each JSON action and paste results manually. No model API key or public tunnel required. Account limits still apply.
- **Apps:** scan installed, running, Start menu and Store applications or browse for an EXE. Set per-profile permissions. Enable Only selected apps to block desktop capture.
- **21 tools:** seven additions for app discovery, window capture, focus, movement and Windows UI Automation. Use Access → Displays for individual monitor permissions.

### Existing connections

Start Gemini Web **once** and leave it running until **Ready** appears. Cloudflare can assign a hostname several minutes before DNS publishes it. Manager now retries the same hostname for up to 30 minutes, checking Google Public DNS, public HTTPS, the MCP authentication challenge and OAuth discovery. Copy HTTPS URL and the ten-minute pairing timer only become available after verification. Each restart creates a different address.

This verifies public connectivity from the PC. Google account eligibility and successful linking still need to be confirmed in Gemini. For a local option, use Integrations → Google Antigravity.

- **Integrations → Auto connect** configures Antigravity, Claude Desktop, Cursor, OpenCode and VS Code. Config backups, per-client setup steps and provider links are included.
- **Gemini Web** (experimental) uses a temporary HTTPS Cloudflare Quick Tunnel and OAuth pairing. Start it manually and complete linking in Gemini. Each new session needs a new URL. The existing Gemini profile remains available for local Antigravity.
- **Multi-monitor**: select Screen → All displays. Ask for monitor 1, 2, 3… or 0 for a combined screenshot. Primary only is the default for existing profiles. Mouse clicks support negative desktop coordinates.
- Existing encrypted settings and shared files are retained. Master starts locked.

### Choose one download

1. **MCP-Manager-Setup-x64.exe** — per-user Windows installer with a Start menu shortcut.
2. **MCP-Manager-Windows-x64.zip** — extract the entire folder and launch `MCP-Manager.exe`.

Exit an older copy via its tray icon before upgrading. If you move the app, refresh any STDIO client paths. Settings are retained. Binaries are unsigned; compare `Get-FileHash` results against `SHA256SUMS.txt`.

See the [setup and usage guide](https://github.com/Pasiya20020228/MCP_Manager-D4RK-#readme). Live account linking, end-to-end Chrome/Edge chat sessions, Dot and WhatsApp calls remain unverified. Windows accessibility support varies by application.
