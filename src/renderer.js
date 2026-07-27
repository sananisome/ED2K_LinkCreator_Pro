/**
 * renderer.js - Frontend Application Controller
 * ===============================================
 * State management, queue view rendering, search/filter, multi-format exporter,
 * real-time speed & ETA computation.
 */

// Application State
const state = {
    jobs: [], // Array of Job objects: { id, path, name, size, status, link, error }
    jobsById: new Map(),
    jobCounter: 0,

    isRunning: false,
    filterText: '',
    filterStatus: 'ALL',
    format: 'ed2k',

    speedSamples: [], // Array of { time, bytes }
    totalTaskBytes: 0,
    completedTaskBytes: 0
};

// DOM References
const dom = {
    body: document.body,
    dropzone: document.getElementById('dropzone'),

    valCount: document.getElementById('val-count'),
    valSize: document.getElementById('val-size'),
    valSpeed: document.getElementById('val-speed'),
    valEta: document.getElementById('val-eta'),

    selectTheme: document.getElementById('select-theme'),
    selectThreads: document.getElementById('select-threads'),
    chkUpper: document.getElementById('chk-upper'),
    chkBuggy: document.getElementById('chk-buggy'),

    btnStart: document.getElementById('btn-start'),
    btnStop: document.getElementById('btn-stop'),

    btnAddFiles: document.getElementById('btn-add-files'),
    btnAddFolder: document.getElementById('btn-add-folder'),
    btnClear: document.getElementById('btn-clear'),

    inputSearch: document.getElementById('input-search'),
    segmentedStatus: document.getElementById('segmented-status'),
    queueContainer: document.getElementById('queue-container'),
    emptyHint: document.getElementById('empty-hint'),

    txtTask: document.getElementById('txt-task'),
    txtPct: document.getElementById('txt-pct'),
    barFill: document.getElementById('bar-fill'),

    selectFormat: document.getElementById('select-format'),
    btnSave: document.getElementById('btn-save'),
    btnCopy: document.getElementById('btn-copy'),
    txtResult: document.getElementById('txt-result'),

    toast: document.getElementById('toast')
};

// Initialize Event Listeners
function init() {
    // Theme Switch
    dom.selectTheme.addEventListener('change', (e) => {
        if (e.target.value === 'light') {
            dom.body.classList.remove('dark-theme');
            dom.body.classList.add('light-theme');
        } else {
            dom.body.classList.remove('light-theme');
            dom.body.classList.add('dark-theme');
        }
    });

    // Add Files & Folder Buttons
    dom.btnAddFiles.addEventListener('click', async () => {
        if (state.isRunning) return;
        const files = await window.electronAPI.selectFiles();
        addFilesToQueue(files);
    });

    dom.btnAddFolder.addEventListener('click', async () => {
        if (state.isRunning) return;
        const files = await window.electronAPI.selectFolder();
        addFilesToQueue(files);
    });

    dom.btnClear.addEventListener('click', () => {
        if (state.isRunning) onStop();
        state.jobs = [];
        state.jobsById.clear();
        state.completedTaskBytes = 0;
        state.totalTaskBytes = 0;
        resetSpeedTracker();
        renderQueue();
        updateSummary();
        updateResultsDisplay();

        dom.txtTask.textContent = '就绪';
        dom.txtPct.textContent = '0%';
        dom.barFill.style.width = '0%';
        dom.valSpeed.textContent = '0 B/s';
        dom.valEta.textContent = '--:--';
    });

    // Drag and Drop
    setupDragAndDrop();

    // Search and Filter
    dom.inputSearch.addEventListener('input', (e) => {
        state.filterText = e.target.value.trim().toLowerCase();
        renderQueue();
    });

    dom.segmentedStatus.addEventListener('click', (e) => {
        if (e.target.classList.contains('seg-btn')) {
            document.querySelectorAll('.seg-btn').forEach(btn => btn.classList.remove('active'));
            e.target.classList.add('active');
            state.filterStatus = e.target.dataset.status;
            renderQueue();
        }
    });

    // Format Change
    dom.selectFormat.addEventListener('change', (e) => {
        state.format = e.target.value;
        updateResultsDisplay();
    });

    // Actions
    dom.btnStart.addEventListener('click', onStart);
    dom.btnStop.addEventListener('click', onStop);
    dom.btnCopy.addEventListener('click', onCopy);
    dom.btnSave.addEventListener('click', onSave);

    // Progress Listener from IPC
    window.electronAPI.onProgress(({ jobId, doneBytes, totalBytes }) => {
        const job = state.jobsById.get(jobId);
        if (job) {
            job.status = 'hashing';
            updateJobRowStatus(job);
        }
        updateSpeedTracker(doneBytes);
    });
}

