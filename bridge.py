"""Line-delimited MCP stdio to the manager's stateless JSON HTTP endpoint."""
import json
import os
import sys
import urllib.request


def main():
    url = "http://127.0.0.1:8765/mcp"
    if "--test-instance" in sys.argv:
        url = "http://127.0.0.1:18765/mcp"
    key = os.environ["PC_MANAGER_TOKEN"]
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for line in sys.stdin.buffer:
        msg = json.loads(line)
        try:
            req = urllib.request.Request(url, line, {
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                "Authorization": "Bearer " + key,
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
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
