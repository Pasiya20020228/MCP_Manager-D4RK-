import base64
import hashlib
import io
import secrets
import tempfile
import unittest
import httpx
import time
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from PIL import Image
from starlette.testclient import TestClient
from server import Access, create_server
from gemini_web import Gateway, WebLink, check_public
import integrations as ai


class Local(unittest.TestCase):
    def test_v2_migration(self):
        entry = ai.config("OpenCode","bridge.exe","fake")
        original = '{"mcp":{"pc-manager":{"environment":{"PC_MANAGER_TOKEN":"old"}}, /* keep */ "servers":{"another":{}}}}'
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"opencode.jsonc"
            path.write_text(original)
            ai.install(path,entry)
            backup = next(path.parent.glob("*.bak"))
            data = ai.scan(path.read_text())[0]["mcp"]
            self.assertNotIn("pc-manager",data)
            self.assertIn("pc-manager",data["servers"])
            ai.install(path,entry,"remove")
            self.assertIn("/* keep */",path.read_text())
            self.assertEqual(ai.scan(path.read_text())[0]["mcp"]["servers"],{"another":{}})
            ai.install(path,entry,"restore",backup)
            self.assertEqual(path.read_text(),original)

    def test_window_permissions(self):
        import desktop
        access = Access()
        access.master = True
        access.log = lambda _: None
        profile = access.profiles["Custom"]
        profile.update(enabled=True,auto=True,caps=["Screen","Applications"],selected_apps=True,
                       app_rules={desktop.canonical(desktop.defaults()["notepad"]):["Open"]})
        with TestClient(create_server(access).config.app,base_url="http://127.0.0.1:8765",
                headers={"Authorization":"Bearer "+profile["token"],"Accept":"application/json, text/event-stream"}) as c:
            def call(tool,**kw):
                return c.post("/mcp",json=dict(jsonrpc="2.0",id=1,method="tools/call",
                    params=dict(name=tool,arguments=kw))).json()["result"]
            self.assertEqual(call("list_installed_apps")["structuredContent"]["result"],["notepad"])
            self.assertTrue(call("screen_capture")["isError"])
            with patch("desktop.start") as launch, patch("desktop.identity",return_value=(desktop.defaults()["notepad"],"")):
                self.assertTrue(call("app_open",name="calculator")["isError"])
                self.assertTrue(call("capture_window",window_id=1)["isError"])
                launch.assert_not_called()

    def test_profiles(self):
        before = b'{\n// keep me\n "other":{"items":[true, "test"]},\n}'
        with tempfile.TemporaryDirectory() as folder:
            for name in ai.LOCAL:
                p = Path(folder) / (name + ".json")
                p.write_bytes(before)
                cfg = ai.config(name, "test bridge.exe", "abc")
                ai.install(p, cfg)
                self.assertIn("// keep me", p.read_text())
                self.assertEqual(next(p.parent.glob(p.name+".*.bak")).read_bytes(), before)
                self.assertEqual(ai.install(p, cfg), "Already configured")
                ai.install(p, ai.config(name, "new.exe", "xyz"))
                self.assertIn("xyz", p.read_text())
                self.assertEqual(ai.scan(p.read_text())[0]["other"]["items"], [True, "test"])

    def test_preserve_unknown(self):
        cfg = ai.config("Gemini", "bridge", "test")
        for invalid in ['{"mcpServers":{"pc-manager":{}}}', '{bad', '[]', '{"a":1,"a":2}']:
            with self.assertRaises(ValueError):
                ai.merged(invalid, cfg)
        data = ai.scan(ai.merged('{"mcpServers":{"unrelated":{}}}', cfg))[0]
        self.assertIn("unrelated", data["mcpServers"])

    def test_monitors(self):
        access = Access()
        access.master = True
        profile = access.profiles["Gemini"]
        profile.update(enabled=True, auto=True, caps=["Screen"])
        access.log = lambda s: None
        layout = [dict(left=0, top=0, width=100, height=100), dict(left=-120, top=0, width=120, height=80),
                  dict(left=0, top=-70, width=100, height=70)]
        for i,d in enumerate(layout,1):
            d.update(id=i,device=str(i))
        def capture(n):
            return client.post("/mcp", json=dict(jsonrpc="2.0", id=1, method="tools/call",
                params={"name":"screen_capture", "arguments":{"monitor":n}})).json()["result"]
        with TestClient(create_server(access).config.app, base_url="http://127.0.0.1:8765",
                headers={"Authorization":"Bearer "+profile["token"], "Accept":"application/json, text/event-stream"}) as client, \
                patch("server.displays", return_value=layout), patch("server.ImageGrab.grab") as grab:
            def fake(bbox, all_screens):
                l, t, r, b = bbox
                return Image.new("RGB", (r-l, b-t))
            grab.side_effect = fake
            access.primary_only.add("Gemini")
            self.assertTrue(capture(2)["isError"])
            access.primary_only.clear()
            for n, size in [(1,(100,100)), (2,(120,80)), (3,(100,70)), (0,(220,170))]:
                result = capture(n)
                self.assertFalse(result["isError"], result)
                self.assertEqual(Image.open(io.BytesIO(base64.b64decode(result["content"][0]["data"]))).size, size)
            self.assertTrue(capture(4)["isError"])
            profile["devices"]=["2"]
            self.assertTrue(capture(0)["isError"])
            self.assertTrue(capture(1)["isError"])
            self.assertFalse(capture(2)["isError"])


