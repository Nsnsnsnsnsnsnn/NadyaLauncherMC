const UI = {
  toast(message, type = 'info', timeout = 4200) {
    const area = document.getElementById('toastArea');
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    el.textContent = message;
    area.appendChild(el);
    setTimeout(() => { el.remove(); }, timeout);
  },
  setProgress(prefix, stage, current, total) {
    const status = document.getElementById(prefix + 'Status');
    const percent = document.getElementById(prefix + 'Percent');
    const fill = document.getElementById(prefix + 'ProgressFill');
    if (!status || !percent || !fill) return;
    const safeTotal = total && total > 0 ? total : 0;
    const pct = safeTotal ? Math.max(0, Math.min(100, Math.round((current / safeTotal) * 100))) : (current > 0 ? 100 : 0);
    status.textContent = stage || '...';
    percent.textContent = pct + '%';
    fill.style.width = pct + '%';
  },
  esc(s) {
    return String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  },
  fmtBytes(bytes) {
    if (!bytes && bytes !== 0) return '';
    const units = ['B', 'KB', 'MB', 'GB'];
    let v = Number(bytes); let i = 0;
    while (v >= 1024 && i < units.length - 1) { v /= 1024; i++; }
    return `${v.toFixed(i === 0 ? 0 : 1)} ${units[i]}`;
  }
};
window.UI = UI;
