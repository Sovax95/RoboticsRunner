# app.py - RoboticsRunner Cloud
from flask import Flask, request, jsonify
from flask_cors import CORS
import os, json, sqlite3, uuid, datetime, logging

app = Flask(__name__)
CORS(app)  # Permite que o Dashboard acesse os dados

# --- Configuração de Dados ---
DATA_DIR = os.path.abspath("data")
os.makedirs(DATA_DIR, exist_ok=True)
DB_PATH = os.path.join(DATA_DIR, "robotics.db")

# --- Lógica de Negócios (Adaptada do v0.1) ---

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS machines (
            id TEXT PRIMARY KEY,
            name TEXT,
            status TEXT,
            last_seen TEXT
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS telemetry (
            id TEXT PRIMARY KEY,
            machine_id TEXT,
            timestamp TEXT,
            action TEXT,
            reason TEXT
        )
    """)
    conn.commit()
    conn.close()

init_db()

def register_machine_logic(name):
    mid = str(uuid.uuid4())
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    # Verifica se já existe maquina com esse nome (simples)
    cur.execute("SELECT id FROM machines WHERE name = ?", (name,))
    exists = cur.fetchone()
    if exists:
        return exists[0] # Retorna ID existente
    
    cur.execute("INSERT INTO machines (id, name, status, last_seen) VALUES (?, ?, ?, ?)",
                (mid, name, "idle", datetime.datetime.utcnow().isoformat()))
    conn.commit()
    conn.close()
    return mid

def simulate_logic(machine_id, sensors):
    # Lógica simplificada de decisão
    action = "produce"
    reason = "normal"
    status = "active"
    
    material = float(sensors.get("material_level", 50))
    temp = float(sensors.get("temperature", 40))
    
    if material < 10:
        action = "pause"
        reason = "low_material"
        status = "warning"
    elif temp > 80:
        action = "shutdown"
        reason = "overheat"
        status = "critical"
        
    # Atualiza status da máquina
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("UPDATE machines SET status = ?, last_seen = ? WHERE id = ?", 
                (status, datetime.datetime.utcnow().isoformat(), machine_id))
    
    # Grava telemetria
    tid = str(uuid.uuid4())
    cur.execute("INSERT INTO telemetry (id, machine_id, timestamp, action, reason) VALUES (?, ?, ?, ?, ?)",
                (tid, machine_id, datetime.datetime.utcnow().isoformat(), action, reason))
    conn.commit()
    conn.close()
    
    return {"action": action, "reason": reason, "status": status}

# --- Rotas da API ---

@app.route('/')
def home():
    return jsonify({"runner": "RoboticsRunner", "status": "operational"})

@app.route('/register', methods=['POST'])
def register():
    data = request.get_json() or {}
    name = data.get("name", "Robot-1")
    mid = register_machine_logic(name)
    return jsonify({"id": mid, "name": name})

@app.route('/simulate', methods=['POST'])
def simulate():
    data = request.get_json() or {}
    mid = data.get("machine_id")
    if not mid:
        # Se não passar ID, cria/usa um padrão para teste rápido
        mid = register_machine_logic("Auto-Bot-Alpha")
        
    result = simulate_logic(mid, data.get("sensors", {}))
    return jsonify(result)

@app.route('/machines', methods=['GET'])
def list_machines():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT id, name, status, last_seen FROM machines")
    rows = cur.fetchall()
    conn.close()
    
    machines = [{"id":r[0], "name":r[1], "status":r[2], "last_seen":r[3]} for r in rows]
    return jsonify(machines)

@app.route('/summary')
def summary():
    """
    Endpoint Mestre para o Dashboard.
    Retorna o status consolidado da fábrica.
    """
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    
    # Contagem de máquinas por status
    cur.execute("SELECT status, COUNT(*) FROM machines GROUP BY status")
    rows = cur.fetchall()
    stats = {r[0]: r[1] for r in rows} # ex: {'active': 2, 'idle': 1}
    
    total = sum(stats.values())
    active = stats.get('active', 0)
    critical = stats.get('critical', 0)
    
    global_status = "OK"
    details = f"{active}/{total} Ativos"
    
    if critical > 0:
        global_status = "CRITICAL"
        details = f"{critical} Máquinas Paradas!"
    elif total == 0:
        global_status = "EMPTY"
        details = "Sem Robôs"
        
    conn.close()

    return jsonify({
        "status": global_status,
        "summary": {
            "total_machines": total,
            "active": active,
            "critical": critical,
            "message": details
        }
    })

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    app.run(host="0.0.0.0", port=port)