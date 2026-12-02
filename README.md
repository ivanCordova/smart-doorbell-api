# Smart Doorbell

Infraestructura unificada de un videoportero inteligente para **ESP32-CAM**. Este repositorio agrupa los servicios de visión por computadora, voz y procesamiento de lenguaje natural (asistente con palabra clave "Portero"), y está preparado para incorporar nuevos servicios bajo `services/`.

## Servicios

| Servicio | Contenedor | Puerto | Descripción |
|---|---|---|---|
| `services/api` | `doorbell_api` | `8000` | Gateway de video: recibe el stream MJPEG, detecta/reconoce rostros, registra eventos y expone el panel web. |
| `services/voice` | `doorbell_voice` | `8001` | Servicio de voz: wake word "Portero", captura con Vosk y respuestas por TTS (Piper neuronal, respaldo espeak). |
| `services/nlu` | `doorbell_nlu` | `8010` (interno) | PLN de 4 capas: normalización léxica, dependencias con spaCy y ontología de acceso; devuelve intención, individuo y estado. |

Flujo de integración:

```
ESP32-CAM --MJPEG--> doorbell-api --anuncio--> doorbell-voice
                           ^                        |  ^
                           |   voice-command        |  | transcripción
                           +------------------------+  v
                                              doorbell-nlu
                                                   |
                                          /api/status (CHECK)
```

Cuando `doorbell-api` detecta una persona, notifica a `doorbell-voice` en `/api/voice/announce`, que solo anuncia al visitante. **Toda orden debe empezar con la palabra clave "Portero"**: el servicio de voz la detecta, envía la transcripción a `doorbell-nlu` en `/api/nlu/interpret`, reproduce la respuesta (`tts`) y devuelve la orden (`cmd`) a `/api/system/voice-command`. Para `CHECK`, el servicio NLU consulta `/api/status` y `/api/system/status` para responder con datos reales.


## Características

- Stream en vivo del ESP32-CAM retransmitido al navegador en formato MJPEG.
- Detección de rostros con `face_detection_yunet.onnx`.
- Reconocimiento facial con `face_recognition_sface.onnx` (similitud coseno, umbral `0.363`).
- Registro de personas con foto subida o capturada desde el stream.
- Historial de eventos con la imagen anotada.
- Wake word configurable (por defecto "Portero") y captura de comandos en español con Vosk.
- PLN modular: normaliza conservando acentos, ignora muletillas, extrae lemas/dependencias con spaCy y bloquea negaciones ("no abras" ≠ "abre").
- Ontología de acceso: resuelve sinónimos (`zaguán` → `PORTON_COCHERA`), valida estado y evita re-disparar hardware en órdenes redundantes.
- Relé de la cámara: `OPEN` llama a `/relay/on` y `REJECT` a `/relay/off` sobre la IP del stream configurada en la web, ignorando el puerto MJPEG (por ejemplo `:81`).
- Anuncios y respuestas por TTS neuronal con Piper (respaldo espeak).
- Mitigación de eco: se descarta el audio capturado durante el TTS y se aplica un cooldown antes de volver a escuchar la palabra clave.
- Persistencia simple: metadatos en `services/api/known_faces/persons.json` y capturas en `services/api/captures/`.

## Estructura del repositorio

```
.
├── docker-compose.yml          # Compose único para todos los servicios
├── .env.example                # Variables de entorno de ejemplo
├── services/
│   ├── api/
│   │   ├── app/main.py
│   │   ├── app/relay.py               # Relé HTTP de la cámara (/relay/on|off)
│   │   ├── tests/test_relay.py
│   │   ├── templates/
│   │   ├── models/             # Modelos ONNX (no se versionan)
│   │   ├── captures/           # Capturas de eventos (no se versionan)
│   │   ├── known_faces/        # Rostros registrados (no se versionan)
│   │   ├── Dockerfile
│   │   ├── .dockerignore
│   │   └── requirements.txt
│   ├── voice/
│   │   ├── app/audio_asr.py          # Capa acústica: sounddevice + Vosk (WFST)
│   │   ├── app/voice_service.py      # Wake word, FSM y TTS
│   │   ├── Dockerfile
│   │   ├── .dockerignore
│   │   └── requirements.txt
│   └── nlu/
│       ├── app/preprocesador.py      # Capa léxica (regex precompiladas)
│       ├── app/analizador_sintactico.py  # spaCy: ROOT, lemas, obj/obl/nmod, negación
│       ├── app/ontologia.py          # Clases, individuos y axiomas de estado
│       ├── app/actuador.py           # Ejecución simulada / hook de hardware
│       ├── app/main.py               # Orquestación y prueba en consola
│       ├── app/intents.py            # Frases legacy de compatibilidad
│       ├── app/nlu_service.py        # Adaptador HTTP
│       ├── Dockerfile
│       ├── .dockerignore
│       └── requirements.txt
```

