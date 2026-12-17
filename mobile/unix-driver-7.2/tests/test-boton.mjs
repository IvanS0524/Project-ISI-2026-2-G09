import { JSDOM, VirtualConsole } from 'jsdom';
import fs from 'fs';
import { fileURLToPath } from 'url';
const www = fileURLToPath(new URL('../www', import.meta.url)).replace(/\/+$/, '');
const vc = new VirtualConsole(); const errs = [];
vc.on('jsdomError', e => { const m = String(e.message || e);
  if (!/getContext|not implemented|Could not parse CSS|canvas|Could not load|Viewport/i.test(m)) errs.push(m); });
const dom = new JSDOM(fs.readFileSync(www + '/index.html', 'utf8'),
  { runScripts: 'dangerously', url: 'http://localhost/', virtualConsole: vc, pretendToBeVisual: true });
const w = dom.window, d = w.document;
const L = () => { const o = { setView(){return o}, fitBounds(){return o}, addLayer(){return o}, removeLayer(){return o}, remove(){}, on(){return o}, invalidateSize(){return o} }; return o; };
w.L = { map: L, tileLayer: () => ({ addTo(){return this}, on(){return this} }), marker: () => ({ addTo(){return this}, bindPopup(){return this}, setLatLng(){return this} }),
  polyline: () => ({ addTo(){return this} }), latLngBounds: () => ({}), divIcon: () => ({}), icon: () => ({}) };
