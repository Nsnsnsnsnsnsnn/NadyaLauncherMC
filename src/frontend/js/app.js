const state = { config: null, hardware: null, versions: [], installed: [], mods: [], servers: [], selectedServer: null, busy: false, friends: null, chatMessages: [], chatState: { user: "Player", connected: false } };
const $ = (id) => document.getElementById(id);

function setBusy(busy, label) {
  state.busy = busy;
  $('playBtn').disabled = busy;
  $('installVersionBtn').disabled = busy;
  $('playServerBtn').disabled = busy;
  $('quickConnectBtn').disabled = busy;
  $('playBtnText').textContent = label || (busy ? 'Запуск...' : 'Играть');
}

function applyTheme(theme) {
  document.documentElement.setAttribute('data-theme', theme === 'light' ? 'light' : 'dark');
  const icon = $('themeIcon');
  icon.innerHTML = theme === 'light'
    ? '<path d="M6.76 4.84l-1.8-1.79-1.41 1.41 1.79 1.8 1.42-1.42zm10.48 0 1.79-1.8 1.41 1.41-1.8 1.79-1.4-1.4zM12 4V1h-0v3h0zm0 19v-3h0v3h0zM4 12H1v0h3v0zm19 0h-3v0h3v0zM6.76 19.16l-1.42 1.42-1.79-1.8 1.41-1.41 1.8 1.79zm12.03 1.42-1.41-1.41 1.79-1.8 1.42 1.42-1.8 1.79zM12 8a4 4 0 100 8 4 4 0 000-8z"/>'
    : '<path d="M12 3a9 9 0 1 0 9 9c0-.46-.04-.92-.1-1.36a5.39 5.39 0 0 1-4.4 2.26 5.4 5.4 0 0 1-5.4-5.4c0-1.8.88-3.39 2.26-4.4A8.99 8.99 0 0 0 12 3z"/>';
}

function showPage(name) {
  document.querySelectorAll('.nav-item').forEach(b => b.classList.toggle('active', b.dataset.page === name));
  document.querySelectorAll('.page').forEach(p => p.classList.toggle('active', p.id === `page-${name}`));
  const titles = {
    play: ['Играть', 'Запуск Minecraft с автоматической оптимизацией'],
    versions: ['Версии', 'Установка и управление версиями Minecraft'],
    mods: ['Моды', 'Поиск, установка и управление модами'],
    skins: ['Скин', 'Загрузка и применение скина персонажа'],
    servers: ['Серверы', 'Сохранённые серверы и быстрое подключение'],
    friends: ['Друзья', 'Список друзей и чат'],
    settings: ['Настройки', 'Аккаунт, оптимизация, Java и параметры запуска'],
  };
  const t = titles[name] || titles.play;
  $('pageTitle').textContent = t[0];
  $('pageSubtitle').textContent = t[1];
}

function setUserChip(cfg) {
  const name = (cfg.nickname || 'Player').trim() || 'Player';
  let displayName = name;
  let mode = 'Офлайн';
  if (cfg.auth_mode === 'microsoft') {
    displayName = cfg.microsoft?.username || name;
    mode = 'Microsoft';
  } else if (cfg.auth_mode === 'elyby') {
    displayName = cfg.elyby?.username || name;
    mode = 'Ely.by';
  }
  $('userName').textContent = displayName;
  $('userMode').textContent = mode;
  $('avatar').textContent = (displayName[0] || 'N').toUpperCase();
}

function updateAuthBlocks(mode) {
  const blocks = [
    ['msAuthBlock', 'microsoft'],
    ['elybyAuthBlock', 'elyby'],
    ['friendsMsBlock', 'microsoft'],
    ['friendsElybyBlock', 'elyby'],
  ];
  for (const [id, value] of blocks) {
    const el = $(id);
    if (el) el.style.display = mode === value ? 'block' : 'none';
  }
}

function fillConfigUI(cfg) {
  setUserChip(cfg);
  applyTheme(cfg.theme || 'dark');
  $('themeSelect').value = cfg.theme || 'dark';
  $('nicknameInput').value = cfg.nickname || '';
  $('authModeSelect').value = cfg.auth_mode || 'offline';
  if ($('friendsAuthMode')) $('friendsAuthMode').value = cfg.auth_mode || 'offline';
  $('autoOptimizeCheck').checked = !!cfg.auto_optimize;
  $('ramAutoCheck').checked = !!cfg.ram_auto;
  $('profileSelect').value = cfg.optimization_profile || 'auto';
  $('ramRange').value = String(cfg.ram_mb || 2048);
  $('ramValueLabel').textContent = `${cfg.ram_mb || 2048} MB`;
  $('ramRange').disabled = !!cfg.ram_auto;
  $('resWidthInput').value = cfg.resolution?.width || 1280;
  $('resHeightInput').value = cfg.resolution?.height || 720;
  $('javaPathInput').value = cfg.java_path || '';
  $('jvmArgsInput').value = cfg.jvm_extra_args || '';
  $('playLoaderSelect').value = cfg.last_loader || 'vanilla';
  $('loaderSelect').value = cfg.last_loader || 'vanilla';
  $('modMcVersionInput').value = cfg.last_version || '';
  $('modLoaderSelect').value = (cfg.last_loader && cfg.last_loader !== 'vanilla') ? cfg.last_loader : 'fabric';
  $('elybyLoginInput').value = cfg.elyby?.email || cfg.elyby?.username || '';
  updateAuthBlocks(cfg.auth_mode);
  
  if (cfg.auth_mode === 'microsoft') {
    $('authStatus').textContent = cfg.microsoft?.username ? `Microsoft: вход выполнен (${cfg.microsoft.username})` : 'Microsoft выбран. Нажмите «Войти через Microsoft».';
  } else if (cfg.auth_mode === 'elyby') {
    $('authStatus').textContent = cfg.elyby?.username ? `Ely.by: вход выполнен (${cfg.elyby.username})` : 'Ely.by выбран. Введите логин и пароль.';
  } else {
    $('authStatus').textContent = 'Офлайн-режим активен.';
  }
}