// Drag & Drop Setup
function setupDragAndDrop() {
    window.addEventListener('dragover', (e) => e.preventDefault());
    window.addEventListener('drop', (e) => e.preventDefault());

    dom.dropzone.addEventListener('dragover', (e) => {
        e.preventDefault();
        e.dataTransfer.dropEffect = state.isRunning ? 'none' : 'copy';
        dom.dropzone.classList.toggle('drag-active', !state.isRunning);
    });

    dom.dropzone.addEventListener('dragleave', () => {
        dom.dropzone.classList.remove('drag-active');
    });

    dom.dropzone.addEventListener('drop', async (e) => {
        e.preventDefault();
        dom.dropzone.classList.remove('drag-active');
        if (state.isRunning) return;

        const files = await window.electronAPI.collectDroppedFiles(...e.dataTransfer.files);
        addFilesToQueue(files);
    });
}

// Queue Management
function addFilesToQueue(fileList) {
    if (!fileList || fileList.length === 0) return;

    const existingPaths = new Set(state.jobs.map(j => j.path));
    let added = 0;

    for (const f of fileList) {
        if (!f || !f.path || existingPaths.has(f.path)) continue;

        state.jobCounter++;
        const job = {
            id: state.jobCounter,
            path: f.path,
            name: f.name,
            size: f.size,
            status: 'waiting',
            link: '',
            error: ''
        };

        state.jobs.push(job);
        state.jobsById.set(job.id, job);
        existingPaths.add(f.path);
        added++;
    }

    if (added > 0) {
        renderQueue();
        updateSummary();
    }
}

function removeJob(jobId) {
    if (state.isRunning) return;
    const job = state.jobsById.get(jobId);
    if (job) {
        state.jobsById.delete(jobId);
        state.jobs = state.jobs.filter(j => j.id !== jobId);
        renderQueue();
        updateSummary();
        updateResultsDisplay();
    }
}

// Queue View Rendering
function renderQueue() {
    const filtered = state.jobs.filter(job => {
        if (state.filterStatus !== 'ALL' && job.status !== state.filterStatus) return false;
        if (state.filterText && !job.name.toLowerCase().includes(state.filterText) && !job.path.toLowerCase().includes(state.filterText)) {
            return false;
        }
        return true;
    });

    dom.queueContainer.innerHTML = '';

    if (filtered.length === 0) {
        dom.queueContainer.appendChild(dom.emptyHint);
        return;
    }

    filtered.forEach((job, index) => {
        const row = document.createElement('div');
        row.className = 'file-row';
        row.dataset.id = job.id;

        const badgeInfo = getBadgeInfo(job.status);

        row.innerHTML = `
            <span class="row-idx">${index + 1}</span>
            <div class="row-info">
                <span class="row-name" title="${escapeHtml(job.name)}">${escapeHtml(job.name)}</span>
                <span class="row-path" title="${escapeHtml(job.path)}">${escapeHtml(job.path)}</span>
            </div>
            <span class="row-size">${fmtSize(job.size)}</span>
            <span class="row-badge ${badgeInfo.class}">${badgeInfo.text}</span>
            <button class="row-del" onclick="removeJob(${job.id})">✕</button>
        `;

        dom.queueContainer.appendChild(row);
    });
}

function updateJobRowStatus(job) {
    const row = dom.queueContainer.querySelector(`.file-row[data-id="${job.id}"]`);
    if (row) {
        const badge = row.querySelector('.row-badge');
        if (badge) {
            const badgeInfo = getBadgeInfo(job.status);
            badge.className = `row-badge ${badgeInfo.class}`;
            badge.textContent = badgeInfo.text;
        }
    }
}

