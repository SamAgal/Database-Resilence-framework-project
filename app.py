import time
from flask import Flask, render_template, request, redirect, url_for, session, jsonify
from config.settings import Config
from core import AuthManager, DatabaseManager, WALEngine, AerisRecoveryEngine, TelemetryCollector
import os
from flask import Flask

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

app = Flask(
    __name__,
    static_folder=os.path.join(BASE_DIR, 'static'),
    template_folder=os.path.join(BASE_DIR, 'templates'),
)

app.config.from_object(Config)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        if AuthManager.authenticate(username, password):
            return redirect(url_for('dashboard'))
        return render_template('login.html', error='Invalid Netrunner handle or passkey.')
    return render_template('login.html')

@app.route('/logout')
def logout():
    AuthManager.logout()
    return redirect(url_for('login'))

@app.route('/')
@AuthManager.login_required
def dashboard():
    DatabaseManager.initialize_infrastructure()
    return render_template('index.html', user=session.get('user'), clearance=session.get('clearance'))

@app.route('/api/telemetry')
@AuthManager.login_required
def api_telemetry():
    metrics = TelemetryCollector.capture_metrics()
    conn = DatabaseManager.get_connection()
    with conn.cursor() as cursor:
        cursor.execute("SELECT * FROM buffer_pages ORDER BY page_id ASC")
        pages = cursor.fetchall()
        cursor.execute("SELECT * FROM wal_journal ORDER BY lsn DESC LIMIT 25")
        logs = cursor.fetchall()
    conn.close()
    return jsonify({'metrics': metrics, 'pages': pages, 'logs': logs})

@app.route('/api/tx/begin', methods=['POST'])
@AuthManager.login_required
def api_tx_begin():
    tx_id = request.json.get('tx_id', 'TX_01')
    lsn = WALEngine.begin_transaction(tx_id)
    return jsonify({'messages': [{'text': f"[WAL] LSN #{lsn} :: BEGIN transaction {tx_id}", 'color': '#58a6ff'}]})

@app.route('/api/tx/update', methods=['POST'])
@AuthManager.login_required
def api_tx_update():
    data = request.json
    tx_id = data.get('tx_id')
    page_id = data.get('page_id')
    new_val = int(data.get('new_val', 0))
    res = WALEngine.execute_write(tx_id, page_id, new_val)
    return jsonify({'messages': [
        {'text': f"[WAL] LSN #{res['lsn']} :: Flushed UPDATE ({page_id}: {res['old_val']} -> {res['new_val']}) BEFORE page write.", 'color': '#d29922'},
        {'text': f"[BUFFER] Marked {page_id} DIRTY in MariaDB storage frame.", 'color': '#c9d1d9'}
    ]})

@app.route('/api/tx/commit', methods=['POST'])
@AuthManager.login_required
def api_tx_commit():
    tx_id = request.json.get('tx_id')
    lsn = WALEngine.commit_transaction(tx_id)
    return jsonify({'messages': [{'text': f"[COMMIT] LSN #{lsn} :: Transaction {tx_id} permanently committed.", 'color': '#56d364'}]})

@app.route('/api/checkpoint', methods=['POST'])
@AuthManager.login_required
def api_checkpoint():
    res = WALEngine.fuzzy_checkpoint()
    return jsonify({'messages': [
        {'text': f"[CHECKPOINT] LSN #{res['lsn']} :: Fuzzy checkpoint synced {res['flushed_pages']} dirty pages (Active TXs: {res['active_txs']}).", 'color': '#bc8cff'}
    ]})

@app.route('/api/benchmark', methods=['POST'])
@AuthManager.login_required
def api_benchmark():
    start = time.time()
    pages = ['PAGE_0x01', 'PAGE_0x02', 'PAGE_0x03', 'PAGE_0x04', 'PAGE_0x05']
    for i in range(15):
        tx = f"TX_STRESS_{i}"
        pg = pages[i % 5]
        WALEngine.begin_transaction(tx)
        WALEngine.execute_write(tx, pg, 5000 + (i * 11))
        if i % 3 != 0:
            WALEngine.commit_transaction(tx)
    elapsed = round(time.time() - start, 3)
    tps = round(15 / elapsed, 1)
    return jsonify({'messages': [
        {'text': f"[BENCHMARK] Executed 15 concurrent transactions (10 Committed, 5 Uncommitted Losers) in {elapsed}s ({tps} TPS).", 'color': '#00f0ff'}
    ]})

@app.route('/api/aeris/recover', methods=['POST'])
@AuthManager.login_required
def api_aeris_recover():
    res = AerisRecoveryEngine.execute_recovery()
    msgs = [{'text': line, 'color': '#00f0ff' if '●' in line or 'PHASE' in line else '#56d364'} for line in res['trace']]
    return jsonify({'messages': msgs})

@app.route('/api/reset', methods=['POST'])
@AuthManager.login_required
def api_reset():
    conn = DatabaseManager.get_connection()
    with conn.cursor() as cursor:
        cursor.execute("TRUNCATE TABLE wal_journal;")
        cursor.execute("TRUNCATE TABLE buffer_pages;")
        cursor.execute("TRUNCATE TABLE checkpoint_registry;")
    conn.commit()
    conn.close()
    DatabaseManager.initialize_infrastructure()
    return jsonify({'messages': [{'text': '[SYSTEM] Storage frames, WAL journal, and checkpoints purged to clean state.', 'color': '#8b949e'}]})

if __name__ == '__main__':
    DatabaseManager.initialize_infrastructure()
    app.run(debug=True, host='127.0.0.1', port=5000)

