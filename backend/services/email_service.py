import html
import json
import logging
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from dotenv import load_dotenv

ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=ENV_PATH)

logger = logging.getLogger(__name__)

BREVO_SMTP_EMAIL_URL = "https://api.brevo.com/v3/smtp/email"
BREVO_TIMEOUT_SEC = 10


class EmailServiceError(RuntimeError):
    """Error controlado al intentar enviar un correo transaccional."""


def _construir_html_recuperacion(nombre: str, codigo: str) -> str:
    """Construye el cuerpo HTML limpio de UniX Driver para el código de 6 dígitos."""
    nombre_seguro = html.escape(str(nombre or "usuario").strip() or "usuario")
    codigo_seguro = html.escape(str(codigo).strip())
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <title>Recuperación de contraseña · UniX Driver</title>
</head>
<body style="margin:0;padding:24px;background-color:#F1F5F9;font-family:Arial,Helvetica,sans-serif;color:#0F172A;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:520px;margin:0 auto;background:#FFFFFF;border-radius:16px;overflow:hidden;border:1px solid #E2E8F0;">
    <tr>
      <td style="background:linear-gradient(135deg,#0A2540,#0B46C4);padding:24px 28px;color:#FFFFFF;">
        <div style="font-size:20px;font-weight:800;letter-spacing:-0.3px;">UniX Driver</div>
        <div style="font-size:13px;opacity:0.9;margin-top:4px;">Cartagena Movilidad</div>
      </td>
    </tr>
    <tr>
      <td style="padding:28px;">
        <h2 style="margin:0 0 12px 0;font-size:19px;color:#0A2540;">Restablece tu contraseña</h2>
        <p style="margin:0 0 16px 0;font-size:14px;line-height:1.6;color:#334155;">
          Hola <strong>{nombre_seguro}</strong>, recibimos una solicitud para cambiar la contraseña de tu cuenta en <strong>UniX Driver</strong>.
        </p>
        <p style="margin:0 0 12px 0;font-size:14px;color:#334155;">
          Ingresa el siguiente código de verificación en la aplicación:
        </p>
        <div style="margin:18px 0 22px 0;padding:18px;text-align:center;background:#EEF2FF;border:1px solid #C7D2FE;border-radius:12px;">
          <span style="font-family:'Courier New',Courier,monospace;font-size:32px;font-weight:800;letter-spacing:8px;color:#0B46C4;">{codigo_seguro}</span>
        </div>
        <p style="margin:0 0 12px 0;font-size:13px;line-height:1.5;color:#475569;">
          Este código tiene una vigencia de <strong>15 minutos</strong> y es de un solo uso.
        </p>
        <p style="margin:0;font-size:12.5px;line-height:1.5;color:#64748B;">
          Si no solicitaste este restablecimiento, puedes ignorar este correo de forma segura. Tu contraseña actual seguirá protegida.
        </p>
      </td>
    </tr>
    <tr>
      <td style="padding:16px 28px;background:#F8FAFC;border-top:1px solid #E2E8F0;font-size:12px;color:#64748B;text-align:center;">
        UniX Driver · Cartagena de Indias, Colombia
      </td>
    </tr>
  </table>
</body>
</html>"""


def enviar_codigo_recuperacion(destinatario: str, nombre: str, codigo: str) -> bool:
    """
    Envía un correo con el código de recuperación de 6 dígitos usando la API REST de Brevo.
    Lanza EmailServiceError si faltan variables de configuración o si Brevo responde error.
    """
    api_key = (os.getenv("BREVO_API_KEY") or "").strip()
    sender_email = (os.getenv("BREVO_SENDER_EMAIL") or "").strip()
    sender_name = (os.getenv("BREVO_SENDER_NAME") or "UniX Driver").strip() or "UniX Driver"

    if not api_key or not sender_email:
        logger.warning("Brevo no configurado: faltan BREVO_API_KEY o BREVO_SENDER_EMAIL.")
        raise EmailServiceError(
            "El servicio de envío de correos no está disponible en este momento. Intenta más tarde."
        )

    correo_destino = str(destinatario or "").strip().lower()
    if not correo_destino:
        raise EmailServiceError("El correo de destino no es válido.")

    payload = {
        "sender": {
            "name": sender_name,
            "email": sender_email,
        },
        "to": [
            {
                "email": correo_destino,
                "name": str(nombre or correo_destino).strip() or correo_destino,
            }
        ],
        "subject": "Código de recuperación de contraseña · UniX Driver",
        "htmlContent": _construir_html_recuperacion(nombre, codigo),
    }

    req = Request(
        BREVO_SMTP_EMAIL_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )

    try:
        with urlopen(req, timeout=BREVO_TIMEOUT_SEC) as resp:
            status_code = getattr(resp, "status", None) or resp.getcode()
            if status_code is not None and not (200 <= int(status_code) < 300):
                logger.error("Brevo respondió estado HTTP inesperado: %s", status_code)
                raise EmailServiceError(
                    "No se pudo enviar el correo de recuperación. Inténtalo nuevamente en unos minutos."
                )
            return True
    except HTTPError as exc:
        logger.error("Error HTTP desde Brevo al enviar correo de recuperación (status=%s).", exc.code)
        raise EmailServiceError(
            "No se pudo enviar el correo de recuperación en este momento. Inténtalo nuevamente más tarde."
        ) from exc
    except (URLError, TimeoutError, OSError) as exc:
        logger.error("Error de red al conectar con Brevo: %s", type(exc).__name__)
        raise EmailServiceError(
            "No fue posible conectar con el servicio de correo. Verifica tu conexión e inténtalo de nuevo."
        ) from exc
