# Frontend — Sitio Web Comercial de UniX Driver

Sitio web estático de presentación y descarga de **UniX Driver** en Cartagena de Indias, listo para publicarse directamente en **GitHub Pages** mediante `.github/workflows/deploy-pages.yml`.

## Estructura

```text
frontend/
├── index.html                  # Landing page comercial (Hero, flujo de 3 etapas, exhibidor interactivo, Bento Cartagena, descarga + QR)
├── faq.html                    # Página dedicada de Preguntas Frecuentes en 2 columnas con acordeón accesible
├── img/
│   ├── cartagena-map-art.png   # Ilustración cartográfica arquitectónica de la bahía de Cartagena
│   └── app/                    # Capturas reales de la aplicación móvil Android
│       ├── 01-inicio.png
│       ├── 02-ofertas.png
│       ├── 03-seguimiento.png
│       └── 04-historial.png
└── assets/
    ├── css/
    │   └── styles.css          # Tokens de diseño, Bento grid, exhibidor interactivo, mockups y responsive
    └── js/
        ├── qrcode-svg.js       # Generador SVG de códigos QR (ISO/IEC 18004 Nivel M) sin dependencias
        └── app.js              # Constante APK_DOWNLOAD_URL, exhibidor de capturas, rutas, QR, acordeón FAQ y modales
```

## Actualizar enlace de descarga del APK

Edite la constante `APK_DOWNLOAD_URL` al inicio de [`assets/js/app.js`](assets/js/app.js) (y opcionalmente el `href` de respaldo en [`index.html`](index.html)):

```javascript
var APK_DOWNLOAD_URL = 'https://github.com/IvanS0524/Project-ISI-2026-2-G09/releases/latest/download/UniX-Driver.apk';
```

Tanto los botones de descarga como el código QR SVG se actualizan automáticamente a partir de esa URL.

## Ejecución local

Sirva la carpeta `frontend/` con cualquier servidor estático o abra `index.html` directamente en el navegador. No requiere compilación previa ni dependencias externas.

## Publicación en GitHub Pages

El repositorio incluye el workflow `.github/workflows/deploy-pages.yml` para desplegar automáticamente el contenido de `frontend/` en GitHub Pages cuando hay cambios en `main` o `master`.
