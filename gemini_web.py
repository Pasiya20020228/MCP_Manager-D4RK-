"""Short-lived Gemini Web endpoint. No long-lived profile tokens leave the PC."""
import re
import secrets
import socket
import threading
import time
import httpx

from mcp.server.auth.provider import (
    AccessToken, AuthorizationCode, AuthorizeError, RefreshToken,
    RegistrationError, TokenError, construct_redirect_uri,
)
from mcp.server.auth.routes import create_auth_routes, create_protected_resource_routes
from mcp.server.auth.settings import ClientRegistrationOptions, RevocationOptions
from mcp.shared.auth import OAuthToken
from pydantic import AnyHttpUrl
from starlette.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from starlette.routing import Route, Router

from integrations import WEB

CALLBACK = re.compile(r"https://oauth-redirect(?:-sandbox|-test)?\.googleusercontent\.com/[ra]/[A-Za-z0-9_.~-]+")
PUBLIC_URL = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


def check_public(client, base):
    """Return a retry reason, or an empty string after public MCP discovery works."""
    if not PUBLIC_URL.fullmatch(base):
        raise ValueError("Invalid HTTPS tunnel")
    host = base[8:]
    try:
        dns = client.get("https://dns.google/resolve", params={"name": host, "type": "A"})
        if dns.status_code == 200 and dns.json().get("Status") == 3:
            return "Waiting for Cloudflare DNS"
    except (httpx.HTTPError, ValueError, AttributeError):
        # DNS-over-HTTPS can be blocked; the HTTPS checks still require working DNS.
        pass
    try:
        challenge = client.post(base + "/mcp", headers={"Accept": "application/json, text/event-stream"},
            json={"jsonrpc":"2.0", "id":1, "method":"initialize", "params":{
                "protocolVersion":"2025-06-18", "capabilities":{},
                "clientInfo":{"name":"MCP Manager readiness", "version":"1"}}})
        discovery = base + "/.well-known/oauth-protected-resource/mcp"
        if challenge.status_code != 401:
            return f"Waiting for MCP endpoint (HTTP {challenge.status_code})"
        if discovery not in challenge.headers.get("www-authenticate", ""):
            return "Checking OAuth challenge"
        resource = client.get(discovery)
        if resource.status_code != 200 or resource.json().get("resource") != base + "/mcp":
            return "Checking MCP discovery"
        metadata = client.get(base + "/.well-known/oauth-authorization-server")
        if metadata.status_code != 200 or metadata.json().get("authorization_endpoint") != base + "/authorize":
            return "Checking OAuth discovery"
    except httpx.ConnectError as exc:
        if "getaddrinfo" in str(exc).lower() or "name resolution" in str(exc).lower():
            return "Waiting for local DNS"
        return "Waiting for HTTPS connection"
    except (httpx.HTTPError, ValueError, AttributeError):
        return "Waiting for HTTPS response"
    return ""