## Stack tecnológico por sección de la arquitectura

Resumen de lenguajes, tecnologías y librerías usadas en cada parte del sistema:

| Sección de la arquitectura | Lenguajes | Tecnologías / frameworks | Librerías y modelos principales |
|---|---|---|---|
| Infraestructura y orquestación | YAML, Dockerfile, Bash | Docker, Docker Compose v2, healthchecks | Imágenes `python:3.11-slim`; `curl`, `urllib` (stdlib) |
| Gateway de video (`services/api`) | Python 3.11, HTML5, CSS3, JavaScript | FastAPI, Uvicorn, MJPEG, Jinja2 | OpenCV, NumPy, Pydantic, `python-multipart`; modelos ONNX YuNet y SFace |
| Panel web | HTML5, CSS3, JavaScript (vanilla) | Fetch API, FormData, `multipart/x-mixed-replace` | Sin framework de frontend |
| Servicio de voz (`services/voice`) | Python 3.11 | FastAPI, Uvicorn, FSM por hilos, ALSA/PipeWire | `sounddevice`, Vosk, Piper, `pyttsx3` + espeak-ng |
| Servicio NLU (`services/nlu`) | Python 3.11 | FastAPI, Uvicorn, PLN de 4 capas | spaCy + `es_core_news_sm`, `re`, `dataclasses`, `enum` |
| Comunicación entre servicios | JSON sobre HTTP | REST, red interna de Docker Compose | `urllib.request` (stdlib) |
| ESP32-CAM (hardware externo) | C++ (firmware Arduino, fuera del repo) | Servidor HTTP MJPEG y endpoints de relé | Cámara MJPEG en `:81`, relé HTTP `/relay/on` y `/relay/off` |
| Persistencia | JSON, JPG | Sistema de archivos y estado en memoria | `json` (stdlib), OpenCV para imágenes |

### Infraestructura y orquestación

- **Lenguajes:** YAML (`docker-compose.yml`), Dockerfile y Bash (comandos de operación y healthchecks).
- **Tecnologías:** Docker, Docker Compose v2 y una red interna de Compose que resuelve los nombres `doorbell-api`, `doorbell-voice` y `doorbell-nlu`.
- **Base de las imágenes:** `python:3.11-slim` para los tres servicios.
- **Healthchecks:** ejecutados con `python -c` y `urllib.request` de la biblioteca estándar.
- **Dependencias del sistema:** `libglib2.0-0` y `curl` en el API; `libportaudio2`, `espeak-ng`, `alsa-utils`, `libasound2-plugins`, `pulseaudio-utils`, `libgomp1`, `unzip` y `libatomic1` en voz.
- **Persistencia de contenedores:** volúmenes bind para `captures/` y `known_faces/`, además del socket de PipeWire y `/dev/snd`.

### Gateway de video — `services/api`

- **Lenguajes:** Python 3.11 en el backend; HTML5, CSS3 y JavaScript en las plantillas.
- **Framework HTTP:** FastAPI sobre Uvicorn, con modelos de entrada validados por Pydantic.
- **Visión por computadora:** OpenCV (`opencv-python-headless`) y NumPy.
  - Detección de rostros con `cv2.FaceDetectorYN` y el modelo ONNX **YuNet**.
  - Reconocimiento facial con `cv2.FaceRecognizerSF` y el modelo ONNX **SFace** (similitud coseno).
  - Captura del stream MJPEG con `cv2.VideoCapture`, codificación JPEG con `cv2.imencode` y anotación de imágenes con `cv2.rectangle` / `cv2.putText`.