function renderHardware(hw) {
  if (!hw) return;
  $('hwCpu').textContent = hw.cpu_name || 'Не удалось определить';
  $('hwRam').textContent = hw.ram_total_mb ? `${Math.round(hw.ram_total_mb / 1024 * 10) / 10} GB (доступно ~${Math.round((hw.ram_available_mb||0)/1024*10)/10} GB)` : '—';
  $('hwGpu').textContent = (hw.gpus && hw.gpus.length) ? hw.gpus.join(', ') : 'Не удалось определить';
  const names = { low: 'Низкий', medium: 'Средний', high: 'Высокий' };
  const p = hw.recommended_profile || 'medium';
  $('hwProfile').textContent = names[p] || p;
  $('hwPillText').textContent = `Профиль: ${names[p] || p}`;
  $('profileDesc').textContent = `Автопрофиль: ${names[p] || p}. Рекомендуемая RAM для игры: ${hw.recommended_ram_mb || 2048} MB.`;
  $('hwSummarySettings').textContent = `${hw.cpu_name || 'CPU ?'} • RAM ${hw.ram_total_mb || '?'} MB • GPU: ${(hw.gpus||[]).join(', ') || 'не определён'} • профиль: ${names[p] || p}`;
  const total = Number(hw.ram_total_mb || 8192);
  const maxRam = Math.max(2048, Math.min(total - 1024, 32768));
  $('ramRange').max = String(maxRam);
  $('ramMaxLabel').textContent = `${Math.round(maxRam/1024)} GB`;
}

function renderVersionSelects() {
  const selects = [$('playVersionSelect'), $('versionSelect')];
  for (const sel of selects) {
    const prev = sel.value || state.config?.last_version || '';
    sel.innerHTML = '';
    const installedIds = new Set((state.installed || []).map(v => v.id));
    const installed = (state.installed || []).slice().sort((a,b)=>b.id.localeCompare(a.id));
    if (installed.length) {
      const og = document.createElement('optgroup'); og.label = 'Установленные';
      for (const v of installed) { const o = document.createElement('option'); o.value = v.id; o.textContent = v.id; og.appendChild(o); }
      sel.appendChild(og);
    }
    const avail = (state.versions || []).filter(v => !installedIds.has(v.id));
    const og2 = document.createElement('optgroup'); og2.label = 'Доступные (Vanilla)';
    for (const v of avail.slice(0, 120)) { const o = document.createElement('option'); o.value = v.id; o.textContent = `${v.id}${v.type === 'snapshot' ? ' (snapshot)' : ''}`; og2.appendChild(o); }
    sel.appendChild(og2);
    if (prev) sel.value = prev;
    if (!sel.value && sel.options.length) sel.value = sel.options[0].value;
  }
  $('heroDesc').textContent = state.config?.last_version
    ? `Выбрана версия ${state.config.last_version}. Перед запуском лаунчер применит профиль оптимизации под ваш ПК.`
    : 'Выберите версию, и лаунчер сам подберёт оптимальные настройки под ваш ПК.';
}

function renderInstalledVersions() {
  const box = $('installedVersionsList');
  const items = state.installed || [];
  $('installedCount').textContent = String(items.length);
  if (!items.length) { box.innerHTML = '<div class="empty-state">Пока нет установленных версий. Выберите версию выше и нажмите «Установить».</div>'; return; }
  box.innerHTML = items.map(v => `
    <div class="list-item">
      <div class="list-item-main"><div class="list-item-title">${UI.esc(v.id)}</div><div class="list-item-sub">Локальная версия</div></div>
      <div class="list-item-actions"><button class="btn-tonal small-btn" data-action="use-version" data-id="${UI.esc(v.id)}">Выбрать</button></div>
    </div>`).join('');
}