class Gateway:
    def __init__(self, base, access):
        if not PUBLIC_URL.fullmatch(base):
            raise ValueError("Invalid HTTPS tunnel")
        self.base = base
        self.resource = base + "/mcp"
        self.access = access
        self.local = access.profiles[WEB]["token"]
        self.closed = False
        self.clients = {}
        self.pending = {}
        self.codes = {}
        self.pin = secrets.token_urlsafe(12)
        self.pair_until = time.time() + 600
        self.session_until = time.time() + 8 * 3600
        self.bearer = self.refresh = None

    async def register_client(self, client_info):
        if len(self.clients) >= 64 or not self.pin:
            raise RegistrationError("invalid_client_metadata")
        if not client_info.redirect_uris or not all(CALLBACK.fullmatch(str(u)) for u in client_info.redirect_uris):
            raise RegistrationError("invalid_redirect_uri")
        self.clients[client_info.client_id] = client_info

    async def get_client(self, client_id):
        return self.clients.get(client_id)

    async def authorize(self, client, params):
        if params.resource and params.resource.rstrip("/") != self.resource:
            raise AuthorizeError("invalid_request", "Wrong resource")
        if not self.pin or time.time() >= self.pair_until:
            raise AuthorizeError("access_denied", "Restart the Gemini Web link in MCP Manager")
        if len(self.pending) >= 64:
            raise AuthorizeError("temporarily_unavailable")
        ticket = secrets.token_urlsafe(32)
        self.pending[ticket] = (client, params)
        return self.base + "/pair/" + ticket

    async def pair(self, request):
        ticket = request.path_params["ticket"]
        if ticket not in self.pending or not self.pin or time.time() >= self.pair_until:
            return PlainTextResponse("Expired. Restart the Gemini Web link.", 403)
        if request.method == "GET":
            return HTMLResponse("""<!doctype html><meta name="viewport" content="width=device-width">
                <title>Pair Gemini | MCP Manager</title>
                <main style="max-width:30rem;margin:10vh auto;font:18px/1.5 system-ui">
                <h2>Connect Gemini to this PC</h2>
                <p>Only continue if you just added this exact server in your own Gemini account.
                Gemini will be able to use tools you enable in MCP Manager.</p>
                <form method="post"><label>One-time pairing code from the Windows app<br>
                <input type="password" name="pin" required autocomplete="off"></label>
                <button>Allow Gemini</button></form>
                <p>Never enter your Google password or an API key here.</p></main>""",
                headers={"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'self' https://*.googleusercontent.com",
                         "Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
        if request.headers.get("origin") != self.base or request.headers.get("content-type") != "application/x-www-form-urlencoded":
            return PlainTextResponse("Invalid request", 403)
        supplied = (await request.form()).get("pin", "")
        if not self.pin or not secrets.compare_digest(str(supplied).strip().encode(), self.pin.encode()):
            return PlainTextResponse("Incorrect pairing code. Go back to retry.", 403)
        client, params = self.pending[ticket]
        self.pin = None
        self.pending.clear()
        code = secrets.token_urlsafe(32)
        self.codes[code] = AuthorizationCode(code=code, client_id=client.client_id, expires_at=time.time()+120,
            scopes=params.scopes or ["mcp"], code_challenge=params.code_challenge, resource=params.resource,
            redirect_uri=params.redirect_uri, redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly)
        return RedirectResponse(construct_redirect_uri(str(params.redirect_uri), code=code, state=params.state),
                                status_code=303, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})

    async def load_authorization_code(self, client, authorization_code):
        code = self.codes.get(authorization_code)
        if code and code.client_id == client.client_id:
            return code

    def issue(self, client, scopes):
        self.bearer = AccessToken(token=secrets.token_urlsafe(32), client_id=client.client_id, scopes=scopes,
                                  expires_at=int(time.time())+3600, resource=self.resource)
        self.refresh = RefreshToken(token=secrets.token_urlsafe(32), client_id=client.client_id, scopes=scopes,
                                    expires_at=int(self.session_until))
        return OAuthToken(access_token=self.bearer.token, refresh_token=self.refresh.token, expires_in=3600,
                          scope=" ".join(scopes))

    async def exchange_authorization_code(self, client, authorization_code):
        if self.codes.pop(authorization_code.code, None) != authorization_code:
            raise TokenError("invalid_grant")
        return self.issue(client, authorization_code.scopes)

    async def load_access_token(self, token):
        if self.bearer and self.bearer.expires_at > time.time() and secrets.compare_digest(token.encode(), self.bearer.token.encode()):
            return self.bearer

    async def load_refresh_token(self, client, refresh_token):
        if self.refresh and self.refresh.client_id == client.client_id and secrets.compare_digest(refresh_token.encode(), self.refresh.token.encode()):
            return self.refresh

    async def exchange_refresh_token(self, client, refresh_token, scopes):
        if self.refresh != refresh_token:
            raise TokenError("invalid_grant")
        return self.issue(client, scopes)

    async def revoke_token(self, token):
        self.bearer = self.refresh = None

    def wrap(self, app):
        issuer = AnyHttpUrl(self.base)
        routes = create_auth_routes(self, issuer, client_registration_options=ClientRegistrationOptions(
            enabled=True, valid_scopes=["mcp"], default_scopes=["mcp"]), revocation_options=RevocationOptions(enabled=True))
        routes += create_protected_resource_routes(AnyHttpUrl(self.resource), [issuer], ["mcp"], "MCP Manager")
        routes.append(Route("/pair/{ticket}", self.pair, methods=["GET", "POST"]))
        oauth = Router(routes, redirect_slashes=False)

        async def handle(scope, receive, send):
            if scope["type"] != "http":
                return await app(scope, receive, send)
            headers = dict(scope["headers"])
            if (self.closed or time.time() >= self.session_until or not self.access.profiles[WEB]["enabled"]
                    or headers.get(b"host") != self.base[8:].encode()):
                return await PlainTextResponse("Unavailable", 403)(scope, receive, send)
            if scope["path"] != "/mcp":
                if scope["path"] == "/.well-known/oauth-protected-resource":
                    scope = dict(scope, path=scope["path"]+"/mcp")
                if scope["path"].startswith("/pair/") and scope["method"] == "POST":
                    size = headers.get(b"content-length", b"")
                    if not size.isdigit() or len(size) > 4 or int(size) > 512:
                        return await PlainTextResponse("Invalid form", 400)(scope, receive, send)
                return await oauth(scope, receive, send)
            raw = headers.get(b"authorization", b"")
            if not raw.startswith(b"Bearer ") or not await self.load_access_token(raw[7:].decode("latin1")):
                meta = self.base + "/.well-known/oauth-protected-resource/mcp"
                return await PlainTextResponse("Pair in Gemini", 401, headers={"WWW-Authenticate": f'Bearer resource_metadata="{meta}"'})(scope, receive, send)
            clean = [(k, v) for k, v in scope["headers"] if k in
                     (b"accept", b"content-type", b"content-length", b"mcp-protocol-version")]
            clean += [(b"host", b"127.0.0.1:8765"), (b"authorization", ("Bearer "+self.local).encode())]
            return await app(dict(scope, headers=clean), receive, send)
        return handle


class WebLink:
    def __init__(self):
        self.socket = socket.socket()
        self.socket.bind(("127.0.0.1", 0))
        self.port = self.socket.getsockname()[1]
        self.gateway = self.server = None
        self.buffer = ""
        self.cancel = threading.Event()
        self.ready = False
        self.reason = "Verifying public HTTPS"

    def start(self, text, access):
        from server import create_server
        if self.gateway:
            return
        self.buffer = (self.buffer + text)[-8192:]
        match = PUBLIC_URL.search(self.buffer)
        if match:
            self.gateway = Gateway(match.group(), access)
            self.gateway.pair_until = 0
            self.server = create_server(access, self.port, self.gateway)
            threading.Thread(target=self.server.run, kwargs={"sockets": [self.socket]}, daemon=True).start()
            threading.Thread(target=self.verify, daemon=True).start()

    def verify(self):
        with httpx.Client(timeout=6, trust_env=False, follow_redirects=False) as client:
            delay = 5
            while not self.cancel.is_set():
                if self.server.started:
                    self.reason = check_public(client, self.gateway.base)
                    if not self.reason and not self.cancel.is_set():
                        self.gateway.pair_until = time.time() + 600
                        self.ready = True
                        return
                self.cancel.wait(delay)
                delay = min(30, delay + 5)

    def close(self):
        self.cancel.set()
        if self.gateway:
            self.gateway.closed = True
            self.server.should_exit = True
        else:
            self.socket.close()