- **Streaming:** `StreamingResponse` de FastAPI/Starlette con `multipart/x-mixed-replace` para retransmitir MJPEG al navegador.
- **Plantillas:** Jinja2 (`Jinja2Templates`) para renderizar `home.html` y `register.html`.
- **Carga de archivos:** `python-multipart` para el formulario de registro de personas.
- **Concurrencia:** `threading` (hilos daemon para el bucle de captura y las notificaciones de voz), `asyncio` y cerrojos (`RLock` / `Lock`).
- **Comunicación saliente:** `urllib.request` de la biblioteca estándar para llamar al relé y al servicio de voz.
- **Persistencia:** metadatos en `known_faces/persons.json` con el módulo `json`; fotos y capturas como archivos JPG.
- **Utilidades de la stdlib:** `re`, `os`, `time`, `datetime`, `contextlib.asynccontextmanager` y `typing`.
- **Pruebas:** `unittest` y `unittest.mock` en `tests/test_relay.py` (sin dependencias adicionales).

### Panel web

- **Lenguajes:** HTML5, CSS3 y JavaScript estándar (sin transpiladores ni frameworks como React o Vue).
- **Renderizado:** plantillas Jinja2 servidas por FastAPI.
- **Interacción:** Fetch API para consultar `/api/system/status`, registrar personas y cambiar la URL del stream; `FormData` para enviar imágenes.
- **Video:** etiqueta `<img>` apuntando a `/video_feed`, que consume el stream MJPEG del backend.
- **Estilos:** CSS embebido con variables, Grid y media queries; no usa Tailwind, Bootstrap ni preprocesadores.
- **Actualización:** `setInterval` y actualización del DOM para reflejar estado de cámara, IA e historial.

### Servicio de voz — `services/voice`

- **Lenguaje:** Python 3.11.
- **Framework HTTP:** FastAPI sobre Uvicorn, con Pydantic para los cuerpos de las peticiones.
- **Reconocimiento de voz (ASR):** Vosk (`vosk>=0.3.45`) con el modelo `vosk-model-small-es-0.42` y `KaldiRecognizer` (decodificación WFST).
- **Captura de audio:** `sounddevice` (enlace a PortAudio) mediante `RawInputStream` a 16 kHz, mono, `int16`.
- **Procesamiento concurrente:** `threading`, `queue.Queue` y una máquina de estados finitos (`ESPERA_WAKEWORD`, `ANUNCIANDO`, `ESCUCHA_COMANDO`).
- **TTS neuronal:** `piper-tts` con modelos ONNX (por defecto `es_MX-claude-high`), síntesis a WAV con el módulo `wave` y reproducción con `aplay`.
- **TTS de respaldo:** `pyttsx3` sobre `espeak-ng` (voz `roa/es-419` por defecto).
- **Audio del sistema:** ALSA, PortAudio, PipeWire/PulseAudio y `libasound2-plugins`; `asound.conf` redirige el dispositivo ALSA predeterminado a PulseAudio/PipeWire.
- **Subprocess y archivos temporales:** `subprocess`, `tempfile` y `pathlib` para generar y reproducir los WAV.
- **Comunicación saliente:** `urllib.request` (stdlib) para consultar al NLU y enviar la orden al API.
- **Utilidades de la stdlib:** `os`, `json`, `re`, `time` y `threading`.

### Servicio NLU — `services/nlu`

- **Lenguaje:** Python 3.11.
- **Framework HTTP:** FastAPI sobre Uvicorn, con Pydantic para validar `{"text": ...}`.
- **PLN / sintaxis:** spaCy `>=3.7` con el modelo español `es_core_news_sm`; extracción de lemas, dependencias (`ROOT`, `obj`, `obl`, `nmod`) y detección de negación mediante `advmod`.
- **Capa léxica:** módulo `re` con expresiones regulares precompiladas para limpiar muletillas y ruido del ASR.
- **Capa semántica / ontología:** `dataclasses`, `enum.Enum`, `typing` y `threading.RLock`; estados de los puntos de acceso en memoria.
- **Capa de ejecución:** módulo `json` para trazar acciones y un hook preparado para integrar hardware (`RPi.GPIO`, `pyserial` o `paho-mqtt`), sin dependencias activas.
- **Compatibilidad:** `intents.py` usa `re` y `unicodedata` para las frases heredadas del prototipo.
- **Comunicación saliente:** `urllib.request` (stdlib) para consultar `/api/status` y `/api/system/status` del API cuando la intención es `CHECK`.
- **Pruebas:** runner de aceptación propio con `python -m app.main --verificar` y ejecución de una frase con `python -m app.main "abre la puerta"`.

