/* ════════════════════════════════════════
   PRAV-J - app.js
   SPA Controller v3.0 — Touchless (100% Facial)
════════════════════════════════════════ */

// ─── Estado Global ───
const State = {
  usuario: null,
  nome: null,
  funcionarios: [],
  config: {},
  pontoFuncId: null,
  scanInterval: null,
  scanVotos: 0,
};

// ─── Utilitários ───
const $ = id => document.getElementById(id);
const api = async (method, url, body) => {
  const opts = {
    method,
    headers: { 'Content-Type': 'application/json' },
    credentials: 'same-origin',
  };
  if (body) opts.body = JSON.stringify(body);
  const res = await fetch(url, opts);
  const data = await res.json();
  return { ok: res.ok, status: res.status, data };
};

function toast(msg, tipo = 'info') {
  const icons = { success: '✅', error: '❌', info: 'ℹ️', warn: '⚠️' };
  const el = document.createElement('div');
  el.className = `toast toast-${tipo === 'warn' ? 'info' : tipo}`;
  el.innerHTML = `<span class="toast-icon">${icons[tipo] || 'ℹ️'}</span><span>${msg}</span>`;
  $('toast-container').appendChild(el);
  setTimeout(() => el.remove(), 4000);
}

function formatarData(str) {
  if (!str) return '--';
  if (str.includes('/')) return str;
  const d = new Date(str);
  return isNaN(d) ? str : `${String(d.getDate()).padStart(2,'0')}/${String(d.getMonth()+1).padStart(2,'0')}/${d.getFullYear()}`;
}

function logTerminal(msg, tipo = 'info') {
  const el = $('ponto-log-entries');
  if (!el) return;
  const now = new Date();
  const time = `${String(now.getHours()).padStart(2,'0')}:${String(now.getMinutes()).padStart(2,'0')}:${String(now.getSeconds()).padStart(2,'0')}`;
  const div = document.createElement('div');
  div.className = `log-entry log-${tipo}`;
  div.textContent = `[${time}] ${msg}`;
  el.appendChild(div);
  el.scrollTop = el.scrollHeight;
}

// ─── Relógio ───
function iniciarRelogio() {
  const atualizar = () => {
    const now = new Date();
    const h = String(now.getHours()).padStart(2,'0');
    const m = String(now.getMinutes()).padStart(2,'0');
    const s = String(now.getSeconds()).padStart(2,'0');
    const el = $('clock-display');
    if (el) el.textContent = `${h}:${m}:${s}`;
    const dias = ['Domingo','Segunda','Terça','Quarta','Quinta','Sexta','Sábado'];
    const meses = ['Jan','Fev','Mar','Abr','Mai','Jun','Jul','Ago','Set','Out','Nov','Dez'];
    const dd = $('date-display');
    if (dd) dd.textContent = `${dias[now.getDay()]}, ${String(now.getDate()).padStart(2,'0')} ${meses[now.getMonth()]} ${now.getFullYear()}`;
  };
  atualizar();
  setInterval(atualizar, 1000);
}

// ─── Partículas do Login ───
function criarParticulas() {
  const container = $('particles');
  if (!container) return;
  for (let i = 0; i < 20; i++) {
    const p = document.createElement('div');
    p.className = 'particle';
    const size = Math.random() * 6 + 2;
    p.style.cssText = `
      width: ${size}px; height: ${size}px;
      left: ${Math.random() * 100}%;
      animation-duration: ${Math.random() * 10 + 8}s;
      animation-delay: ${Math.random() * 5}s;
    `;
    container.appendChild(p);
  }
}

// ─── Autenticação ───
async function verificarSessao() {
  const { ok, data } = await api('GET', '/api/session');
  if (ok && data.autenticado) {
    State.usuario = data.usuario;
    State.nome = data.nome;
    mostrarTelaPrincipal();
  } else {
    mostrarTelaLogin();
  }
}

function mostrarTelaLogin() {
  $('login-screen').classList.add('active');
  $('login-screen').classList.remove('hidden');
  $('main-screen').classList.add('hidden');
  $('main-screen').classList.remove('active');
}

function mostrarTelaPrincipal() {
  $('login-screen').classList.remove('active');
  $('login-screen').classList.add('hidden');
  $('main-screen').classList.remove('hidden');
  $('main-screen').classList.add('active');

  const letra = (State.nome || 'A')[0].toUpperCase();
  $('user-avatar-text').textContent = letra;
  $('sidebar-user-name').textContent = State.nome || 'Admin';
  iniciarRelogio();
  carregarConfig();
  navegarPara('dashboard');
}