const dbUsuarios = new Map();
let seqUsuario = 1;
// Pre-sembrar administrador en memoria (id_rol = 2)
dbUsuarios.set('jorge.herrera@unixdriver.com', {
  id_usuario: 99,
  nombre: 'Jorge Herrera',
  correo: 'jorge.herrera@unixdriver.com',
  contrasena: 'admin123',
  id_rol: 2,
  estado: 'ACTIVO'
});
let configComisionHist = [
  { id_configuracion: 1, porcentaje: 10, fecha_inicio: '2026-10-01T00:00:00', estado: 'ACTIVA', id_administrador: 99 }
];
const mockViajes = [
  {
    id_viaje: 101,
    estado: 'COMPLETADO',
    precio_final: 12000,
    fecha_hora_inicio: '2026-11-16T14:20:00',
    oferta: {
      precio_estimado: 12000,
      plataforma: { nombre: 'Uber' },
      busqueda: { origen: 'Manga', destino: 'Bocagrande', id_usuario: 1 }
    }
  },
  {
    id_viaje: 102,
    estado: 'CANCELADO',
    precio_final: 0,
    fecha_hora_inicio: '2026-11-17T09:10:00',
    oferta: {
      precio_estimado: 8500,
      plataforma: { nombre: 'DiDi' },
      busqueda: { origen: 'Centro', destino: 'Crespo', id_usuario: 1 }
    }
  }
];
const patchViajesLog = [];
let simularFalloPago = false;
let forzarComisionesAnuladas = false;
let forzar401EnHistorial = false;
let forzar409Solicitar = false;
const authHeadersVistos = [];
w.fetch = async (url, opts = {}) => {
  const u = String(url);
  const authHdr = (opts && opts.headers && (opts.headers.Authorization || opts.headers.authorization)) || null;
  if (authHdr) authHeadersVistos.push({ url: u, auth: authHdr });
  if (u.includes('router.project-osrm.org')) {
    return {
      ok: true,
      status: 200,
      json: async () => ({
        code: 'Ok',
        routes: [{ distance: 4200, duration: 540, geometry: { type: 'LineString', coordinates: [[-75.5, 10.4], [-75.53, 10.42]] } }]
      })
    };
  }
  if (u.endsWith('/busquedas/') && (opts.method || 'GET').toUpperCase() === 'POST') {
    return {
      ok: true,
      status: 200,
      json: async () => ({
        id_busqueda: 301,
        ofertas: [
          { id_oferta: 701, precio_estimado: 14000, tiempo_estimado: 15, plataforma: { nombre: 'Uber' }, conductor: { nombre: 'Carlos M.', calificacion: 4.9 }, vehiculo: { marca: 'TVS', modelo: 'Raider', placa: 'CTG-123', tipo: 'moto' } }
        ]
      })
    };
  }
  if (u.endsWith('/viajes/solicitar') && (opts.method || 'GET').toUpperCase() === 'POST') {
    if (forzar409Solicitar) {
      return { ok: false, status: 409, json: async () => ({ detail: 'La oferta ya fue tomada por otro viaje.' }) };
    }
    return { ok: true, status: 201, json: async () => ({ id_viaje: 888, estado: 'SOLICITADO' }) };
  }
  const mViajeEst = u.match(/\/viajes\/(\d+)\/estado$/);
  if (mViajeEst && (opts.method || 'GET').toUpperCase() === 'PATCH') {
    if (simularFalloPago) {
      return { ok: false, status: 500, json: async () => ({ detail: 'Error temporal en pasarela de pago.' }) };
    }
    const body = JSON.parse(opts.body || '{}');
    patchViajesLog.push({ id_viaje: Number(mViajeEst[1]), ...body });
    const precioSrv = body.estado === 'CANCELADO'
      ? (body.es_no_show ? 3000 : 0)
      : (body.precio_final != null ? Number(body.precio_final) : 14000);
    const respViaje = { id_viaje: Number(mViajeEst[1]), estado: body.estado, precio_final: precioSrv };
    if (body.estado === 'COMPLETADO') {
      const pct = Number(configComisionHist[0].porcentaje || 10);
      respViaje.comision_porcentaje = pct;
      respViaje.comision_estado = 'GENERADA';
      respViaje.comision_monto = Number(((precioSrv * pct) / 100).toFixed(2));
    }
    return { ok: true, status: 200, json: async () => respViaje };
  }
  if (u.endsWith('/usuarios/registro')) {
    const body = JSON.parse(opts.body || '{}');
    const correo = String(body.correo || '').toLowerCase();
    if (dbUsuarios.has(correo)) return { ok: false, status: 400, json: async () => ({ detail: 'Ya existe una cuenta con ese correo.' }) };
    const nuevo = { id_usuario: seqUsuario++, nombre: body.nombre, correo, contrasena: body.contrasena, id_rol: 1, estado: 'ACTIVO' };
    dbUsuarios.set(correo, nuevo);
    return { ok: true, status: 201, json: async () => ({ id_usuario: nuevo.id_usuario, nombre: nuevo.nombre, correo: nuevo.correo, id_rol: 1, estado: 'ACTIVO', access_token: `jwt-token-${nuevo.id_usuario}`, token_type: 'bearer' }) };
  }
  if (u.endsWith('/usuarios/login')) {
    const body = JSON.parse(opts.body || '{}');
    const correo = String(body.correo || '').toLowerCase();
    const usr = dbUsuarios.get(correo);
    if (!usr) return { ok: false, status: 404, json: async () => ({ detail: 'No hay ninguna cuenta con ese correo.' }) };
    if (body.contrasena !== usr.contrasena) return { ok: false, status: 401, json: async () => ({ detail: 'Contraseña incorrecta.' }) };
    return { ok: true, status: 200, json: async () => ({ id_usuario: usr.id_usuario, nombre: usr.nombre, correo: usr.correo, id_rol: usr.id_rol || 1, estado: usr.estado || 'ACTIVO', access_token: `jwt-token-${usr.id_usuario}`, token_type: 'bearer' }) };
  }
  if (/\/usuarios\/(\?|$)/.test(u)) {
    return { ok: true, status: 200, json: async () => [...dbUsuarios.values()] };
  }
  const mEst = u.match(/\/usuarios\/(\d+)\/estado$/);
  if (mEst && (opts.method || 'GET').toUpperCase() === 'PATCH') {
    const id = Number(mEst[1]);
    const usr = [...dbUsuarios.values()].find(x => x.id_usuario === id);
    if (!usr) return { ok: false, status: 404, json: async () => ({ detail: 'No encontrado' }) };
    const body = JSON.parse(opts.body || '{}');
    usr.estado = body.estado;
    return { ok: true, status: 200, json: async () => usr };
  }
  const mUsr = u.match(/\/usuarios\/(\d+)$/);
  if (mUsr) {
    const id = Number(mUsr[1]);
    const usr = [...dbUsuarios.values()].find(x => x.id_usuario === id);
    if (!usr) return { ok: false, status: 404, json: async () => ({ detail: 'Usuario no encontrado' }) };
    if ((opts.method || 'GET').toUpperCase() === 'PUT') {
      const body = JSON.parse(opts.body || '{}');
      if (body.nombre) usr.nombre = body.nombre;
      if (body.telefono !== undefined) usr.telefono = body.telefono;
      if (body.fecha_nacimiento !== undefined) usr.fecha_nacimiento = body.fecha_nacimiento;
    }
    return { ok: true, status: 200, json: async () => ({
      id_usuario: usr.id_usuario, nombre: usr.nombre, correo: usr.correo,
      telefono: usr.telefono || null, fecha_nacimiento: usr.fecha_nacimiento || null,
      id_rol: usr.id_rol || 1, estado: usr.estado || 'ACTIVO'
    }) };
  }
  const mViajesUsr = u.match(/\/viajes\/usuario\/(\d+)$/);
  if (mViajesUsr) {
    if (forzar401EnHistorial) {
      return { ok: false, status: 401, json: async () => ({ detail: 'El token de sesión ha expirado.' }) };
    }
    const id = Number(mViajesUsr[1]);
    return {
      ok: true,
      status: 200,
      json: async () => mockViajes.filter(v => v.oferta && v.oferta.busqueda && Number(v.oferta.busqueda.id_usuario) === id)
    };
  }
  if (/\/viajes\/(\?|$)/.test(u)) {
    return { ok: true, status: 200, json: async () => mockViajes };
  }
  if (u.endsWith('/comisiones/configuracion/activa')) {
    return { ok: true, status: 200, json: async () => configComisionHist[0] };
  }
  if (u.endsWith('/comisiones/configuracion/historial')) {
    return { ok: true, status: 200, json: async () => configComisionHist };
  }
  if (u.endsWith('/comisiones/configuracion') && (opts.method || 'GET').toUpperCase() === 'POST') {
    const body = JSON.parse(opts.body || '{}');
    configComisionHist.forEach(c => { c.estado = 'INACTIVA'; });
    const nueva = {
      id_configuracion: configComisionHist.length + 1,
      porcentaje: Number(body.porcentaje),
      fecha_inicio: body.fecha_inicio || new Date().toISOString(),
      estado: 'ACTIVA',
      id_administrador: body.id_administrador || 99
    };
    configComisionHist.unshift(nueva);
    return { ok: true, status: 201, json: async () => nueva };
  }
  if (u.endsWith('/comisiones/')) {
    if (forzarComisionesAnuladas) {
      return {
        ok: true,
        status: 200,
        json: async () => [
          {
            id_comision: 999,
            id_viaje: 101,
            porcentaje_aplicado: 10,
            fecha_generacion: '2026-11-16T14:40:00',
            estado: 'ANULADA',
            monto_calculado: 0,
            viaje: mockViajes[0]
          }
        ]
      };
    }
    const pct = configComisionHist[0].porcentaje;
    const listaCom = [
      {
        id_comision: 1,
        id_viaje: 101,
        porcentaje_aplicado: pct,
        fecha_generacion: '2026-11-16T14:40:00',
        estado: 'GENERADA',
        monto_calculado: (12000 * pct) / 100,
        viaje: mockViajes[0]
      }
    ];
    for (let i = 2; i <= 17; i++) {
      const esDidi = i % 2 === 0;
      const precio = esDidi ? 8000 + i * 500 : 15000 + i * 400;
      listaCom.push({
        id_comision: i,
        id_viaje: 100 + i,
        porcentaje_aplicado: pct,
        fecha_generacion: `2026-11-17T10:${String(i).padStart(2, '0')}:00`,
        estado: 'GENERADA',
        monto_calculado: (precio * pct) / 100,
        viaje: {
          id_viaje: 100 + i,
          estado: 'COMPLETADO',
          precio_final: precio,
          oferta: {
            precio_estimado: precio,
            plataforma: { nombre: esDidi ? 'DiDi' : 'Uber' },
            busqueda: { origen: 'Centro', destino: 'Bocagrande', id_usuario: 1 }
          }
        }
      });
    }
    return {
      ok: true,
      status: 200,
      json: async () => listaCom
    };
  }
  return { ok: true, status: 200, json: async () => ({}) };
};
for (const f of ['config/api-env.js','config/tarifas.js','js/storage.js','js/apiService.js','js/auth.js','js/mapa.js',
  'data/destinos.js','js/state.js','js/destinos.js','js/origen.js','js/ui.js','js/flows.js','js/viaje.js','js/admin.js','js/boot.js']) {
  if (!fs.existsSync(www + '/' + f)) continue;
  const c = d.createElement('script'); c.textContent = fs.readFileSync(www + '/' + f, 'utf8'); d.body.appendChild(c);
}
d.dispatchEvent(new w.Event('DOMContentLoaded', { bubbles: true }));
await new Promise(r => setTimeout(r, 300));
let pass = 0, fail = 0;
const click = el => el.dispatchEvent(new w.MouseEvent('click', { bubbles: true, cancelable: true }));
const t = (n, c, x = '') => { c ? (pass++, console.log('PASS · ' + n + (x ? ' → ' + x : ''))) : (fail++, console.log('FAIL · ' + n + (x ? ' → ' + x : ''))); };
const $ = id => d.getElementById(id);
const vis = id => { const e = $(id); if (!e) return false;
  for (let n = e; n && n.classList; n = n.parentElement) if (n.classList.contains('hidden')) return false;
  return !!(e.offsetParent !== null || e.getBoundingClientRect().width > 0 || true); };

