#!/usr/bin/env python3
"""
OpenSERP HTTP Wrapper — expose l'API OpenSERP MCP via HTTP.
Lancement: python3 fresh_pipeline/server/openserp_server.py 7000
Systemd:   samagent-openserp.service
"""
import subprocess, json, sys, threading, queue, time, os
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 7000
MCP_PROCESS = None
REQ_QUEUE = queue.Queue()
RESP_MAP = {}
RESP_LOCK = threading.Lock()
REQ_ID = [0]


def start_mcp():
    """Lance le processus MCP OpenSERP via npx."""
    global MCP_PROCESS
    try:
        env = {**os.environ, "OPENSERP_BASE_URL": "http://localhost:7600"}
        MCP_PROCESS = subprocess.Popen(
            ["npx", "-y", "@openserp/mcp"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env=env,
        )
        # Init MCP
        init_req = {
            "jsonrpc": "2.0",
            "id": 0,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "samagent", "version": "1.0"},
            },
        }
        send_mcp(init_req)
        time.sleep(0.5)
        # Send initialized notification
        send_mcp({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return True
    except Exception as e:
        print(f"[OpenSERP] Failed to start MCP: {e}", file=sys.stderr)
        return False


def send_mcp(msg):
    """Envoie un message JSON-RPC au processus MCP."""
    if not MCP_PROCESS or MCP_PROCESS.poll() is not None:
        return None
    try:
        payload = json.dumps(msg) + "\n"
        MCP_PROCESS.stdin.write(payload)
        MCP_PROCESS.stdin.flush()
    except Exception:
        return None


def reader_thread():
    """Lit les réponses du processus MCP en continu (attend le démarrage)."""
    while True:
        if MCP_PROCESS is None or MCP_PROCESS.poll() is not None:
            time.sleep(0.2)
            continue
        try:
            line = MCP_PROCESS.stdout.readline()
            if not line:
                time.sleep(0.2)
                continue
            resp = json.loads(line.strip())
            rid = resp.get("id")
            if rid is not None:
                with RESP_LOCK:
                    RESP_MAP[rid] = resp
        except Exception:
            time.sleep(0.2)
            continue


def call_mcp_tool(tool_name: str, args: dict, timeout: float = 15.0) -> dict:
    """Appelle un outil MCP et retourne le résultat."""
    if not MCP_PROCESS or MCP_PROCESS.poll() is not None:
        if not start_mcp():
            return {"error": "MCP server not available"}

    rid = REQ_ID[0] + 1
    REQ_ID[0] = rid

    # Lister les outils si première fois
    list_req = {"jsonrpc": "2.0", "id": rid, "method": "tools/list", "params": {}}
    send_mcp(list_req)
    time.sleep(0.3)

    # Appeler l'outil
    rid2 = REQ_ID[0] + 1
    REQ_ID[0] = rid2
    call_req = {
        "jsonrpc": "2.0",
        "id": rid2,
        "method": "tools/call",
        "params": {"name": tool_name, "arguments": args},
    }
    send_mcp(call_req)

    # Attendre la réponse
    deadline = time.time() + timeout
    while time.time() < deadline:
        with RESP_LOCK:
            if rid2 in RESP_MAP:
                resp = RESP_MAP.pop(rid2)
                content = resp.get("result", {}).get("content", [])
                if content and isinstance(content, list):
                    return {"result": "\n".join(c.get("text", "") for c in content if isinstance(c, dict))}
                return resp
        time.sleep(0.1)

    return {"error": "OpenSERP timeout"}


def search_web(query: str) -> str:
    """Recherche web via OpenSERP MCP."""
    result = call_mcp_tool("search", {"text": query, "limit": 5, "engine": "duckduckgo"})
    if "error" in result:
        return ""
    return result.get("result", "")


# ── HTTP Server ──────────────────────────────────────────

class OpenSERPHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/health":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"status":"ok"}')
            return
        if parsed.path == "/search":
            params = parse_qs(parsed.query)
            query = params.get("q", [""])[0]
            if not query:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b'{"error":"Missing q param"}')
                return
            result = search_web(query)
            resp = json.dumps({"results": result} if result else {"results": "", "error": "no results"})
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(resp.encode())
            return
        self.send_response(404)
        self.end_headers()

    def log_message(self, format, *args):
        pass  # silencieux


def main():
    # Démarrer le thread de lecture MCP
    threading.Thread(target=reader_thread, daemon=True).start()
    start_mcp()

    server = HTTPServer(("127.0.0.1", PORT), OpenSERPHandler)
    print(f"[OpenSERP] HTTP wrapper → http://127.0.0.1:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if MCP_PROCESS:
            MCP_PROCESS.terminate()


if __name__ == "__main__":
    main()