// Login Form
$('login-form').addEventListener('submit', async e => {
  e.preventDefault();
  const usuario = $('login-usuario').value.trim();
  const senha = $('login-senha').value;
  const erro = $('login-erro');
  const btn = $('login-btn');

  if (!usuario || !senha) {
    erro.textContent = 'Preencha usuário e senha.';
    erro.classList.remove('hidden');
    return;
  }
  erro.classList.add('hidden');
  btn.querySelector('.btn-text').classList.add('hidden');
  btn.querySelector('.btn-spinner').classList.remove('hidden');
  btn.disabled = true;

  const { ok, data } = await api('POST', '/api/login', { usuario, senha });
  if (ok) {
    State.usuario = data.usuario;
    State.nome = data.nome;
    mostrarTelaPrincipal();
  } else {
    erro.textContent = data.erro || 'Erro ao fazer login.';
    erro.classList.remove('hidden');
  }
  btn.querySelector('.btn-text').classList.remove('hidden');
  btn.querySelector('.btn-spinner').classList.add('hidden');
  btn.disabled = false;
});

// Logout
$('logout-btn').addEventListener('click', async () => {
  await api('POST', '/api/logout');
  State.usuario = null;
  State.nome = null;
  mostrarTelaLogin();
});

// ─── Navegação SPA ───
const paginaInfo = {
  dashboard:    { titulo: 'Dashboard',            subtitulo: 'Visão geral do sistema' },
  ponto:        { titulo: 'Registro de Ponto',    subtitulo: 'Terminal de acesso por reconhecimento facial' },
  funcionarios: { titulo: 'Funcionários',          subtitulo: 'Gerenciamento de colaboradores' },
  relatorios:   { titulo: 'Relatórios',            subtitulo: 'Histórico e exportação de registros de ponto' },
  config:       { titulo: 'Configurações',         subtitulo: 'Hardware, segurança e preferências do sistema' },
};

function navegarPara(pagina) {
  // Atualiza nav
  document.querySelectorAll('.nav-item').forEach(el => el.classList.remove('active'));
  const navEl = $(`nav-${pagina}`);
  if (navEl) navEl.classList.add('active');

  // Atualiza páginas
  document.querySelectorAll('.page').forEach(el => { el.classList.remove('active'); el.classList.add('hidden'); });
  const pageEl = $(`page-${pagina}`);
  if (pageEl) { pageEl.classList.remove('hidden'); pageEl.classList.add('active'); }

  // Atualiza títulos
  const info = paginaInfo[pagina] || { titulo: pagina, subtitulo: '' };
  $('page-title').textContent = info.titulo;
  $('page-subtitle').textContent = info.subtitulo;

  // Carrega dados da página
  if (pagina === 'dashboard') carregarDashboard();
  if (pagina === 'funcionarios') carregarFuncionarios();
  if (pagina === 'ponto') iniciarPaginaPonto();
  if (pagina === 'relatorios') { carregarFuncionariosFiltro(); carregarRelatorios(); }
  if (pagina === 'config') carregarConfigUI();
}

// Vincular cliques da nav
document.querySelectorAll('.nav-item[data-page]').forEach(el => {
  el.addEventListener('click', e => {
    e.preventDefault();
    navegarPara(el.dataset.page);
  });
});

// Sidebar toggle
$('sidebar-toggle').addEventListener('click', () => {
  $('sidebar').classList.toggle('collapsed');
});

// ─── DASHBOARD ───
async function carregarDashboard() {
  const { ok, data } = await api('GET', '/api/dashboard');
  if (!ok) return;

  $('stat-total-func').textContent = data.total_funcionarios;
  $('stat-presentes').textContent = data.presentes_hoje;
  $('stat-pontos-hoje').textContent = data.pontos_hoje;

  const tbody = $('tbody-ultimas-batidas');
  if (!data.ultimas_batidas.length) {
    tbody.innerHTML = '<tr><td colspan="3" class="text-center text-muted">Nenhuma batida hoje</td></tr>';
    return;
  }
  tbody.innerHTML = data.ultimas_batidas.map(r => `
    <tr>
      <td>${r.nome}</td>
      <td><span class="badge badge-${r.tipo === 'Entrada' ? 'entrada' : 'saida'}">${r.tipo}</span></td>
      <td>${r.hora}</td>
    </tr>
  `).join('');
}

