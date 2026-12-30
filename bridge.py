"""Line-delimited MCP stdio to the manager's stateless JSON HTTP endpoint."""
import json
import os
import sys
import urllib.request
import struct
from pathlib import Path

EXT_ORIGIN = "chrome-extension://kclhckkbcennlckicanlkhmcnhaifccp/"


def native_input():
    """Each browser port sends a single user-reviewed action."""
    size = struct.unpack("<I", sys.stdin.buffer.read(4))[0]
    if not 0 < size <= 131072:
        raise ValueError("Invalid browser message length")
    request = json.loads(sys.stdin.buffer.read(size))
    if request.get("list") is True:
        return {"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}
    if not isinstance(request.get("tool"), str) or not isinstance(request.get("arguments", {}), dict):
        raise ValueError("Expected a tool and JSON arguments")
    return {"jsonrpc":"2.0","id":1,"method":"tools/call",
            "params":{"name":request["tool"],"arguments":request.get("arguments", {})}}


def native_result(result):
    encoded = json.dumps(result, ensure_ascii=True)
    for start in range(0, len(encoded), 300000):
        payload = json.dumps({"chunk":encoded[start:start+300000], "done":start+300000>=len(encoded)}).encode()
        sys.stdout.buffer.write(struct.pack("<I", len(payload)) + payload)
    sys.stdout.buffer.flush()


def main():
    url = "http://127.0.0.1:8765/mcp"
    if "--test-instance" in sys.argv:
        url = "http://127.0.0.1:18765/mcp"
    browser = len(sys.argv) > 1 and sys.argv[1].startswith("chrome-extension:")
    if browser:
        if sys.argv[1] != EXT_ORIGIN:
            return
        import win32crypt
        try:
            root = Path(os.environ["LOCALAPPDATA"]) / "MCP Manager"
            if "--test-instance" in sys.argv:
                root = root / "Test"
            data = win32crypt.CryptUnprotectData((root/"browser.dat").read_bytes(), None, None, None, 0)[1]
            key = data.decode()
            lines = [json.dumps(native_input()).encode()]
        except Exception:
            return native_result({"error":{"message":"Check browser pairing in MCP Manager and the selected JSON."}})
    else:
        key = os.environ["PC_MANAGER_TOKEN"]
        lines = sys.stdin.buffer
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for line in lines:
        msg = json.loads(line)
        try:
            req = urllib.request.Request(url, line, {
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                "Authorization": "Bearer " + key,
                "X-Manager-Source": "test" if "--probe" in sys.argv else "client",
            })
            with client.open(req, timeout=85) as response:
                data = response.read()
            if not data.strip():
                continue
            result = json.loads(data)
        except Exception as exc:
            if "id" not in msg:
                continue
            result = {"jsonrpc": "2.0", "id": msg["id"],
                      "error": {"code": -32000, "message": str(exc)}}
        if browser:
            native_result(result)
        else:
            print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
