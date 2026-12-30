# MCP Manager · Windows x64

Give an MCP client access to selected Windows tools from a system-tray app. Choose a profile, grant permissions, and unlock access for a limited session. Includes a local MCP server, STDIO bridge, OpenAI tunnel client and offline Whisper transcription.

**[Download Windows installer (.exe)](https://github.com/Pasiya20020228/MCP_Manager-D4RK-/releases/latest/download/MCP-Manager-Setup-x64.exe)** · [Portable ZIP](https://github.com/Pasiya20020228/MCP_Manager-D4RK-/releases/latest/download/MCP-Manager-Windows-x64.zip) · [Release notes and checksums](https://github.com/Pasiya20020228/MCP_Manager-D4RK-/releases/latest)

## Install or upgrade

1. Use Windows 10/11 x64. You don't need Python, admin access or an API key for local MCP clients.
2. Upgrading? Right-click the **MCP Manager tray icon → Exit** first. Closing the dashboard leaves it running.
3. Run the per-user installer and open **MCP Manager** from Start. Alternatively, extract the ZIP and run `MCP-Manager\MCP-Manager.exe`. Keep `_internal` alongside it. The release is unsigned. Compare `Get-FileHash .\MCP-Manager-Setup-x64.exe` with the published SHA-256 before running.
4. Confirm **Local server online**. Click **Setup guide** for steps with website buttons and shortcuts. Return to Guide to continue where you left off.
5. Open **Integrations**. Choose [Antigravity or another desktop client](#one-click-desktop-setup), [Gemini Web](#gemini-web) or [ChatGPT / Dot](#chatgpt--dot). Review [task approval](#task-approval) before unlocking.

**සිංහල:** පරණ app එක tray එකෙන් Exit කරලා අලුත් EXE එක install කරන්න. OpenCode හෝ Antigravity සඳහා **Integrations → Auto connect** තෝරලා chat එකේ `pc_status` ඉල්ලන්න. Model API key එකක් හෝ tunnel එකක් අවශ්‍ය නැහැ. **Apps → Only selected apps → Scan installed apps** හරහා අවශ්‍ය app එකට **Open** සහ **Read UI** තෝරලා **Save for profile** කරන්න. Access වල **Applications** තෝරන්න. Master unlock කරන්න කලින් permissions බලන්න.

**Gemini / ChatGPT / Claude වෙබ් chat:** **Browser → Pair this PC** තෝරන්න. `chrome://extensions` හෝ `edge://extensions` වෙත ගිහින් Developer mode → Load unpacked හරහා **Copy folder path** එකෙන් ලැබෙන folder එක තෝරන්න. Chat එකේ extension එක විවෘත කරලා **Copy chat prompt** එක paste කරන්න. AI දෙන JSON එක select කරලා **Use selection → Review & run** කරන්න. ප්‍රතිඵලය බලලා chat එකට paste කරන්න.

## Browser companion

Use **Browser → Pair this PC** with Master locked. Copy the folder path. Open `chrome://extensions` or `edge://extensions`, enable Developer mode, choose **Load unpacked**, and select that folder. Pin the extension and click it on a chat tab. Check the connection, then **Copy chat prompt** and paste it with your request. Select one JSON response and click **Use selection**, or paste it into the panel. Test with `{"tool":"pc_status","arguments":{}}`. Check every action before **Review & run**. **Copy result** copies text or an image for manual sharing. Review clipboard history and avoid sharing secrets.

The panel uses Windows native messaging, with a dedicated **Browser extension** profile and local DPAPI credential. It only imports selected text on demand. It has no automatic message sending or continuous agent loop. For multi-step tasks, use a native MCP client with a tool-capable model. Account quotas and client approvals still apply. After moving the folder or rotating the key, pair again. **Unpair** and remove the browser extension before uninstalling.

## Application access

Choose the AI profile, enable **Applications** and select **Apps → Only selected apps** for a restricted list. Scan or browse for a trusted executable. Select permissions and **Save for profile**. **Open** adds a launch name. **Read UI** allows window discovery, titles and visible control labels; these can contain private data. **Capture** requires Screen. **Mouse** and **Keyboard** require Mouse & keyboard. Use **Access → Displays** to select monitors. Refresh display choices after changing hardware.

Rules apply to executable paths or Store app identities. Apps with separate launchers and windows can require two entries. Restore minimized windows manually. Protected windows, elevated programs and custom controls can reject capture, focus or UI Automation. Scanning is local; only approved launch names are listed to AI. With restrictions off, existing launch, close and input permissions continue by default. **Block** cannot hide an app in a desktop screenshot; enable **Only selected apps** to disable desktop capture. These rules do not sandbox programs or prevent indirect actions through other tools. Disable Browser, WhatsApp, Windows settings and other unneeded capabilities separately.

## One-click desktop setup

1. Close your client so it cannot overwrite settings. Keep Manager open with Master locked.
2. In **Integrations**, click **Scan again** to check standard Windows config locations. File detection alone cannot confirm a running client. **Steps** opens the in-app instructions. **Guide ↗** opens the provider documentation.
3. Choose **Auto connect** beside Google Antigravity, Claude Desktop, Cursor, OpenCode or VS Code. Confirm the destination. The app creates the `pc-manager` entry and enables its profile. Antigravity uses the existing **Gemini** profile. **Gemini Web** has independent permissions.
4. Existing JSON/JSONC files get a timestamped `.bak` before changes. Unrelated entries and comments are kept. Protect these files and backups: they can contain tokens. To roll back, close the client, restore its backup and disable the profile. If there was no previous file, remove only `pc-manager`.
5. Restart your client and accept its MCP trust prompt. Select a Gemini model in Antigravity. Ask **“Call pc_status from pc-manager.”** Enable Overlay and unlock Master for a test. Run Auto connect again after moving the app or rotating its token.
6. **Test bridge** checks local tool discovery. **Seen** records the latest authenticated client traffic, including discovery. Check `/mcps` in OpenCode V2 or MCP Servers in Antigravity. **Disconnect** removes the managed entry. **Restore backup** replaces the entire config with a selected backup. Both disable the selected profile.

## Manual desktop setup

1. Select an AI profile. Check **Enable profile**. Start with only **Overlay** allowed.
2. In **Connect**, copy the STDIO config. Merge its entry with existing settings on the same PC. Keep the app in its final folder because the bridge path is absolute. Restart the client.
3. For local Streamable HTTP clients, use `http://127.0.0.1:8765/mcp` with `Authorization: Bearer <token>`. Use a native client with configurable headers. Browser-origin requests are rejected.
4. Ask the client to call `pc_status`. Check the last authenticated request in Connect. Discovery and status work with Master locked.
5. Unlock **Master access** and try `show_overlay` with a short message. Review the prompt and choose Yes within 45 seconds.

Each profile is a separate bearer credential. A token gives its holder that profile's permissions. The client name is a label, not proof of identity. Keep configs private, including clipboard history and synced settings. Rotate a key after accidental sharing, update the client, and restart the tunnel if applicable.

| Local client | Where to merge **Copy STDIO config** |
| --- | --- |
| Claude Desktop | Settings → Developer → Edit Config (`claude_desktop_config.json`) |
| Google Antigravity (Gemini profile) | `%USERPROFILE%\.gemini\config\mcp_config.json` |
| Cursor | `%USERPROFILE%\.cursor\mcp.json` |
| OpenCode V2 | `%USERPROFILE%\.config\opencode\opencode.json` or `opencode.jsonc` under `mcp.servers`; respects `XDG_CONFIG_HOME` |
| VS Code | `%APPDATA%\Code\User\mcp.json` under `servers` |
| Custom | Your host’s `mcpServers` configuration, or Streamable HTTP with bearer authentication |

If you switch from portable to installed or move the folder, recopy the bridge config. Never forward port 8765 or paste the local token into a chat.

## Gemini Web

**Experimental, for temporary testing.** Gemini requires a public HTTPS endpoint. Manager starts a separate OAuth endpoint through Cloudflare Quick Tunnel only when you confirm. Google and Cloudflare handle this traffic. Review [Google's requirements](https://support.google.com/gemini/answer/17209137?hl=en) and [Quick Tunnel limits](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/do-more-with-tunnels/trycloudflare/). No OpenAI tunnel or API key is needed.

1. Choose **Integrations → Gemini Web → Set up**. Enable the profile. Keep Master locked. Click **Start Gemini Web** once. Leave it running until **Ready**. Manager checks Google Public DNS and the public HTTPS MCP challenge and OAuth metadata. DNS can take several minutes. The same address is retried for up to 30 minutes; restarting generates a different hostname. The ten-minute pairing window begins at Ready. Copy the `https://…trycloudflare.com/mcp` address.
2. Click **Copy HTTPS URL → Open Gemini Apps** or visit [Gemini Connected Apps](https://gemini.google.com/apps) on a computer. In **Custom apps → Add a custom app**, paste the URL and start linking. If unavailable, check Google account eligibility and History settings.
3. Check that the browser pairing page has **the exact same HTTPS hostname** as Manager. Only proceed for a connection you initiated in your own account. Click **Copy pairing code** and paste into that page within 10 minutes. Never paste this code into chat. No Google password, local token or API key belongs on the pairing page.
4. In Gemini type `@`, select the custom app and ask for `pc_status`. Check for the **Gemini Web** profile. Enable only Overlay, unlock Master and test `show_overlay`.
5. **Stop Gemini Web**, disabling the profile, Stop all, session expiry or exiting closes the link. Maximum link lifetime is eight hours. Remove stale apps from Google. Each restart produces a new URL and requires relinking. OAuth uses dynamic registration, PKCE and in-memory credentials. The local bearer token stays on the PC.

For timeouts, check Cloudflare availability, network restrictions and existing cloudflared configuration. Some Google accounts or policies may reject temporary endpoints. Antigravity works locally without a public URL.

## ChatGPT / Dot

Cloud services cannot reach your PC via their own localhost. For supported OpenAI accounts:

1. Select **ChatGPT / Dot → Enable profile → Connect**. The [official tunnel client](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels/) v0.0.23 is bundled. No separate CLI installation is required.
2. Click **Open Platform** or visit [Tunnels](https://platform.openai.com/settings/organization/tunnels). Select the organization linked to your ChatGPT account. Create or reuse a tunnel, associate your target ChatGPT workspace, and paste its `tunnel_…` ID in **Tunnel ID**. Creating tunnels requires Tunnels Read + Manage.
3. Click **API Keys** or visit [runtime keys](https://platform.openai.com/settings/organization/api-keys). Create a restricted secret key in that organization with **Tunnels Read + Use**. Copy the full secret when shown and paste in **Runtime API key**, directly below Tunnel ID. A tracking ID or masked value won't work. Replace lost secrets and revoke obsolete ones.
4. Check **Remember on this PC** only if you want Windows DPAPI storage. To forget a saved key, stop the tunnel, uncheck Remember and clear the field. Never include secrets in chat, screenshots or issues.
5. Choose **Check setup**. When the check finishes choose **Start tunnel**. Stop tunnel indicates the process is running. Local checks and probes do not establish workspace access. The app passes credentials via environment references. Keep the manager running.
6. In [ChatGPT Plugins](https://chatgpt.com/plugins), select **+ → Add custom MCP server → Connection: Tunnel**. Name it **My PC Manager**, select the tunnel and choose no additional authentication if available. Manager supplies the local authorization header. Review the warning and create the **private** plugin. Only allow trusted users to access it.
7. Enable the plugin in ChatGPT and check the apps available to your dot. Ask: **“Use My PC Manager to call pc_status. Which profile and tools are available?”** Verify the returned profile. A timestamp in Connect can be a local startup probe.
8. Enable just **Overlay**, unlock Master and ask **“Use show_overlay to display Hello.”** Review the request. If you see the message, the end-to-end connection works.

This integration requires an external account. Dot tool support and voice availability depend on the host. Native computer access granted separately in another app is outside Manager's control.

## Task approval

Select an **AI profile → Settings → Task approval**. The choice persists per profile across restarts.

| Mode | Behavior |
| --- | --- |
| **Approve one by one** (default) | Review each action locally. No, timeout or locking cancels it. Discovery and `pc_status` are available to authenticated profiles while locked. |
| **Approve all** | Confirm once when selecting this mode. Enabled tool calls run without local Yes/No prompts while Master is on. This applies to permissions added later too. Your AI client may still show its own prompts. |

**Approve all with Full control allows broad PC access.** Screens, files, audio and meeting notes can be sent to the requesting client without another prompt. Malicious instructions in messages or webpages may influence an AI. Limit permissions and unlock time, especially for mouse, keyboard, browser and sharing tools. Starting continuous routing or transcription locally still requires participant consent. Switch back to **Approve one by one** to restore prompts.

## Access and exit

- X hides the dashboard while Windows has a system tray. Click the tray icon to reopen. Right-click → Exit to quit. Windows sign-in launch is opt-in.
- Master starts locked. Session duration defaults to 30 minutes; changes apply on the next unlock. Master unlocks **all enabled profiles**. Full control enables all listed tools for that profile, subject to its selected approval mode.
- **Stop all** or **Ctrl+Alt+F12** locks access, resets full control, interrupts capture, and stops the managed tunnel. Session expiry does the same. This keeps your approval preferences. It cannot undo actions, close launched apps or erase shared data. The local endpoint stays up until Exit.
- Permissions gate tools. Desktop input can interact with other apps and browser links can open WhatsApp. Review every action carefully. Use a dedicated shared folder, trusted executables and a non-admin Windows account. Don't approve actions involving secrets. Settings are protected with Windows DPAPI under `%LOCALAPPDATA%\MCP Manager`. The activity log is session-only.

### Tool reference

| Permission | Tool and limits |
| --- | --- |
| Authenticated profile | `pc_status` reports effective permissions |
| Browser / WhatsApp | `browser_open` opens HTTPS; `whatsapp_draft` opens an international-number draft for manual sending |
| Screen | `screen_capture` shares a selected monitor or combined desktop as JPEG |
| Mouse & keyboard | `mouse_click` uses absolute Windows coordinates; `type_text` posts a single line to the focused external control. Some apps ignore WM_CHAR |
| Applications | `app_open` launches Notepad, Calculator, Paint, Explorer or a trusted EXE added in Settings. `app_close` requests a graceful close by exact window title |
| Applications | `list_installed_apps`, `list_running_apps`, `focus_window`, `move_window`, `get_ui_elements` use profile permissions |
| Applications + Screen | `capture_window` requests a JPEG of the selected window |
| Applications + Mouse & keyboard | `click_element` invokes an enabled control by exact name; requires Read UI and Mouse |
| Files | `text_file` reads or creates `.txt`/`.md` in **Settings → Shared text folder**. No overwrite |
| Windows settings | `windows_settings` opens sound, display, Bluetooth or privacy |
| Overlay / Voice | `show_overlay` displays a message for 10 seconds; `speak` uses the default Windows voice |
| Microphone / System audio | `audio_sample` shares a short WAV from the selected source |
| Meeting notes | `meeting_transcript` shares recent notes with the owning profile |

## Multiple monitors

Select the profile, allow **Screen** and choose **Screen & mouse scope → All displays**. Existing profiles start with **Primary only**. Full control respects this separate scope. Unlock Master and try:

| Ask the AI | Result |
| --- | --- |
| `Call pc_status and list displays` | IDs, sizes and Windows left/top positions |
| `Call screen_capture with monitor 1` | Primary display (default) |
| `Call screen_capture with monitor 2` | Second display. Use 3, 4 etc. for more |
| `Call screen_capture with monitor 0` | Combined desktop, including gaps |

IDs can differ from Windows labels. Recheck `pc_status` after changes. For a click, add the monitor’s left/top to the pixel position within its image. For a combined image, use the smallest left and top across displays. Coordinates may be negative. Enable **Mouse & keyboard** separately. Scope limits clicks and capture. Keyboard input follows focus. For large desktops, request individual screens to stay within client limits.

## Audio

Get everyone's consent before sharing audio and disclose AI voice participation. In Audio, select a mic or WASAPI loopback source. The `audio_sample` tool returns 1–5 seconds of WAV to an audio-capable MCP client.

For live routing, install trusted virtual cable drivers separately. [VB-CABLE](https://vb-audio.com/Cable/) is donationware from VB-Audio. Download from the vendor, read the terms, extract the package and run the x64 installer as administrator if you accept, then restart Windows. One cable supports a single direction. For two-way routing you need two independent virtual cables, e.g. [VB-CABLE A+B](https://vb-audio.com/Cable/VirtualCables.htm).

| Direction | Windows playback device | Manager source → destination | Receiving app microphone |
| --- | --- | --- | --- |
| Dot → WhatsApp | Dot plays through device 1 | System audio: device 1 loopback → cable A Input | WhatsApp: cable A Output |
| WhatsApp → Dot | WhatsApp plays through device 2 | Check reverse routing; Call playback: device 2 loopback → cable B Input | Dot: cable B Output |

Use Windows volume mixer or app settings to isolate playback. Set devices to stereo 48 kHz where possible. Enable System audio and Master, select **Start routing** and approve. Both apps must allow selection of the required audio devices and have active voice sessions. All sounds on either selected source are shared. Keep output levels low and use headphones to avoid feedback. Stop via the floating audio button. No automatic answering or direct access to a private Dot stream.

## Meeting notes

In Audio select **System audio** for the meeting playback, or a **Microphone**. Enable the matching permission, **Meeting notes**, profile and Master. In Meeting choose the source, select the language and start with consent. For simultaneous duplex routing and meeting notes, choose the meeting playback as the primary System audio source and swap the two route directions in the table.

Whisper Tiny runs locally on CPU in ~7-second chunks. Accuracy varies, especially with mixed languages, Sinhala, overlap and noisy input. Check critical details manually. Stop discards unfinished audio. Notes stay in memory for up to 2,000 lines until cleared, replaced or the app exits. Save TXT exports unencrypted text. The owning profile can request `meeting_transcript(last_lines=30)` under its selected approval mode, up to 200 lines / 32,000 characters. This shares text with the requesting AI.

## Troubleshooting

| Problem | Check |
| --- | --- |
| Already running or port 8765 busy | Check the system tray for another instance. Exit it before upgrading. |
| 401 Unauthorized | Enable the correct profile and refresh the copied config after token rotation. Restart the client. |
| Tunnel absent or rate limited | Check the organization and workspace association, restricted key, plugin permissions and client process. Pause retries; follow the provider’s retry guidance. Restart the tunnel after Stop all or expiry. |
| Still seeing prompts | Check the selected profile and badge. The client’s own confirmations are independent. |
| No audio or feedback | Refresh devices, isolate playback, match sample rates and check Windows privacy settings. Never route a playback source back into itself. |
| Reset or uninstall | Exit via tray. Use Windows Installed Apps for the installer, or remove the portable folder. Preferences and shared files remain in `%LOCALAPPDATA%\MCP Manager`. To reset credentials remove only `settings.dat` after exiting, and revoke obsolete cloud keys. |

## Development

Windows x64, Python 3.12 and [uv](https://docs.astral.sh/uv/). Use PowerShell in the repository. The build downloads the pinned tunnel client, model and NSIS compiler, verifies archive hashes and runs local tests. Keep port 18765 free for tests. Tests use temporary credentials, local endpoints and sample audio.

```powershell
uv venv --python 3.12 .venv
uv pip install -r requirements.txt
.\package.ps1
```

Artifacts appear in `release\`. For development after the build, run `.\.venv\Scripts\python manager.py`. Run `.\.venv\Scripts\python -m unittest test_manager test_extensions test_integrations` to repeat the local tests. Live cloud access and call routing require the relevant accounts and devices.

Third-party software includes [PySide6 / Qt](https://code.qt.io/cgit/pyside/pyside-setup.git/), [OpenAI tunnel-client](https://github.com/openai/tunnel-client), [Whisper](https://github.com/openai/whisper) and [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx). See `Notices` and `_internal` in the distribution for license information.
