let tpsHistory = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0];

function appendConsole(text, color = '#2ee59d') {
    const box = document.getElementById('aerisConsole');
    const time = new Date().toLocaleTimeString();
    box.innerHTML += `<div style="color:${color}; margin-bottom:4px;"><span style="color:#7e8b9e;">[${time}]</span> ${text}</div>`;
    box.scrollTop = box.scrollHeight;
}

function drawSparkline() {
    const canvas = document.getElementById('telemetryChart');
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const w = canvas.width = canvas.offsetWidth;
    const h = canvas.height = canvas.offsetHeight;

    ctx.clearRect(0, 0, w, h);
    ctx.strokeStyle = '#18e0ff';
    ctx.lineWidth = 2;
    ctx.beginPath();

    const maxVal = Math.max(...tpsHistory, 100);
    const step = w / (tpsHistory.length - 1);

    tpsHistory.forEach((val, idx) => {
        const x = idx * step;
        const y = h - ((val / maxVal) * (h - 14)) - 7;
        if (idx === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
    });
    ctx.stroke();
}

async function syncTelemetryAndState() {
    try {
        const res = await fetch('/api/telemetry');
        if (res.status === 401) {
            window.location.href = '/login';
            return;
        }
        const data = await res.json();

        document.getElementById('mCpu').innerText = data.metrics.cpu_percent + '%';
        document.getElementById('mRam').innerText = data.metrics.ram_used_gb + ' GB';
        document.getElementById('mDirty').innerText = `${data.metrics.dirty_pages} / ${data.metrics.total_pages}`;
        document.getElementById('mWal').innerText = data.metrics.total_logs + ' LSN';
        document.getElementById('mInnodbWal').innerText = (parseInt(data.metrics.innodb_wal_bytes) / 1024).toFixed(1) + ' KB';

        if (document.getElementById('ckptCount')) {
            document.getElementById('ckptCount').innerText = data.metrics.ckpt_count;
        }
        if (document.getElementById('activeTxCount')) {
            document.getElementById('activeTxCount').innerText = data.metrics.active_tx;
        }

        tpsHistory.push(data.metrics.cpu_percent + (data.metrics.dirty_pages * 18));
        tpsHistory.shift();
        drawSparkline();

        const pagesTbody = document.getElementById('pagesTbody');
        pagesTbody.innerHTML = data.pages.map(p => `
            <tr>
                <td><strong style="color:#18e0ff;">${p.page_id}</strong></td>
                <td style="color:#7e8b9e;">${p.sector_name}</td>
                <td><strong>${p.data_value}</strong></td>
                <td>${p.dirty_flag ? '<span class="status-tag st-ACTIVE">DIRTY</span>' : '<span class="status-tag st-COMMITTED">CLEAN</span>'}</td>
                <td>${p.last_lsn}</td>
            </tr>
        `).join('');

        const walTbody = document.getElementById('walTbody');
        walTbody.innerHTML = data.logs.map(l => `
            <tr>
                <td>#${l.lsn}</td>
                <td>${l.tx_id}</td>
                <td><strong>${l.op_type}</strong></td>
                <td>${l.page_id || '-'}</td>
                <td>${l.before_img !== null ? `${l.before_img} -> ${l.after_img}` : '-'}</td>
                <td><span class="status-tag st-${l.tx_state}">${l.tx_state}</span></td>
                <td style="color:#7e8b9e; font-size:11px;">${l.checksum}</td>
            </tr>
        `).join('');
    } catch (err) {
        console.error(err);
    }
}

async function sendAction(endpoint, payload = {}) {
    const res = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
    });
    const result = await res.json();
    if (result.messages) {
        result.messages.forEach(m => appendConsole(m.text, m.color || '#2ee59d'));
    }
    await syncTelemetryAndState();
}

function handleBegin() {
    const txId = document.getElementById('txIdInput').value;
    sendAction('/api/tx/begin', { tx_id: txId });
}

function handleUpdate() {
    const txId = document.getElementById('txIdInput').value;
    const pageId = document.getElementById('pageSelect').value;
    const val = parseInt(document.getElementById('valInput').value);
    sendAction('/api/tx/update', { tx_id: txId, page_id: pageId, new_val: val });
}

function handleCommit() {
    const txId = document.getElementById('txIdInput').value;
    sendAction('/api/tx/commit', { tx_id: txId });
}

function simulatePowerCrash() {
    appendConsole('[FAULT] Simulated sudden power loss. Volatile buffer state invalidated.', '#ff1e42');
    document.getElementById('crashModal').style.display = 'flex';
}

async function invokeAerisRecovery() {
    document.getElementById('crashModal').style.display = 'none';
    appendConsole('[● AERIS] Starting Analysis, Redo, and Undo recovery phases...', '#18e0ff');
    await sendAction('/api/aeris/recover');
}

setInterval(syncTelemetryAndState, 2500);
window.onload = syncTelemetryAndState;