// 1) clic en la pestaña "Crear cuenta"
const tabReg = [...d.querySelectorAll('#authTabs .tab')].find(b => b.dataset.tab === 'registro');
t('existe la pestaña Crear cuenta', !!tabReg, tabReg && tabReg.textContent.trim());
click(tabReg); await new Promise(r => setTimeout(r, 60));
t('la sección de registro se abre', !$('tabRegistro').classList.contains('hidden'));
t('la de login se oculta', $('tabLogin').classList.contains('hidden'));
t('la pestaña queda activa', tabReg.classList.contains('active'));
t('campos de registro presentes', ['rNombre','rEmail','rPass','rPass2'].every(id => !!$(id)));
// 2) clic sobre un hijo del botón (el texto interno) → delegación
click(d.querySelector('#authTabs .tab[data-tab="login"]')); await new Promise(r => setTimeout(r, 40));
const reg2 = d.querySelector('#authTabs .tab[data-tab="registro"]');
click(reg2.firstChild || reg2); await new Promise(r => setTimeout(r, 40));
t('clic sobre el texto interno también abre registro', !$('tabRegistro').classList.contains('hidden'));
// 3) enlace "Iniciar sesión" dentro de registro
const back = [...d.querySelectorAll('#tabRegistro .auth-switch a')][0];
t('existe enlace Iniciar sesión en registro', !!back);
if (back) { click(back); await new Promise(r => setTimeout(r, 40)); }
t('enlace vuelve al login', !$('tabLogin').classList.contains('hidden') && $('tabRegistro').classList.contains('hidden'));
// 4) formulario: crear cuenta real y entrar
click(d.querySelector('#authTabs .tab[data-tab="registro"]')); await new Promise(r => setTimeout(r, 40));
$('rNombre').value = 'Luis Perez'; $('rEmail').value = 'luis@correo.com'; $('rPass').value = 'clave123'; $('rPass2').value = 'clave123';
click($('regBtn')); await new Promise(r => setTimeout(r, 400));
t('cuenta creada tras el arreglo', /Cuenta creada/i.test($('regNotice').textContent), $('regNotice').textContent.replace(/<[^>]+>/g,'').slice(0,70));
await new Promise(r => setTimeout(r, 900));
t('tras crearla, vuelve al login', $('tabLogin').classList.contains('hidden') === false);
$('aEmail').value = 'luis@correo.com'; $('aPass').value = 'clave123'; click($('authBtn'));
await new Promise(r => setTimeout(r, 300));
t('ingreso con la cuenta recién creada', $('screen1').classList.contains('active'));
// 5) abrir Perfil a pantalla completa, editar perfil (PUT /usuarios/{id}) y cerrar sesión con #btnLogout
w.eval('UI.abrirCuenta()'); await new Promise(r => setTimeout(r, 80));
t('pantalla Perfil se abre y oculta inicio', !$('cuentaOverlay').classList.contains('hidden') && $('cuentaOverlay').classList.contains('active') && !$('screen1').classList.contains('active'));
t('en Perfil se oculta vista de viaje inactivo', !$('screen11').classList.contains('active') && ($('viajeBody').classList.contains('hidden')));
t('tab Perfil queda activo en barra inferior', d.querySelector('.nav-btn[data-cuenta="1"]').classList.contains('active'));
t('formulario de perfil precarga nombre y correo', $('perfilNombre').value === 'Luis Perez' && $('perfilEmail').value === 'luis@correo.com');
$('perfilNombre').value = 'Luis Fernando Perez';
$('perfilTelefono').value = '3001234567';
$('perfilNacimiento').value = '2001-05-14';
click($('btnGuardarPerfil')); await new Promise(r => setTimeout(r, 120));
t('guardar perfil actualiza datos en RDS y sesión', /actualizado correctamente/i.test($('perfilNotice').textContent) && $('cuentaNombre').textContent === 'Luis Fernando Perez');
click($('btnLogout')); await new Promise(r => setTimeout(r, 60));
t('cerrar sesión cierra vista Perfil', $('cuentaOverlay').classList.contains('hidden'));
t('cerrar sesión oculta barra inferior y activa login', !d.body.classList.contains('auth-ok') && $('screen0').classList.contains('active') && !$('screen1').classList.contains('active'));
t('cerrar sesión limpia campos de login', $('aEmail').value === '' && $('aPass').value === '');

// 6) pestaña "Más": menú dedicado, sin prototipo, modales informativos y cerrar sesión
$('aEmail').value = 'luis@correo.com'; $('aPass').value = 'clave123'; click($('authBtn'));
await new Promise(r => setTimeout(r, 200));
const btnMas = d.querySelector('.nav-btn[data-screen="13"]');
t('botón Más en barra inferior apunta a pantalla 13', !!btnMas);
click(btnMas); await new Promise(r => setTimeout(r, 60));
t('pestaña Más abre #screen13 y oculta #screen11', $('screen13').classList.contains('active') && !$('screen11').classList.contains('active') && $('viajeBody').classList.contains('hidden'));
t('tab Más queda activo en barra inferior', btnMas.classList.contains('active'));
const masTxt = $('screen13').textContent;
t('pestaña Más contiene los 4 ítems requeridos', ['Acerca de UniX Driver', 'Términos y condiciones', 'Ayuda y soporte', 'Cerrar sesión'].every(x => masTxt.includes(x)));
t('pestaña Más sin texto de prototipo y con pie limpio', !/prototipo|simulaci/i.test(masTxt) && /UniX Driver · Cartagena/.test(masTxt));
click($('btnMasAcerca')); await new Promise(r => setTimeout(r, 40));
t('Acerca de UniX Driver abre modal con Uber, DiDi e inDrive', !$('masInfoOverlay').classList.contains('hidden') && /Uber.*DiDi.*inDrive/i.test($('masModalBody').textContent));
click($('btnMasTerminos')); await new Promise(r => setTimeout(r, 40));
t('Términos y condiciones actualiza el modal', $('masModalTitle').textContent.includes('Términos') && /datos personales/i.test($('masModalBody').textContent));
click($('btnMasSoporte')); await new Promise(r => setTimeout(r, 40));
t('Ayuda y soporte actualiza el modal', $('masModalTitle').textContent.includes('Ayuda') && /Cartagena/i.test($('masModalBody').textContent));
click(d.querySelector('.mas-modal-btn')); await new Promise(r => setTimeout(r, 40));
t('botón Entendido cierra el modal de Más', $('masInfoOverlay').classList.contains('hidden'));
click($('btnMasLogout')); await new Promise(r => setTimeout(r, 60));
t('Cerrar sesión desde Más cierra sesión y vuelve a Login', !w.localStorage.getItem('unixdriver.sesion.v2') && !d.body.classList.contains('auth-ok') && $('screen0').classList.contains('active'));