function renderServers() {
  const list = $('serversList');
  const quick = $('quickServerSelect');
  const servers = state.servers || [];
  list.innerHTML = servers.length ? servers.map(s => `
    <div class="list-item">
      <div class="list-item-main"><div class="list-item-title">${UI.esc(s.name || s.host)}</div><div class="list-item-sub">${UI.esc(s.address || (s.host + ':' + s.port))}</div></div>
      <div class="list-item-actions">
        <button class="btn-tonal small-btn" data-action="pick-server" data-address="${UI.esc(s.address)}">Выбрать</button>
        <button class="text-btn" data-action="delete-server" data-address="${UI.esc(s.address)}">Удалить</button>
      </div>
    </div>`).join('') : '<div class="empty-state">Серверов пока нет. Добавьте IP и порт выше.</div>';
  quick.innerHTML = '';
  const none = document.createElement('option'); none.value = ''; none.textContent = servers.length ? 'Выберите сервер...' : 'Нет сохранённых серверов'; quick.appendChild(none);
  for (const s of servers) { const o = document.createElement('option'); o.value = s.address; o.textContent = `${s.name} (${s.address})`; quick.appendChild(o); }
  if (state.selectedServer) { $('selectedServerInput').value = state.selectedServer; quick.value = state.selectedServer; }
}

function renderMods(mods) {
  state.mods = mods || [];
  const box = $('installedModsList');
  if (!state.mods.length) { box.innerHTML = '<div class="empty-state">В папке mods пока нет модов.</div>'; return; }
  box.innerHTML = state.mods.map(m => `
    <div class="list-item">
      <div class="list-item-main">
        <div class="list-item-title">${UI.esc(m.name)}</div>
        <div class="list-item-sub">${UI.esc(UI.fmtBytes(m.size))} • ${m.enabled ? '<span class="badge ok">включён</span>' : '<span class="badge">выключен</span>'}</div>
      </div>
      <div class="list-item-actions">
        <button class="btn-tonal small-btn" data-action="toggle-mod" data-file="${UI.esc(m.file)}" data-enabled="${m.enabled ? '1':'0'}">${m.enabled ? 'Выключить' : 'Включить'}</button>
        <button class="text-btn" data-action="delete-mod" data-file="${UI.esc(m.file)}">Удалить</button>
      </div>
    </div>`).join('');
}

async function refreshMods() {
  try {
    const res = await Api.call('list_mods');
    renderMods(res.mods || []);
  } catch (e) {
    UI.toast(e.message || 'Не удалось загрузить список модов', 'error');
    renderMods([]);
  }
}

function renderSearchResults(items) {
  const box = $('modSearchResults');
  $('modsSearchCount').textContent = items.length ? `${items.length} найдено` : '';
  if (!items.length) { box.innerHTML = '<div class="empty-state">Ничего не найдено. Попробуйте другой запрос.</div>'; return; }
  box.innerHTML = items.map(m => `
    <div class="list-item">
      <div class="list-item-main"><div class="list-item-title">${UI.esc(m.title || m.slug)}</div><div class="list-item-sub">${UI.esc(m.description || '')}</div></div>
      <div class="list-item-actions"><button class="btn-tonal small-btn" data-action="install-modrinth" data-project="${UI.esc(m.project_id)}" data-title="${UI.esc(m.title || m.slug)}">Установить</button></div>
    </div>`).join('');
}

function renderFriendsList(friends) {
  const box = $('friendsList');
  if (!friends || friends.length === 0) {
    box.innerHTML = '<div class="empty-state">Список пуст. Добавьте друга по нику — он должен добавить ваш ник в ответ.</div>';
    return;
  }
  box.innerHTML = friends.map(f => `
    <div class="list-item">
      <div class="list-item-main">
        <div class="list-item-title">${UI.esc(f.username || f.name || 'Игрок')}</div>
        <div class="list-item-sub"><span class="badge ${f.online ? 'ok' : ''}">${UI.esc(f.status || (f.online ? 'В сети' : 'Не в сети'))}</span></div>
      </div>
      <div class="list-item-actions">
        <span class="badge">${f.premium === true ? 'Premium' : f.premium === false ? 'Офлайн' : '—'}</span>
        <button class="text-btn" data-action="remove-friend" data-name="${UI.esc(f.username || '')}">Удалить</button>
      </div>
    </div>`).join('');
}

function renderChatMessages(messages) {
  const box = $('chatMessages');
  if (!messages || messages.length === 0) {
    box.innerHTML = '<div class="system-message">Сообщений пока нет.</div>';
    return;
  }
  box.innerHTML = messages.map(m => `
    <div class="chat-message ${m.type || 'normal'}">
      <span class="chat-sender">${UI.esc(m.sender || 'Игрок')}:</span>
      <span class="chat-text">${UI.esc(m.text || '')}</span>
      <span class="chat-time">${m.time ? new Date(m.time).toLocaleTimeString() : ''}</span>
    </div>`).join('');
}

function addChatMessage(sender, text, type) {
  state.chatMessages.push({ sender, text, type: type || 'normal', time: Date.now() });
  if (state.chatMessages.length > 300) state.chatMessages = state.chatMessages.slice(-300);
  renderChatMessages(state.chatMessages);
  const area = $('chatArea');
  if (area) area.scrollTop = area.scrollHeight;
}