// ─── FUNCIONÁRIOS ───
async function carregarFuncionarios(busca = '') {
  const tbody = $('tbody-funcionarios');
  tbody.innerHTML = '<tr><td colspan="6" class="text-center text-muted">Carregando...</td></tr>';

  const { ok, data } = await api('GET', `/api/funcionarios?q=${encodeURIComponent(busca)}`);
  if (!ok) { tbody.innerHTML = '<tr><td colspan="6" class="text-center text-muted">Erro ao carregar</td></tr>'; return; }

  State.funcionarios = data;

  if (!data.length) {
    tbody.innerHTML = `<tr><td colspan="6" class="text-center text-muted">Nenhum funcionário encontrado</td></tr>`;
    return;
  }

  tbody.innerHTML = data.map(f => `
    <tr>
      <td>
        <div class="func-cell">
          <div class="func-cell-avatar">${(f.nome || '?')[0].toUpperCase()}</div>
          <span class="func-cell-nome">${f.nome}</span>
        </div>
      </td>
      <td>${f.matricula || '--'}</td>
      <td>${f.cargo || '--'}</td>
      <td>${f.departamento || '--'}</td>
      <td><span class="badge badge-${f.status === 'Ativo' ? 'ativo' : 'inativo'}">${f.status}</span></td>
      <td class="td-acoes">
        <button class="btn btn-sm btn-ghost" onclick="editarFuncionario(${f.id})" title="Editar">✏️</button>
        <button class="btn btn-sm btn-ghost" onclick="confirmarExcluir(${f.id}, '${f.nome.replace(/'/g, "\\'")}')" title="Desativar">🗑️</button>
      </td>
    </tr>
  `).join('');
}

// Busca
let buscaTimeout;
$('busca-funcionarios').addEventListener('input', e => {
  clearTimeout(buscaTimeout);
  buscaTimeout = setTimeout(() => carregarFuncionarios(e.target.value), 350);
});

// ─── MODAL FUNCIONÁRIO ───
let fotoParaUpload = null;
let fotoBase64ParaUpload = null;
let fotoMode = 'upload'; // 'upload' | 'webcam'
let webcamStream = null;

function alternarFotoMode(forceMode = null) {
  const mode = forceMode || (fotoMode === 'upload' ? 'webcam' : 'upload');
  
  if (mode === 'webcam') {
    fotoMode = 'webcam';
    $('foto-upload-area').classList.add('hidden');
    $('webcam-container').classList.remove('hidden');
    $('btn-capturar-webcam').classList.remove('hidden');
    $('toggle-foto-mode').textContent = 'Fazer upload de arquivo';
    $('foto-hint-text').textContent = 'Olhe para a câmera e clique em Capturar';
    iniciarWebcamModal();
  } else {
    fotoMode = 'upload';
    $('foto-upload-area').classList.remove('hidden');
    $('webcam-container').classList.add('hidden');
    $('btn-capturar-webcam').classList.add('hidden');
    $('toggle-foto-mode').textContent = 'Tirar foto com câmera';
    $('foto-hint-text').textContent = 'JPG ou PNG, max 5MB';
    pararWebcamModal();
  }
}

async function iniciarWebcamModal() {
  pararWebcamModal();
  try {
    webcamStream = await navigator.mediaDevices.getUserMedia({ video: { width: 320, height: 320, facingMode: 'user' } });
    const video = $('webcam-feed');
    if (video) {
      video.srcObject = webcamStream;
    }
  } catch (err) {
    console.error('Erro ao acessar webcam:', err);
    toast('Não foi possível acessar a webcam.', 'error');
    alternarFotoMode('upload');
  }
}

function pararWebcamModal() {
  if (webcamStream) {
    webcamStream.getTracks().forEach(track => track.stop());
    webcamStream = null;
  }
}

function abrirModalFuncionario() {
  $('modal-func-titulo').textContent = 'Novo Funcionário';
  $('func-id').value = '';
  $('func-nome').value = '';
  $('func-matricula').value = '';
  $('func-cpf').value = '';
  $('func-cargo').value = '';
  $('func-departamento').value = '';
  $('func-status-select').value = 'Ativo';
  $('modal-func-erro').classList.add('hidden');
  $('foto-preview-img').classList.add('hidden');
  $('foto-preview-wrapper').classList.remove('hidden');
  fotoParaUpload = null;
  fotoBase64ParaUpload = null;
  alternarFotoMode('upload');
  $('modal-funcionario').classList.remove('hidden');
}