// 7) Login como Administrador (id_rol === 2) -> Panel de Administrador (#adminAppView)
$('aEmail').value = 'jorge.herrera@unixdriver.com'; $('aPass').value = 'admin123'; click($('authBtn'));
await new Promise(r => setTimeout(r, 250));
const sesAdmin = JSON.parse(w.localStorage.getItem('unixdriver.sesion.v2') || '{}');
t('sesión de administrador guarda id_rol=2 y estado=ACTIVO', sesAdmin.id_rol === 2 && sesAdmin.estado === 'ACTIVO');
t('login de administrador abre #adminAppView y activa admin-mode', !$('adminAppView').classList.contains('hidden') && d.body.classList.contains('admin-mode'));
t('KPIs de Panel se calculan desde la API', $('kpiPasajerosActivos').textContent === '1' && $('kpiViajesFinalizados').textContent === '1' && $('kpiComisionVigente').textContent === '10%');
t('Viajes recientes muestra destino de busqueda y plataforma', /Bocagrande/.test($('adminRecentTripsList').textContent) && /Uber/.test($('adminRecentTripsList').textContent));
click($('btnQuickUsuarios')); await new Promise(r => setTimeout(r, 40));
t('botón rápido Usuarios abre pestaña Usuarios', !$('adminTabUsuarios').classList.contains('hidden') && /Luis Fernando Perez/.test($('adminUsersList').textContent));
t('enmascararCorreo y enmascararTelefono cumplen formato de privacidad',
  w.eval("ADMIN.enmascararCorreo('carlos.mendoza@unicartagena.edu.co')") === 'car•••@unicartagena.edu.co' &&
  w.eval("ADMIN.enmascararTelefono('3001234567')") === '300 •••• 67');
