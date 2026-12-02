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