### Comunicación entre servicios

- **Protocolo:** HTTP/JSON (REST) sobre la red interna de Docker Compose.
- **Cliente HTTP:** `urllib.request` de la biblioteca estándar en los tres servicios; no se usa `requests` ni `httpx`.
- **Endpoints de integración:** `/api/voice/announce` (API → voz), `/api/nlu/interpret` (voz → NLU) y `/api/system/voice-command` (voz → API).
- **Video:** MJPEG sobre HTTP con `multipart/x-mixed-replace`.
- **Configuración:** variables de entorno inyectadas por `docker-compose.yml` y documentadas en `.env.example`.

### ESP32-CAM y hardware externo

- **Firmware:** C++ sobre Arduino (fuera de este repositorio); no se compila ni se despliega desde aquí.
- **Stream:** servidor HTTP MJPEG accesible en el puerto `81` (configurable con `ESP32_STREAM_URL`).
- **Relé:** endpoints HTTP `/relay/on` y `/relay/off` en el puerto HTTP estándar del dispositivo; el API los invoca con `urllib.request`.
- **Integración local:** el API consume el stream con OpenCV y deriva la URL del relé a partir de la misma IP configurada en el panel web.

### Resumen de lenguajes y herramientas transversales

- **Lenguajes:** Python 3.11, HTML5, CSS3, JavaScript, YAML, JSON, Dockerfile y Bash.
- **Control de versiones:** Git.
- **Contenedores:** Docker y Docker Compose v2.
- **Pruebas:** `unittest` / `unittest.mock` en el API y runner de aceptación en el NLU.
- **Documentación de API:** metadatos de FastAPI (título y endpoints), sin generación OpenAPI adicional.

## Requisitos

- Docker y Docker Compose v2.
- Stream MJPEG accesible desde la cámara, por ejemplo `http://192.168.8.32:81/mjpeg`.
- Raspberry Pi (arm64) o Linux para el servicio de voz con audio real.
- Acceso a `/dev/snd` y pertenencia al grupo `audio` del host.

Las imágenes descargan automáticamente los modelos durante el build:

- API: modelos ONNX de OpenCV Zoo (`YuNet` + `SFace`) si no están en `services/api/models/`.
- Voz: `vosk-model-small-es-0.42` desde `alphacephei.com`.
- NLU: `es_core_news_sm` de spaCy (se descarga durante el build).

## Configuración

Copia el archivo de ejemplo y ajusta los valores:

```bash
cp .env.example .env
```

| Variable | Descripción | Valor por defecto |
|---|---|---|
| `ESP32_STREAM_URL` | URL del stream MJPEG del ESP32-CAM | `http://192.168.8.32:81/mjpeg` |
| `CAMERA_ROTATION` | Rotación del frame de cámara: `none`, `cw90`, `ccw90`, `180` | `cw90` |
| `RELAY_TIMEOUT` | Timeout de la petición HTTP al relé de la cámara | `1.5` |
| `AUDIO_GID` | GID del grupo `audio` del host | `29` |
| `WAKE_WORD` | Palabra clave que activa al asistente | `portero` |
| `WAKE_TIMEOUT` | Segundos de espera por la orden tras la palabra clave | `6.0` |
| `WAKE_COOLDOWN` | Silencio tras cada TTS para evitar eco | `0.8` |
| `VOICE_DEDUPE_S` | Deduplicación de reintentos HTTP en el servicio de voz | `3.0` |
| `VISIT_GAP_S` | Sin detecciones durante este tiempo cierra la visita | `15.0` |
| `VISIT_REMINDER_S` | Recordatorio si la visita sigue sin resolver (`0` desactiva) | `60.0` |
| `CAPTURE_COOLDOWN_S` | Cadencia para guardar capturas/historial | `6.0` |
| `NLU_TIMEOUT` | Timeout al consultar `doorbell-nlu` | `2.0` |

Verifica el GID del grupo de audio en el host:

```bash
getent group audio
```

## Ejecución con Docker

```bash
docker compose up -d --build
```

- Panel web: <http://localhost:8000>
- Salud del API: <http://localhost:8000/api/status>
- Salud de voz: <http://localhost:8001/health>
- Salud del NLU: solo interna (`http://doorbell-nlu:8010/health`)

Comandos útiles:

```bash
docker compose ps
docker compose logs -f doorbell-api doorbell-voice doorbell-nlu
docker compose down
```

