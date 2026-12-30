"""In-app onboarding. All external destinations are fixed HTTPS links."""

STEPS = [
    ("Choose a connection", "Start with a locked desktop",
     "Select an AI profile at the top, then tick Enable profile. Leave Master access locked for now. "
     "The server should say Local server online.\n\n"
     "For ChatGPT or Dot, continue to step 2. For a desktop MCP client such as Claude, Gemini CLI or Cursor, jump to step 7.",
     "Access", "OpenAI tunnel guide", "https://developers.openai.com/api/docs/guides/secure-mcp-tunnels/"),
    ("Create a tunnel", "Link your ChatGPT workspace",
     "Open Platform Tunnels and sign in with the account you use for ChatGPT. Select the right organization. "
     "Create a tunnel named My PC Manager or reuse one. Associate your ChatGPT workspace as well as your organization.\n\n"
     "Copy the tunnel_… ID. Select ChatGPT / Dot here, open Connect and paste into Tunnel ID. "
     "Missing the Create button? Ask your organization admin for Tunnels Read + Manage.",
     "Connect", "Open Platform Tunnels", "https://platform.openai.com/settings/organization/tunnels"),
    ("Create a runtime key", "Use a restricted key",
     "Open API Keys in the same organization. Create a new secret key, choose your project and select Restricted. "
     "Grant only Tunnels Read and Use. The workspace must also have access to this tunnel.\n\n"
     "Copy the complete secret immediately. Paste it in Runtime API key below Tunnel ID. "
     "The tracking ID and masked key cannot be used. If lost, replace the key and revoke the old one. "
     "Never send the key in chat or screenshots.",
     "Connect", "Open API Keys", "https://platform.openai.com/settings/organization/api-keys"),
    ("Start the client", "Check setup, then start the tunnel",
     "Enable ChatGPT / Dot. Remember on this PC saves the runtime key with Windows account protection. "
     "Leave it unchecked for session-only use.\n\n"
     "On Connect click Check setup. When it finishes, click Start tunnel. Keep the app running. "
     "Stop tunnel means the process is running; confirm the connection in ChatGPT. "
     "Stop all and session expiry stop this client too.",
     "Connect", "Tunnel documentation", "https://developers.openai.com/api/docs/guides/secure-mcp-tunnels/"),
    ("Add the plugin", "Connect ChatGPT and Dot",
     "Open ChatGPT Plugins → + → Add custom MCP server. Choose Connection: Tunnel. Select your tunnel or enter its ID. "
     "Select no additional authentication if offered; Manager supplies its local credential. Review the warning and create the private plugin.\n\n"
     "Enable it for your account and check your dot’s apps. Availability depends on workspace permissions. "
     "If rate limited, pause retries and confirm the tunnel is running before trying again.",
     "Connect", "Open ChatGPT Plugins", "https://chatgpt.com/plugins"),
    ("Verify access", "Try a harmless action",
     "Ask the AI: “Use My PC Manager to call pc_status.” Confirm it reports the expected profile. "
     "A last-request timestamp alone can come from a startup probe.\n\n"
     "Allow Overlay in Access. Enable Master. Ask: “Call show_overlay with the text Hello.” "
     "Approve the request. Use Settings to choose approvals for future calls. Press Stop all when done.",
     "Access", "Dot app permissions", "https://developers.openai.com/codex/dots/computers-and-apps"),
    ("Local clients", "Connect directly on this PC",
     "Select your client profile and enable it. On Connect, use Copy STDIO config. Merge the entry into your client’s settings at the path shown there. "
     "Keep the config private and restart your client. Moving the app requires updating the bridge path.\n\n"
     "For native HTTP clients use Copy URL and Authorization: Bearer <token> with Copy token. "
     "Keep the endpoint local. Skip tunnel setup. Try step 6.",
     "Connect", "Full README", "https://github.com/Pasiya20020228/MCP_Manager-D4RK-#readme"),
    ("Approvals & safety", "Choose which actions can run",
     "Settings → Task approval applies to the selected profile and is remembered. Approve one by one asks before each action. "
     "Approve all lets enabled tools run without prompts while Master is unlocked, including audio and screen sharing if enabled. "
     "Only use this with trusted clients and participants’ consent.\n\n"
     "Full control grants all listed permissions. Stop all locks every profile. X hides the window. To quit, right-click the tray icon → Exit.",
     "Settings", "Full README", "https://github.com/Pasiya20020228/MCP_Manager-D4RK-#readme"),
    ("Audio & meetings", "Route sound or take notes",
     "Get consent from everyone. For voice routing, install trusted virtual cables separately. Use one isolated playback device and one cable per direction. "
     "In Audio, choose each source and cable Input. Select the matching cable Output as the receiving app’s mic.\n\n"
     "For local notes, select a source in Audio. Enable that permission and Meeting notes. Open Meeting, choose a language and start. "
     "Save TXT before closing. Check the README for two-way routing examples.",
     "Audio", "VB-Audio cables", "https://vb-audio.com/Cable/VirtualCables.htm"),
]