async function refreshInitialState() {
  const res = await Api.call('get_initial_state');
  state.config = res.config;
  state.hardware = res.hardware;
  state.installed = res.installed_versions || [];
  state.servers = res.config?.servers || [];
  fillConfigUI(state.config);
  renderHardware(state.hardware);
  renderVersionSelects();
  renderInstalledVersions();
  renderServers();
  if (res.skin_preview) {
    $('skinPreviewImg').src = res.skin_preview;
    $('skinPreviewImg').style.display = 'block';
    $('skinPlaceholder').style.display = 'none';
    $('skinPathInput').value = res.config?.skin?.path || '';
  }
  $('dataPathLabel').textContent = res.paths?.data_dir || '—';
  $('logPathLabel').textContent = res.paths?.log_file || '—';
  await refreshFriendsList();
  await refreshVersions(false);
}

async function refreshFriendsList() {
  try {
    const res = await Api.call('get_friends_list');
    state.friends = res.friends || [];
    if (Array.isArray(res.messages)) {
      state.chatMessages = res.messages;
      renderChatMessages(state.chatMessages);
    }
    renderFriendsList(state.friends);
    updateFriendsIdentityLabel(res);
    const mode = $('friendsAuthMode')?.value || state.config?.auth_mode || 'offline';
    $('friendsAuthStatus').textContent = mode === 'offline' ? 'Офлайн-режим активен.' : `Режим: ${mode}`;
  } catch (e) {
    UI.toast(e.message || 'Не удалось загрузить список друзей', 'error');
    renderFriendsList([]);
  }
}

function updateFriendsIdentityLabel(data) {
  const label = $('friendsIdentityLabel');
  if (!label) return;
  const identity = data?.identity || '';
  if (!identity) { label.textContent = ''; return; }
  const relay = data?.connected ? 'релей подключён' : 'подключение к релею...';
  label.textContent = `Ваш ник в чате: ${identity} • ${relay}`;
}

async function addFriend() {
  const input = $('friendAddInput');
  const name = (input?.value || '').trim();
  if (!name) { UI.toast('Введите ник друга', 'error'); return; }
  try {
    const res = await Api.call('add_friend', name);
    state.friends = res.friends || [];
    renderFriendsList(state.friends);
    updateFriendsIdentityLabel(res);
    if (input) input.value = '';
    UI.toast(`Друг добавлен: ${name}`, 'success');
  } catch (e) {
    UI.toast(e.message || 'Ошибка добавления друга', 'error');
  }
}

async function saveSettings(showToast = true) {
  const cfgPatch = {
    nickname: $('nicknameInput').value.trim() || 'Player',
    auth_mode: $('authModeSelect').value,
    auto_optimize: $('autoOptimizeCheck').checked,
    ram_auto: $('ramAutoCheck').checked,
    ram_mb: parseInt($('ramRange').value, 10) || 2048,
    optimization_profile: $('profileSelect').value,
    theme: $('themeSelect').value,
    java_path: $('javaPathInput').value.trim(),
    jvm_extra_args: $('jvmArgsInput').value.trim(),
    resolution: {
      width: parseInt($('resWidthInput').value, 10) || 1280,
      height: parseInt($('resHeightInput').value, 10) || 720,
      fullscreen: false,
    },
    last_version: $('playVersionSelect').value || $('versionSelect').value || '',
    last_loader: $('playLoaderSelect').value || 'vanilla',
  };
  const res = await Api.call('save_settings', cfgPatch);
  state.config = res.config;
  fillConfigUI(state.config);
  if (showToast) UI.toast('Настройки сохранены', 'success');
  return state.config;
}

async function handleInstallVersion() {
  try {
    await saveSettings(false);
    const version = $('versionSelect').value;
    const loader = $('loaderSelect').value;
    if (!version) { UI.toast('Выберите версию Minecraft', 'error'); return; }
    $('installVersionBtn').disabled = true;
    UI.setProgress('install', 'Подготовка...', 0, 100);
    const res = await Api.call('install_version', version, loader);
    UI.setProgress('install', 'Установка завершена', 100, 100);
    UI.toast(`Версия установлена: ${res.version_id || version}`, 'success');
    await refreshVersions();
    $('playVersionSelect').value = version;
    $('versionSelect').value = version;
  } catch (e) {
    UI.toast(e.message || 'Ошибка установки версии', 'error');
    UI.setProgress('install', 'Ошибка установки', 0, 100);
  } finally {
    $('installVersionBtn').disabled = false;
  }
}

async function handleLaunch(serverAddress = null) {
  if (state.busy) return;
  try {
    await saveSettings(false);
    const version = $('playVersionSelect').value;
    if (!version) { UI.toast('Сначала выберите версию Minecraft', 'error'); return; }
    setBusy(true, 'Запуск...');
    UI.setProgress('launch', 'Подготовка запуска...', 0, 100);
    const res = await Api.call('launch', version, $('playLoaderSelect').value, serverAddress || '');
    UI.setProgress('launch', `Minecraft запущен (PID ${res.pid})`, 100, 100);
    UI.toast(`Minecraft запущен. Версия: ${res.version_id}`, 'success');
    const st = await Api.call('get_initial_state');
    state.config = st.config;
    state.installed = st.installed_versions || state.installed;
    fillConfigUI(state.config);
    renderServers();
  } catch (e) {
    UI.toast(e.message || 'Не удалось запустить игру', 'error');
    UI.setProgress('launch', 'Ошибка запуска', 0, 100);
  } finally {
    setBusy(false);
  }
}