Ejemplo de interacción (con el micrófono habilitado):

```
Bocina: Iván está en la puerta. Di la palabra clave si deseas dar una orden.
Usuario: Portero, abre la puerta.
Bocina: Abriendo la puerta enseguida.
```

También funciona con pausa: decir "Portero", esperar el "¿Te escucho?" y luego "no abras" o "quién hay".

El anuncio se hace **una sola vez por visita**. Mientras la persona siga en la puerta, se emite un recordatorio cada `VISIT_REMINDER_S` segundos (60 s por defecto) y se detiene en cuanto llega una orden reconocida (`OPEN`, `REJECT` o `CHECK`). Si la persona desaparece y vuelve, se considera una visita nueva. Los anuncios nunca interrumpen una orden en curso: el estado `active_visit` se puede consultar en `/api/status`.

## Audio en Raspberry Pi (Bluetooth / PipeWire)

En Linux, una bocina Bluetooth **no aparece como tarjeta ALSA**: la gestiona PipeWire/PulseAudio. Por eso el contenedor de voz se conecta al servidor de audio del usuario en lugar de usar únicamente `/dev/snd`.

El compose de `doorbell-voice`:

- Monta el socket `/run/user/<UID>/pulse/native` y el cookie `~/.config/pulse/cookie`.
- Define `PULSE_SERVER`, `PULSE_COOKIE` y `MIC_ENABLED`.
- Instala `libasound2-plugins` y configura `/etc/asound.conf` para que `aplay` (usado por `pyttsx3`) salga por PipeWire.
- Sigue el **sink predeterminado** de PipeWire. Si la bocina Bluetooth está conectada y seleccionada, el audio sale por ella.

Variables relevantes en `.env`:

```env
PULSE_UID=1000
PULSE_COOKIE_PATH=/home/ivan/.config/pulse/cookie
MIC_ENABLED=false
```

Comprobaciones útiles en el host:

```bash
id -u
wpctl status
wpctl inspect @DEFAULT_AUDIO_SINK@ | grep node.name
ls -l /run/user/1000/pulse/native ~/.config/pulse/cookie
```

Si el Pi arranca sin iniciar sesión gráfica, habilita la sesión persistente del usuario para que PipeWire exista siempre:

```bash
sudo loginctl enable-linger ivan
```

Con `MIC_ENABLED=false` el servicio **solo reproduce anuncios**: no escucha la palabra clave ni comandos. Para habilitar la escucha, define `MIC_ENABLED=true` (y opcionalmente `AUDIO_INPUT_DEVICE`). Usar el micrófono de la misma bocina Bluetooth puede provocar eco; por eso, al terminar cada TTS se descarta el audio en cola, se reinician los recognizers y se aplica `WAKE_COOLDOWN` antes de volver a detectar "Portero". Si aún hay falsos disparos, baja el volumen de la bocina o activa la cancelación de eco de PipeWire.

Si no hay salida de audio disponible, el servicio arranca igualmente en **modo log** (`audio_available: false`) y no tumba el contenedor.

## TTS neuronal con Piper

El servicio usa **Piper** para sintetizar voz de forma local y natural. La voz por defecto es `es_MX-claude-high` (español de México, 22.05 kHz, licencia Apache-2.0).

- El modelo se descarga durante el build y queda en `/code/models/piper/`.
- Piper carga el modelo una sola vez al arrancar y sintetiza cada frase a un WAV temporal que se reproduce con `aplay` → PipeWire.
- Si Piper no está disponible, el servicio usa `espeak-ng` como respaldo (voz `roa/es-419` por defecto).

Variables relevantes:

```env
TTS_ENGINE=piper          # piper | espeak | auto
PIPER_VOICE=es_MX-claude-high
PIPER_LENGTH_SCALE=1.0    # menor = más rápido, mayor = más pausado
PIPER_VOLUME=1.0
ESPEAK_VOICE=roa/es-419   # Latinoamérica; usa roa/es para España
```

Para cambiar de voz, edita `PIPER_VOICE` en `.env` y reconstruye:

```bash
docker compose build doorbell-voice
docker compose up -d doorbell-voice
```

