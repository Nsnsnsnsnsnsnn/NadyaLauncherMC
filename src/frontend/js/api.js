// JS <-> Python bridge helpers for pywebview

const Api = {
  async call(method, ...args) {
    if (!window.pywebview || !window.pywebview.api || typeof window.pywebview.api[method] !== 'function') {
      throw new Error('Интерфейс лаунчера ещё не готов. Попробуйте через секунду.');
    }
    const res = await window.pywebview.api[method](...args);
    if (res && res.ok === false) {
      const err = new Error(res.error || 'Неизвестная ошибка');
      err.details = res;
      throw err;
    }
    return res;
  },
  onProgress(payload) { window.dispatchEvent(new CustomEvent('nadya-progress', { detail: payload || {} })); },
  onStatus(payload) { window.dispatchEvent(new CustomEvent('nadya-status', { detail: payload || {} })); },
  onToast(payload) { window.dispatchEvent(new CustomEvent('nadya-toast', { detail: payload || {} })); },
  onFriends(payload) { window.dispatchEvent(new CustomEvent('nadya-friends', { detail: payload || {} })); },
  onChat(payload) { window.dispatchEvent(new CustomEvent('nadya-chat', { detail: payload || {} })); }
};
window.NadyaApi = Api;