async function handleMsLogin() {
  try {
    $('msLoginBtn').disabled = true;
    $('authStatus').textContent = 'Запрос к Microsoft... следуйте инструкции.';
    const res = await Api.call('ms_login_start');
    $('authStatus').textContent = res.message || 'Проверьте сообщение для входа.';
    if (res.user_code) {
      UI.toast(`Код для входа: ${res.user_code}. Откройте ${res.verification_uri}`, 'info', 12000);
      try { await Api.call('copy_to_clipboard', res.user_code); UI.toast('Код входа скопирован в буфер обмена', 'success'); } catch {}
    }
    const started = Date.now();
    while (Date.now() - started < 10 * 60 * 1000) {
      await new Promise(r => setTimeout(r, 1500));
      const st = await Api.call('ms_login_status');
      if (st.message) $('authStatus').textContent = st.message;
      if (st.user_code && !res.user_code) {
        UI.toast(`Код для входа: ${st.user_code}. Откройте ${st.verification_uri}`, 'info', 12000);
        res.user_code = st.user_code;
      }
      if (st.status === 'done') {
        state.config = st.config;
        fillConfigUI(state.config);
        UI.toast(st.message || 'Вход выполнен', 'success');
        return;
      }
      if (st.status === 'error') throw new Error(st.message || 'Ошибка входа Microsoft');
    }
    throw new Error('Время ожидания входа истекло.');
  } catch (e) {
    UI.toast(e.message || 'Ошибка входа Microsoft', 'error');
    $('authStatus').textContent = 'Ошибка входа Microsoft. Можно использовать офлайн или Ely.by.';
  } finally {
    $('msLoginBtn').disabled = false;
  }
}

async function handleElybyLogin() {
  try {
    $('elybyLoginBtn').disabled = true;
    const login = $('elybyLoginInput').value.trim();
    const password = $('elybyPasswordInput').value;
    if (!login || !password) { UI.toast('Введите логин/email и пароль Ely.by', 'error'); return; }
    $('authStatus').textContent = 'Вход в Ely.by...';
    const res = await Api.call('elyby_login', login, password);
    state.config = res.config;
    $('elybyPasswordInput').value = '';
    fillConfigUI(state.config);
    UI.toast(res.message || 'Вход Ely.by выполнен', 'success');
  } catch (e) {
    UI.toast(e.message || 'Ошибка входа Ely.by', 'error');
    $('authStatus').textContent = 'Ошибка входа Ely.by.';
  } finally {
    $('elybyLoginBtn').disabled = false;
  }
}

// --- Friends and Chat functionality ---