Voces disponibles (muestras en <https://rhasspy.github.io/piper-samples/>):

| Voz | Acento | Calidad | Licencia |
|---|---|---|---|
| `es_MX-claude-high` | México | high | Apache-2.0 |
| `es_ES-davefx-medium` | España | medium | CC0 |
| `es_ES-sharvard-medium` | España (2 voces) | medium | CC BY 3.0 |
| `es_AR-daniela-high` | Argentina | high | CC BY-SA 4.0 |

`piper-tts` se distribuye bajo GPL-3.0; revisa la licencia si vas a redistribuir el proyecto.

Prueba de audio:

```bash
docker exec doorbell_voice curl -s -X POST http://localhost:8001/api/voice/test \
  -H 'Content-Type: application/json' \
  -d '{"text":"Hola, soy el portero. ¿Deseas abrir la puerta?"}'
```

El endpoint `/health` indica el motor activo:

```json
{
  "audio_available": true,
  "tts_engine": "piper",
  "piper_voice": "es_MX-claude-high"
}
```

## Agregar un nuevo servicio (por ejemplo, audio)

1. Crea `services/audio/` con su `app/`, `Dockerfile`, `requirements.txt` y `.dockerignore`.
2. Añade el bloque del servicio en el `docker-compose.yml` de la raíz.
3. Usa los nombres de servicio (`doorbell-api`, `doorbell-voice`, `doorbell-audio`) como hostnames dentro de la red de Compose.
4. Documenta sus variables en `.env.example`.

## Endpoints del API

| Método | Ruta | Descripción |
|---|---|---|
| `GET` | `/` | Panel principal |
| `GET` | `/register-view` | Formulario de registro de personas |
| `GET` | `/video_feed` | Stream MJPEG retransmitido |
| `GET` | `/api/system/status` | Estado, historial y URL actual |
| `POST` | `/api/system/stream-url` | Cambiar la URL del stream |
| `POST` | `/api/system/toggle-ai` | Activar/desactivar la IA |
| `GET` | `/api/persons` | Listar personas registradas |
| `POST` | `/api/persons/register` | Registrar persona |
| `DELETE` | `/api/persons/{person_id}` | Eliminar persona |
| `GET` | `/api/status` | Healthcheck y resumen del sistema |
| `POST` | `/api/system/voice-command` | Recibir órdenes del servicio de voz (`OPEN`→relé on, `REJECT`→relé off) |

### Control del relé de la cámara

La URL del relé se deriva en cada orden de `system_state["stream_url"]`, es
decir, de la IP que se haya configurado desde la aplicación web. El puerto del
stream **no se propaga**: en la ESP32-CAM `:81` suele ser un servidor MJPEG
exclusivo, mientras que el relé responde en el puerto HTTP estándar (`80` para
`http`, `443` para `https`).

| Orden | Petición |
|---|---|
| `OPEN` | `GET http://IP_DE_LA_CAMARA/relay/on` |
| `REJECT` | `GET http://IP_DE_LA_CAMARA/relay/off` |
| `CHECK` / `NONE` | Sin petición al relé |

Por ejemplo, si el stream está en `http://192.168.8.32:81/mjpeg`, la orden de
apertura va a `http://192.168.8.32/relay/on`. Si desde la web se cambia a
`http://10.0.0.5:81/mjpeg`, la siguiente orden usa
`http://10.0.0.5/relay/on` sin reiniciar nada. Se conservan las credenciales
de la URL, si las hubiera.

`Cierra la puerta` y `No abras el portón` llegan como `REJECT`, por lo que
ambos envían `/relay/off` (operación idempotente). Si la cámara no responde en
`RELAY_TIMEOUT` segundos, se imprime un aviso y la orden sigue respondiendo
`OK`.

```bash
curl -s -X POST http://localhost:8000/api/system/stream-url \
  -H 'Content-Type: application/json' \
  -d '{"url":"http://192.168.8.32:81/mjpeg"}'

curl -s -X POST http://localhost:8000/api/system/voice-command \
  -H 'Content-Type: application/json' \
  -d '{"command":"OPEN"}'
# -> {"status":"ok","executed":"OPEN","relay":"on"}
```

## Endpoints del servicio de voz

| Método | Ruta | Descripción |
|---|---|---|
| `GET` | `/health` | Estado del servicio, `wake_word` y disponibilidad de audio |
| `POST` | `/api/voice/announce` | Anunciar visitante (la orden requiere la palabra clave) |
| `POST` | `/api/voice/test` | Reproducir una frase de prueba por la salida de audio |

## Endpoints del servicio NLU

| Método | Ruta | Descripción |
|---|---|---|
| `GET` | `/health` | Estado del servicio y lista de intenciones |
| `GET` | `/api/nlu/intents` | Intenciones soportadas con su comando y respuesta |
| `POST` | `/api/nlu/interpret` | Interpretar una orden: `{"text":"no abras la puerta"}` |

Ejemplo de respuesta:

```json
{
  "estado": "ACCION_NEGADA",
  "intent": "RECHAZAR",
  "cmd": "REJECT",
  "tts": "Entendido, no abriré.",
  "confidence": 0.95,
  "accion": null,
  "individuo": null,
  "texto_normalizado": "no abras la puerta",
  "debug": {
    "analisis": {
      "valido": true,
      "lema_accion": "abrir",
      "lemas_objetivo": ["puerta"],
      "negado": true
    }
  }
}
```

Estados posibles: `LISTO`, `ACCION_NEGADA`, `FUERA_DOMINIO`, `REDUNDANTE`,
`REQUIERE_PIN` y `COMPATIBILIDAD` (frases heredadas). La trazabilidad en
consola muestra `[LÉXICO]`, `[SINTÁCTICO]`, `[ONTOLOGÍA]`, `[ACCIÓN]` y,
cuando aplica, `[COMPATIBILIDAD]`.

Frases admitidas:

| Intención | Individuo | Ejemplos |
|---|---|---|
| `ABRIR_PUERTA` | `PUERTA_PRINCIPAL` / `PORTON_COCHERA` | "abre la puerta", "desbloquea el zaguán de la cochera", "abre la reja" |
| `RECHAZAR` | `PUERTA_PRINCIPAL` / `PORTON_COCHERA` | "no abras el portón", "cierra la puerta", "tranca el garaje" |
| `CONSULTA` | — | "quién hay", "hay alguien", "revisa la cámara" |
| `DESCONOCIDO` | — | "hoy hace mucho calor afuera" |

Las frases del prototipo que la ontología no modela ("deja entrar",
"adelante", "sí") siguen funcionando vía `intents.py` y se marcan con
`estado: COMPATIBILIDAD`.

## Ejecución local sin Docker

API:

```bash
cd services/api
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

export ESP32_STREAM_URL="http://192.168.8.32:81/mjpeg"
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Voz:

```bash
cd services/voice
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

export API_SERVICE_URL="http://localhost:8000"
export NLU_SERVICE_URL="http://localhost:8010"
export WAKE_WORD="portero"
uvicorn app.voice_service:app --host 0.0.0.0 --port 8001
```

NLU:

```bash
cd services/nlu
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python -m spacy download es_core_news_sm

export API_SERVICE_URL="http://localhost:8000"
uvicorn app.nlu_service:app --host 0.0.0.0 --port 8010
```

Prueba de los casos de aceptación del pipeline (sin micrófono ni Docker):

```bash
cd services/nlu
python -m app.main --verificar
python -m app.main "abre la puerta"   # una sola frase
```

Para la ejecución local del servicio de voz necesitas descargar el modelo Vosk en `services/voice/models/`:

```bash
curl -fsSL -o /tmp/vosk.zip https://alphacephei.com/vosk/models/vosk-model-small-es-0.42.zip
unzip -q /tmp/vosk.zip -d services/voice/models
```

## Notas

- El sistema compara cada rostro detectado contra todos los rostros registrados y elige la mejor coincidencia sobre el umbral.
- Si no hay coincidencia, la persona se marca como **Desconocido** y la captura se resalta en rojo.
- Las capturas antiguas se eliminan automáticamente al superar `MAX_CAPTURES`.
- Las notificaciones al servicio de voz se envían en un hilo aparte para no bloquear el bucle de captura.
- El NLU usa un modelo spaCy local (`es_core_news_sm`): normaliza, extrae el núcleo verbal y sus dependencias, detecta negación con `advmod` y valida la intención contra la ontología antes de ejecutar.
- El estado de `PUERTA_PRINCIPAL`, `PORTON_COCHERA` y `CAMARA_EXTERIOR` vive en memoria dentro de `doorbell-nlu`; se reinicia al recrear el contenedor. `/health` lo expone en `estados`.
- Si `doorbell-nlu` no responde, el servicio de voz responde "No pude procesar la orden en este momento" y no envía ninguna orden al API.
