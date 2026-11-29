'use strict';
/* ============================================================
   UniX Driver · CONFIGURACIÓN CENTRAL
   ------------------------------------------------------------
   Todo lo configurable del servicio vive aquí. Nada de precios
   está escrito en el código de los destinos: si se cambia este
   archivo (o la configuración administrativa dentro de la app)
   cambian los precios de los 747 lugares a la vez.

   IMPORTANTE SOBRE LAS TARIFAS
   ----------------------------
   `parametros` contiene los valores del modelo anterior,
   conservados como REFERENCIA operativa provisional
   (estado: 'provisional'). No son precios comerciales
   definitivos: reemplázalos por los que definas.
   Si dejas un valor en null, la app NO muestra precio y avisa
   «Tarifa no configurada» en lugar de inventar una cifra.
   ============================================================ */

window.UNIX_CONFIG = {
  version: '1.0.0',

  /* ---------- Tarifas por kilómetro ---------- */
  tarifas: {
    moneda: 'COP',
    // 'inicial_aproximado' → tabla inicial cargada (editable)
    // 'definitivo'         → valores comerciales ya aprobados
    estado: 'inicial_aproximado',

    // Para dejar una tarifa SIN definir usa null: la app mostrará
    // «Tarifa no configurada» y no permitirá solicitar el viaje.
    parametros: {
      // 'lineal'  → precio = base + km × porKm, con redondeo a 100 y pisos realistas
      // 'tramos'  → precio = primerKm + ((kmCobrable - 1) × porKm)
      modo: 'lineal',

      // Valores proporcionales coherentes con el backend para Cartagena.
      primerKm: { moto: 2500, carro: 5500 },
      porKm:    { moto: 700, carro: 1500 },
      minimo:   { moto: 2500, carro: 5500 },  // tarifas mínimas realistas por vehículo (COP)
      // La motocicleta se calcula como este porcentaje del precio del automóvil.
      motoPct: 0.45,
      base:     { moto: 1600, carro: 3500 },

      redondeo: 100,
      recargos: [
        // Desactivado por defecto; se puede activar y dar un % desde la app.
        { id: 'trayecto-largo', nombre: 'Recargo por distancia', activo: false, desde_km: 15, pct: 0 }
      ]
    },

    // Tabla de referencia proporcional.
    referencia: {
      nota: 'Tarifas proporcionales por distancia con mínimos realistas para trayectos cortos.',
      formula: 'auto = max(5.500, round_100(3.500 + km × 1.500)) · moto = max(2.500, round_100(auto × 0,45))',
      tabla: [
        { km: 1, carro: 5500, moto: 2500 }, { km: 2, carro: 6500, moto: 2900 },
        { km: 3, carro: 8000, moto: 3600 }, { km: 4, carro: 9500, moto: 4300 },
        { km: 5, carro: 11000, moto: 5000 }, { km: 6, carro: 12500, moto: 5600 },
        { km: 7, carro: 14000, moto: 6300 }, { km: 8, carro: 15500, moto: 7000 },
        { km: 9, carro: 17000, moto: 7700 }, { km: 10, carro: 18500, moto: 8300 }
      ]
    },

    // Referencia histórica del modelo por zonas (ya NO se usa para cobrar).
    historico: {
      nota: 'Tarifas fijas por zona vigentes antes del cálculo por kilómetro.',
      corto: { moto: 5000, carro: 15000, rango: 'hasta 3 km' },
      medio: { moto: 9000, carro: 20000, rango: '3 – 7 km' },
      largo: { moto: 14000, carro: 32000, rango: 'más de 7 km' }
    }
  },

  /* ---------- Mapas y rutas ---------- */
  mapas: {
    // 'osm' (por defecto, sin claves) | 'google' (requiere apiKey)
    proveedor: 'osm',
    osm: {
      osrm: 'https://router.project-osrm.org',
      nominatim: 'https://nominatim.openstreetmap.org',
      teselas: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
      teselasAlt: 'https://a.tile.openstreetmap.org/{z}/{x}/{y}.png',
      atribucion: '© OpenStreetMap · rutas OSRM',
      timeoutMs: 9000
    },
    google: {
      // Rellenar para usar Google Maps Platform (Directions + Geocoding).
      apiKey: null,
      directions: 'https://maps.googleapis.com/maps/api/directions/json',
      geocode: 'https://maps.googleapis.com/maps/api/geocode/json'
    }
  },

  /* ---------- Backend API REST (inyectado desde .env vía config/api-env.js) ---------- */
  api: {
    baseUrl: (typeof window !== 'undefined' && window.UNIX_API_URL) || 'http://localhost:8000',
    fallbackUrls: [],
    timeoutMs: 8000
  },

  /* ---------- Integraciones de plataformas ----------
     'aws_rest'      → cotización y persistencia en el backend FastAPI (AWS EC2 + S3 + RDS)
                       con respaldo local automático si no hay red.
     'no_integrado'  → las tarifas comparadas se calculan localmente. */
  integraciones: {
    plataformas: 'aws_rest',
    pagos: 'aws_rest',
    autenticacion: 'aws_rds'
  },

  /* ---------- Origen por defecto (desactivado: usa ubicación GPS compartida o selección manual) ---------- */
  origenSugerido: null
};