async function editarFuncionario(id) {
  const { ok, data } = await api('GET', `/api/funcionarios/${id}`);
  if (!ok) { toast('Erro ao carregar funcionário', 'error'); return; }

  $('modal-func-titulo').textContent = 'Editar Funcionário';
  $('func-id').value = data.id;
  $('func-nome').value = data.nome || '';
  $('func-matricula').value = data.matricula || '';
  $('func-cpf').value = data.cpf || '';
  $('func-cargo').value = data.cargo || '';
  $('func-departamento').value = data.departamento || '';
  $('func-status-select').value = data.status || 'Ativo';
  $('modal-func-erro').classList.add('hidden');

  if (data.foto_path) {
    $('foto-preview-img').src = `/funcionarios/foto/${data.foto_path}`;
    $('foto-preview-img').classList.remove('hidden');
    $('foto-preview-wrapper').classList.add('hidden');
  } else {
    $('foto-preview-img').classList.add('hidden');
    $('foto-preview-wrapper').classList.remove('hidden');
  }

  fotoParaUpload = null;
  fotoBase64ParaUpload = null;
  alternarFotoMode('upload');
  $('modal-funcionario').classList.remove('hidden');
}

function fecharModalFuncionario() {
  pararWebcamModal();
  $('modal-funcionario').classList.add('hidden');
}

// Bind dos eventos da webcam
$('toggle-foto-mode').addEventListener('click', e => {
  e.preventDefault();
  alternarFotoMode();
});

$('btn-capturar-webcam').addEventListener('click', () => {
  const video = $('webcam-feed');
  if (!video || !webcamStream) return;

  const canvas = document.createElement('canvas');
  const size = Math.min(video.videoWidth, video.videoHeight) || 320;
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');
  
  const sx = (video.videoWidth - size) / 2;
  const sy = (video.videoHeight - size) / 2;
  ctx.drawImage(video, sx, sy, size, size, 0, 0, size, size);
  
  const base64 = canvas.toDataURL('image/jpeg', 0.9);
  fotoBase64ParaUpload = base64;
  fotoParaUpload = null;
  
  $('foto-preview-img').src = base64;
  $('foto-preview-img').classList.remove('hidden');
  $('foto-preview-wrapper').classList.add('hidden');
  
  alternarFotoMode('upload');
  toast('Foto capturada com sucesso!', 'success');
});

$('input-foto').addEventListener('change', e => {
  const file = e.target.files[0];
  if (!file) return;
  if (file.size > 5 * 1024 * 1024) { toast('Foto muito grande. Máximo 5MB.', 'error'); return; }
  fotoParaUpload = file;
  fotoBase64ParaUpload = null;
  const reader = new FileReader();
  reader.onload = ev => {
    $('foto-preview-img').src = ev.target.result;
    $('foto-preview-img').classList.remove('hidden');
    $('foto-preview-wrapper').classList.add('hidden');
  };
  reader.readAsDataURL(file);
});

async function salvarFuncionario() {
  const btn = $('btn-salvar-funcionario');
  const erro = $('modal-func-erro');
  const funcId = $('func-id').value;

  // Preserva a foto existente se nenhuma nova foi selecionada
  let fotoPathAtual = null;
  if (funcId && !fotoParaUpload && !fotoBase64ParaUpload) {
    const imgEl = $('foto-preview-img');
    if (imgEl && !imgEl.classList.contains('hidden') && imgEl.src && imgEl.src.includes('/funcionarios/foto/')) {
      fotoPathAtual = imgEl.src.split('/funcionarios/foto/').pop();
    }
  }

  const dados = {
    nome: $('func-nome').value.trim(),
    matricula: $('func-matricula').value.trim(),
    cpf: $('func-cpf').value.trim(),
    cargo: $('func-cargo').value.trim(),
    departamento: $('func-departamento').value.trim(),
    foto_path: fotoPathAtual,
    status: $('func-status-select').value,
  };

  if (!dados.nome) { erro.textContent = 'Nome é obrigatório.'; erro.classList.remove('hidden'); return; }
  erro.classList.add('hidden');
  btn.disabled = true;

  const endpoint = funcId ? `/api/funcionarios/${funcId}` : '/api/funcionarios';
  const method = funcId ? 'PUT' : 'POST';
  const { ok, data } = await api(method, endpoint, dados);

  if (!ok) {
    erro.textContent = data.erro || 'Erro ao salvar.';
    erro.classList.remove('hidden');
    btn.disabled = false;
    return;
  }

  // Envio da foto se houver
  const novoId = funcId || data.id;
  if (fotoBase64ParaUpload && novoId) {
    await fetch(`/api/funcionarios/${novoId}/foto`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ foto_base64: fotoBase64ParaUpload }),
      credentials: 'same-origin',
    });
  } else if (fotoParaUpload && novoId) {
    const formData = new FormData();
    formData.append('foto', fotoParaUpload);
    await fetch(`/api/funcionarios/${novoId}/foto`, {
      method: 'POST',
      body: formData,
      credentials: 'same-origin',
    });
  }

  fecharModalFuncionario();
  toast(funcId ? 'Funcionário atualizado com sucesso!' : 'Funcionário cadastrado com sucesso!', 'success');
  carregarFuncionarios();
  btn.disabled = false;
}