function bindFriendsEvents() {
  // Toggle auth mode
  $('friendsAuthMode').addEventListener('change', () => {
    updateAuthBlocks($('friendsAuthMode').value);
    saveSettings(false).catch(()=>{});
  });

  // Add / remove friends
  if ($('friendAddBtn')) $('friendAddBtn').addEventListener('click', addFriend);
  if ($('friendAddInput')) $('friendAddInput').addEventListener('keypress', (e) => { if (e.key === 'Enter') addFriend(); });
  $('friendsList').addEventListener('click', async (e) => {
    const del = e.target.closest('[data-action="remove-friend"]');
    if (!del) return;
    try {
      const res = await Api.call('remove_friend', del.dataset.name);
      state.friends = res.friends || [];
      renderFriendsList(state.friends);
      UI.toast(`Друг удалён: ${del.dataset.name}`, 'success');
    } catch (err) {
      UI.toast(err.message || 'Не удалось удалить друга', 'error');
    }
  });
  
  // Microsoft login
  $('friendsMsLoginBtn').addEventListener('click', async () => {
    $('friendsMsLoginBtn').disabled = true;
    $('friendsAuthStatus').textContent = 'Запрос к Microsoft...';
    const res = await Api.call('ms_login_start');
    $('friendsAuthStatus').textContent = res.message || 'Проверьте сообщение для входа.';
    if (res.user_code) {
      UI.toast(`Код для входа: ${res.user_code}. Откройте ${res.verification_uri}`, 'info', 12000);
      try { await Api.call('copy_to_clipboard', res.user_code); UI.toast('Код входа скопирован', 'success'); } catch {}
    }
    const started = Date.now();
    while (Date.now() - started < 10 * 60 * 1000) {
      await new Promise(r => setTimeout(r, 1500));
      const st = await Api.call('ms_login_status');
      if (st.message) $('friendsAuthStatus').textContent = st.message;
      if (st.user_code && !res.user_code) {
        UI.toast(`Код для входа: ${st.user_code}. Откройте ${st.verification_uri}`, 'info', 12000);
        res.user_code = st.user_code;
      }
      if (st.status === 'done') {
        state.friends = st.friends || [];
        renderFriendsList(state.friends);
        $('friendsAuthStatus').textContent = 'Microsoft: вход выполнен';
        UI.toast('Вход выполнен', 'success');
        return;
      }
      if (st.status === 'error') throw new Error(st.message || 'Ошибка входа Microsoft');
    }
    throw new Error('Время ожидания входа истекло.');
  });
  
  // Microsoft logout
  $('friendsMsLogoutBtn').addEventListener('click', async () => {
    const res = await Api.call('ms_logout');
    state.config = res.config;
    fillConfigUI(state.config);
    $('friendsAuthStatus').textContent = 'Аккаунт Microsoft отключён';
    UI.toast('Аккаунт Microsoft отключён', 'success');
  });
  
  // Ely.by login
  $('friendsElybyLoginBtn').addEventListener('click', async () => {
    $('friendsElybyLoginBtn').disabled = true;
    const login = $('friendsElybyLoginInput').value.trim();
    const password = $('friendsElybyPasswordInput').value;
    if (!login || !password) { UI.toast('Введите логин/email и пароль Ely.by', 'error'); return; }
    $('friendsAuthStatus').textContent = 'Вход в Ely.by...';
    const res = await Api.call('elyby_login', login, password);
    state.config = res.config;
    $('friendsElybyPasswordInput').value = '';
    fillConfigUI(state.config);
    $('friendsAuthStatus').textContent = `Ely.by: вход выполнен (${res.config.elyby?.username || ''})`;
    UI.toast('Вход выполнен', 'success');
    renderFriendsList(state.friends || []);
  });
  
  // Ely.by logout
  $('friendsElybyLogoutBtn').addEventListener('click', async () => {
    const res = await Api.call('elyby_logout');
    state.config = res.config;
    fillConfigUI(state.config);
    $('friendsAuthStatus').textContent = 'Аккаунт Ely.by отключён';
    UI.toast('Аккаунт Ely.by отключён', 'success');
    renderFriendsList([]);
  });
  
  // Send chat message
  $('chatSendBtn').addEventListener('click', async () => {
    const text = $('chatInput').value.trim();
    if (!text) return;
    try {
      $('chatSendBtn').disabled = true;
      await Api.call('send_chat_message', text);
      addChatMessage('Вы', text, 'sent');
      $('chatInput').value = '';
    } catch (e) {
      UI.toast(e.message || 'Ошибка отправки', 'error');
    } finally {
      $('chatSendBtn').disabled = false;
    }
  });
  
  // Input enter key
  $('chatInput').addEventListener('keypress', (e) => {
    if (e.key === 'Enter') {
      $('chatSendBtn').click();
    }
  });
}

