"""One-use localhost HTTPS callback for an interactive Connected Accounts test."""

import base64
import hashlib
import json
import socket
import ssl
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlsplit

CALLBACK = 'https://localhost:3702/connected-accounts/callback'
ORIGIN = 'https://localhost:3702'
PATH = '/connected-accounts/callback'
NOTION_PATH = '/notion/callback'
NOTION_CALLBACK = ORIGIN + NOTION_PATH
PREVIEW_ORIGIN = 'http://localhost:3701'
PREVIEW_PATH = '/relay/connections'

SCRIPT = b"""(()=>{const q=new URLSearchParams(location.search),h=new URLSearchParams(location.hash.slice(1));
history.replaceState(null,'',location.pathname);
const state=[...q.getAll('state'),...h.getAll('state')],code=[...q.getAll('connect_code'),...h.getAll('connect_code')];
if(state.length!==1||code.length!==1){document.body.textContent='Callback invalid; return to terminal.';return;}
fetch(location.pathname,{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({state:state[0],connect_code:code[0]})})
.then(r=>{document.body.textContent=r.ok?'Return to the operator terminal.':'Callback rejected; return to terminal.';})
.catch(()=>{document.body.textContent='Callback failed; return to terminal.';});})();"""

NOTION_SCRIPT = b"""(()=>{const q=new URLSearchParams(location.search);
history.replaceState(null,'',location.pathname);
const state=q.getAll('state'),code=q.getAll('code'),iss=q.getAll('iss');
if(state.length!==1||code.length!==1||iss.length>1){document.body.textContent='Notion authorization was not completed.';return;}
fetch(location.pathname,{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({state:state[0],code:code[0],issuer:iss[0]??null})})
.then(r=>{document.body.textContent=r.ok?'Return to Relay to finish linking Notion.':'Notion callback rejected.';})
.catch(()=>{document.body.textContent='Notion callback failed.';});})();"""


class PreviewAuthenticationError(ValueError):
    """The preview could not verify the presented credentials."""


class PreviewUnavailableError(RuntimeError):
    """The operator has not enabled the requested preview capability."""


class PreviewVerificationRequired(RuntimeError):
    """A provider needs a verified My Account binding before this read."""


