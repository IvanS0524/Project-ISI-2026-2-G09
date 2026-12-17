'use strict';
/* ============================================================
   UniX Driver · Arranque, autenticación en pantalla y botón Atrás
   ============================================================ */

const AUTH_UI = (() => {
  const set = (id, txt, cls) => UI.setNotice(id, txt, cls);
  const SVG_ARROW_RIGHT = '<svg class="ico-svg" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><line x1="5" y1="12" x2="19" y2="12"/><polyline points="13 6 19 12 13 18"/></svg>';
  const SVG_EYE_OFF = '<svg class="ico-svg" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>';
  const SVG_EYE_ON = '<svg class="ico-svg" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>';

  function togglePass(inputId, btn) {
    const inp = document.getElementById(inputId);
    if (!inp) return;
    const mostrar = inp.type === 'password';
    inp.type = mostrar ? 'text' : 'password';
    if (btn) btn.innerHTML = mostrar ? SVG_EYE_ON : SVG_EYE_OFF;
  }

  function tab(nombre) {
    const n = (nombre === 'registro' || nombre === 'recuperar') ? nombre : 'login';
    document.querySelectorAll('#authTabs .tab').forEach(b => b.classList.toggle('active', b.dataset.tab === n));
    [['tabLogin', 'login'], ['tabRegistro', 'registro'], ['tabRecuperar', 'recuperar']].forEach(([id, k]) => {
      const el = document.getElementById(id);
      if (el) el.classList.toggle('hidden', k !== n);
    });
    const titleEl = document.getElementById('authHeroTitle');
    const subEl = document.getElementById('authHeroSub');
    if (titleEl && subEl) {
      if (n === 'registro') {
        titleEl.innerHTML = 'Crea tu<br>cuenta';
        subEl.textContent = 'Regístrate para comparar y elegir el mejor transporte en Cartagena.';
      } else if (n === 'recuperar') {
        titleEl.innerHTML = 'Recuperar<br>acceso';
        subEl.textContent = 'Ingresa tu correo registrado para restablecer tu contraseña.';
      } else {
        titleEl.innerHTML = '¡Bienvenido<br>de nuevo!';
        subEl.textContent = 'Inicia sesión para comparar y elegir el mejor transporte en Cartagena.';
      }
    }
    // Si la pantalla de acceso está oculta, se muestra (p. ej. al tocar "Crear cuenta" desde otro sitio)
    try { if (typeof UI !== 'undefined' && UI.goToScreen) UI.goToScreen(0, false); } catch (_) { }
    const panel = document.getElementById('tab' + n.charAt(0).toUpperCase() + n.slice(1));
    if (panel && panel.scrollIntoView) { try { panel.scrollIntoView({ block: 'nearest' }); } catch (_) { } }
    const first = panel && panel.querySelector('input');
    if (first) setTimeout(() => { try { first.focus(); } catch (_) { } }, 120);
  }

  function entrar(usuario) {
    const ses = usuario || (typeof AUTH !== 'undefined' && typeof AUTH.sesionActual === 'function' ? AUTH.sesionActual() : (typeof AUTH !== 'undefined' && AUTH.sesion ? AUTH.sesion() : null));
    if (ses && Number(ses.id_rol) === 2) {
      if (typeof ADMIN !== 'undefined' && typeof ADMIN.abrir === 'function') {
        ADMIN.abrir();
        return;
      }
    }
    if (typeof ADMIN !== 'undefined' && typeof ADMIN.ocultar === 'function') {
      ADMIN.ocultar();
    }
    if (typeof STORE !== 'undefined' && typeof STORE.limpiarHistorialEnMemoria === 'function') {
      STORE.limpiarHistorialEnMemoria();
    }
    if (typeof UI !== 'undefined' && typeof UI.limpiarHistorialDOM === 'function') {
      UI.limpiarHistorialDOM();
    }
    UI.actualizarBadgeUsuario();
    UI.limpiarUIviaje();
    UI.goToScreen(1, true);
    if (typeof sincronizarComisionActivaDesdeNube === 'function') {
      sincronizarComisionActivaDesdeNube(true).catch(() => {});
    }
    if (typeof ORIGEN_UI !== 'undefined' && typeof ORIGEN_UI.detectarUbicacionInicial === 'function') {
      ORIGEN_UI.detectarUbicacionInicial();
    }
    if (ses && ses.id_usuario && !ses.invitado && typeof UI.sincronizarHistorialDesdeAws === 'function') {
      UI.sincronizarHistorialDesdeAws(ses.id_usuario);
    }
    if (typeof MAPA !== 'undefined') setTimeout(() => { try { MAPA.invalidar(); } catch (_) { } }, 240);
  }

  async function ingresar() {
    const email = document.getElementById('aEmail').value;
    const pass = document.getElementById('aPass').value;
    const rec = document.getElementById('aRecordar').checked;
    set('authNotice', '');
    const btn = document.getElementById('authBtn');
    btn.disabled = true; btn.innerHTML = '<span>Verificando…</span>';
    let r;
    try { r = await AUTH.ingresar(email, pass, rec); }
    catch (e) { r = { ok: false, error: 'No se pudo verificar la cuenta. Inténtalo de nuevo.' }; }
    btn.disabled = false; btn.innerHTML = '<span>Iniciar sesión</span>' + SVG_ARROW_RIGHT;
    if (!r.ok) { set('authNotice', r.error, 'error'); return; }
    document.getElementById('aPass').value = '';
    set('authNotice', '');
    entrar(r.usuario);
  }

  async function registrar() {
    const nombre = (document.getElementById('rNombre').value || '').trim();
    const email = (document.getElementById('rEmail').value || '').trim();
    const pass = document.getElementById('rPass').value;
    const pass2 = document.getElementById('rPass2').value;
    set('regNotice', '');
    // Validaciones en el orden en que el usuario llena el formulario
    if (nombre.length < 2) { set('regNotice', 'Escribe tu nombre completo.', 'error'); return; }
    if (!AUTH.emailValido(email)) { set('regNotice', 'El correo no tiene un formato válido (ejemplo: nombre@correo.com).', 'error'); return; }
    if (!pass || String(pass).length < 6) { set('regNotice', 'La contraseña debe tener al menos 6 caracteres.', 'error'); return; }
    if (pass !== pass2) { set('regNotice', 'Las contraseñas no coinciden.', 'error'); return; }

    const btn = document.getElementById('regBtn');
    btn.disabled = true; btn.textContent = 'Creando cuenta…';
    let r;
    try { r = await AUTH.registrar({ nombre, email, pass }); }
    catch (e) { r = { ok: false, error: 'No se pudo crear la cuenta. Inténtalo de nuevo.' }; }
    btn.disabled = false; btn.textContent = 'Crear mi cuenta';
    if (!r.ok) {
      const existe = r.code === 'EMAIL_EXISTE' || r.code === 'EMAIL_EXISTS';
      set('regNotice', r.error + (existe ? ' <b>¿Olvidaste tu contraseña?</b>' : ''), 'error');
      return;
    }
    set('regNotice', 'Cuenta creada para <b>' + r.usuario.email + '</b>. Ya puedes ingresar.', 'success');
    document.getElementById('aEmail').value = r.usuario.email;
    document.getElementById('aPass').value = '';
    setTimeout(() => {
      tab('login'); set('authNotice', 'Cuenta creada. Escribe tu contraseña para ingresar.', 'success');
      const ap = document.getElementById('aPass'); if (ap) { try { ap.focus(); } catch (_) { } }
    }, 900);
  }

  async function solicitarCodigo() {
    const email = (document.getElementById('recEmail').value || '').trim();
    set('recNotice', '');
    if (!AUTH.emailValido(email)) { set('recNotice', 'Escribe un correo válido (ejemplo: nombre@correo.com).', 'error'); return; }
    const btn = document.getElementById('recBtn');
    if (btn) { btn.disabled = true; btn.textContent = 'Enviando código…'; }
    let r;
    try { r = await AUTH.solicitarCodigo(email); }
    catch (e) { r = { ok: false, error: 'No se pudo procesar la solicitud. Revisa tu conexión.' }; }
    if (btn) { btn.disabled = false; btn.textContent = 'Enviar código'; }
    if (!r.ok) { set('recNotice', r.error, 'error'); return; }
    const paso2 = document.getElementById('recPaso2');
    if (paso2) paso2.classList.remove('hidden');
    set('recNotice', 'Revisa tu bandeja de entrada (o carpeta de spam) e ingresa el código de 6 dígitos.', 'success');
    const codeInp = document.getElementById('recCode');
    if (codeInp) setTimeout(() => { try { codeInp.focus(); } catch (_) { } }, 120);
  }

  async function cambiarConCodigo() {
    const email = (document.getElementById('recEmail').value || '').trim();
    const codigo = (document.getElementById('recCode').value || '').trim();
    const pass = document.getElementById('recPass').value;
    const pass2 = document.getElementById('recPass2').value;
    set('recNotice', '');
    const btn = document.getElementById('recConfirmBtn');
    if (btn) { btn.disabled = true; btn.textContent = 'Actualizando…'; }
    let r;
    try { r = await AUTH.cambiarConCodigo(email, codigo, pass, pass2); }
    catch (e) { r = { ok: false, error: 'No se pudo actualizar la contraseña. Revisa tu conexión.' }; }
    if (btn) { btn.disabled = false; btn.textContent = 'Cambiar contraseña'; }
    if (!r.ok) { set('recNotice', r.error, 'error'); return; }
    ['recCode', 'recPass', 'recPass2'].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.value = '';
    });
    const paso2 = document.getElementById('recPaso2');
    if (paso2) paso2.classList.add('hidden');
    const aEmail = document.getElementById('aEmail');
    if (aEmail) aEmail.value = email.toLowerCase();
    const aPass = document.getElementById('aPass');
    if (aPass) aPass.value = '';
    const msgExito = r.mensaje || 'Contraseña actualizada correctamente. Ya puedes iniciar sesión.';
    set('recNotice', msgExito, 'success');
    tab('login');
    set('authNotice', msgExito, 'success');
  }

  let googleInicializado = false;
  let googleClientIdActivo = '';
  let googleEnProgreso = false;

  function obtenerGoogleClientId() {
    return (typeof window !== 'undefined' && typeof window.UNIX_GOOGLE_CLIENT_ID === 'string')
      ? window.UNIX_GOOGLE_CLIENT_ID.trim()
      : '';
  }

  function esAndroidNativo() {
    if (typeof AUTH !== 'undefined' && typeof AUTH.esPlataformaNativa === 'function') {
      return AUTH.esPlataformaNativa();
    }
    try {
      return !!(window.Capacitor && typeof window.Capacitor.isNativePlatform === 'function' && window.Capacitor.isNativePlatform());
    } catch (_) {
      return false;
    }
  }

  async function manejarCredencialGoogle(response) {
    if (!response || !response.credential) {
      set('googleNotice', 'No se recibió la credencial de Google. Inténtalo nuevamente.', 'error');
      return;
    }
    set('googleNotice', 'Verificando cuenta de Google…', 'info');
    let r;
    try { r = await AUTH.ingresarConGoogle(response.credential); }
    catch (e) { r = { ok: false, error: 'No se pudo iniciar sesión con Google. Inténtalo de nuevo.' }; }
    if (!r.ok) {
      set('googleNotice', r.error, 'error');
      return;
    }
    set('googleNotice', '');
    entrar(r.usuario);
  }

  function inicializarGoogle() {
    const clientId = obtenerGoogleClientId();
    const cont = document.getElementById('googleGsiContainer');
    const fallbackBtn = document.getElementById('authGoogleBtn');

    // En Android nativo (Capacitor): no usar el iframe/popup web gsi/client;
    // mantener visible el botón nativo estilizado y pre-inicializar el plugin SocialLogin.
    if (esAndroidNativo()) {
      if (cont) {
        cont.innerHTML = '';
        cont.classList.add('hidden');
      }
      if (fallbackBtn) {
        fallbackBtn.classList.remove('hidden');
      }
      if (clientId && typeof AUTH !== 'undefined' && typeof AUTH.inicializarGoogleNativo === 'function') {
        Promise.resolve(AUTH.inicializarGoogleNativo(clientId)).catch(() => { });
      }
      return true;
    }

    // En Web (PC): mantener intacto el flujo con Google Identity Services (gsi/client)
    if (!clientId) return false;
    const gsi = (typeof window !== 'undefined' && window.google && window.google.accounts && window.google.accounts.id)
      ? window.google.accounts.id
      : null;
    if (!gsi) return false;

    try {
      if (!googleInicializado || googleClientIdActivo !== clientId) {
        gsi.initialize({
          client_id: clientId,
          callback: manejarCredencialGoogle,
          auto_select: false,
          cancel_on_tap_outside: true
        });
        googleInicializado = true;
        googleClientIdActivo = clientId;
      }

      const wrap = document.getElementById('googleBtnWrap');
      if (cont && typeof gsi.renderButton === 'function') {
        const ancho = Math.min(340, Math.max(240, (wrap && wrap.clientWidth) ? wrap.clientWidth : 320));
        cont.innerHTML = '';
        gsi.renderButton(cont, {
          type: 'standard',
          theme: 'outline',
          size: 'large',
          shape: 'pill',
          text: 'continue_with',
          locale: 'es',
          width: ancho
        });
        if (cont.childElementCount > 0) {
          cont.classList.remove('hidden');
          if (fallbackBtn) fallbackBtn.classList.add('hidden');
        }
      }
      return true;
    } catch (_) {
      return false;
    }
  }

  async function google() {
    if (googleEnProgreso) return;
    set('googleNotice', '');
    const clientId = obtenerGoogleClientId();
    if (!clientId) {
      set('googleNotice', 'El acceso con Google no está configurado en esta instalación. Inicia sesión con tu correo y contraseña.', 'error');
      return;
    }
    if (typeof navigator !== 'undefined' && navigator.onLine === false) {
      set('googleNotice', 'Sin conexión a internet. Conéctate para continuar con Google o usa tu correo y contraseña.', 'error');
      return;
    }

    // Flujo nativo en Android APK con @capgo/capacitor-social-login (Credential Manager)
    if (esAndroidNativo()) {
      const btn = document.getElementById('authGoogleBtn');
      const labelSpan = btn ? btn.querySelector('span') : null;
      const textoOriginal = labelSpan ? labelSpan.textContent : 'Continuar con Google';
      googleEnProgreso = true;
      if (btn) btn.disabled = true;
      if (labelSpan) labelSpan.textContent = 'Conectando con Google…';
      set('googleNotice', 'Abriendo selector de cuentas de Google…', 'info');

      let r;
      try {
        r = await AUTH.loginGoogleNativo();
      } catch (e) {
        r = { ok: false, error: (e && e.message) || 'No se pudo iniciar sesión con Google. Inténtalo de nuevo.' };
      } finally {
        googleEnProgreso = false;
        if (btn) btn.disabled = false;
        if (labelSpan) labelSpan.textContent = textoOriginal;
      }

      if (!r || !r.ok) {
        set('googleNotice', (r && r.error) || 'No se pudo iniciar sesión con Google.', 'error');
        return;
      }
      set('googleNotice', '');
      entrar(r.usuario);
      return;
    }

    // Flujo Web (PC) con gsi/client
    const gsi = (typeof window !== 'undefined' && window.google && window.google.accounts && window.google.accounts.id)
      ? window.google.accounts.id
      : null;
    if (!gsi) {
      set('googleNotice', 'No se pudo cargar el servicio de Google. Verifica tu conexión a internet o inicia sesión con tu correo y contraseña.', 'error');
      return;
    }
    inicializarGoogle();
    if (typeof gsi.prompt === 'function') {
      try {
        gsi.prompt(notification => {
          if (notification && ((typeof notification.isNotDisplayed === 'function' && notification.isNotDisplayed()) ||
            (typeof notification.isSkippedMoment === 'function' && notification.isSkippedMoment()))) {
            set('googleNotice', 'Usa el botón oficial de Google o inicia sesión con tu correo y contraseña.', 'info');
          }
        });
        return;
      } catch (_) { }
    }
    set('googleNotice', 'No se pudo iniciar el selector de Google. Inicia sesión con tu correo y contraseña.', 'error');
  }

  function entrarInvitado() {
    const u = AUTH.invitado();
    entrar(u);
  }

  function limpiarFormularioLogin() {
    ['aEmail', 'aPass', 'rNombre', 'rEmail', 'rPass', 'rPass2', 'recEmail', 'recCode', 'recPass', 'recPass2'].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.value = '';
    });
    ['authNotice', 'regNotice', 'recNotice', 'googleNotice'].forEach(id => set(id, ''));
    const vb = document.getElementById('viajeBody');
    if (vb) vb.innerHTML = '';
    const lt = document.getElementById('lastTripBox');
    if (lt) lt.classList.add('hidden');
    if (typeof UI !== 'undefined' && typeof UI.limpiarHistorialDOM === 'function') {
      UI.limpiarHistorialDOM();
    }
  }

  function salir() {
    AUTH.cerrarSesion();
    if (typeof ADMIN !== 'undefined' && typeof ADMIN.ocultar === 'function') {
      ADMIN.ocultar();
    }
    UI.cerrarCuenta();
    ['cuentaOverlay', 'pickerOverlay', 'origenOverlay', 'cancelOverlay', 'masInfoOverlay'].forEach(id => UI.ocultar(id));
    document.body.classList.remove('auth-ok', 'admin-mode');
    resetTripState();
    UI.limpiarUIviaje();
    limpiarFormularioLogin();
    UI.actualizarBadgeUsuario();
    tab('login');
    UI.goToScreen(0, true);
  }

  async function borrarCuenta() {
    if (window.confirm && !window.confirm('¿Desactivar tu cuenta y cerrar la sesión en este dispositivo?')) return;
    const btn = document.getElementById('btnDeleteAccount');
    if (btn) btn.disabled = true;
    let res = { ok: false, error: 'No se pudo eliminar tu cuenta.' };
    try {
      res = await AUTH.eliminarCuenta();
    } catch (err) {
      res = { ok: false, error: (err && err.message) || 'No se pudo eliminar tu cuenta.' };
    } finally {
      if (btn) btn.disabled = false;
    }
    if (!res || !res.ok) {
      set('perfilNotice', (res && res.error) || 'No se pudo inactivar tu cuenta. Verifica tu conexión.', 'error');
      return;
    }
    if (typeof ADMIN !== 'undefined' && typeof ADMIN.ocultar === 'function') {
      ADMIN.ocultar();
    }
    UI.cerrarCuenta();
    ['cuentaOverlay', 'pickerOverlay', 'origenOverlay', 'cancelOverlay', 'masInfoOverlay'].forEach(id => UI.ocultar(id));
    document.body.classList.remove('auth-ok', 'admin-mode');
    resetTripState();
    UI.limpiarUIviaje();
    limpiarFormularioLogin();
    UI.actualizarBadgeUsuario();
    tab('login');
    UI.goToScreen(0, true);
    set('authNotice', 'Tu cuenta ha sido desactivada correctamente.', 'success');
  }

  return { tab, ingresar, registrar, solicitarCodigo, cambiarConCodigo, google, inicializarGoogle, manejarCredencialGoogle, entrarInvitado, salir, borrarCuenta, eliminarCuenta: borrarCuenta, entrar, togglePass };
})();

