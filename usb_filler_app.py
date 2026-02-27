#!/usr/bin/env python3
"""
USB FILLER - App complète avec interface web
Lance : python usb_filler_app.py
Puis ouvre : http://localhost:5000
"""

import os, sys, shutil, time, threading, json
from http.server import HTTPServer, BaseHTTPRequestHandler

# ─── État global ───────────────────────────────────────────────────────────────
state = {
    "running": False,
    "written": 0,
    "speed": 0,
    "files": 0,
    "progress": 0,
    "status": "idle",
    "log": [],
    "free": 0,
    "total": 0,
}
fill_thread = None
stop_event = threading.Event()

def add_log(msg, kind="info"):
    ts = time.strftime("%H:%M:%S")
    state["log"].append({"t": ts, "m": msg, "k": kind})
    if len(state["log"]) > 200:
        state["log"] = state["log"][-200:]

# ─── Logique de remplissage ────────────────────────────────────────────────────
def fill_worker(path, mode, chunk_mb, fill_pct):
    global state
    stop_event.clear()
    CHUNK = chunk_mb * 1024 * 1024
    chunk_data = os.urandom(CHUNK)

    try:
        total, used, free = shutil.disk_usage(path)
        target = int(free * fill_pct / 100)
        state["free"] = free
        state["total"] = total
        add_log(f"Espace libre : {free/1073741824:.2f} Go | Objectif : {target/1073741824:.2f} Go", "ok")
        add_log(f"Mode : {'fichier unique' if mode == 'single' else 'multi-fichiers'} | Chunks : {chunk_mb} Mo", "ok")
    except Exception as e:
        add_log(f"Erreur disque : {e}", "err")
        state["status"] = "error"
        state["running"] = False
        return

    written = 0
    files = 0
    start = time.time()

    try:
        if mode == "single":
            fpath = os.path.join(path, "_FILL_DATA_.bin")
            with open(fpath, "wb", buffering=0) as f:
                files = 1
                while not stop_event.is_set():
                    remaining = target - written
                    if remaining <= 0:
                        break
                    to_write = min(CHUNK, remaining)
                    f.write(chunk_data[:to_write])
                    written += to_write
                    elapsed = time.time() - start or 0.001
                    state["written"] = written
                    state["speed"] = written / elapsed / 1048576
                    state["files"] = files
                    state["progress"] = min(100, written / target * 100)
                    if written % (CHUNK * 4) < CHUNK:
                        add_log(f"Écrit : {written/1073741824:.2f} Go @ {state['speed']:.0f} Mo/s", "ok")
        else:
            while not stop_event.is_set():
                remaining = target - written
                if remaining <= 0:
                    break
                to_write = min(CHUNK, remaining)
                fpath = os.path.join(path, f"fill_{files:06d}.txt")
                with open(fpath, "wb", buffering=0) as f:
                    f.write(chunk_data[:to_write])
                written += to_write
                files += 1
                elapsed = time.time() - start or 0.001
                state["written"] = written
                state["speed"] = written / elapsed / 1048576
                state["files"] = files
                state["progress"] = min(100, written / target * 100)
                if files % 10 == 0:
                    add_log(f"fill_{files:06d}.txt — {written/1073741824:.2f} Go @ {state['speed']:.0f} Mo/s", "ok")

        if stop_event.is_set():
            add_log(f"Arrêté manuellement — {written/1073741824:.2f} Go écrits", "warn")
            state["status"] = "stopped"
        else:
            elapsed = time.time() - start
            avg = written / elapsed / 1048576
            add_log(f"✓ Terminé ! {written/1073741824:.2f} Go en {elapsed:.1f}s (moy. {avg:.0f} Mo/s)", "ok")
            state["status"] = "done"
            state["progress"] = 100

    except OSError as e:
        add_log(f"Disque plein ou erreur : {e}", "warn")
        state["status"] = "done"
        state["progress"] = 100
    except Exception as e:
        add_log(f"Erreur : {e}", "err")
        state["status"] = "error"

    state["running"] = False