async function confirmarExcluir(id, nome) {
  if (!confirm(`Deseja desativar o funcionário "${nome}"?\n\nEle não poderá mais registrar ponto, mas seus registros serão preservados.`)) return;
  const { ok, data } = await api('DELETE', `/api/funcionarios/${id}`);
  if (ok) {
    toast(`${nome} desativado com sucesso.`, 'success');
    carregarFuncionarios();
  } else {
    toast(data.erro || 'Erro ao desativar.', 'error');
  }
}

// Fechar modal clicando fora
$('modal-funcionario').addEventListener('click', e => {
  if (e.target === $('modal-funcionario')) fecharModalFuncionario();
});

// ─── REGISTRO DE PONTO ───
async function iniciarPaginaPonto() {
  // Preenche select de funcionários
  const { ok, data } = await api('GET', '/api/funcionarios?q=');
  if (!ok) return;

  State.funcionarios = data.filter(f => f.status === 'Ativo');
  const sel = $('select-funcionario-ponto');
  sel.innerHTML = '<option value="">-- Selecione o funcionário --</option>';
  State.funcionarios.forEach(f => {
    const opt = document.createElement('option');
    opt.value = f.id;
    opt.textContent = `${f.nome}${f.cargo ? ' — ' + f.cargo : ''}`;
    sel.appendChild(opt);
  });

  resetarPainelPonto();
  logTerminal('Painel de ponto inicializado. Selecione um funcionário.', 'info');
}

function resetarPainelPonto() {
  State.pontoFuncId = null;
  State.scanVotos = 0;
  clearInterval(State.scanInterval);

  $('func-info-preview').classList.add('hidden');
  $('btn-simular-facial').disabled = true;
  $('btn-registrar-manual').disabled = true;

  mostrarCameraIdle();
  atualizarLCD('Aponte o Rosto', 'Para Registrar');
}

$('select-funcionario-ponto').addEventListener('change', async e => {
  const id = parseInt(e.target.value);
  if (!id) { resetarPainelPonto(); return; }

  const func = State.funcionarios.find(f => f.id === id);
  if (!func) return;

  State.pontoFuncId = id;

  // Buscar status de ponto
  const { ok, data } = await api('GET', `/api/ponto/status/${id}`);
  const statusPonto = ok ? data.status : 'Entrada';

  // Mostra preview
  $('ponto-func-avatar').textContent = func.nome[0].toUpperCase();
  $('ponto-func-nome').textContent = func.nome;
  $('ponto-func-cargo').textContent = func.cargo || 'Colaborador';
  const badgeEl = $('ponto-func-status');
  badgeEl.textContent = statusPonto;
  badgeEl.className = `badge badge-${statusPonto === 'Entrada' ? 'entrada' : statusPonto === 'Saída' ? 'saida' : 'bloqueado'}`;
  $('func-info-preview').classList.remove('hidden');

  // Botão facial ativado diretamente (sem passo RFID)
  $('btn-simular-facial').disabled = statusPonto === 'Bloqueado';
  $('btn-registrar-manual').disabled = statusPonto === 'Bloqueado';

  mostrarCameraIdle();
  atualizarLCD('Aponte o Rosto', 'Para Registrar');
  logTerminal(`Funcionário selecionado: ${func.nome} | Próximo: ${statusPonto}`, 'blue');
});

function mostrarCameraIdle() {
  $('camera-idle').classList.remove('hidden');
  $('camera-scanning').classList.add('hidden');
  $('camera-result').classList.add('hidden');
}

function mostrarCameraScanning() {
  $('camera-idle').classList.add('hidden');
  $('camera-scanning').classList.remove('hidden');
  $('camera-result').classList.add('hidden');
}