class Gemini(unittest.TestCase):
    def test_public_readiness(self):
        base = "https://test-local.trycloudflare.com"
        access = Access()
        access.profiles[ai.WEB]["enabled"] = True
        gateway = Gateway(base, access)
        app = create_server(access, gateway=gateway).config.app
        with TestClient(app, base_url=base, follow_redirects=False) as local:
            dns = [3, 0, 0]
            def dispatch(request):
                if request.url.host == "dns.google":
                    return httpx.Response(200, json={"Status":dns.pop(0)})
                if len(dns) == 1:
                    return httpx.Response(530)
                self.assertNotIn("Authorization", request.headers)
                return local.request(request.method, str(request.url), content=request.content, headers=request.headers)
            with httpx.Client(transport=httpx.MockTransport(dispatch)) as c:
                self.assertIn("DNS", check_public(c, base))
                self.assertIn("530", check_public(c, base))
                self.assertEqual(check_public(c, base), "")
        link = WebLink()
        try:
            link.gateway = gateway
            link.gateway.pair_until = 0
            link.server = type("Server", (), {"started":True})()
            with patch("gemini_web.check_public", side_effect=["Waiting for DNS",""]) as probe, \
                    patch.object(link.cancel, "wait", return_value=False):
                link.verify()
                self.assertEqual(probe.call_count, 2)
                self.assertTrue(link.ready)
                self.assertGreater(gateway.pair_until, time.time()+590)
        finally:
            link.close()
            link.socket.close()

    def test_pairing(self):
        access = Access()
        access.profiles[ai.WEB]["enabled"] = True
        base = "https://test-local.trycloudflare.com"
        gateway = Gateway(base, access)
        app = create_server(access, gateway=gateway).config.app
        with TestClient(app, base_url=base, follow_redirects=False) as client:
            self.assertEqual(client.post("/mcp").status_code, 401)
            self.assertEqual(client.get("/.well-known/oauth-protected-resource/mcp").json()["resource"], base+"/mcp")
            metadata = client.get("/.well-known/oauth-authorization-server").json()
            registration = {"redirect_uris":["https://invalid.example/r/123"], "grant_types":["authorization_code","refresh_token"],
                            "token_endpoint_auth_method":"client_secret_post", "response_types":["code"]}
            self.assertEqual(client.post(metadata["registration_endpoint"], json=registration).status_code, 400)
            callback = "https://oauth-redirect.googleusercontent.com/r/user_bound_custom-mcp-localtest"
            registration["redirect_uris"] = [callback]
            cred = client.post(metadata["registration_endpoint"], json=registration).json()
            verifier = secrets.token_urlsafe(48)
            challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
            auth = client.get(metadata["authorization_endpoint"], params={"client_id":cred["client_id"], "state":"state",
                "redirect_uri":callback, "response_type":"code", "code_challenge":challenge, "code_challenge_method":"S256",
                "resource":base+"/mcp","scope":"mcp"})
            page = auth.headers["location"]
            self.assertEqual(client.get(page).status_code, 200)
            def pair(pin):
                return client.post(page, headers={"Origin":base}, data={"pin":pin})
            pin = gateway.pin
            self.assertEqual(pair("wrong").status_code, 403)
            success = pair(pin)
            self.assertEqual(success.status_code, 303)
            self.assertEqual(pair(pin).status_code, 403)
            code = parse_qs(urlsplit(success.headers["location"]).query)["code"][0]
            data = dict(grant_type="authorization_code",client_id=cred["client_id"],client_secret=cred["client_secret"],
                        code=code,code_verifier=verifier,redirect_uri=callback,resource=base+"/mcp")
            tokens = client.post(metadata["token_endpoint"],data=data).json()
            self.assertIn("access_token", tokens)
            self.assertNotEqual(tokens["access_token"], access.profiles[ai.WEB]["token"])
            def status(token):
                return client.post("/mcp",headers={"Authorization":"Bearer "+token,"Accept":"application/json, text/event-stream"},
                    json=dict(jsonrpc="2.0",id=1,method="tools/call",params={"name":"pc_status","arguments":{}}))
            self.assertIn(ai.WEB, status(tokens["access_token"]).text)
            self.assertEqual(status(access.profiles[ai.WEB]["token"]).status_code, 401)
            rotated = client.post(metadata["token_endpoint"],data=dict(grant_type="refresh_token",client_id=cred["client_id"],
                client_secret=cred["client_secret"],refresh_token=tokens["refresh_token"])).json()
            self.assertEqual(status(tokens["access_token"]).status_code, 401)
            self.assertEqual(status(rotated["access_token"]).status_code, 200)
            gateway.closed = True
            self.assertEqual(status(rotated["access_token"]).status_code, 403)
