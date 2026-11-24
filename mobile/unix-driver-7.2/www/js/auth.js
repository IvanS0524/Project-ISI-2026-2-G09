'use strict';
/* ============================================================
   UniX Driver · Autenticación conectada a AWS EC2 + RDS
   ------------------------------------------------------------
   - Consume el backend FastAPI en AWS mediante `apiService`
     (POST /usuarios/registro y POST /usuarios/login).
   - Almacena id_usuario de PostgreSQL en la sesión activa.
   - Conserva copia y respaldo local (SHA-256) si no hay red.
   ============================================================ */

const AUTH = (() => {
  const K_USERS = 'unixdriver.users.v2';
  const K_SES = 'unixdriver.sesion.v2';
  const K_RESET = 'unixdriver.reset.v2';

  const leer = (k, def) => { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : def; } catch (_) { return def; } };
  const escribir = (k, v) => {
    try { localStorage.setItem(k, JSON.stringify(v)); } catch (_) { }
    try { if (typeof STORE !== 'undefined') STORE.setJSON(k, v); } catch (_) { }
  };
  const borrar = k => {
    try { localStorage.removeItem(k); } catch (_) { }
    try { if (typeof STORE !== 'undefined') STORE.remove(k); } catch (_) { }
  };

  /** Reconstruye cuentas y sesión desde el almacenamiento nativo. */
  async function hidratar() {
    if (typeof STORE === 'undefined') return false;
    try {
      if (!localStorage.getItem(K_SES)) {
        const s = await STORE.getJSON(K_SES, null);
        if (s) localStorage.setItem(K_SES, JSON.stringify(s));
      }
      if (!localStorage.getItem(K_USERS)) {
        const u = await STORE.getJSON(K_USERS, null);
        if (Array.isArray(u) && u.length) localStorage.setItem(K_USERS, JSON.stringify(u));
      }
    } catch (_) { return false; }
    return true;
  }

  const mail = e => String(e || '').trim().toLowerCase();
  const emailValido = e => /^[^\s@]+@[^\s@]+\.[a-z]{2,}$/i.test(mail(e));

  function hash(pass, salt) {
    const txt = salt + '|' + pass;
    if (window.crypto && crypto.subtle && crypto.subtle.digest && window.TextEncoder) {
      return crypto.subtle.digest('SHA-256', new TextEncoder().encode(txt)).then(buf => {
        let h = '';
        new Uint8Array(buf).forEach(b => { h += b.toString(16).padStart(2, '0'); });
        return 'sha256:' + h;
      }).catch(() => 'djb2:' + djb2(txt));
    }
    return Promise.resolve('djb2:' + djb2(txt));
  }
  function djb2(t) { let h = 5381; for (let i = 0; i < t.length; i++) h = ((h << 5) + h + t.charCodeAt(i)) >>> 0; return h.toString(16); }
  const salt = () => Math.random().toString(36).slice(2, 10) + Date.now().toString(36);

  const usuarios = () => leer(K_USERS, []);
  const buscar = e => usuarios().find(u => u.email === mail(e)) || null;

  /* ============ Llamada auxiliar al Backend FastAPI vía apiService ============ */
  async function peticionBackend(ruta, metodo = 'GET', cuerpo = null, timeoutMs = 7000) {
    if (typeof window !== 'undefined' && window.apiService && typeof window.apiService.peticion === 'function') {
      return window.apiService.peticion(ruta, { method: metodo, body: cuerpo, timeoutMs });
    }
    const baseUrl = (window.UNIX_API_URL || 'http://localhost:8000').replace(/\/+$/, '');
    const ctrl = typeof AbortController !== 'undefined' ? new AbortController() : null;
    const timer = ctrl ? setTimeout(() => ctrl.abort(), timeoutMs) : null;
    try {
      const opciones = {
        method: metodo,
        headers: { 'Content-Type': 'application/json' }
      };
      if (cuerpo) opciones.body = JSON.stringify(cuerpo);
      if (ctrl) opciones.signal = ctrl.signal;
      const resp = await fetch(baseUrl + ruta, opciones);
      let data = null;
      try { data = await resp.json(); } catch (_) { }
      return { ok: resp.ok, status: resp.status, data };
    } catch (_) {
      return { ok: false, status: 0, redError: true, data: null };
    } finally {
      if (timer) clearTimeout(timer);
    }
  }

  async function registrar({ nombre, email, pass }) {
    if (!nombre || nombre.trim().length < 2) return { ok: false, code: 'NOMBRE_INVALIDO', error: 'Escribe tu nombre.' };
    if (!emailValido(email)) return { ok: false, code: 'EMAIL_INVALIDO', error: 'El correo no tiene un formato válido.' };
    if (!pass || String(pass).length < 6) return { ok: false, code: 'PASS_CORTA', error: 'La contraseña debe tener al menos 6 caracteres.' };

    // Registro estricto en AWS EC2 + RDS (POST /usuarios/registro)
    const api = await peticionBackend('/usuarios/registro', 'POST', {
      nombre: nombre.trim(),
      correo: mail(email),
      contrasena: String(pass),
      id_rol: 1
    });

    if (api.redError || !api.status) {
      return { ok: false, code: 'NETWORK_ERROR', error: 'No se pudo conectar con el servidor de UniX Driver. Verifica tu conexión e inténtalo de nuevo.' };
    }

    if (api.ok && api.data && typeof api.data.id_usuario === 'number') {
      limpiarEstadoHistorialEnSesion();
      const u = await guardarLocal(api.data.nombre || nombre, email, pass, api.data.id_usuario, 'aws_rds');
      return {
        ok: true,
        nube: true,
        usuario: { id_usuario: u.id_usuario, email: u.email, nombre: u.nombre }
      };
    }

    // Si el servidor respondió un error de negocio (ej. 400 Correo ya registrado)
    if (api.status >= 400 && api.status < 500) {
      const detalle = (api.data && api.data.detail)
        ? (typeof api.data.detail === 'string' ? api.data.detail : 'Datos inválidos para el registro.')
        : 'Ya existe una cuenta con ese correo en el servidor.';
      return { ok: false, code: 'EMAIL_EXISTE', error: detalle };
    }

    return { ok: false, code: 'NETWORK_ERROR', error: 'No se pudo conectar con el servidor de UniX Driver. Verifica tu conexión e inténtalo de nuevo.' };
  }

  function extraerDetalleBackend(api, respaldo) {
    if (api && api.data && api.data.detail) {
      if (typeof api.data.detail === 'string' && api.data.detail.trim()) {
        return api.data.detail.trim();
      }
      if (Array.isArray(api.data.detail) && api.data.detail[0] && api.data.detail[0].msg) {
        return String(api.data.detail[0].msg);
      }
    }
    return respaldo;
  }

  async function ingresar(email, pass, recordar) {
    if (!emailValido(email)) return { ok: false, code: 'EMAIL_INVALIDO', error: 'El correo no tiene un formato válido.' };
    if (!pass) return { ok: false, code: 'PASS_VACIA', error: 'Escribe tu contraseña.' };

    // Login estricto (POST /usuarios/login)
    const api = await peticionBackend('/usuarios/login', 'POST', {
      correo: mail(email),
      contrasena: String(pass)
    });

    if (api.redError || !api.status) {
      return { ok: false, code: 'NETWORK_ERROR', error: 'No se pudo conectar con el servidor de UniX Driver. Verifica tu conexión e inténtalo de nuevo.' };
    }

    if (api.ok && api.data && typeof api.data.id_usuario === 'number') {
      const idRol = Number(
        api.data.id_rol != null
          ? api.data.id_rol
          : (api.data.rol && api.data.rol.id_rol != null ? api.data.rol.id_rol : 1)
      );
      const estadoUsr = String(api.data.estado || 'ACTIVO').toUpperCase();
      await guardarLocal(api.data.nombre, email, pass, api.data.id_usuario, 'aws_rds', idRol, estadoUsr);
      const sesionObj = guardarSesionDesdeBackend(api.data, recordar, 'aws_rds');
      return { ok: true, usuario: sesionObj };
    }

    // Mostrar exactamente el detail devuelto por el backend para 401, 403, 404 y otros 4xx
    if (api.status === 401 || api.status === 403) {
      return {
        ok: false,
        code: api.status === 403 ? 'CUENTA_BLOQUEADA' : 'PASS_INCORRECTA',
        error: extraerDetalleBackend(api, 'Correo o contraseña incorrectos.')
      };
    }

    if (api.status === 404) {
      return {
        ok: false,
        code: 'NO_EXISTE',
        error: extraerDetalleBackend(api, 'No existe ninguna cuenta registrada con ese correo electrónico.')
      };
    }

    if (api.status >= 400 && api.status < 500) {
      return {
        ok: false,
        code: 'LOGIN_ERROR',
        error: extraerDetalleBackend(api, 'No se pudo iniciar sesión. Verifica tus datos.')
      };
    }

    return { ok: false, code: 'NETWORK_ERROR', error: 'No se pudo conectar con el servidor de UniX Driver. Verifica tu conexión e inténtalo de nuevo.' };
  }

  function guardarSesionDesdeBackend(usuarioApi, recordar = true, origen = 'aws_rds') {
    limpiarEstadoHistorialEnSesion();
    const idRol = Number(
      usuarioApi.id_rol != null
        ? usuarioApi.id_rol
        : (usuarioApi.rol && usuarioApi.rol.id_rol != null ? usuarioApi.rol.id_rol : 1)
    );
    const estadoUsr = String(usuarioApi.estado || 'ACTIVO').toUpperCase();
    const correoUsr = mail(usuarioApi.correo || usuarioApi.email);
    const nombreUsr = (usuarioApi.nombre || '').trim() || (correoUsr ? correoUsr.split('@')[0] : 'Usuario');
    const sesionObj = {
      id_usuario: usuarioApi.id_usuario,
      id_rol: idRol,
      estado: estadoUsr,
      email: correoUsr,
      correo: correoUsr,
      nombre: nombreUsr,
      telefono: usuarioApi.telefono || '',
      fecha_nacimiento: usuarioApi.fecha_nacimiento ? String(usuarioApi.fecha_nacimiento).slice(0, 10) : '',
      desde: usuarioApi.fecha_registro || new Date().toISOString(),
      recordar: !!recordar,
      origen
    };
    escribir(K_SES, sesionObj);
    if (Number(idRol) !== 2 && typeof UI !== 'undefined' && typeof UI.sincronizarHistorialDesdeAws === 'function') {
      UI.sincronizarHistorialDesdeAws(sesionObj.id_usuario);
    }
    return sesionObj;
  }

  let socialLoginInitClientId = '';

  function esPlataformaNativa() {
    try {
      return !!(
        typeof window !== 'undefined' &&
        window.Capacitor &&
        typeof window.Capacitor.isNativePlatform === 'function' &&
        window.Capacitor.isNativePlatform()
      );
    } catch (_) {
      return false;
    }
  }

  function obtenerPluginSocialLogin() {
    try {
      if (typeof window !== 'undefined' && window.Capacitor && window.Capacitor.Plugins && window.Capacitor.Plugins.SocialLogin) {
        return window.Capacitor.Plugins.SocialLogin;
      }
      if (typeof window !== 'undefined' && window.SocialLogin) {
        return window.SocialLogin;
      }
    } catch (_) { }
    return null;
  }

  async function inicializarGoogleNativo(clientId) {
    const cid = String(clientId || (typeof window !== 'undefined' ? window.UNIX_GOOGLE_CLIENT_ID : '') || '').trim();
    if (!cid) return false;
    const plugin = obtenerPluginSocialLogin();
    if (!plugin || typeof plugin.initialize !== 'function') return false;
    if (socialLoginInitClientId === cid) return true;
    await plugin.initialize({
      google: {
        webClientId: cid,
        mode: 'online'
      }
    });
    socialLoginInitClientId = cid;
    return true;
  }

  async function loginGoogleNativo() {
    const clientId = (typeof window !== 'undefined' && typeof window.UNIX_GOOGLE_CLIENT_ID === 'string')
      ? window.UNIX_GOOGLE_CLIENT_ID.trim()
      : '';
    if (!clientId) {
      return {
        ok: false,
        code: 'GOOGLE_NO_CONFIGURADO',
        error: 'El acceso con Google no está configurado en esta instalación. Inicia sesión con tu correo y contraseña.'
      };
    }

    const plugin = obtenerPluginSocialLogin();
    if (!plugin || typeof plugin.initialize !== 'function' || typeof plugin.login !== 'function') {
      return {
        ok: false,
        code: 'GOOGLE_PLUGIN_NO_DISPONIBLE',
        error: 'El servicio nativo de Google Sign-In no está disponible en este dispositivo. Inicia sesión con tu correo y contraseña.'
      };
    }

    try {
      await inicializarGoogleNativo(clientId);
      const res = await plugin.login({
        provider: 'google',
        options: {
          scopes: ['email', 'profile']
        }
      });
      const idToken = String(
        (res && res.result && res.result.idToken) ||
        (res && res.idToken) ||
        ''
      ).trim();

      if (!idToken) {
        return {
          ok: false,
          code: 'GOOGLE_SIN_TOKEN',
          error: 'Google no devolvió un token de identidad válido. Inténtalo de nuevo.'
        };
      }

      return await ingresarConGoogle(idToken);
    } catch (err) {
      const msg = String((err && err.message) || err || '').trim();
      if (/cancel|canceled|cancelled|dismiss|abort|user_canceled|12501/i.test(msg)) {
        return {
          ok: false,
          code: 'GOOGLE_CANCELADO',
          error: 'Inicio de sesión con Google cancelado.'
        };
      }
      if (/no credential|no google account|nocredentialexception/i.test(msg)) {
        return {
          ok: false,
          code: 'GOOGLE_SIN_CUENTA',
          error: 'No se encontró una cuenta de Google activa en el dispositivo. Verifica tus cuentas en Android o usa tu correo y contraseña.'
        };
      }
      return {
        ok: false,
        code: 'GOOGLE_ERROR',
        error: msg || 'No se pudo iniciar sesión con Google. Inténtalo de nuevo.'
      };
    }
  }

  async function ingresarConGoogle(idToken) {
    const token = String(idToken || '').trim();
    if (token.length < 20) {
      return { ok: false, code: 'GOOGLE_TOKEN_INVALIDO', error: 'No se recibió una credencial válida de Google.' };
    }
    try {
      let usuarioApi = null;
      if (typeof window !== 'undefined' && window.apiService && typeof window.apiService.loginConGoogle === 'function') {
        usuarioApi = await window.apiService.loginConGoogle(token);
      } else {
        const api = await peticionBackend('/usuarios/auth/google', 'POST', { id_token: token }, 10000);
        if (!api.ok || !api.data) {
          throw new Error((api.data && api.data.detail) || 'No se pudo iniciar sesión con Google.');
        }
        usuarioApi = api.data;
      }
      if (!usuarioApi || typeof usuarioApi.id_usuario !== 'number') {
        return { ok: false, code: 'GOOGLE_RESPUESTA_INVALIDA', error: 'El servidor no devolvió una sesión válida.' };
      }
      const sesionObj = guardarSesionDesdeBackend(usuarioApi, true, 'google_oauth');
      return { ok: true, usuario: sesionObj };
    } catch (err) {
      return {
        ok: false,
        code: 'GOOGLE_ERROR',
        error: (err && err.message) ? err.message : 'No se pudo iniciar sesión con Google. Inténtalo de nuevo.'
      };
    }
  }

  function limpiarEstadoHistorialEnSesion() {
    try {
      if (typeof STORE !== 'undefined' && typeof STORE.limpiarHistorialEnMemoria === 'function') {
        STORE.limpiarHistorialEnMemoria();
      } else if (typeof limpiarHistorialEnMemoria === 'function') {
        limpiarHistorialEnMemoria();
      }
    } catch (_) { }
    try {
      if (typeof UI !== 'undefined' && typeof UI.limpiarHistorialDOM === 'function') {
        UI.limpiarHistorialDOM();
      } else if (typeof document !== 'undefined') {
        const hl = document.getElementById('histList');
        if (hl) hl.innerHTML = '';
        const hk = document.getElementById('histKpis');
        if (hk) hk.innerHTML = '';
        const lt = document.getElementById('lastTripBox');
        if (lt) lt.classList.add('hidden');
        const vj = document.getElementById('cuentaViajes');
        if (vj) vj.textContent = '0';
      }
    } catch (_) { }
  }

  function sesion() { return leer(K_SES, null); }
  function sesionActual() { return sesion(); }
  function cerrarSesion() {
    const s = sesion();
    borrar(K_SES);
    limpiarEstadoHistorialEnSesion();
    if (s && s.origen === 'google_oauth' && esPlataformaNativa()) {
      try {
        const plugin = obtenerPluginSocialLogin();
        if (plugin && typeof plugin.logout === 'function' && socialLoginInitClientId) {
          Promise.resolve(plugin.logout({ provider: 'google' })).catch(() => { });
        }
      } catch (_) { }
    }
  }
  function salir() { cerrarSesion(); }
  function actualizarSesion(cambios = {}) {
    const s = sesion();
    if (!s) return null;
    const nueva = Object.assign({}, s, {
      nombre: cambios.nombre != null ? String(cambios.nombre).trim() : s.nombre,
      telefono: cambios.telefono !== undefined ? (cambios.telefono || '') : (s.telefono || ''),
      fecha_nacimiento: cambios.fecha_nacimiento !== undefined ? (cambios.fecha_nacimiento ? String(cambios.fecha_nacimiento).slice(0, 10) : '') : (s.fecha_nacimiento || ''),
      desde: cambios.fecha_registro ? String(cambios.fecha_registro) : s.desde,
      id_rol: cambios.id_rol != null ? Number(cambios.id_rol) : (s.id_rol || 1),
      estado: cambios.estado ? String(cambios.estado).toUpperCase() : (s.estado || 'ACTIVO')
    });
    escribir(K_SES, nueva);
    if (nueva.email) {
      const lista = usuarios().map(u => u.email === mail(nueva.email) ? Object.assign({}, u, {
        nombre: nueva.nombre,
        telefono: nueva.telefono,
        fecha_nacimiento: nueva.fecha_nacimiento
      }) : u);
      escribir(K_USERS, lista);
    }
    return nueva;
  }
  function invitado() {
    limpiarEstadoHistorialEnSesion();
    escribir(K_SES, { id_usuario: null, email: null, nombre: 'Invitado', invitado: true, desde: new Date().toISOString(), recordar: false });
    return { id_usuario: null, nombre: 'Invitado', email: null, invitado: true };
  }

  async function solicitarCodigo(email) {
    if (!emailValido(email)) {
      return { ok: false, code: 'EMAIL_INVALIDO', error: 'Escribe un correo válido, por ejemplo nombre@correo.com.' };
    }
    borrar(K_RESET);
    try {
      let data = null;
      if (typeof window !== 'undefined' && window.apiService && typeof window.apiService.solicitarRecuperacion === 'function') {
        data = await window.apiService.solicitarRecuperacion(mail(email));
      } else {
        const api = await peticionBackend('/usuarios/recuperar/solicitar', 'POST', { correo: mail(email) }, 12000);
        if (!api.ok) {
          throw new Error(extraerDetalleBackend(api, 'No se pudo enviar el código de recuperación.'));
        }
        data = api.data;
      }
      return {
        ok: true,
        enviado: true,
        mensaje: (data && data.mensaje)
          ? 'Revisa tu bandeja de entrada (o carpeta de spam) e ingresa el código de 6 dígitos.'
          : 'Revisa tu bandeja de entrada (o carpeta de spam) e ingresa el código de 6 dígitos.'
      };
    } catch (err) {
      return {
        ok: false,
        code: 'RECUPERACION_ERROR',
        error: (err && err.message) ? err.message : 'No se pudo enviar el código de recuperación. Inténtalo nuevamente.'
      };
    }
  }

  async function cambiarConCodigo(email, codigo, pass, pass2) {
    if (!emailValido(email)) {
      return { ok: false, code: 'EMAIL_INVALIDO', error: 'Escribe un correo válido.' };
    }
    const codigoLimpio = String(codigo || '').trim();
    if (!/^\d{6}$/.test(codigoLimpio)) {
      return { ok: false, code: 'CODIGO_INVALIDO', error: 'Ingresa el código de 6 dígitos enviado a tu correo.' };
    }
    if (!pass || String(pass).length < 6) {
      return { ok: false, code: 'PASS_CORTA', error: 'La contraseña debe tener al menos 6 caracteres.' };
    }
    if (pass !== pass2) {
      return { ok: false, code: 'PASS_DISTINTA', error: 'Las contraseñas no coinciden.' };
    }
    borrar(K_RESET);
    try {
      let data = null;
      if (typeof window !== 'undefined' && window.apiService && typeof window.apiService.confirmarRecuperacion === 'function') {
        data = await window.apiService.confirmarRecuperacion(mail(email), codigoLimpio, String(pass));
      } else {
        const api = await peticionBackend('/usuarios/recuperar/confirmar', 'POST', {
          correo: mail(email),
          codigo: codigoLimpio,
          nueva_contrasena: String(pass)
        }, 10000);
        if (!api.ok) {
          throw new Error(extraerDetalleBackend(api, 'No se pudo actualizar la contraseña.'));
        }
        data = api.data;
      }
      return {
        ok: true,
        mensaje: (data && data.mensaje) || 'Contraseña actualizada correctamente. Ya puedes iniciar sesión.'
      };
    } catch (err) {
      return {
        ok: false,
        code: 'RECUPERACION_ERROR',
        error: (err && err.message) ? err.message : 'No se pudo actualizar la contraseña. Verifica el código e inténtalo de nuevo.'
      };
    }
  }

  /* Guarda la cuenta también en el dispositivo: permite ingresar sin conexión. */
  async function guardarLocal(nombre, email, pass, idUsuario = 1, origen = 'aws_rds', idRol = 1, estado = 'ACTIVO') {
    const s = salt();
    const u = {
      id_usuario: idUsuario || 1,
      id_rol: Number(idRol) || 1,
      estado: String(estado || 'ACTIVO').toUpperCase(),
      email: mail(email),
      nombre: (nombre || '').trim() || mail(email).split('@')[0],
      salt: s,
      hash: await hash(pass, s),
      creado: new Date().toISOString(),
      origen
    };
    const lista = usuarios().filter(x => x.email !== u.email);
    lista.push(u);
    escribir(K_USERS, lista);
    return u;
  }

  function google() {
    const clientId = (typeof window !== 'undefined' && typeof window.UNIX_GOOGLE_CLIENT_ID === 'string')
      ? window.UNIX_GOOGLE_CLIENT_ID.trim()
      : '';
    if (!clientId) {
      return {
        ok: false,
        code: 'GOOGLE_NO_CONFIGURADO',
        error: 'El acceso con Google no está configurado en esta instalación. Inicia sesión con tu correo y contraseña.'
      };
    }
    return {
      ok: false,
      code: 'GOOGLE_NO_DISPONIBLE',
      error: 'No se pudo conectar con Google. Verifica tu conexión a internet o inicia sesión con tu correo y contraseña.'
    };
  }

  function eliminarCuenta() {
    const s = sesion();
    if (!s || !s.email) { salir(); return { ok: true }; }
    escribir(K_USERS, usuarios().filter(u => u.email !== s.email));
    salir();
    return { ok: true };
  }

  return {
    registrar, ingresar, ingresarConGoogle, loginGoogleNativo, inicializarGoogleNativo, esPlataformaNativa,
    sesion, sesionActual, salir, cerrarSesion, actualizarSesion, invitado, solicitarCodigo, cambiarConCodigo, google,
    eliminarCuenta, emailValido, hidratar,
    get nubeActiva() { return false; },
    get awsActivo() { return true; }
  };
})();