function mostrarCameraResult(nome, tipo, hora, sucesso) {
  $('camera-idle').classList.add('hidden');
  $('camera-scanning').classList.add('hidden');
  $('camera-result').classList.remove('hidden');

  $('result-icon').textContent = sucesso ? (tipo === 'Entrada' ? '🟢' : '🔵') : '🔴';
  $('result-name').textContent = nome;

  const tipoEl = $('result-tipo');
  tipoEl.textContent = tipo === 'Bloqueado' ? '⛔ Limite atingido' : `${tipo === 'Entrada' ? '➡️' : '⬅️'} ${tipo}`;
  tipoEl.className = `result-tipo ${tipo.toLowerCase()}`;
  $('result-hora').textContent = hora;

  // Volta ao idle após 4 segundos
  setTimeout(() => mostrarCameraIdle(), 4000);
}

function atualizarLCD(linha1, linha2) {
  $('lcd-line1').textContent = linha1.substring(0, 16);
  $('lcd-line2').textContent = linha2.substring(0, 16);
}

// Simular Reconhecimento Facial (direto, sem passo RFID)
$('btn-simular-facial').addEventListener('click', async () => {
  if (!State.pontoFuncId) return;

  $('btn-simular-facial').disabled = true;
  State.scanVotos = 0;
  $('scan-progress-fill').style.width = '0%';
  $('scan-votes').textContent = '0 / 5 confirmações';
  mostrarCameraScanning();
  atualizarLCD('LENDO ROSTO...', '(Analisando)');
  logTerminal('Análise facial iniciada...', 'info');

  // Animação de votos progressivos
  State.scanInterval = setInterval(() => {
    State.scanVotos++;
    const pct = (State.scanVotos / 5) * 100;
    $('scan-progress-fill').style.width = `${pct}%`;
    $('scan-votes').textContent = `${State.scanVotos} / 5 confirmações`;
    logTerminal(`Confirmação ${State.scanVotos}/5...`, 'info');

    if (State.scanVotos >= 5) {
      clearInterval(State.scanInterval);
      concluirSimulacaoFacial();
    }
  }, 500);
});

async function concluirSimulacaoFacial() {
  const { ok, data } = await api('POST', '/api/simular/facial', { funcionario_id: State.pontoFuncId });
  if (!ok) { toast(data.erro || 'Erro na simulação', 'error'); mostrarCameraIdle(); return; }

  const sucesso = !data.bloqueado;
  mostrarCameraResult(data.funcionario, data.tipo, data.hora, sucesso);
  atualizarLCD(data.lcd_linha1, data.lcd_linha2);

  if (sucesso) {
    logTerminal(`✅ Acesso Liberado (${data.tipo}): ${data.funcionario} às ${data.hora}`, 'success');
    logTerminal(`→ Comando Arduino: ${data.comando_arduino}`, 'blue');
    toast(`${data.tipo} registrada: ${data.funcionario} às ${data.hora}`, 'success');
  } else {
    logTerminal(`❌ Acesso Negado: ${data.funcionario} — Limite atingido`, 'error');
    logTerminal(`→ Comando Arduino: ${data.comando_arduino}`, 'warn');
    toast('Limite de registros atingido para hoje.', 'warn');
  }

  // Atualiza status no preview
  const { ok: ok2, data: d2 } = await api('GET', `/api/ponto/status/${State.pontoFuncId}`);
  if (ok2) {
    const badgeEl = $('ponto-func-status');
    badgeEl.textContent = d2.status;
    badgeEl.className = `badge badge-${d2.status === 'Entrada' ? 'entrada' : d2.status === 'Saída' ? 'saida' : 'bloqueado'}`;
    $('btn-simular-facial').disabled = d2.status === 'Bloqueado';
    if (d2.status === 'Bloqueado') $('btn-registrar-manual').disabled = true;
  }
}

// Registrar Manual
$('btn-registrar-manual').addEventListener('click', async () => {
  if (!State.pontoFuncId) return;
  const { ok, data } = await api('POST', '/api/ponto/registrar', { funcionario_id: State.pontoFuncId, metodo: 'Manual' });
  if (ok) {
    toast(`${data.tipo} manual registrada: ${data.funcionario} às ${data.hora}`, 'success');
    logTerminal(`✅ Ponto manual: ${data.funcionario} — ${data.tipo} às ${data.hora}`, 'success');
    atualizarLCD(`${data.tipo}: ${data.hora}`, data.funcionario.split(' ')[0].substring(0,16));
    mostrarCameraResult(data.funcionario, data.tipo, data.hora, true);
    // Atualiza status
    const { ok: ok2, data: d2 } = await api('GET', `/api/ponto/status/${State.pontoFuncId}`);
    if (ok2) {
      const badgeEl = $('ponto-func-status');
      badgeEl.textContent = d2.status;
      badgeEl.className = `badge badge-${d2.status === 'Entrada' ? 'entrada' : d2.status === 'Saída' ? 'saida' : 'bloqueado'}`;
      if (d2.status === 'Bloqueado') {
        $('btn-registrar-manual').disabled = true;
        $('btn-simular-facial').disabled = true;
      }
    }
  } else {
    toast(data.erro || 'Erro ao registrar.', 'error');
  }
});