function getBadgeInfo(status) {
    switch (status) {
        case 'waiting': return { text: '等待', class: 'badge-waiting' };
        case 'hashing': return { text: '计算中...', class: 'badge-hashing' };
        case 'done': return { text: '完成', class: 'badge-done' };
        case 'error': return { text: '错误', class: 'badge-error' };
        default: return { text: '等待', class: 'badge-waiting' };
    }
}

// Hashing Job Execution
async function onStart() {
    const waitingJobs = state.jobs.filter(j => j.status !== 'done');
    if (waitingJobs.length === 0) {
        showToast(state.jobs.length === 0 ? '请先添加要计算的文件' : '所有文件已计算完成');
        return;
    }

    state.isRunning = true;
    setRunningUI(true);

    const options = {
        upper: dom.chkUpper.checked,
        buggy: dom.chkBuggy.checked
    };

    state.totalTaskBytes = waitingJobs.reduce((acc, j) => acc + j.size, 0);
    state.completedTaskBytes = 0;
    resetSpeedTracker();

    for (let i = 0; i < waitingJobs.length; i++) {
        if (!state.isRunning) break;

        const job = waitingJobs[i];
        job.status = 'hashing';
        updateJobRowStatus(job);
        dom.txtTask.textContent = `⚡ 正在计算: ${ellipsize(job.name, 70)}`;

        const result = await window.electronAPI.hashFile(job.id, job.path, options);

        if (!state.isRunning || result.cancelled) {
            job.status = 'waiting';
            updateJobRowStatus(job);
            break;
        }

        if (result.success) {
            job.status = 'done';
            job.link = result.link;
            state.completedTaskBytes += job.size;
        } else {
            job.status = 'error';
            job.error = result.error;
            state.completedTaskBytes += job.size;
        }

        updateJobRowStatus(job);
        updateOverallProgress();
        updateSummary();
        updateResultsDisplay();
    }

    state.isRunning = false;
    setRunningUI(false);
    dom.valSpeed.textContent = '0 B/s';
    dom.valEta.textContent = '00:00';
    dom.txtTask.textContent = `✅ 处理完成: 成功 ${state.jobs.filter(j => j.status === 'done').length} 个`;
    dom.barFill.style.width = '100%';
    dom.txtPct.textContent = '100%';
}

function onStop() {
    state.isRunning = false;
    window.electronAPI.cancelHashing();
    setRunningUI(false);
    dom.txtTask.textContent = '⏸ 已停止任务';
    dom.valSpeed.textContent = '0 B/s';
    dom.valEta.textContent = '--:--';
}

// Speed & ETA Computation
function resetSpeedTracker() {
    state.speedSamples = [{ time: performance.now(), bytes: state.completedTaskBytes }];
}

function updateSpeedTracker(currentBytesDone) {
    const now = performance.now();
    const totalDone = state.completedTaskBytes + currentBytesDone;

    state.speedSamples.push({ time: now, bytes: totalDone });

    // Keep last 2 seconds of samples
    const cutoff = now - 2000;
    while (state.speedSamples.length > 2 && state.speedSamples[0].time < cutoff) {
        state.speedSamples.shift();
    }

    if (state.speedSamples.length >= 2) {
        const first = state.speedSamples[0];
        const last = state.speedSamples[state.speedSamples.length - 1];
        const dt = (last.time - first.time) / 1000;
        const db = last.bytes - first.bytes;

        if (dt > 0.001) {
            const speed = Math.max(0, db / dt); // B/s
            const remaining = Math.max(0, state.totalTaskBytes - totalDone);
            const eta = speed > 0 ? remaining / speed : 0;

            dom.valSpeed.textContent = fmtSpeed(speed);
            dom.valEta.textContent = fmtEta(eta);
        }
    }

    updateOverallProgress(totalDone);
}

function updateOverallProgress(currentTotalDone = state.completedTaskBytes) {
    if (state.totalTaskBytes <= 0) return;
    const ratio = Math.min(1.0, currentTotalDone / state.totalTaskBytes);
    const pct = Math.floor(ratio * 100);
    dom.barFill.style.width = `${pct}%`;
    dom.txtPct.textContent = `${pct}%`;
}

