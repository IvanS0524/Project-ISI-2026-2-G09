# Manual de Usuario — UniX Driver (Cartagena de Indias)

Bienvenido a **UniX Driver**, la aplicación que te permite comparar tarifas, tiempos de llegada y solicitar viajes urbanos en **Cartagena de Indias** desde un solo lugar, comparando opciones simuladas de **Uber**, **DiDi** e **inDrive**.

---

## 1. Requisitos e Instalación

### 1.1. Requisitos Mínimos
- **Dispositivo Android** (Android 6.0 o superior, `minSdkVersion = 23`) o navegador web moderno (Chrome, Edge o Safari).
- **Conexión activa a Internet** (Wi-Fi o datos móviles) para consultar tarifas, mapas y registrar viajes.
- **Permiso de ubicación (GPS)** opcional, recomendado si deseas usar tu ubicación actual como punto de recogida.

### 1.2. Instalación en Android (archivo APK)
1. Ingresa a la sección de descargas de la web oficial o a [GitHub Releases (`IvanS0524/Project-ISI-2026-2-G09`)](https://github.com/IvanS0524/Project-ISI-2026-2-G09/releases) y descarga el activo **`UniX-Driver.apk`** correspondiente a la última versión publicada.
2. Toca el archivo desde el administrador de archivos o notificaciones.
3. Si Android solicita autorización para instalar aplicaciones de fuentes externas, activa la opción **"Permitir desde esta fuente"** para tu navegador o gestor de archivos.
4. Presiona **Instalar** y luego **Abrir** para iniciar **UniX Driver**.

### 1.3. Uso desde Navegador Web
También puedes abrir la aplicación abriendo el archivo web compilado o accediendo a la URL de despliegue web publicada por el equipo. El funcionamiento y la sincronización con tu cuenta son idénticos a la versión móvil.

---

## 2. Guía del Pasajero

### 2.1. Registro e Inicio de Sesión
Al abrir la aplicación verás la pantalla de bienvenida **"¡Bienvenido de nuevo!"**:

1. **Crear una cuenta nueva:**
   - Toca la pestaña **Crear cuenta**.
   - Ingresa tu **Nombre completo**, **Correo electrónico**, **Contraseña** (mínimo 6 caracteres) y **Confirmar contraseña**.
   - Toca **Crear mi cuenta**. Verás una confirmación y volverás automáticamente a la pestaña de inicio de sesión.
2. **Iniciar sesión (correo o Google):**
   - En la pestaña **Iniciar sesión**, escribe tu **Correo electrónico** y tu **Contraseña** (puedes usar el ícono del ojo para ver lo que escribes y activar *"Recordar mis datos"*).
   - También puedes tocar **Continuar con Google** para autenticarte mediante **Google OAuth 2.0** con tu cuenta de Google.
   - Toca **Iniciar sesión** para entrar a la pantalla principal de viajes.
3. **Recuperar acceso por correo electrónico:**
   - Si olvidaste tu clave, selecciona **¿Olvidaste tu contraseña?**, escribe tu correo registrado y solicita el código de verificación.
   - Por seguridad, el sistema muestra una confirmación genérica (*"Si el correo está registrado, recibirás un código de 6 dígitos"*, con espera de `60 s` entre reenvíos) y envía el código vía **Brevo** a tu bandeja de entrada (nunca se muestra el código en pantalla).
   - Ingresa el código de 6 dígitos recibido en tu correo junto con tu nueva contraseña para restablecer el acceso.

---

### 2.2. Selección de Origen, Destino y Tipo de Vehículo
En la pestaña **Inicio** verás el mapa de Cartagena en la parte superior y la tarjeta para planificar tu viaje:

1. **Elegir el Origen:**
   - Al entrar, si otorgaste permiso de ubicación (**GPS**), la aplicación detecta tu posición actual automáticamente; si no lo compartiste, verás el aviso *"Selecciona tu punto de origen"* (sin un origen fijo predeterminado).
   - Toca el recuadro **Origen** para elegir **Usar mi ubicación actual** (GPS), seleccionar un origen frecuente o escribir el nombre de un barrio o sitio de Cartagena (desde `3` caracteres busca automáticamente lugares en la ciudad).
2. **Elegir el Destino:**
   - Toca **¿A dónde vas?** (*Elige tu destino*).
   - Puedes filtrar por categoría (**Barrios de Cartagena**, hoteles, centros comerciales, restaurantes, clínicas, etc.) o escribir en el buscador.
   - **Búsqueda inteligente de sitios y direcciones:** El buscador muestra coincidencias instantáneas sobre los **212 barrios oficiales** y lugares verificados. Si escribes un sitio específico (por ejemplo, un hotel, monumento o calle) que no aparece al instante, espera medio segundo sin pulsar nada adicional: aparecerá brevemente el mensaje **"Buscando en Cartagena..."** y el listado mostrará las opciones encontradas con su barrio de referencia y ubicación exacta para que solo tengas que tocar **Elegir**.
3. **Elegir Moto o Carro:**
   - Selecciona **Moto** o **Carro** antes de buscar. Verás la ruta trazada en el mapa y el precio estimado actualizado en pantalla.
4. **Consultar alternativas:**
   - Toca **Buscar opciones**.

---

### 2.3. Comparación de Ofertas (`Uber`, `DiDi`, `inDrive`)
En la pantalla de **Ofertas disponibles**:
- Verás el mapa de tu ruta y las alternativas comparativas de **Uber**, **DiDi** e **inDrive** *(cotizaciones simuladas para comparación en plataforma)*.
- La opción con mejor equilibrio entre precio, tiempo de llegada y calificación aparece destacada con la etiqueta **RECOMENDADA**.
- Cada tarjeta muestra el **nombre de la plataforma**, **nombre del conductor**, **modelo y placa del vehículo**, **calificación**, **tiempo estimado de llegada** y **tarifa total**.
- Toca la tarjeta de tu preferencia para solicitar el viaje.

---

### 2.4. Solicitud, Seguimiento, Política No-Show y Cancelación del Viaje
1. **Conductor asignado (confirmación en `60 s`):** Revisa el resumen del viaje, conductor, placa, tiempo estimado de llegada y tarifa, y confirma dentro de los primeros **60 segundos** (de lo contrario la solicitud se cancela automáticamente sin penalización).
2. **Conductor en camino:** Verás el reloj de cuenta regresiva y el progreso de llegada hasta el punto de recogida.
   - **Cancelar viaje:** Si necesitas cancelar antes de abordar o durante el servicio, toca el botón **Cancelar viaje**, elige un motivo de la lista (o selecciona *Otro motivo* para escribir el detalle) y confirma la cancelación (las políticas de cancelación en *En camino* y *En curso* son consistentes en ambas vistas).
3. **Conductor ha llegado y Política *No-Show* (`45 s`):** Cuando el conductor llegue al punto de recogida, dispones de **45 segundos** de cortesía para tocar **Iniciar viaje**. Si vence el tiempo sin abordar, el sistema aplica cancelación por inasistencia (*No-Show*) con recargo de **`$ 3.000 COP`**; al acumular **3 incidencias**, las nuevas solicitudes se bloquean temporalmente durante **5 minutos**.
4. **Cobro y Viaje Completado:** Al finalizar el recorrido verás el desglose de tarifa, comisión UniX y método de pago. Toca **Confirmar pago** (la app registra el cierre en la nube antes de mostrar el comprobante) para obtener tu recibo digital del trayecto y regresar a **Inicio** cuando lo desees.

> **Retorno automático al viaje activo:** Si cambias de pestaña mientras tienes un viaje en curso, aparecerá en la parte inferior el banner flotante **«Viaje activo»** (`Ver viaje`) y al tocar **Inicio** regresarás directo al seguimiento actual.

---

### 2.5. Consulta de Historial, Mi Perfil y pestaña Más
En la barra de navegación inferior dispones de cuatro pestañas principales:
- **Inicio:** Planificación, solicitud y seguimiento de tu viaje activo (además del acceso desde el banner flotante **Viaje activo** si te encuentras en otra pestaña).
- **Historial:** Lista exclusiva de tus viajes realizados y cancelados (con filtro por estado e indicadores de viajes completados, cancelados y total facturado). Tu historial es estrictamente privado para tu cuenta y nunca se mezcla con el de otras cuentas que inicien sesión en el mismo teléfono.
- **Perfil:** Muestra tus iniciales, fecha de registro, cantidad de **Viajes realizados**, un formulario para editar y guardar tu **Nombre completo**, **Teléfono** y **Fecha de nacimiento** (el correo no es editable por seguridad), la opción **Eliminar mi cuenta** (desactiva la cuenta en el servidor) y **Cerrar sesión**.
- **Más:** Menú informativo con acceso directo a *Acerca de UniX Driver*, *Términos y condiciones*, *Ayuda y soporte* y *Cerrar sesión*.

---

## 3. Guía del Administrador

El rol **Administrador** permite supervisar el estado general de la plataforma desde el mismo aplicativo móvil. Por seguridad, **no existe registro abierto para administradores**: el acceso se realiza iniciando sesión en la pantalla principal con una cuenta autorizada.

### 3.1. Pestaña `Panel` (Resumen Ejecutivo)
Al ingresar como Administrador verás el tablero principal con cuatro indicadores en vivo:
- **Pasajeros activos:** Total de cuentas de pasajeros habilitadas actualmente.
- **Viajes finalizados:** Cantidad total de recorridos completados.
- **Comisión vigente:** Porcentaje actual aplicado por la plataforma.
- **Ingresos por comisión:** Sumatoria calculada de comisiones generadas.

Debajo cuentas con **Accesos rápidos** (*Usuarios*, *Comisión*, *Reportes*) y el listado de **Viajes recientes**. En la barra superior puedes tocar el ícono de **recargar** para refrescar datos en vivo, el ícono de **perfil** o el botón **Salir**.

### 3.2. Pestaña `Usuarios` (Control de Cuentas y Privacidad)
1. Utiliza la barra de búsqueda superior para filtrar usuarios por nombre o correo, o toca las pestañas **Todos**, **Activos**, **Inactivos** y **Suspendidos**.
2. **Privacidad y protección de datos (Ley 1581 de 2012 - Habeas Data):** Por defecto, los correos electrónicos y teléfonos de los usuarios aparecen **enmascarados** en las tarjetas (por ejemplo: `car•••@correo.com` y `300 •••• 67`).
3. Si necesitas verificar el contacto puntual de un usuario, toca el **botón con ícono de ojo** en su tarjeta para mostrar u ocultar únicamente sus datos, manteniendo protegidos los demás registros.
4. Para suspender o habilitar el acceso a un pasajero, toca **Inactivar cuenta** o **Activar cuenta**; el cambio se guarda de inmediato y actualiza los contadores del Panel.

### 3.3. Pestaña `Comisión` (Reglas Tarifarias e Historial)
1. **Actualizar porcentaje:** En el recuadro **Actualizar porcentaje (%)** escribe la nueva tasa (entre `0` y `100`), revisa la simulación automática sobre un viaje ejemplo de `$ 10.000` y presiona **Actualizar comisión**.
2. **Historial de configuraciones:** Muestra todas las tasas históricas y la regla marcada como **ACTIVA**. Si deseas volver a aplicar una tasa anterior sin digitarla de nuevo, toca el botón **Activar** junto a cualquier regla inactiva.
3. **Comisiones generadas por viaje:** Presenta el registro contable anonimizado por viaje (ID de comisión, ID de viaje, plataforma, fecha, tarifa base, tasa aplicada, monto de comisión y estado) sin exponer rutas individuales ni barrios de los pasajeros.

### 3.4. Pestaña `Reportes` (Analítica de Demanda)
Ofrece métricas consolidadas en tiempo real:
- **Resumen operativo:** Total de viajes finalizados, en curso, cancelados y tarifa promedio.
- **Ingresos y participación por plataforma:** Comparativa visual de demanda y facturación estimada entre **Uber**, **DiDi** e **inDrive** *(plataformas simuladas)*.
- **Top 5 destinos en Cartagena:** Ranking de los barrios más solicitados por los pasajeros.

### 3.5. Perfil del Administrador y Marco Legal
Toca el **ícono de persona** en la esquina superior derecha del Panel para abrir la ventana **"Perfil del Administrador y Aspectos Legales"**:
- Permite actualizar tu **Nombre completo**, **Teléfono** y **Fecha de nacimiento** (el correo permanece de solo lectura) presionando **Guardar cambios**.
- Incluye la sección informativa **"Marco Legal, Privacidad y Términos de Administración"** sobre la **Ley 1581 de 2012 (Habeas Data)**, trazabilidad de comisiones y uso identificativo de marcas externas.

---

## 4. Preguntas Frecuentes y Solución de Problemas Básicos

| Situación | Causa Probable | Solución Recomendada |
| :--- | :--- | :--- |
| **Aparece un mensaje indicando que no se pudo conectar con el servidor.** | Sin acceso a Internet o servidor temporalmente inaccesible. | Verifica tu conexión Wi-Fi o datos móviles e inténtalo de nuevo tras unos segundos. |
| **El botón *"Buscar opciones"* permanece bloqueado.** | Falta seleccionar un origen, un destino o aún no se completa el cálculo de la ruta. | Verifica que tanto **Origen** como **Destino** tengan un lugar válido seleccionado y espera 1–2 segundos a que aparezca el precio estimado. |
| **No encuentro un hotel, clínica o sitio turístico al escribirlo rápido.** | El lugar no está en el catálogo local de barrios y requiere resolución adicional. | Escribe al menos `3` caracteres del nombre en Cartagena y espera ~0.5 segundos a que desaparezca *"Buscando en Cartagena..."* para elegir el resultado exacto. |
| **El botón *"Usar mi ubicación actual"* indica permiso denegado.** | El usuario rechazó el permiso de ubicación en Android o en el navegador. | Ingresa a *Ajustes del teléfono → Aplicaciones → UniX Driver → Permisos → Ubicación* y selecciona **"Permitir solo mientras se usa la app"**, o busca tu origen manualmente en la lista. |
| **Veo viajes antiguos o diferentes al cambiar de cuenta en el mismo móvil.** | Cada cuenta consulta su propio historial en la nube desde cero. | Toca el botón **Cerrar sesión** desde *Perfil* o *Más* antes de entregar el teléfono a otro usuario e inicia sesión con la nueva cuenta para cargar únicamente sus viajes. |
| **¿Las tarifas mostradas de Uber, DiDi e inDrive son cobros reales en esas apps?** | Alcance académico de comparación unificada. | No. Las plataformas actúan como **proveedores simulados** dentro de UniX Driver para demostrar la comparación multicriterio de precios, tiempos y liquidación de comisiones en Cartagena. |