// ─── RELATÓRIOS ───
async function carregarFuncionariosFiltro() {
  const { ok, data } = await api('GET', '/api/funcionarios?q=');
  if (!ok) return;
  const sel = $('filtro-funcionario');
  sel.innerHTML = '<option value="">Todos</option>';
  data.forEach(f => {
    const opt = document.createElement('option');
    opt.value = f.id;
    opt.textContent = f.nome;
    sel.appendChild(opt);
  });
}

async function carregarRelatorios() {
  const funcId = $('filtro-funcionario').value;
  const dataInicio = $('filtro-data-inicio').value;
  const dataFim = $('filtro-data-fim').value;
  const tbody = $('tbody-relatorios');
  tbody.innerHTML = '<tr><td colspan="7" class="text-center text-muted">Carregando...</td></tr>';

  // Converter data de input (YYYY-MM-DD) para DD/MM/YYYY para filtro
  const fmtParaApi = d => {
    if (!d) return '';
    const [y, m, dd] = d.split('-');
    return `${dd}/${m}/${y}`;
  };

  let url = `/api/ponto/logs?`;
  if (funcId) url += `funcionario_id=${funcId}&`;
  if (dataInicio) url += `data_inicio=${encodeURIComponent(fmtParaApi(dataInicio))}&`;
  if (dataFim) url += `data_fim=${encodeURIComponent(fmtParaApi(dataFim))}&`;

  const { ok, data } = await api('GET', url);
  if (!ok) { tbody.innerHTML = '<tr><td colspan="7" class="text-center text-muted">Erro ao carregar</td></tr>'; return; }

  $('badge-total-registros').textContent = `${data.length} registros`;

  if (!data.length) {
    tbody.innerHTML = '<tr><td colspan="8" class="text-center text-muted">Nenhum registro encontrado</td></tr>';
    $('btn-excluir-pontos').disabled = true;
    return;
  }

  tbody.innerHTML = data.map(r => `
    <tr>
      <td style="text-align:center">
        <input type="checkbox" class="chk-ponto" data-id="${r.id}" style="cursor:pointer;width:16px;height:16px;" />
      </td>
      <td style="color:var(--text-400);font-size:0.78rem">#${r.id}</td>
      <td>
        <div class="func-cell">
          <div class="func-cell-avatar">${(r.funcionario_nome||'?')[0].toUpperCase()}</div>
          <span class="func-cell-nome">${r.funcionario_nome}</span>
        </div>
      </td>
      <td style="color:var(--text-400)">${r.matricula || '--'}</td>
      <td><span class="badge badge-${r.tipo === 'Entrada' ? 'entrada' : 'saida'}">${r.tipo}</span></td>
      <td>${r.data}</td>
      <td><strong>${r.hora}</strong></td>
      <td style="color:var(--text-400);font-size:0.78rem">${r.metodo}</td>
    </tr>
  `).join('');

  // Bind do checkbox global (selecionar todos)
  const chkTodos = $('chk-selecionar-todos');
  if (chkTodos) {
    chkTodos.checked = false;
    chkTodos.addEventListener('change', () => {
      document.querySelectorAll('.chk-ponto').forEach(chk => { chk.checked = chkTodos.checked; });
      atualizarBotaoExcluir();
    });
  }

  // Bind de cada checkbox individual
  document.querySelectorAll('.chk-ponto').forEach(chk => {
    chk.addEventListener('change', () => {
      const todos = document.querySelectorAll('.chk-ponto');
      const marcados = document.querySelectorAll('.chk-ponto:checked');
      if (chkTodos) chkTodos.checked = todos.length === marcados.length;
      atualizarBotaoExcluir();
    });
  });

  atualizarBotaoExcluir();
}

