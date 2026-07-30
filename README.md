# Asistente ENDCH — Manual de Usuario (ChromaDB + FastAPI + Docker)

Servicio web que responde preguntas sobre el Manual de Usuario de la ENDCH usando
ChromaDB para búsqueda semántica. Los usuarios pueden calificar las respuestas
(👍/👎) o escribir su propia respuesta cuando el asistente no acierta; todo eso
se guarda y se suma a la base de conocimiento en caliente (sin reiniciar el
contenedor). Un botón discreto en el pie de página permite exportar el JSON
completo (original + aprendido) con usuario y contraseña.

## 1. Configurar credenciales de administrador

```bash
cp .env.example .env
```

Edita `.env` y define una contraseña segura:

```
ADMIN_USER=1123581321LRlg
ADMIN_PASSWORD=tu_contraseña_segura
```

`ADMIN_USER` ya viene con el valor que indicaste; `ADMIN_PASSWORD` es
obligatorio: si no lo defines, el contenedor no arranca.

## 2. Construir y levantar el servicio

```bash
docker compose up --build -d
```

La primera construcción tarda varios minutos porque descarga el modelo de
embeddings (`paraphrase-multilingual-mpnet-base-v2`, ~1.1 GB) dentro de la
imagen. Los arranques posteriores son rápidos.

La aplicación queda disponible en:

```
http://localhost:3339
```

## 3. Persistencia de datos

La carpeta `./data` (en el host) se monta como volumen en `/app/data` dentro
del contenedor y contiene:

- `chroma_endch_db/` — índice vectorial persistente.
- `aprendido.json` — preguntas/respuestas confirmadas o escritas por usuarios.
- `negativas.json` — feedback negativo (para revisión manual, no se indexa).

El JSON original del manual (`endch_qa_chromadb.json`) va dentro de la imagen
en `/app/reference/` y nunca se sobreescribe; sirve como base fija que se
combina con lo aprendido la primera vez que se crea el índice.

Para reiniciar todo desde cero (borrar lo aprendido e índice):

```bash
docker compose down
rm -rf ./data/*
docker compose up -d
```

## 4. Endpoints principales

| Método | Ruta                     | Descripción                                              |
|--------|--------------------------|------------------------------------------------------------|
| POST   | `/api/preguntar`         | `{pregunta, perfil?, seccion?}` → respuesta más relevante  |
| POST   | `/api/feedback`          | `{pregunta_usuario, respuesta_mostrada, tipo}` (positiva/negativa) |
| POST   | `/api/respuesta-manual`  | `{pregunta, respuesta, seccion?, perfil?}`                 |
| GET    | `/api/admin/exportar`    | Descarga JSON completo (requiere usuario/contraseña, HTTP Basic Auth) |
| GET    | `/api/admin/negativas`   | Feedback negativo registrado (requiere usuario/contraseña) |
| GET    | `/api/salud`             | Chequeo de salud                                            |

## 5. Actualizar el manual original

Si el manual cambia, reemplaza `app/reference/endch_qa_chromadb.json`, borra
`./data/chroma_endch_db` y reinicia el contenedor para reconstruir el índice
desde cero (lo aprendido de usuarios en `aprendido.json` se conserva y se
vuelve a indexar automáticamente).

## 6. Notas de seguridad

- Cambia `ADMIN_PASSWORD` antes de exponer el servicio fuera de tu red local.
- Si vas a exponerlo en internet, coloca el contenedor detrás de HTTPS
  (por ejemplo con un reverse proxy como Caddy o Nginx + Let's Encrypt), ya
  que HTTP Basic Auth viaja en texto claro sobre HTTP simple.