// Formatted Results & Export
function buildFormattedResults() {
    const doneJobs = state.jobs.filter(j => j.status === 'done' && j.link);
    if (doneJobs.length === 0) return '';

    switch (state.format) {
        case 'html':
            return doneJobs.map(j => `<a href="${j.link}">${escapeHtml(j.name)}</a>`).join('\n');
        case 'markdown':
            return doneJobs.map(j => `[${j.name}](${j.link})`).join('\n');
        case 'bbcode':
            return doneJobs.map(j => `[url=${j.link}]${j.name}[/url]`).join('\n');
        case 'csv':
            const header = 'Filename,Size,ED2K_Link\n';
            const rows = doneJobs.map(j => {
                const name = j.name.includes(',') ? `"${j.name}"` : j.name;
                return `${name},${j.size},${j.link}`;
            }).join('\n');
            return header + rows;
        default: // Standard ED2K
            return doneJobs.map(j => j.link).join('\n');
    }
}

function updateResultsDisplay() {
    const text = buildFormattedResults();
    dom.txtResult.value = text || '生成的 ED2K 链接将集中显示在此区域...';
    const hasResults = Boolean(text);
    dom.btnSave.disabled = !hasResults || state.isRunning;
    dom.btnCopy.disabled = !hasResults || state.isRunning;
}

async function onCopy() {
    const text = buildFormattedResults();
    if (!text) return;
    await window.electronAPI.copyToClipboard(text);
    const count = state.jobs.filter(j => j.status === 'done').length;
    showToast(`已成功复制 ${count} 条 ED2K 链接！`);
}

async function onSave() {
    const text = buildFormattedResults();
    if (!text) return;
    const ext = state.format === 'csv' ? '.csv' : (state.format === 'html' ? '.html' : '.txt');
    const defaultName = `ed2k-links${ext}`;
    const success = await window.electronAPI.saveFile(defaultName, text);
    if (success) {
        showToast('保存成功！');
    }
}

// UI State Sync
function updateSummary() {
    const totalSize = state.jobs.reduce((sum, j) => sum + j.size, 0);
    dom.valCount.textContent = state.jobs.length;
    dom.valSize.textContent = fmtSize(totalSize);
}

function setRunningUI(running) {
    dom.btnStart.disabled = running;
    dom.btnStop.disabled = !running;
    dom.btnAddFiles.disabled = running;
    dom.btnAddFolder.disabled = running;
    dom.btnClear.disabled = running;
    dom.selectThreads.disabled = running;
    dom.chkUpper.disabled = running;
    dom.chkBuggy.disabled = running;
    updateResultsDisplay();
}

function showToast(msg) {
    dom.toast.textContent = msg;
    dom.toast.classList.add('show');
    setTimeout(() => dom.toast.classList.remove('show'), 2500);
}

// Formatting Utilities
function fmtSize(bytes) {
    if (bytes <= 0) return '0 B';
    const units = ['B', 'KB', 'MB', 'GB', 'TB'];
    let val = bytes;
    for (let i = 0; i < units.length; i++) {
        if (val < 1024 || i === units.length - 1) {
            return i === 0 ? `${val} B` : `${val.toFixed(2)} ${units[i]}`;
        }
        val /= 1024;
    }
    return `${val.toFixed(2)} TB`;
}

function fmtSpeed(bps) {
    if (bps <= 0) return '0 B/s';
    const units = ['B/s', 'KB/s', 'MB/s', 'GB/s'];
    let val = bps;
    for (let i = 0; i < units.length; i++) {
        if (val < 1024 || i === units.length - 1) {
            return i === 0 ? `${Math.round(val)} B/s` : `${val.toFixed(1)} ${units[i]}`;
        }
        val /= 1024;
    }
    return `${val.toFixed(1)} GB/s`;
}

function fmtEta(secs) {
    if (!secs || secs <= 0 || !isFinite(secs)) return '--:--';
    const s = Math.floor(secs % 60);
    const m = Math.floor((secs / 60) % 60);
    const h = Math.floor(secs / 3600);
    const pad = (n) => String(n).padStart(2, '0');
    return h > 0 ? `${pad(h)}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`;
}

function ellipsize(str, limit) {
    return str.length > limit ? str.slice(0, limit - 3) + '...' : str;
}

function escapeHtml(str) {
    return str.replace(/[&<>"']/g, m => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
}

// Global scope expose for removeJob inline onclick
window.removeJob = removeJob;

// Launch App
document.addEventListener('DOMContentLoaded', init);