function exportarExcel() {
  const funcId = $('filtro-funcionario').value;
  const dataInicio = $('filtro-data-inicio').value;
  const dataFim = $('filtro-data-fim').value;

  const fmtParaApi = d => {
    if (!d) return '';
    const [y, m, dd] = d.split('-');
    return `${dd}/${m}/${y}`;
  };

  let url = `/api/ponto/exportar?`;
  if (funcId) url += `funcionario_id=${funcId}&`;
  if (dataInicio) url += `data_inicio=${encodeURIComponent(fmtParaApi(dataInicio))}&`;
  if (dataFim) url += `data_fim=${encodeURIComponent(fmtParaApi(dataFim))}&`;

  window.location.href = url;
  toast('Exportação iniciada...', 'info');
}

function atualizarBotaoExcluir() {
  const btn = $('btn-excluir-pontos');
  if (!btn) return;
  const marcados = document.querySelectorAll('.chk-ponto:checked');
  btn.disabled = marcados.length === 0;
}

async function excluirPontosSelecionados() {
  const marcados = document.querySelectorAll('.chk-ponto:checked');
  if (!marcados.length) return;

  const ids = Array.from(marcados).map(chk => parseInt(chk.dataset.id));
  if (!confirm(`Deseja excluir permanentemente ${ids.length} registro(s) de ponto selecionado(s)?\n\nEsta ação não pode ser desfeita.`)) return;

  const res = await fetch('/api/pontos/excluir', {
    method: 'DELETE',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'same-origin',
    body: JSON.stringify({ ids }),
  });
  const data = await res.json();
  if (res.ok) {
    toast(`${data.deletados} registro(s) excluído(s) com sucesso.`, 'success');
    // Desmarca o checkbox global e recarrega a tabela com os filtros ativos
    const chkTodos = $('chk-selecionar-todos');
    if (chkTodos) chkTodos.checked = false;
    carregarRelatorios();
  } else {
    toast(data.erro || 'Erro ao excluir registros.', 'error');
  }
}


// ─── CONFIGURAÇÕES ───
async function carregarConfig() {
  const { ok, data } = await api('GET', '/api/config');
  if (!ok) return;
  State.config = data;

  // Atualiza badge do modo
  const badgeModo = $('badge-modo-sim');
  if (data.modo_simulacao) {
    badgeModo.textContent = 'SIMULAÇÃO';
    badgeModo.className = 'badge badge-sim';
    $('stat-modo').textContent = 'Simulação';
  } else {
    badgeModo.textContent = 'MODO REAL';
    badgeModo.className = 'badge badge-real';
    $('stat-modo').textContent = 'Modo Real';
  }
}

async function carregarConfigUI() {
  const { ok, data } = await api('GET', '/api/config');
  if (!ok) return;
  State.config = data;

  $('cfg-porta-serial').value = data.porta_serial || 'COM6';
  $('cfg-threshold').value = data.threshold_facial || 60;
  $('cfg-timeout').value = data.timeout_facial || 10;

  if (data.modo_simulacao) {
    $('modo-sim').checked = true;
  } else {
    $('modo-real').checked = true;
  }
}

async function salvarConfig() {
  const config = {
    modo_simulacao: $('modo-sim').checked,
    porta_serial: $('cfg-porta-serial').value.trim() || 'COM6',
    threshold_facial: parseInt($('cfg-threshold').value) || 60,
    timeout_facial: parseInt($('cfg-timeout').value) || 10,
  };

  const { ok } = await api('POST', '/api/config', config);
  if (ok) {
    toast('Configurações salvas com sucesso!', 'success');
    carregarConfig();
  } else {
    toast('Erro ao salvar configurações.', 'error');
  }
}

async function alterarSenha() {
  const feedback = $('senha-feedback');
  const payload = {
    senha_atual: $('senha-atual').value,
    senha_nova: $('senha-nova').value,
    senha_confirma: $('senha-confirma').value,
  };

  feedback.classList.add('hidden');

  const { ok, data } = await api('POST', '/api/config/senha', payload);
  if (ok) {
    feedback.textContent = 'Senha alterada com sucesso!';
    feedback.className = 'alert alert-success';
    feedback.classList.remove('hidden');
    $('senha-atual').value = '';
    $('senha-nova').value = '';
    $('senha-confirma').value = '';
  } else {
    feedback.textContent = data.erro || 'Erro ao alterar senha.';
    feedback.className = 'alert alert-error';
    feedback.classList.remove('hidden');
  }
}

// ─── INICIALIZAÇÃO ───
document.addEventListener('DOMContentLoaded', () => {
  criarParticulas();
  verificarSessao();
});