class LocalConsentCallback:
    """Receive only a bounded same-origin callback and leave state validation to the workflow."""

    def __init__(self, certificate, private_key, *, port=3702, preview=None):
        self._result = None
        self._received = threading.Event()
        outer = self
        script = (
            SCRIPT
            if preview is None
            else (
                SCRIPT.replace(b'Return to the operator terminal.', b'Return to Relay to finish linking.').replace(
                    b'return to terminal.', b'return to Relay.'
                )
            )
        )
        script_hash = base64.b64encode(hashlib.sha256(script).digest()).decode('ascii')
        notion_hash = base64.b64encode(hashlib.sha256(NOTION_SCRIPT).digest()).decode('ascii')
        page = (
            b'<!doctype html><html><head><meta charset="utf-8"><title>Relay</title></head>'
            b'<body>Completing connection...<script>' + script + b'</script></body></html>'
        )

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def _valid_host(self, *, allow_query=False, path=PATH):
                url = urlsplit(self.path)
                return (
                    self.headers.get('Host') == f'localhost:{outer._port}'
                    and url.path == path
                    and not url.scheme
                    and not url.netloc
                    and len(url.query) <= 20000
                    and (allow_query or not url.query)
                )

            def _preview_request(self):
                return (
                    preview is not None
                    and self._valid_host(path=PREVIEW_PATH)
                    and self.headers.get('Origin') == PREVIEW_ORIGIN
                )

            def _preview_response(self, status, payload=None):
                body = json.dumps(payload).encode('utf-8') if payload is not None else b''
                self.send_response(status)
                self.send_header('Access-Control-Allow-Origin', PREVIEW_ORIGIN)
                self.send_header('Vary', 'Origin')
                self.send_header('Cache-Control', 'no-store')
                if status == 204:
                    self.send_header('Access-Control-Allow-Methods', 'POST')
                    self.send_header('Access-Control-Allow-Headers', 'Authorization, Content-Type, X-Relay-My-Account')
                else:
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Length', str(len(body)))
                    self.send_header('X-Content-Type-Options', 'nosniff')
                self.end_headers()
                if body:
                    self.wfile.write(body)

            def do_OPTIONS(self):  # noqa: N802
                if self._preview_request() and self.headers.get('Access-Control-Request-Method') == 'POST':
                    self._preview_response(204)
                else:
                    self.send_error(403)

            def _read_json(self):
                length = int(self.headers.get('Content-Length', '0'))
                if not 1 <= length <= 20000 or self.headers.get('Content-Type') != 'application/json':
                    raise ValueError('Invalid request.')
                return json.loads(self.rfile.read(length))

            def _handle_preview(self):
                try:
                    # Finish reading the bounded body before replying. Closing a Windows TLS socket
                    # with an unread request body can reset it before the client sees the rejection.
                    data = self._read_json()
                    authorization = self.headers.get_all('Authorization', [])
                    accounts = self.headers.get_all('X-Relay-My-Account', [])
                    if len(authorization) != 1 or not authorization[0].startswith('Bearer '):
                        self._preview_response(401, {})
                        return
                    api_token = authorization[0].removeprefix('Bearer ')
                    if not 1 <= len(api_token) <= 32768:
                        self._preview_response(401, {})
                        return
                    if (
                        isinstance(data, dict)
                        and data.get('action') == 'ask_document'
                        and set(data) == {'action', 'question'}
                    ):
                        result = preview.answer_document(data['question'], api_token)
                    elif isinstance(data, dict) and data.get('action') == 'organizations':
                        if (
                            data.get('operation')
                            in ('preview_auto_chat', 'saved_chats_open', 'saved_chats_send', 'saved_chats_citation')
                            and accounts
                        ):
                            if len(accounts) != 1 or not 1 <= len(accounts[0]) <= 32768:
                                self._preview_response(401, {})
                                return
                            result = preview.organization_request(data, api_token, accounts[0])
                        else:
                            result = preview.organization_request(data, api_token)
                    elif isinstance(data, dict) and data.get('action') == 'check_history':
                        if accounts and (len(accounts) != 1 or not 1 <= len(accounts[0]) <= 32768):
                            self._preview_response(401, {})
                            return
                        result = preview.history_request(data, api_token, accounts[0] if accounts else None)
                    elif isinstance(data, dict) and data.get('action') in (
                        'notion_status',
                        'notion_start',
                        'notion_finish',
                        'notion_test_ask',
                        'notion_test_citation',
                    ):
                        result = preview.notion_request(data, api_token)
                    elif not accounts or (len(accounts) == 1 and 1 <= len(accounts[0]) <= 32768):
                        result = preview.operation(data, api_token, accounts[0] if accounts else None)
                    else:
                        self._preview_response(401, {})
                        return
                except PreviewAuthenticationError:
                    self._preview_response(401, {})
                    return
                except PermissionError:
                    self._preview_response(403, {})
                    return
                except PreviewUnavailableError:
                    self._preview_response(503, {})
                    return
                except PreviewVerificationRequired:
                    self._preview_response(428, {})
                    return
                except Exception:
                    self._preview_response(400, {})
                    return
                self._preview_response(200, result)

            def do_GET(self):
                notion = preview is not None and self._valid_host(allow_query=True, path=NOTION_PATH)
                if not notion and not self._valid_host(allow_query=True):
                    self.send_error(400)
                    return
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Referrer-Policy', 'no-referrer')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.send_header(
                    'Content-Security-Policy',
                    f"default-src 'none'; script-src 'sha256-{notion_hash if notion else script_hash}'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'",
                )
                self.end_headers()
                self.wfile.write(page.replace(script, NOTION_SCRIPT, 1) if notion else page)

            def do_POST(self):
                if self._preview_request():
                    self._handle_preview()
                    return
                try:
                    data = self._read_json()
                    if preview is not None and self._valid_host(path=NOTION_PATH):
                        if (
                            self.headers.get('Origin') != f'https://localhost:{outer._port}'
                            or not isinstance(data, dict)
                            or set(data) != {'state', 'code', 'issuer'}
                            or any(
                                not isinstance(data[k], str) or not 1 <= len(data[k]) <= 8192 for k in ('state', 'code')
                            )
                            or not preview.receive_notion(data['state'], data['code'], data['issuer'])
                        ):
                            raise ValueError('Invalid Notion callback.')
                        self.send_response(204)
                        self.send_header('Cache-Control', 'no-store')
                        self.end_headers()
                        return
                    if (
                        not self._valid_host()
                        or self.headers.get('Origin') != f'https://localhost:{outer._port}'
                        or outer._received.is_set()
                    ):
                        raise ValueError('Invalid callback.')
                    if (
                        not isinstance(data, dict)
                        or set(data) != {'state', 'connect_code'}
                        or any(not isinstance(data[k], str) or not data[k] or len(data[k]) > 8192 for k in data)
                    ):
                        raise ValueError('Invalid callback.')
                    if preview is None:
                        outer._result = (data['state'], data['connect_code'])
                        outer._received.set()
                    elif not preview.receive(data['state'], data['connect_code']):
                        raise ValueError('Invalid callback.')
                    self.send_response(204)
                    self.send_header('Cache-Control', 'no-store')
                    self.end_headers()
                except (ValueError, TypeError, UnicodeDecodeError):
                    self.send_error(400)

        class ExclusiveServer(HTTPServer):
            allow_reuse_address = False

            def handle_error(self, *_args):
                pass

            def server_bind(self):
                if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
                    self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                super().server_bind()

        self._server = ExclusiveServer(('127.0.0.1', port), Handler)
        self._port = self._server.server_address[1]
        try:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(certfile=str(certificate), keyfile=str(private_key))
            self._server.socket = context.wrap_socket(self._server.socket, server_side=True)
        except Exception:
            self._server.server_close()
            raise
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def __enter__(self):
        self._thread.start()
        return self

    def wait(self, timeout=300):
        if not self._received.wait(timeout):
            raise TimeoutError('Connected Accounts callback timed out.')
        return self._result

    def __exit__(self, *_args):
        self._server.shutdown()
        self._thread.join()
        self._server.server_close()
