import uvicorn
from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from threading import Thread
from urllib.parse import urlparse

from core.database import fetch_all_entries
from core.crypto import decrypt_entry

# Optional decoy support
try:
    from core.decoy import safe_decrypt_fake
except ImportError:
    safe_decrypt_fake = None

app = FastAPI(title="PasswordVault Extension API")

# Allow the extension to communicate with this local server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # For production, this should be restricted to chrome-extension://<id>
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ExtensionServer:
    _instance = None
    
    def __init__(self):
        self.fernet = None
        self.fake_mode = False
        self.thread = None
        self.is_running = False
        self.port = 54321
        self.host = "127.0.0.1"

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def start(self, fernet, fake_mode=False):
        self.fernet = fernet
        self.fake_mode = fake_mode
        
        if self.is_running:
            return
            
        self.is_running = True
        
        def run_server():
            config = uvicorn.Config(app, host=self.host, port=self.port, log_level="critical")
            server = uvicorn.Server(config)
            server.run()
            
        self.thread = Thread(target=run_server, daemon=True)
        self.thread.start()

    def lock(self):
        self.fernet = None

server_instance = ExtensionServer.get_instance()

class URLRequest(BaseModel):
    url: str

@app.get("/status")
def status():
    if server_instance.fernet is None:
        return {"status": "locked"}
    return {"status": "unlocked"}

@app.post("/api/get-credentials")
def get_credentials(req: URLRequest):
    if server_instance.fernet is None:
        raise HTTPException(status_code=401, detail="Vault is locked")
        
    target_domain = urlparse(req.url).netloc.lower()
    if not target_domain:
        # Fallback if URL lacks scheme
        target_domain = req.url.split('/')[0].lower()
        
    if target_domain.startswith("www."):
        target_domain = target_domain[4:]
        
    matches = []
    
    rows = fetch_all_entries(fake=server_instance.fake_mode)
    for id_, _, blob in rows:
        try:
            payload = (
                safe_decrypt_fake(server_instance.fernet, blob)
                if server_instance.fake_mode and safe_decrypt_fake
                else decrypt_entry(server_instance.fernet, blob)
            )
            
            entry_url = payload.get("url", "").lower()
            if entry_url:
                entry_domain = urlparse(entry_url).netloc
                if not entry_domain:
                    entry_domain = entry_url.split('/')[0]
                if entry_domain.startswith("www."):
                    entry_domain = entry_domain[4:]
                    
                # Broad matching: if 'github.com' is in 'github.com'
                if target_domain and entry_domain and (target_domain in entry_domain or entry_domain in target_domain):
                    matches.append({
                        "id": id_,
                        "service": payload.get("service", ""),
                        "login": payload.get("login", ""),
                        "password": payload.get("password", "")
                    })
        except Exception:
            pass
            
    return {"credentials": matches}