function bindEvents() {
  document.querySelectorAll('.nav-item').forEach(btn => btn.addEventListener('click', () => showPage(btn.dataset.page)));
  
  $('themeToggle').addEventListener('click', async () => {
    const next = (state.config?.theme || 'dark') === 'dark' ? 'light' : 'dark';
    $('themeSelect').value = next; applyTheme(next); await saveSettings(false);
  });
  $('themeSelect').addEventListener('change', async () => { applyTheme($('themeSelect').value); await saveSettings(false); });
  $('ramRange').addEventListener('input', () => { $('ramValueLabel').textContent = `${$('ramRange').value} MB`; scheduleAutoSave(700); });
  $('ramAutoCheck').addEventListener('change', () => { $('ramRange').disabled = $('ramAutoCheck').checked; scheduleAutoSave(200); });
  $('authModeSelect').addEventListener('change', () => { updateAuthBlocks($('authModeSelect').value); scheduleAutoSave(100); });
  $('saveSettingsBtn').addEventListener('click', async () => { try { await saveSettings(true); } catch (e) { UI.toast(e.message, 'error'); } });
  
  ['nicknameInput','profileSelect','autoOptimizeCheck','resWidthInput','resHeightInput','javaPathInput','jvmArgsInput'].forEach(id => {
    const el = $(id); if (!el) return;
    const evt = (el.type === 'checkbox' || el.tagName === 'SELECT') ? 'change' : 'input';
    el.addEventListener(evt, () => scheduleAutoSave(600));
  });
  
  $('refreshVersionsBtn').addEventListener('click', () => refreshVersions());
  $('showSnapshots').addEventListener('change', () => refreshVersions($('showSnapshots').checked));
  $('installVersionBtn').addEventListener('click', handleInstallVersion);
  $('playBtn').addEventListener('click', () => handleLaunch(null));
  const play2 = $('playBtnSecondary'); if (play2) play2.addEventListener('click', () => handleLaunch(null));
  
  $('playVersionSelect').addEventListener('change', () => { $('versionSelect').value = $('playVersionSelect').value; scheduleAutoSave(100); });
  $('versionSelect').addEventListener('change', () => { $('playVersionSelect').value = $('versionSelect').value; scheduleAutoSave(100); });
  $('playLoaderSelect').addEventListener('change', () => { $('loaderSelect').value = $('playLoaderSelect').value; scheduleAutoSave(100); });
  $('loaderSelect').addEventListener('change', () => { $('playLoaderSelect').value = $('playLoaderSelect').value; scheduleAutoSave(100); });
  
  $('installedVersionsList').addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-action="use-version"]');
    if (!btn) return;
    $('playVersionSelect').value = btn.dataset.id; $('versionSelect').value = btn.dataset.id;
    UI.toast(`Выбрана версия ${btn.dataset.id}`, 'success'); showPage('play');
    try { await saveSettings(false); } catch {}
  });
  
  $('searchModsBtn').addEventListener('click', async () => {
    const q = $('modSearchInput').value.trim();
    if (!q) { UI.toast('Введите название мода для поиска', 'error'); return; }
    try { $('searchModsBtn').disabled = true; const res = await Api.call('search_mods', q, $('modMcVersionInput').value.trim(), $('modLoaderSelect').value); renderSearchResults(res.results || []); }
    catch (e) { UI.toast(e.message, 'error'); } finally { $('searchModsBtn').disabled = false; }
  });
  $('installModUrlBtn').addEventListener('click', async () => {
    const url = $('modUrlInput').value.trim();
    if (!url) { UI.toast('Вставьте прямую ссылку на .jar', 'error'); return; }
    try { $('installModUrlBtn').disabled = true; await Api.call('install_mod_url', url); $('modUrlInput').value = ''; UI.toast('Мод скачан в папку mods', 'success'); await refreshMods(); }
    catch (e) { UI.toast(e.message, 'error'); } finally { $('installModUrlBtn').disabled = false; }
  });
  $('refreshModsBtn').addEventListener('click', refreshMods);
  $('modSearchResults').addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-action="install-modrinth"]');
    if (!btn) return;
    try {
      btn.disabled = true;
      await Api.call('install_modrinth', btn.dataset.project, $('modMcVersionInput').value.trim() || $('playVersionSelect').value.trim(), $('modLoaderSelect').value || $('playLoaderSelect').value);
      UI.toast(`Мод "${btn.dataset.title}" установлен`, 'success');
      await refreshMods();
    } catch (err) { UI.toast(err.message, 'error'); } finally { btn.disabled = false; }
  });
  $('installedModsList').addEventListener('click', async (e) => {
    const toggle = e.target.closest('[data-action="toggle-mod"]');
    const del = e.target.closest('[data-action="delete-mod"]');
    try {
      if (toggle) { await Api.call('toggle_mod', toggle.dataset.file, toggle.dataset.enabled !== '1'); await refreshMods(); }
      if (del) { if (!confirm(`Удалить мод ${del.dataset.file}?`)) return; await Api.call('delete_mod', del.dataset.file); await refreshMods(); UI.toast('Мод удалён', 'success'); }
    } catch (err) { UI.toast(err.message, 'error'); }
  });
  
  $('pickSkinBtn').addEventListener('click', async () => {
    try { const res = await Api.call('pick_skin_file'); if (res.path) { $('skinPathInput').value = res.path; if (res.preview) { $('skinPreviewImg').src = res.preview; $('skinPreviewImg').style.display = 'block'; $('skinPlaceholder').style.display = 'none'; } } }
    catch (e) { UI.toast(e.message, 'error'); }
  });
  $('saveSkinBtn').addEventListener('click', async () => {
    const pth = $('skinPathInput').value.trim();
    if (!pth) { UI.toast('Сначала выберите PNG-файл скина', 'error'); return; }
    try { const res = await Api.call('save_skin', pth); UI.toast(res.message || 'Скин сохранён', 'success'); if (res.preview) { $('skinPreviewImg').src = res.preview; $('skinPreviewImg').style.display='block'; $('skinPlaceholder').style.display='none'; } await refreshInitialState().catch(()=>{}); markSaved(); }
    catch (e) { UI.toast(e.message, 'error'); }
  });
  $('applySkinMojangBtn').addEventListener('click', async () => {
    const pth = $('skinPathInput').value.trim();
    if (!pth) { UI.toast('Сначала выберите PNG-файл скина', 'error'); return; }
    try { $('applySkinMojangBtn').disabled = true; const res = await Api.call('apply_skin_mojang', pth, $('skinVariantSelect').value); UI.toast(res.message || 'Скин применён', 'success'); }
    catch (e) { UI.toast(e.message, 'error'); } finally { $('applySkinMojangBtn').disabled = false; }
  });
  
  $('addServerBtn').addEventListener('click', async () => {
    try { const res = await Api.call('add_server', $('serverNameInput').value.trim(), $('serverAddressInput').value.trim()); state.servers = res.servers || []; state.config.servers = state.servers; $('serverNameInput').value=''; $('serverAddressInput').value=''; renderServers(); UI.toast('Сервер сохранён', 'success'); }
    catch (e) { UI.toast(e.message, 'error'); }
  });
  $('serversList').addEventListener('click', async (e) => {
    const pick = e.target.closest('[data-action="pick-server"]');
    const del = e.target.closest('[data-action="delete-server"]');
    if (pick) { state.selectedServer = pick.dataset.address; $('selectedServerInput').value = state.selectedServer; $('quickServerSelect').value = state.selectedServer; UI.toast(`Выбран сервер ${state.selectedServer}`, 'success'); saveSettings(false).catch(()=>{}); }
    if (del) { try { const res = await Api.call('remove_server', del.dataset.address); state.servers = res.servers || []; if (state.selectedServer === del.dataset.address) state.selectedServer = null; renderServers(); saveSettings(false).catch(()=>{}); } catch (err) { UI.toast(err.message, 'error'); } }
  });
  $('playServerBtn').addEventListener('click', () => { const addr = state.selectedServer || $('quickServerSelect').value; if (!addr) { UI.toast('Выберите сервер', 'error'); return; } handleLaunch(addr); });
  $('quickConnectBtn').addEventListener('click', () => { const addr = $('quickServerSelect').value; if (!addr) { UI.toast('Выберите сервер из списка', 'error'); return; } state.selectedServer = addr; $('selectedServerInput').value = addr; saveSettings(false).catch(()=>{}); handleLaunch(addr); });
  $('copyServerBtn').addEventListener('click', async () => { const addr = $('quickServerSelect').value; if (!addr) { UI.toast('Выберите сервер', 'error'); return; } await Api.call('copy_to_clipboard', addr); UI.toast('IP сервера скопирован', 'success'); });
  $('copySelectedServerBtn').addEventListener('click', async () => { const addr = state.selectedServer || $('selectedServerInput').value; if (!addr) { UI.toast('Сервер не выбран', 'error'); return; } await Api.call('copy_to_clipboard', addr); UI.toast('Адрес скопирован', 'success'); });
  $('quickServerSelect').addEventListener('change', () => { state.selectedServer = $('quickServerSelect').value || null; $('selectedServerInput').value = state.selectedServer || ''; scheduleAutoSave(100); });
  
  $('openFolderBtn').addEventListener('click', () => Api.call('open_path', 'minecraft').catch(e=>UI.toast(e.message,'error')));
  $('openDataBtn').addEventListener('click', () => Api.call('open_path', 'data').catch(e=>UI.toast(e.message,'error')));
  $('openModsBtn').addEventListener('click', () => Api.call('open_path', 'mods').catch(e=>UI.toast(e.message,'error')));
  $('pickJavaBtn').addEventListener('click', async () => { try { const r = await Api.call('pick_java_file'); if (r.path) $('javaPathInput').value = r.path; scheduleAutoSave(100); } catch(e) { UI.toast(e.message,'error'); } });
  $('refreshHwBtn').addEventListener('click', async () => { try { $('refreshHwBtn').disabled = true; const r = await Api.call('refresh_hardware'); state.hardware = r.hardware; renderHardware(state.hardware); UI.toast('Характеристики обновлены', 'success'); } catch(e) { UI.toast(e.message,'error'); } finally { $('refreshHwBtn').disabled = false; } });
  $('detectHwBtn').addEventListener('click', () => $('refreshHwBtn').click());
  
  // Friends tab events
  bindFriendsEvents();
  
  window.addEventListener('nadya-progress', (e) => {
    const d = e.detail || {};
    if (d.target === 'install') UI.setProgress('install', d.stage, d.current, d.total);
    if (d.target === 'launch') UI.setProgress('launch', d.stage, d.current, d.total);
  });
  window.addEventListener('nadya-status', (e) => {
    const d = e.detail || {};
    if (d.target === 'launch') $('launchStatus').textContent = d.message || '';
  });
  window.addEventListener('nadya-toast', (e) => {
    const d = e.detail || {};
    UI.toast(d.message || '', d.type || 'info');
  });
  window.addEventListener('nadya-friends', (e) => {
    const d = e.detail || {};
    if (Array.isArray(d.friends)) {
      state.friends = d.friends;
      renderFriendsList(state.friends);
    }
    updateFriendsIdentityLabel(d);
  });
  window.addEventListener('nadya-chat', (e) => {
    const msg = (e.detail || {}).message;
    if (!msg || !msg.text) return;
    if (msg.id && state.chatMessages.some(m => m.id === msg.id)) return;
    state.chatMessages.push(msg);
    if (state.chatMessages.length > 300) state.chatMessages = state.chatMessages.slice(-300);
    renderChatMessages(state.chatMessages);
    const area = $('chatArea');
    if (area) area.scrollTop = area.scrollHeight;
  });
}

async function init() {
  bindEvents();
  const waitApi = () => new Promise((resolve) => {
    const check = () => { if (window.pywebview && window.pywebview.api) return resolve(); setTimeout(check, 60); };
    check();
  });
  await waitApi();
  try {
    await refreshInitialState();
    await refreshFriendsList();
    await refreshMods();
  } catch (e) {
    console.error(e);
    UI.toast('Ошибка инициализации: ' + (e.message || e), 'error');
  }
}

window.addEventListener('DOMContentLoaded', init);