const usersTxtDefault = $('adminUsersList').textContent;
t('tarjetas de usuario muestran ID y enmascaran correo y teléfono por defecto',
  /ID #1/.test(usersTxtDefault) && /lui•••@correo\.com/.test(usersTxtDefault) && /300 •••• 67 · Pasajero/.test(usersTxtDefault) && !/luis@correo\.com/.test(usersTxtDefault));
const btnEyeLuis = d.querySelector('#adminUsersList .admin-user-card[data-user-id="1"] .admin-eye-btn[title="Mostrar/ocultar datos de contacto"]');
t('existe botón ojo para mostrar/ocultar datos de contacto', !!btnEyeLuis);
click(btnEyeLuis); await new Promise(r => setTimeout(r, 30));
t('botón ojo revela correo y teléfono del usuario seleccionado manteniendo otros enmascarados',
  /luis@correo\.com/.test($('adminUsersList').textContent) && /3001234567 · Pasajero/.test($('adminUsersList').textContent) && /jor•••@unixdriver\.com/.test($('adminUsersList').textContent));
click(d.querySelector('#adminUsersList .admin-user-card[data-user-id="1"] .admin-eye-btn[title="Mostrar/ocultar datos de contacto"]')); await new Promise(r => setTimeout(r, 30));
$('adminUserSearch').value = 'luis@correo.com'; w.eval('ADMIN.filtrarUsuarios()');
t('buscador superior de usuarios filtra por correo completo aunque esté enmascarado', /Luis Fernando Perez/.test($('adminUsersList').textContent) && !/Jorge Herrera/.test($('adminUsersList').textContent));
$('adminUserSearch').value = ''; w.eval('ADMIN.filtrarUsuarios()');
click(d.querySelector('.admin-toggle-user-btn')); await new Promise(r => setTimeout(r, 120));
t('inactivar pasajero vía PATCH actualiza KPI en tiempo real', $('kpiPasajerosActivos').textContent === '0');
w.eval("ADMIN.irATab('comision')"); await new Promise(r => setTimeout(r, 40));
$('adminNuevoPorcentaje').value = '12.5'; w.eval('ADMIN.actualizarPreviewComision()');
click($('btnGuardarComision')); await new Promise(r => setTimeout(r, 160));
t('actualizar comisión vía POST actualiza KPI y COMISION_PCT', $('kpiComisionVigente').textContent === '12.5%' && w.eval('COMISION_PCT') === 0.125);
const btnActivarHist = d.querySelector('#adminHistConfigList .btn-activar-config');
t('historial de configuraciones muestra botón Activar en reglas inactivas', !!btnActivarHist && btnActivarHist.textContent.trim() === 'Activar');
click(btnActivarHist); await new Promise(r => setTimeout(r, 160));
t('activar configuración histórica con un clic restaura 10% en KPI y COMISION_PCT', $('kpiComisionVigente').textContent === '10%' && w.eval('COMISION_PCT') === 0.10 && /10%/.test($('adminComisionNotice').textContent));
const comViajesTxt = $('adminComisionesViajesList').textContent;
t('comisiones generadas por viaje aplica minimización de datos (sin origen/destino)', /Comisión #1 · Viaje #101/.test(comViajesTxt) && /Tarifa base:/.test(comViajesTxt) && !/Bocagrande|Centro/.test(comViajesTxt));
const filasComInicial = [...d.querySelectorAll('#adminComisionesViajesList .admin-hist-row')];
t('muestra todas las comisiones sin recorte oculto y ordenadas por id_comision desc',
  filasComInicial.length === 17 &&
  $('adminComisionesCount').textContent === 'Mostrando 17 de 17 comisiones' &&
  filasComInicial[0].getAttribute('data-comision-id') === '17' &&
  filasComInicial[16].getAttribute('data-comision-id') === '1');
click(d.querySelector('#adminComisionesPlatChips .admin-chip[data-plat="didi"]'));
const filasDidi = [...d.querySelectorAll('#adminComisionesViajesList .admin-hist-row')];
t('filtro chip DiDi muestra solo comisiones DiDi y actualiza contador',
  filasDidi.length === 8 &&
  filasDidi.every(r => r.getAttribute('data-plat') === 'didi') &&
  $('adminComisionesCount').textContent === 'Mostrando 8 de 17 comisiones');
click(d.querySelector('#adminComisionesPlatChips .admin-chip[data-plat="indrive"]'));
t('filtro sin resultados muestra estado vacío limpio',
  /No hay comisiones para este filtro/.test($('adminComisionesViajesList').textContent) &&
  $('adminComisionesCount').textContent === 'Mostrando 0 de 17 comisiones');
click(d.querySelector('#adminComisionesPlatChips .admin-chip[data-plat="todas"]'));
$('adminComisionesOrden').value = 'precio_desc'; w.eval("ADMIN.setOrdenComisiones('precio_desc')");
const filasPrecioDesc = [...d.querySelectorAll('#adminComisionesViajesList .admin-hist-row')];
$('adminComisionesOrden').value = 'precio_asc'; w.eval("ADMIN.setOrdenComisiones('precio_asc')");
const filasPrecioAsc = [...d.querySelectorAll('#adminComisionesViajesList .admin-hist-row')];
t('ordenamiento por precio ordena mayor a menor y menor a mayor correctamente',
  filasPrecioDesc[0].getAttribute('data-comision-id') === '17' &&
  filasPrecioAsc[0].getAttribute('data-comision-id') === '2');
w.eval("ADMIN.setOrdenComisiones('recientes')");
click($('btnAdminPerfil')); await new Promise(r => setTimeout(r, 120));
t('botón perfil admin abre #adminPerfilOverlay con correo real, rol y Ley 1581 de 2012',
  !$('adminPerfilOverlay').classList.contains('hidden') &&
  $('adminPerfilCorreo').value === 'jorge.herrera@unixdriver.com' &&
  /ID #99/.test($('adminPerfilRolBadge').textContent) &&
  /Ley 1581 de 2012/.test($('adminPerfilOverlay').textContent));
$('adminPerfilNombre').value = 'Jorge Herrera Admin'; $('adminPerfilTelefono').value = '3159998877';
click($('btnGuardarPerfilAdmin')); await new Promise(r => setTimeout(r, 150));
const sesAdminUpd = JSON.parse(w.localStorage.getItem('unixdriver.sesion.v2') || '{}');
t('guardar perfil admin actualiza datos vía PUT /usuarios/99 y sesión activa', sesAdminUpd.nombre === 'Jorge Herrera Admin' && /actualizado correctamente/i.test($('adminPerfilNotice').textContent));
click($('btnCerrarPerfilAdmin')); await new Promise(r => setTimeout(r, 40));
t('cerrar modal de perfil admin oculta #adminPerfilOverlay', $('adminPerfilOverlay').classList.contains('hidden'));
w.eval("ADMIN.irATab('usuarios')"); await new Promise(r => setTimeout(r, 30));
const chipSusp = d.querySelector('#adminUserChips .admin-chip[data-filtro="SUSPENDIDO"]');
t('existe chip SUSPENDIDO en filtros de Usuarios y filtra usuarios suspendidos', !!chipSusp);
if (chipSusp) {
  dbUsuarios.get('luis@correo.com').estado = 'SUSPENDIDO';
  await w.eval('ADMIN.recargarDatos(true)');
  w.eval("ADMIN.irATab('usuarios')");
  click(d.querySelector('#adminUserChips .admin-chip[data-filtro="SUSPENDIDO"]'));
  await new Promise(r => setTimeout(r, 30));
  t('chip SUSPENDIDO muestra solo cuentas SUSPENDIDO', /Luis Fernando Perez/.test($('adminUsersList').textContent) && !/Jorge Herrera/.test($('adminUsersList').textContent));
  dbUsuarios.get('luis@correo.com').estado = 'ACTIVO';
  await w.eval('ADMIN.recargarDatos(true)');
}
w.eval("ADMIN.irATab('reportes')"); await new Promise(r => setTimeout(r, 40));
t('pestaña Reportes muestra plataformas, Top destinos, comisiones reales y resumen operativo',
  /Uber/.test($('adminRepPlataformas').textContent) && /Bocagrande/.test($('adminRepDestinos').textContent) && $('repTotalFinalizados').textContent === '1');
forzarComisionesAnuladas = true;
await w.eval('ADMIN.recargarDatos(true)');
w.eval("ADMIN.irATab('reportes')");
t('KPI ingresos y Reportes muestran $ 0 cuando todas las comisiones están ANULADA (sin recálculo retroactivo)',
  $('kpiIngresosComision').textContent.replace(/\s+/g, '') === '$0' && /Comisión:\s*\$\s*0/.test($('adminRepPlataformas').textContent));
forzarComisionesAnuladas = false;
await w.eval('ADMIN.recargarDatos(true)');
click($('btnAdminLogout')); await new Promise(r => setTimeout(r, 60));
t('cerrar sesión desde Admin oculta #adminAppView y regresa a Login', $('adminAppView').classList.contains('hidden') && !d.body.classList.contains('admin-mode') && $('screen0').classList.contains('active'));

// 8) Aislamiento de historial de viajes por id_usuario (sin mezcla entre cuentas ni clave legacy v2)
t('claveHistorialUsuario aísla por id_usuario y devuelve null sin sesión',
  w.eval('claveHistorialUsuario(1)') === 'unixdriver.historial.v3.1' &&
  w.eval('claveHistorialUsuario(null)') === null &&
  w.eval('typeof STORE.limpiarHistorialEnMemoria') === 'function');
w.localStorage.setItem('unixdriver.historial.v2', JSON.stringify([{ id: 'V-LEGACY', destino: 'Contaminado', estado: 'pagado', tarifa: 9999 }]));
t('sin usuario autenticado guardarEnHistorial no persiste y leerHistorial devuelve []',
  w.eval("guardarEnHistorial({ id: 'V-ANON', destino: 'Fantasma', estado: 'pagado', tarifa: 5000 })").length === 0 &&
  w.eval('leerHistorial()').length === 0 &&
  w.localStorage.getItem('unixdriver.historial.v2') === null);

// Iniciar sesión con usuario #1 (Luis, tiene 2 viajes en backend: Bocagrande y Crespo)
$('aEmail').value = 'luis@correo.com'; $('aPass').value = 'clave123'; click($('authBtn'));
await new Promise(r => setTimeout(r, 220));
w.eval('UI.goToScreen(10)'); await new Promise(r => setTimeout(r, 120));
const histLuisStorage = JSON.parse(w.localStorage.getItem('unixdriver.historial.v3.1') || '[]');
t('usuario #1 carga estrictamente sus 2 viajes en unixdriver.historial.v3.1 sin clave legacy',
  histLuisStorage.length === 2 && w.localStorage.getItem('unixdriver.historial.v2') === null &&
  /Bocagrande/.test($('histList').textContent) && !/Contaminado/.test($('histList').textContent));
t('contador de perfil y último viaje reflejan los viajes del usuario #1', $('cuentaViajes').textContent === '2');
w.eval('UI.goToScreen(11)'); await new Promise(r => setTimeout(r, 80));
t('en pestaña Viaje #lastTripBox muestra el último viaje del usuario #1',
  !!$('lastTripBox') && !$('lastTripBox').classList.contains('hidden') && /Bocagrande/.test($('lastTripBox').textContent));

// Cerrar sesión: limpia memoria, DOM de historial y oculta #lastTripBox
w.eval('AUTH.cerrarSesion()'); await new Promise(r => setTimeout(r, 60));
t('AUTH.cerrarSesion limpia sesión, historial en memoria, DOM y oculta #lastTripBox',
  !w.localStorage.getItem('unixdriver.sesion.v2') &&
  w.eval('leerHistorial()').length === 0 &&
  !/Bocagrande/.test($('histList').textContent) &&
  $('cuentaViajes').textContent === '0' &&
  (!$('lastTripBox') || $('lastTripBox').classList.contains('hidden')));

// Registrar e iniciar sesión con usuario #2 (María, 0 viajes en backend) con dato viejo local para comprobar NO merge
w.localStorage.setItem('unixdriver.historial.v3.2', JSON.stringify([{ id: 'V-STALE', destino: 'ViajeViejoLocal', estado: 'pagado', tarifa: 7000 }]));
w.localStorage.setItem('unixdriver.historial.v2', JSON.stringify([{ id: 'V-LEGACY2', destino: 'Contaminado2', estado: 'pagado', tarifa: 8000 }]));
w.eval("AUTH_UI.tab('registro')"); await new Promise(r => setTimeout(r, 40));
$('rNombre').value = 'Maria Gomez'; $('rEmail').value = 'maria@correo.com'; $('rPass').value = 'maria123'; $('rPass2').value = 'maria123';
click($('regBtn')); await new Promise(r => setTimeout(r, 200));
w.eval("AUTH_UI.tab('login')"); await new Promise(r => setTimeout(r, 40));
$('aEmail').value = 'maria@correo.com'; $('aPass').value = 'maria123'; click($('authBtn'));
await new Promise(r => setTimeout(r, 220));
w.eval('UI.goToScreen(10)'); await new Promise(r => setTimeout(r, 120));
const histMariaStorage = JSON.parse(w.localStorage.getItem('unixdriver.historial.v3.2') || '[]');
t('usuario #2 reemplaza caché estrictamente con backend (0 viajes, sin merge ni viajes de usuario #1)',
  histMariaStorage.length === 0 &&
  w.localStorage.getItem('unixdriver.historial.v2') === null &&
  !/Bocagrande|ViajeViejoLocal|Contaminado2/.test($('histList').textContent) &&
  $('cuentaViajes').textContent === '0');
w.eval('UI.goToScreen(11)'); await new Promise(r => setTimeout(r, 80));
t('usuario #2 sin viajes mantiene #lastTripBox oculto',
  !!$('lastTripBox') && $('lastTripBox').classList.contains('hidden'));
t('historial aislado del usuario #1 se conserva intacto en su propia clave v3.1',
  JSON.parse(w.localStorage.getItem('unixdriver.historial.v3.1') || '[]').length === 2);

// 9) Origen sin "Universidad de Cartagena" por defecto (GPS compartido vs. selección manual) + Viaje activo, Banner, Expiración y No-Show
w.eval('AUTH.cerrarSesion()'); await new Promise(r => setTimeout(r, 40));
delete w.navigator.geolocation;
$('aEmail').value = 'luis@correo.com'; $('aPass').value = 'clave123'; click($('authBtn'));
await new Promise(r => setTimeout(r, 200));
w.eval('UI.goToScreen(1)'); await new Promise(r => setTimeout(r, 40));
t('sin ubicación compartida no aparece Universidad de Cartagena como origen predeterminado',
  w.eval('tripActual().origen') === null &&
  $('origenLabel').textContent.trim() === 'Selecciona tu punto de origen' &&
  $('origenLabel').classList.contains('is-placeholder') &&
  $('resOrigen').textContent.trim() === '—' &&
  !/Universidad de Cartagena/i.test($('origenLabel').textContent));
w.eval("PICKER.elegir('Bocagrande')"); await new Promise(r => setTimeout(r, 120));
click($('btnBuscar')); await new Promise(r => setTimeout(r, 60));
t('sin origen seleccionado pide elegir origen y abre selector #origenOverlay',
  /Selecciona tu punto de origen/i.test($('searchNotice').textContent) &&
  !$('origenOverlay').classList.contains('hidden'));
// Si el usuario comparte su ubicación (GPS), el origen se actualiza automáticamente a su ubicación
w.navigator.geolocation = {
  getCurrentPosition: (ok) => ok({ coords: { latitude: 10.4236, longitude: -75.5253 } })
};
await w.eval('ORIGEN_UI.usarGPS()');
await new Promise(r => setTimeout(r, 250));
t('al compartir ubicación GPS se asigna como origen y calcula ruta hacia el destino',
  !!w.eval('tripActual().origen') &&
  w.eval('tripActual().origen.fuente') === 'gps' &&
  !$('origenLabel').classList.contains('is-placeholder') &&
  $('origenOverlay').classList.contains('hidden') &&
  $('resOrigen').textContent.trim() === $('origenLabel').textContent.trim());
click($('btnBuscar')); await new Promise(r => setTimeout(r, 1100));
t('UI.pantallaPorEstadoViaje mapea BUSCANDO -> 2', w.eval('UI.pantallaPorEstadoViaje()') === 2);
const offerEl = d.querySelector('#offers .offer');
t('oferta disponible lista para seleccionar', !!offerEl);
click(offerEl); await new Promise(r => setTimeout(r, 150));
t('ASIGNADO activa Screen 3, pantallaPorEstadoViaje()=3 y #assignedTimeoutBox visible',
  $('screen3').classList.contains('active') && w.eval('UI.pantallaPorEstadoViaje()') === 3 && !$('assignedTimeoutBox').classList.contains('hidden'));
// Cambiar a Historial: aparece banner flotante persistente y tab Inicio regresa a Screen 3
w.eval('UI.goToScreen(10)'); await new Promise(r => setTimeout(r, 60));
t('banner flotante #activeTripBanner visible al navegar a otra pestaña durante viaje activo',
  !$('activeTripBanner').classList.contains('hidden') && /Confirma tu viaje/.test($('atbTitle').textContent));
click($('btnVerViajeActivo')); await new Promise(r => setTimeout(r, 60));
t('botón "Ver viaje" del banner regresa exactamente a la pantalla del viaje activo (Screen 3)',
  $('screen3').classList.contains('active') && $('activeTripBanner').classList.contains('hidden'));
w.eval('UI.goToScreen(13)'); await new Promise(r => setTimeout(r, 40));
click(d.querySelector('.bottom-nav .nav-btn[data-screen="1"]')); await new Promise(r => setTimeout(r, 40));
t('tocar tab Inicio en barra inferior regresa automáticamente al viaje activo (Screen 3)',
  $('screen3').classList.contains('active'));
// Probar expiración automática sin sanción en ASIGNADO
w.eval('FLOW.expirarSolicitudPorTimeout()'); await new Promise(r => setTimeout(r, 80));
const ultimoPatchExp = patchViajesLog[patchViajesLog.length - 1];
const histTrasExp = JSON.parse(w.localStorage.getItem('unixdriver.historial.v3.1') || '[]');
t('expiración SOLICITADO envía CANCELADO con $0, guarda historial sin sanción, oculta banner y vuelve a Screen 1',
  !!ultimoPatchExp && ultimoPatchExp.estado === 'CANCELADO' && Number(ultimoPatchExp.precio_final) === 0 &&
  $('screen1').classList.contains('active') && $('activeTripBanner').classList.contains('hidden') &&
  histTrasExp[0] && /Expirado automáticamente por falta de confirmación/.test(histTrasExp[0].motivo));

// Probar flujo hasta LLEGO (Screen 5), alerta <= 15s en banner y No-Show con sanción $ 3.000 + 3 strikes
w.eval("PICKER.elegir('Bocagrande')"); await new Promise(r => setTimeout(r, 250));
click($('btnBuscar')); await new Promise(r => setTimeout(r, 1100));
click(d.querySelector('#offers .offer')); await new Promise(r => setTimeout(r, 120));
click(d.querySelector('#screen3 .btn-solicitar-viaje')); await new Promise(r => setTimeout(r, 120));
t('solicitar viaje pasa a EN_CAMINO (Screen 4) y oculta #assignedTimeoutBox',
  $('screen4').classList.contains('active') && $('assignedTimeoutBox').classList.contains('hidden') && w.eval('UI.pantallaPorEstadoViaje()') === 4);
w.eval('FLOW.llegarConductor()'); await new Promise(r => setTimeout(r, 80));
t('LLEGO abre Screen 5, mapea pantalla 5 y muestra #arrivedTimeoutBox',
  $('screen5').classList.contains('active') && w.eval('UI.pantallaPorEstadoViaje()') === 5 && !$('arrivedTimeoutBox').classList.contains('hidden'));
w.eval('tripActual().timeoutRestanteSeg = 10; UI.goToScreen(12);'); await new Promise(r => setTimeout(r, 40));
t('banner en LLEGO con < 15s se resalta en estado alerta (.is-urgent)',
  !$('activeTripBanner').classList.contains('hidden') && $('activeTripBanner').classList.contains('is-urgent'));
w.eval('FLOW.cancelarPorNoShow()'); await new Promise(r => setTimeout(r, 80));
const ultimoPatchNoShow = patchViajesLog[patchViajesLog.length - 1];
const histTrasNoShow = JSON.parse(w.localStorage.getItem('unixdriver.historial.v3.1') || '[]');
const sanciones1 = JSON.parse(w.localStorage.getItem('unixdriver.sanciones.v1.1') || '{}');
t('No-Show envía CANCELADO con es_no_show=true y sanción $3.000, guarda historial, registra strike 1/3 y abre modal informativo',
  !!ultimoPatchNoShow && ultimoPatchNoShow.estado === 'CANCELADO' && ultimoPatchNoShow.es_no_show === true && Number(ultimoPatchNoShow.precio_final) === 3000 &&
  !$('noShowModalOverlay').classList.contains('hidden') && sanciones1.strikes === 1 &&
  histTrasNoShow[0] && Number(histTrasNoShow[0].tarifa) === 3000 && /No-Show/i.test(histTrasNoShow[0].motivo));
click($('btnCerrarNoShowModal')); await new Promise(r => setTimeout(r, 30));
// Registrar 2 strikes adicionales para verificar bloqueo al 3ro
w.eval('registrarStrikeNoShow(1, 3, 5); registrarStrikeNoShow(1, 3, 5);');
w.eval("PICKER.elegir('Bocagrande')"); await new Promise(r => setTimeout(r, 250));
click($('btnBuscar')); await new Promise(r => setTimeout(r, 60));
t('al alcanzar 3 strikes de No-Show bloquea nuevas solicitudes mostrando tiempo de sanción',
  $('screen1').classList.contains('active') && /suspendida temporalmente/i.test($('searchNotice').textContent));
w.localStorage.removeItem('unixdriver.sanciones.v1.1');

// 10) ETA realista (3-7 min), pie de historial, sincronización de comisión desde la nube (4.4%), perfil Admin y toast de recarga
const pieHist = d.querySelector('#screen10 .footer');
t('pie de Historial muestra "UniX Driver · Historial sincronizado con tu cuenta"',
  !!pieHist && pieHist.textContent.trim() === 'UniX Driver · Historial sincronizado con tu cuenta');

// Simular cambio de tasa activa en la nube a 4.4% y verificar Pasajero + Historial
configComisionHist.unshift({
  id_configuracion: 99,
  porcentaje: 4.4,
  fecha_inicio: '2026-11-28T00:00:00',
  estado: 'ACTIVA',
  id_administrador: 99
});
await w.eval('sincronizarComisionActivaDesdeNube(true)');
t('sincronizarComisionActivaDesdeNube actualiza globalmente COMISION_PCT a 0.044 (4.4%)',
  w.eval('COMISION_PCT') === 0.044);

mockViajes[0].comision = null;
await w.eval('UI.sincronizarHistorialDesdeAws(1)');
const histComSync = JSON.parse(w.localStorage.getItem('unixdriver.historial.v3.1') || '[]');
t('historial calcula comisión con tasa sincronizada (4.4% de $12.000 = $528) si backend no la envía explícita',
  histComSync[0] && histComSync[0].comision === Math.round(12000 * 0.044));

mockViajes[0].comision = { monto_calculado: 777, porcentaje_aplicado: 6.475 };
await w.eval('UI.sincronizarHistorialDesdeAws(1)');
const histComExplicita = JSON.parse(w.localStorage.getItem('unixdriver.historial.v3.1') || '[]');
t('historial respeta comisión explícita del backend cuando viene en el JSON del viaje',
  histComExplicita[0] && histComExplicita[0].comision === 777);
delete mockViajes[0].comision;

// Verificar ETA 3-7 min y cobrar/pagar con tasa 4.4% sincronizada
w.eval('AUTH.cerrarSesion()'); await new Promise(r => setTimeout(r, 40));
$('aEmail').value = 'luis@correo.com'; $('aPass').value = 'clave123'; click($('authBtn'));
await new Promise(r => setTimeout(r, 200));
w.eval('UI.goToScreen(1)'); await new Promise(r => setTimeout(r, 40));
w.eval("PICKER.elegir('Bocagrande')"); await new Promise(r => setTimeout(r, 200));
click($('btnBuscar')); await new Promise(r => setTimeout(r, 1100));
const etaActual = w.eval('tripActual().ofertas && tripActual().ofertas[0] && tripActual().ofertas[0].etaMin');
t('ETA de llegada del conductor acotado entre 3 y 7 min aunque backend devuelva 15 min',
  typeof etaActual === 'number' && etaActual >= 3 && etaActual <= 7, 'etaMin=' + etaActual);
click(d.querySelector('#offers .offer')); await new Promise(r => setTimeout(r, 120));
click(d.querySelector('#screen3 .btn-solicitar-viaje')); await new Promise(r => setTimeout(r, 80));
w.eval('FLOW.llegarConductor()'); await new Promise(r => setTimeout(r, 60));
click(d.querySelector('#screen5 .btn-primary')); await new Promise(r => setTimeout(r, 60));
w.eval('UI.goToScreen(11)'); await new Promise(r => setTimeout(r, 40));
t('en EN_CURSO Screen 11 oculta botón de cancelar viaje (política unificada con Screen 6)',
  !d.querySelector('#viajeBody .btn-danger') && /no se puede cancelar/i.test($('viajeBody').textContent));
w.eval('UI.goToScreen(6)'); await new Promise(r => setTimeout(r, 40));
const patchesAntesFin = patchViajesLog.length;
w.eval('FLOW.finalizarViaje()'); await new Promise(r => setTimeout(r, 100));
t('finalizarViaje abre Screen 7 sin marcar COMPLETADO hasta confirmar pago y muestra Comisión UniX Driver (4.4%)',
  $('screen7').classList.contains('active') &&
  patchViajesLog.length === patchesAntesFin &&
  $('commissionLabel').textContent === 'Comisión UniX Driver (4.4%)' &&
  w.eval('tripActual().comision') === Math.round(w.eval('tripActual().tarifa') * 0.044));
simularFalloPago = true;
click($('payBtn')); await new Promise(r => setTimeout(r, 100));
t('si falla PATCH COMPLETADO el pago no avanza a Screen 8 y muestra error',
  $('screen7').classList.contains('active') && !$('screen8').classList.contains('active') && !$('paymentNotice').classList.contains('hidden'));
simularFalloPago = false;
click($('payBtn')); await new Promise(r => setTimeout(r, 120));
const ultimoPatchPago = patchViajesLog[patchViajesLog.length - 1];
t('confirmar pago envía PATCH COMPLETADO y refleja Comisión UniX (4.4%) en comprobante',
  $('screen8').classList.contains('active') &&
  !!ultimoPatchPago && ultimoPatchPago.estado === 'COMPLETADO' &&
  /Comisión UniX \(4\.4%\)/.test($('receiptBox').textContent));

// Eliminar mi cuenta envía PATCH /usuarios/{id}/estado -> INACTIVO antes de cerrar sesión
w.confirm = () => true;
w.eval('UI.abrirCuenta()'); await new Promise(r => setTimeout(r, 80));
click($('btnDeleteAccount')); await new Promise(r => setTimeout(r, 120));
t('#btnDeleteAccount marca usuario como INACTIVO en backend, limpia JWT y cierra sesión',
  dbUsuarios.get('luis@correo.com').estado === 'INACTIVO' &&
  !w.localStorage.getItem('unixdriver.sesion.v2') &&
  !w.localStorage.getItem('unixdriver.auth.token.v1') &&
  $('screen0').classList.contains('active'));
await w.eval("window.apiService.cambiarEstadoUsuario(1, 'ACTIVO')");

// Verificar envío de Authorization Bearer en rutas protegidas y auto-logout limpio ante 401
t('llamadas protegidas enviaron Authorization Bearer JWT',
  authHeadersVistos.some(h => /\/viajes\/usuario\/1$/.test(h.url) && /^Bearer jwt-token-1$/.test(h.auth)) &&
  authHeadersVistos.some(h => /\/comisiones\/configuracion$/.test(h.url) && /^Bearer jwt-token-99$/.test(h.auth)));
$('aEmail').value = 'luis@correo.com'; $('aPass').value = 'clave123'; click($('authBtn'));
await new Promise(r => setTimeout(r, 220));
forzar401EnHistorial = true;
await w.eval('UI.sincronizarHistorialDesdeAws(1)');
forzar401EnHistorial = false;
await new Promise(r => setTimeout(r, 60));
t('respuesta 401 en endpoint protegido limpia token/sesión y regresa al login',
  !w.localStorage.getItem('unixdriver.auth.token.v1') &&
  !w.localStorage.getItem('unixdriver.sesion.v2') &&
  $('screen0').classList.contains('active') &&
  /expirado/i.test($('authNotice').textContent));

// Verificar Admin: botón Guardar cambios estilizado, animación recarga y toast
w.eval('AUTH.cerrarSesion()'); await new Promise(r => setTimeout(r, 40));
$('aEmail').value = 'jorge.herrera@unixdriver.com'; $('aPass').value = 'admin123'; click($('authBtn'));
await new Promise(r => setTimeout(r, 250));
const refreshPromise = w.eval('ADMIN.recargarDatos()');
const girandoDuranteCarga = $('btnAdminRefresh').classList.contains('is-spinning') && $('btnAdminRefresh').disabled === true;
await refreshPromise;
const limpioTrasCarga = !$('btnAdminRefresh').classList.contains('is-spinning') && $('btnAdminRefresh').disabled === false;
t('botón recarga Admin gira y se deshabilita durante petición y muestra toast "Datos actualizados"',
  girandoDuranteCarga && limpioTrasCarga && !$('adminToast').classList.contains('hidden') && $('adminToast').textContent === 'Datos actualizados');

const cssApp = fs.readFileSync(www + '/styles-app.css', 'utf8');
t('styles-app.css incluye estilo primario perfil Admin, unixSpin, unixFadeSlide y micro-interacción :active',
  $('btnGuardarPerfilAdmin').classList.contains('admin-btn-primary') &&
  /#0B46C4/.test(cssApp) && /#09389E/.test(cssApp) &&
  /@keyframes unixSpin/.test(cssApp) && /@keyframes unixFadeSlide/.test(cssApp) &&
  /scale\(0\.97\)/.test(cssApp));

// UD-05: Anti-XSS en historial y UD-03: comisión histórica inmutable aunque cambie COMISION_PCT
w.eval('AUTH.cerrarSesion()'); await new Promise(r => setTimeout(r, 40));
$('aEmail').value = 'luis@correo.com'; $('aPass').value = 'clave123'; click($('authBtn'));
await new Promise(r => setTimeout(r, 220));
mockViajes.unshift({
  id_viaje: 888,
  estado: 'COMPLETADO',
  precio_final: 12000,
  fecha_hora_inicio: '2026-11-29T10:00:00',
  comision_porcentaje: 5.5,
  comision_monto: 660,
  comision_estado: 'GENERADA',
  oferta: {
    precio_estimado: 12000,
    distancia: 3.1,
    tiempo_estimado: 9,
    plataforma: { nombre: 'Uber' },
    conductor: { nombre: '<b>Conductor</b>' },
    vehiculo: { tipo: 'Automovil' },
    busqueda: {
      origen: '<img src=x onerror="window.__xss=1">',
      destino: '<script>window.__xss=2</script>',
      id_usuario: 1
    }
  }
});
await w.eval('sincronizarComisionActivaDesdeNube(true)'); // COMISION_PCT = 0.044
await w.eval('UI.sincronizarHistorialDesdeAws(1)');
w.eval('UI.goToScreen(10)'); await new Promise(r => setTimeout(r, 60));
const histXss = JSON.parse(w.localStorage.getItem('unixdriver.historial.v3.1') || '[]');
const domImgScript = d.querySelectorAll('#histList img, #histList script').length;
const histText = $('histList').textContent;
t('historial neutraliza payloads XSS en origen/destino y los muestra como texto literal',
  w.__xss === undefined && domImgScript === 0 &&
  histText.includes('<img src=x onerror="window.__xss=1">') &&
  histText.includes('<script>window.__xss=2</script>'));
t('historial usa comision_monto histórico del backend (660) aunque COMISION_PCT sea 4.4%',
  w.eval('COMISION_PCT') === 0.044 && histXss[0] && histXss[0].comision === 660);
mockViajes.shift();

// UD-14: Error 409 diferenciado en seleccionarOferta sin fetch directo sin Bearer
w.eval('UI.goToScreen(1)'); await new Promise(r => setTimeout(r, 40));
w.eval("PICKER.elegir('Bocagrande')"); await new Promise(r => setTimeout(r, 200));
click($('btnBuscar')); await new Promise(r => setTimeout(r, 1100));
forzar409Solicitar = true;
click(d.querySelector('#offers .offer')); await new Promise(r => setTimeout(r, 100));
forzar409Solicitar = false;
t('seleccionarOferta diferencia error 409 de oferta no disponible sin mostrar error genérico de red',
  $('screen2').classList.contains('active') &&
  /oferta ya fue tomada|no está disponible/i.test($('offersNotice').textContent) &&
  !/No se pudo conectar/i.test($('offersNotice').textContent));

t('errores JS: ' + errs.length, errs.length === 0, errs.slice(0,2).join(' | '));
console.log(`TOTAL ${pass}/${pass+fail} PASS`);
process.exit(fail ? 1 : 0);