# ─── Serveur HTTP ──────────────────────────────────────────────────────────────
HTML = r"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>USB FILLER</title>
<style>
@import url('https://fonts.googleapis.com/css2?family=Share+Tech+Mono&family=Orbitron:wght@400;700;900&display=swap');
:root{--g:#00ff88;--r:#ff3355;--o:#ff8800;--bg:#050a06;--panel:#0a120b;--border:#1a3a1f;--dim:#2a4a2f;}
*{margin:0;padding:0;box-sizing:border-box;}
body{background:var(--bg);color:var(--g);font-family:'Share Tech Mono',monospace;min-height:100vh;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:20px;overflow:hidden;}
body::before{content:'';position:fixed;inset:0;background:repeating-linear-gradient(0deg,transparent,transparent 2px,rgba(0,255,136,.015) 2px,rgba(0,255,136,.015) 4px);pointer-events:none;z-index:999;}
body::after{content:'';position:fixed;inset:0;background:radial-gradient(ellipse at center,transparent 60%,rgba(0,0,0,.5) 100%);pointer-events:none;z-index:998;}
.container{width:100%;max-width:700px;animation:flicker 10s infinite;}
@keyframes flicker{0%,95%,100%{opacity:1;}96%{opacity:.85;}97%{opacity:1;}98%{opacity:.9;}}
.header{text-align:center;margin-bottom:28px;}
.title{font-family:'Orbitron',sans-serif;font-size:2.8rem;font-weight:900;letter-spacing:.2em;text-shadow:0 0 20px rgba(0,255,136,.8),0 0 60px rgba(0,255,136,.3);}
.subtitle{font-size:.7rem;color:var(--dim);letter-spacing:.4em;margin-top:6px;}
.panel{background:var(--panel);border:1px solid var(--border);padding:22px;margin-bottom:14px;position:relative;}
.panel::before{content:attr(data-label);position:absolute;top:-10px;left:16px;background:var(--panel);padding:0 8px;font-size:.62rem;letter-spacing:.3em;color:var(--dim);}
.input-row{display:flex;gap:12px;align-items:center;}
.prompt{color:var(--dim);white-space:nowrap;}
input[type=text]{flex:1;background:transparent;border:none;border-bottom:1px solid var(--dim);color:var(--g);font-family:'Share Tech Mono',monospace;font-size:1rem;padding:4px 8px;outline:none;caret-color:var(--g);transition:border-color .2s;}
input[type=text]:focus{border-bottom-color:var(--g);}
input[type=text]::placeholder{color:var(--border);}
.options-grid{display:grid;grid-template-columns:1fr 1fr;gap:16px;}
.option-group label{display:block;font-size:.62rem;letter-spacing:.3em;color:var(--dim);margin-bottom:8px;}
select{width:100%;background:var(--bg);border:1px solid var(--border);color:var(--g);font-family:'Share Tech Mono',monospace;font-size:.85rem;padding:6px 10px;outline:none;cursor:pointer;appearance:none;}
input[type=range]{width:100%;accent-color:var(--g);cursor:pointer;margin-top:4px;}
.stats-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:1px;background:var(--border);}
.stat{background:var(--panel);padding:14px;text-align:center;}
.stat-label{font-size:.6rem;letter-spacing:.3em;color:var(--dim);margin-bottom:6px;}
.stat-value{font-family:'Orbitron',sans-serif;font-size:1.2rem;font-weight:700;}
.progress-track{height:22px;background:var(--bg);border:1px solid var(--border);overflow:hidden;margin:18px 0 6px;}
.progress-fill{height:100%;width:0%;background:linear-gradient(90deg,#003322,var(--g));transition:width .3s ease;position:relative;}
.progress-fill.active::after{content:'';position:absolute;right:0;top:0;bottom:0;width:3px;background:#fff;box-shadow:0 0 12px var(--g);animation:pulse .8s infinite;}
@keyframes pulse{0%,100%{opacity:1;}50%{opacity:.3;}}
.progress-text{display:flex;justify-content:space-between;font-size:.7rem;color:var(--dim);}
.log-box{height:130px;overflow-y:auto;font-size:.75rem;line-height:1.9;color:#4a8a5a;margin-top:16px;}
.log-box::-webkit-scrollbar{width:4px;}
.log-box::-webkit-scrollbar-thumb{background:var(--dim);}
.log-line.ok{color:var(--g);}
.log-line.warn{color:var(--o);}
.log-line.err{color:var(--r);}
.btn-row{display:flex;gap:12px;margin-top:16px;}
.btn{flex:1;padding:14px;font-family:'Orbitron',sans-serif;font-size:.85rem;font-weight:700;letter-spacing:.2em;cursor:pointer;border:1px solid;background:transparent;transition:all .15s;text-transform:uppercase;}
.btn-start{color:var(--g);border-color:var(--g);}
.btn-start:hover:not(:disabled){background:var(--g);color:var(--bg);box-shadow:0 0 30px rgba(0,255,136,.4);}
.btn-stop{color:var(--r);border-color:var(--r);}
.btn-stop:hover:not(:disabled){background:var(--r);color:var(--bg);box-shadow:0 0 30px rgba(255,51,85,.4);}
.btn:disabled{opacity:.2;cursor:not-allowed;}
.status-dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--dim);margin-right:8px;vertical-align:middle;}
.status-dot.active{background:var(--g);box-shadow:0 0 8px var(--g);animation:blink 1s infinite;}
.status-dot.done{background:var(--g);box-shadow:0 0 8px var(--g);}
.status-dot.error,.status-dot.stopped{background:var(--r);box-shadow:0 0 8px var(--r);}
@keyframes blink{0%,100%{opacity:1;}50%{opacity:.3;}}
</style>
</head>
<body>
<div class="container">
  <div class="header">
    <div class="title">USB FILLER</div>
    <div class="subtitle">// DISK SATURATION TOOL — REAL MODE //</div>
  </div>

  <div class="panel" data-label="TARGET DEVICE">
    <div class="input-row">
      <span class="prompt">PATH &gt;</span>
      <input type="text" id="usbPath" placeholder="/media/usb  ou  E:\">
    </div>
  </div>

  <div class="panel" data-label="CONFIGURATION">
    <div class="options-grid">
      <div class="option-group">
        <label>MODE D'ÉCRITURE</label>
        <select id="mode">
          <option value="single">FICHIER UNIQUE (rapide)</option>
          <option value="multi">MULTI-FICHIERS</option>
        </select>
      </div>
      <div class="option-group">
        <label>TAILLE DES CHUNKS</label>
        <select id="chunkSize">
          <option value="16">16 Mo</option>
          <option value="64" selected>64 Mo (optimal)</option>
          <option value="128">128 Mo</option>
          <option value="256">256 Mo</option>
        </select>
      </div>
      <div class="option-group" style="grid-column:1/-1">
        <label>REMPLIR : <span id="pctLabel">100%</span></label>
        <input type="range" id="fillPct" min="10" max="100" value="100" step="5">
      </div>
    </div>
  </div>

  <div class="panel" data-label="MÉTRIQUES">
    <div class="stats-grid">
      <div class="stat"><div class="stat-label">ÉCRIT</div><div class="stat-value" id="statWritten">0.00 Go</div></div>
      <div class="stat"><div class="stat-label">VITESSE</div><div class="stat-value" id="statSpeed">0 Mo/s</div></div>
      <div class="stat"><div class="stat-label">FICHIERS</div><div class="stat-value" id="statFiles">0</div></div>
    </div>
    <div class="progress-track"><div class="progress-fill" id="progFill"></div></div>
    <div class="progress-text">
      <span id="progPct">0.0%</span>
      <span><span class="status-dot" id="dot"></span><span id="statusTxt">EN ATTENTE</span></span>
      <span id="eta">ETA: --</span>
    </div>
    <div class="log-box" id="logBox"></div>
  </div>

  <div class="btn-row">
    <button class="btn btn-start" id="btnStart" onclick="startFill()">▶ LANCER</button>
    <button class="btn btn-stop" id="btnStop" onclick="stopFill()" disabled>■ STOPPER</button>
  </div>
</div>

<script>
const $ = id => document.getElementById(id);
let logLen = 0, polling = null, startTs = null;

$('fillPct').addEventListener('input', () => $('pctLabel').textContent = $('fillPct').value + '%');

function fmt(b){ return b>=1073741824 ? (b/1073741824).toFixed(2)+' Go' : (b/1048576).toFixed(1)+' Mo'; }

async function startFill(){
  const path = $('usbPath').value.trim();
  if(!path){ appendLog('Chemin USB manquant !','err'); return; }
  const res = await fetch('/start',{method:'POST',headers:{'Content-Type':'application/json'},
    body: JSON.stringify({path, mode:$('mode').value, chunk:+$('chunkSize').value, pct:+$('fillPct').value})});
  const d = await res.json();
  if(d.ok){ startTs=Date.now(); $('btnStart').disabled=true; $('btnStop').disabled=false; startPolling(); }
  else appendLog(d.error,'err');
}

async function stopFill(){
  await fetch('/stop',{method:'POST'});
}

function startPolling(){
  polling = setInterval(async()=>{
    const d = await fetch('/status').then(r=>r.json());
    $('statWritten').textContent = fmt(d.written);
    $('statSpeed').textContent = d.speed.toFixed(0)+' Mo/s';
    $('statFiles').textContent = d.files;
    $('progFill').style.width = d.progress.toFixed(1)+'%';
    $('progPct').textContent = d.progress.toFixed(1)+'%';
    $('dot').className = 'status-dot '+d.status;

    const labels = {idle:'EN ATTENTE',running:'EN COURS',done:'TERMINÉ',stopped:'ARRÊTÉ',error:'ERREUR'};
    $('statusTxt').textContent = labels[d.status]||d.status;

    if(d.running && d.speed>0){
      const rem = (100-d.progress)/100*(d.written/d.progress||1);
      const etaSec = rem/d.speed/1048576;
      $('eta').textContent = 'ETA: '+(etaSec<60?etaSec.toFixed(0)+'s':(etaSec/60).toFixed(1)+'m');
      $('progFill').classList.add('active');
    }

    // Nouveaux logs
    const newLogs = d.log.slice(logLen);
    newLogs.forEach(l => appendLog(l.t+' '+l.m, l.k));
    logLen = d.log.length;

    if(!d.running){ clearInterval(polling); $('btnStart').disabled=false; $('btnStop').disabled=true; $('progFill').classList.remove('active'); }
  }, 400);
}

function appendLog(msg, kind=''){
  const box = $('logBox');
  const line = document.createElement('div');
  line.className = 'log-line '+(kind||'');
  line.textContent = msg;
  box.appendChild(line);
  box.scrollTop = box.scrollHeight;
}
</script>
</body>
</html>"""

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass  # Silence les logs HTTP

    def send_json(self, data, code=200):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/status":
            self.send_json({**state})
        else:
            body = HTML.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", len(body))
            self.end_headers()
            self.wfile.write(body)

    def do_POST(self):
        global fill_thread
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length)) if length else {}

        if self.path == "/start":
            if state["running"]:
                return self.send_json({"ok": False, "error": "Déjà en cours"})
            path = body.get("path", "")
            if not os.path.exists(path):
                return self.send_json({"ok": False, "error": f"Chemin introuvable : {path}"})
            state.update({"running": True, "written": 0, "speed": 0, "files": 0,
                          "progress": 0, "status": "running", "log": []})
            add_log(f"Démarrage sur {path}", "ok")
            fill_thread = threading.Thread(
                target=fill_worker,
                args=(path, body.get("mode","single"), body.get("chunk",64), body.get("pct",100)),
                daemon=True
            )
            fill_thread.start()
            self.send_json({"ok": True})

        elif self.path == "/stop":
            stop_event.set()
            self.send_json({"ok": True})

# ─── Main ──────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    port = 5000
    server = HTTPServer(("0.0.0.0", port), Handler)
    print(f"\n  ██╗   ██╗███████╗██████╗     ███████╗██╗██╗     ██╗     ███████╗██████╗")
    print(f"  ██║   ██║██╔════╝██╔══██╗    ██╔════╝██║██║     ██║     ██╔════╝██╔══██╗")
    print(f"  ██║   ██║███████╗██████╔╝    █████╗  ██║██║     ██║     █████╗  ██████╔╝")
    print(f"  ██║   ██║╚════██║██╔══██╗    ██╔══╝  ██║██║     ██║     ██╔══╝  ██╔══██╗")
    print(f"  ╚██████╔╝███████║██████╔╝    ██║     ██║███████╗███████╗███████╗██║  ██║")
    print(f"   ╚═════╝ ╚══════╝╚═════╝     ╚═╝     ╚═╝╚══════╝╚══════╝╚══════╝╚═╝  ╚═╝\n")
    print(f"  → Ouvre ton navigateur sur : http://localhost:{port}\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n  Arrêt du serveur.")
