"""Control del relé de la ESP32-CAM mediante HTTP.

La URL se deriva siempre del stream configurado en la aplicación web, de modo
que un cambio de IP se refleja en la próxima orden sin reiniciar el servicio.
"""

import urllib.request
from typing import Optional
from urllib.parse import urlsplit, urlunsplit

ESTADOS_RELAY = {"on", "off"}


def _netloc_sin_puerto(netloc: str) -> str:
    """Conserva usuario/contraseña y host, pero elimina el puerto explícito."""
    usuario, separador, hostinfo = netloc.rpartition("@")
    if hostinfo.startswith("["):
        fin = hostinfo.find("]")
        host = hostinfo[: fin + 1] if fin != -1 else hostinfo
    else:
        host = hostinfo.split(":", 1)[0]
    return f"{usuario}{separador}{host}"


def url_relay(stream_url: str, estado: str) -> Optional[str]:
    """Convierte ``http://IP:81/mjpeg`` en ``http://IP/relay/<on|off>``.

    El puerto del stream se descarta deliberadamente: en la ESP32-CAM suele
    ser un servidor MJPEG exclusivo (:81), mientras que el relé responde en
    el puerto HTTP estándar del esquema (80 para http, 443 para https). Se
    conservan esquema, host y credenciales; se descartan ruta, query y
    fragmento.
    """
    estado = (estado or "").strip().lower()
    if estado not in ESTADOS_RELAY:
        return None

    try:
        partes = urlsplit((stream_url or "").strip())
    except ValueError:
        return None

    if not partes.scheme or not partes.hostname:
        return None

    netloc = _netloc_sin_puerto(partes.netloc)
    return urlunsplit((partes.scheme, netloc, f"/relay/{estado}", "", ""))


def accionar_relay(stream_url: str, estado: str, timeout: float = 1.5) -> bool:
    """Lanza el GET al relé. Nunca propaga errores hacia la API."""
    url = url_relay(stream_url, estado)
    if url is None:
        print(f"⚠️ [Relé] No se pudo construir la URL desde {stream_url!r} ({estado!r}).")
        return False

    try:
        with urllib.request.urlopen(url, timeout=timeout) as respuesta:
            codigo = getattr(respuesta, "status", None) or respuesta.getcode()
            print(f"🔌 [Relé] {estado.upper()} -> {url} (HTTP {codigo})")
        return True
    except Exception as exc:
        print(f"⚠️ [Relé] Fallo al enviar {estado} a {url}: {exc}")
        return False
