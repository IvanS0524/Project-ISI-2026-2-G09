'use strict';
/**
 * UniX Driver · Inyector de variables de entorno (.env -> www/config/api-env.js)
 * Lee UNIX_API_BASE_URL y UNIX_GOOGLE_CLIENT_ID desde mobile/unix-driver-7.2/.env
 * y genera www/config/api-env.js sin quemar direcciones IP ni claves en el código fuente.
 */
const fs = require('fs');
const path = require('path');

const raizProyecto = path.resolve(__dirname, '..');
const rutaEnv = path.join(raizProyecto, '.env');
const rutaSalida = path.join(raizProyecto, 'www', 'config', 'api-env.js');
const DEFAULT_URL = 'http://localhost:8000';

function leerVariablesDesdeEnv() {
  const vars = {
    UNIX_API_BASE_URL: DEFAULT_URL,
    UNIX_GOOGLE_CLIENT_ID: ''
  };
  if (!fs.existsSync(rutaEnv)) {
    return vars;
  }
  const contenido = fs.readFileSync(rutaEnv, 'utf8');
  const lineas = contenido.split(/\r?\n/);
  for (const linea of lineas) {
    const limpia = linea.trim();
    if (!limpia || limpia.startsWith('#')) continue;

    const matchUrl = limpia.match(/^UNIX_API_BASE_URL\s*=\s*(.*)$/);
    if (matchUrl) {
      const valor = matchUrl[1]
        .trim()
        .replace(/^['"]|['"]$/g, '')
        .replace(/^(https?):\/(?!\/)/i, '$1://')
        .replace(/\/+$/, '');
      if (valor) vars.UNIX_API_BASE_URL = valor;
      continue;
    }

    const matchGoogle = limpia.match(/^UNIX_GOOGLE_CLIENT_ID\s*=\s*(.*)$/);
    if (matchGoogle) {
      const valor = matchGoogle[1]
        .trim()
        .replace(/^['"]|['"]$/g, '');
      vars.UNIX_GOOGLE_CLIENT_ID = valor;
    }
  }
  return vars;
}

const envVars = leerVariablesDesdeEnv();
const apiUrl = envVars.UNIX_API_BASE_URL;
const googleClientId = envVars.UNIX_GOOGLE_CLIENT_ID;

const jsGenerado = `'use strict';
/* Archivo autogenerado por tools/sync-env.js a partir de .env */
window.UNIX_API_URL = ${JSON.stringify(apiUrl)};
window.UNIX_GOOGLE_CLIENT_ID = ${JSON.stringify(googleClientId)};
`;

fs.mkdirSync(path.dirname(rutaSalida), { recursive: true });
fs.writeFileSync(rutaSalida, jsGenerado, 'utf8');
console.log('[env:sync] window.UNIX_API_URL ->', apiUrl, '(', path.relative(raizProyecto, rutaSalida), ')');
console.log('[env:sync] window.UNIX_GOOGLE_CLIENT_ID ->', googleClientId ? '(configurado)' : '(vacío)');