/* Las pestañas se atienden por delegación desde el documento: si algo falla
   al cargar datos, el botón «Crear cuenta» sigue abriendo su sección. */
document.addEventListener('click', ev => {
  const b = ev.target.closest ? ev.target.closest('#authTabs .tab') : null;
  if (!b || !b.dataset || !b.dataset.tab) return;
  ev.preventDefault();
  const fn = (window.AUTH_UI && window.AUTH_UI.tab) || null;
  if (fn) fn(b.dataset.tab);
}, true);

try { window.AUTH_UI = AUTH_UI; } catch (_) { }

document.addEventListener('DOMContentLoaded', async () => {
  // 1) Datos: destinos + tarifas
  let n = 0;
  try { n = await cargarDestinos(); } catch (e) { console.warn('Destinos:', e); }
  try { UI.renderFrecuentes(); } catch (_) { }

  // 2) Pestañas de autenticación y Google Identity Services
  try { AUTH_UI.tab('login'); } catch (_) { }
  try {
    if (!AUTH_UI.inicializarGoogle() && window.UNIX_GOOGLE_CLIENT_ID) {
      let intentosGsi = 0;
      const gsiTimer = setInterval(() => {
        intentosGsi++;
        if (AUTH_UI.inicializarGoogle() || intentosGsi >= 12) {
          clearInterval(gsiTimer);
        }
      }, 500);
    }
  } catch (_) { }

  // 4) Sincronizar tasa de comisión activa desde la nube y recuperar datos persistidos
  try {
    if (window.apiService && typeof window.apiService.onUnauthorized === 'function') {
      window.apiService.onUnauthorized(() => {
        const sActiva = (typeof AUTH !== 'undefined' && typeof AUTH.sesionActual === 'function')
          ? AUTH.sesionActual()
          : null;
        if (sActiva && !sActiva.invitado) {
          AUTH_UI.salir();
          UI.setNotice('authNotice', 'Tu sesión ha expirado. Inicia sesión nuevamente.', 'error');
        }
      });
    }
  } catch (_) { }
  try {
    if (typeof sincronizarComisionActivaDesdeNube === 'function') {
      await sincronizarComisionActivaDesdeNube(true);
    }
  } catch (_) { }
  try { await AUTH.hidratar(); } catch (_) { }
  try { await hidratarPersistencia(); } catch (_) { }

  // 5) Sesión existente → validar que tenga JWT o forzar re-autenticación limpia
  let s = AUTH.sesionActual();
  if (s && !s.invitado && !String(s.access_token || '').trim()) {
    try { AUTH.cerrarSesion(); } catch (_) { }
    s = null;
  }
  if (s && s.access_token && window.apiService && typeof window.apiService.setToken === 'function') {
    window.apiService.setToken(s.access_token);
  }
  UI.actualizarBadgeUsuario();
  if (s && Number(s.id_rol) === 2 && typeof ADMIN !== 'undefined' && typeof ADMIN.abrir === 'function') {
    ADMIN.abrir();
  } else if (s && (s.nombre || s.email || s.invitado)) {
    UI.limpiarUIviaje();
    UI.goToScreen(1, true);
    if (typeof ORIGEN_UI !== 'undefined' && typeof ORIGEN_UI.detectarUbicacionInicial === 'function') {
      ORIGEN_UI.detectarUbicacionInicial();
    }
    if (s.id_usuario && !s.invitado && typeof UI.sincronizarHistorialDesdeAws === 'function') {
      UI.sincronizarHistorialDesdeAws(s.id_usuario);
    }
  } else {
    if (typeof STORE !== 'undefined' && typeof STORE.limpiarHistorialEnMemoria === 'function') {
      STORE.limpiarHistorialEnMemoria();
    }
    if (typeof UI !== 'undefined' && typeof UI.limpiarHistorialDOM === 'function') {
      UI.limpiarHistorialDOM();
    }
    UI.goToScreen(0, true);
  }

  // 6) Selector de vehículo inicial
  if (document.getElementById('btnMoto')) document.getElementById('btnMoto').classList.add('active');

  // 7) Mapa base de la pantalla principal
  if (typeof MAPA !== 'undefined' && MAPA.disponible) {
    setTimeout(() => { try { MAPA.invalidar(); } catch (_) { } }, 320);
  }

  // 8) Botón Atrás de Android
  const onBack = () => UI.atras();
  document.addEventListener('backbutton', onBack, false);
  if (window.Capacitor && Capacitor.Plugins && Capacitor.Plugins.App) {
    try { Capacitor.Plugins.App.addListener('backButton', onBack); } catch (_) { }
  }
  document.body.classList.add('nativo');

  // 9) Aviso de datos cargados
  const sub = document.getElementById('destinoSub');
  if (sub && n) sub.textContent = n + ' lugares · barrios, hoteles, clínicas, centros comerciales…';

  // 10) Errores no controlados visibles en consola
  window.addEventListener('unhandledrejection', ev => { console.error('Promesa rechazada:', ev.reason); });
});

// Pausa/reanudación: el WebView conserva el estado y los mapas se recalculan
document.addEventListener('visibilitychange', () => {
  if (!document.hidden && typeof MAPA !== 'undefined') { try { MAPA.invalidar(); } catch (_) { } }
});
