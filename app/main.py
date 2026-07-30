# -*- coding: utf-8 -*-
"""
main.py
-------
API + servidor web para el asistente de consulta del Manual ENDCH.

- POST /api/preguntar          -> responde preguntas usando ChromaDB
- POST /api/feedback            -> registra respuesta positiva / negativa
- POST /api/respuesta-manual    -> el usuario agrega su propia pregunta/respuesta
- GET  /api/admin/exportar      -> descarga JSON (usuario + contraseña, HTTP Basic Auth)
- GET  /api/admin/negativas     -> ver feedback negativo (HTTP Basic Auth)
- GET  /                        -> front-end estático
"""

import json
import os
import secrets
import threading
import uuid
from datetime import datetime, timezone
from typing import List, Optional

import chromadb
from chromadb.utils import embedding_functions
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# -------------------------------------------------------------------------
# Configuración
# -------------------------------------------------------------------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

REFERENCE_JSON = os.path.join(BASE_DIR, "reference", "endch_qa_chromadb.json")

DATA_DIR = os.environ.get("DATA_DIR", os.path.join(BASE_DIR, "data"))
CHROMA_DB_PATH = os.path.join(DATA_DIR, "chroma_endch_db")
APRENDIDO_JSON = os.path.join(DATA_DIR, "aprendido.json")
NEGATIVAS_JSON = os.path.join(DATA_DIR, "negativas.json")

COLLECTION_NAME = "endch_manual"
EMBEDDING_MODEL_NAME = "paraphrase-multilingual-mpnet-base-v2"

N_RESULTADOS_DEFAULT = 3
UMBRAL_DISTANCIA = 0.6

ADMIN_USER = os.environ.get("ADMIN_USER", "1123581321LRlg")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")  # obligatorio, ver docker-compose.yml

os.makedirs(DATA_DIR, exist_ok=True)

_lock = threading.Lock()
security = HTTPBasic()

app = FastAPI(title="Asistente ENDCH - Manual de Usuario")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# -------------------------------------------------------------------------
# Utilidades de archivos JSON
# -------------------------------------------------------------------------
def _leer_json_lista(path: str) -> List[dict]:
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            contenido = json.load(f)
            return contenido if isinstance(contenido, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def _escribir_json_lista(path: str, datos: List[dict]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)


def _cargar_referencia() -> List[dict]:
    return _leer_json_lista(REFERENCE_JSON)


def _cargar_aprendido() -> List[dict]:
    return _leer_json_lista(APRENDIDO_JSON)


def _agregar_a_aprendido(entrada: dict) -> None:
    with _lock:
        datos = _leer_json_lista(APRENDIDO_JSON)
        datos.append(entrada)
        _escribir_json_lista(APRENDIDO_JSON, datos)


def _agregar_a_negativas(entrada: dict) -> None:
    with _lock:
        datos = _leer_json_lista(NEGATIVAS_JSON)
        datos.append(entrada)
        _escribir_json_lista(NEGATIVAS_JSON, datos)


def _nuevo_id() -> str:
    return f"usr-{uuid.uuid4().hex[:12]}"


def _ahora_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# -------------------------------------------------------------------------
# ChromaDB
# -------------------------------------------------------------------------
_embedding_fn = None
_chroma_client = None
_collection = None


def _get_embedding_fn():
    global _embedding_fn
    if _embedding_fn is None:
        _embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name=EMBEDDING_MODEL_NAME
        )
    return _embedding_fn


def _construir_metadata(item: dict) -> dict:
    return {
        "respuesta": item["respuesta"],
        "seccion": item.get("seccion", "") or "",
        "perfil": item.get("perfil", "") or "",
    }


def _asegurar_coleccion():
    """Conecta a la colección persistente; si no existe, la construye con
    el JSON de referencia + lo que ya se haya aprendido de los usuarios."""
    global _chroma_client, _collection

    if _collection is not None:
        return _collection

    embedding_fn = _get_embedding_fn()
    _chroma_client = chromadb.PersistentClient(path=CHROMA_DB_PATH)

    existentes = [c.name for c in _chroma_client.list_collections()]
    if COLLECTION_NAME in existentes:
        _collection = _chroma_client.get_collection(
            name=COLLECTION_NAME, embedding_function=embedding_fn
        )
        return _collection

    _collection = _chroma_client.create_collection(
        name=COLLECTION_NAME,
        embedding_function=embedding_fn,
        metadata={"hnsw:space": "cosine"},
    )

    datos = _cargar_referencia() + _cargar_aprendido()
    if datos:
        BATCH = 64
        ids = [d["id"] for d in datos]
        documents = [d["pregunta"] for d in datos]
        metadatas = [_construir_metadata(d) for d in datos]
        for i in range(0, len(ids), BATCH):
            _collection.add(
                ids=ids[i : i + BATCH],
                documents=documents[i : i + BATCH],
                metadatas=metadatas[i : i + BATCH],
            )

    return _collection


def _agregar_documento_a_coleccion(item: dict) -> None:
    coleccion = _asegurar_coleccion()
    coleccion.add(
        ids=[item["id"]],
        documents=[item["pregunta"]],
        metadatas=[_construir_metadata(item)],
    )


@app.on_event("startup")
def _on_startup():
    _asegurar_coleccion()


# -------------------------------------------------------------------------
# Modelos de datos (API)
# -------------------------------------------------------------------------
class PreguntaRequest(BaseModel):
    pregunta: str = Field(..., min_length=1)
    perfil: Optional[str] = None
    seccion: Optional[str] = None
    n_resultados: Optional[int] = None


class ResultadoItem(BaseModel):
    pregunta_relacionada: str
    respuesta: str
    seccion: str
    perfil: str
    distancia: float


class PreguntaResponse(BaseModel):
    pregunta_usuario: str
    confianza_baja: bool
    resultados: List[ResultadoItem]


class FeedbackRequest(BaseModel):
    pregunta_usuario: str
    respuesta_mostrada: str
    seccion: Optional[str] = ""
    perfil: Optional[str] = ""
    tipo: str  # "positiva" | "negativa"


class RespuestaManualRequest(BaseModel):
    pregunta: str = Field(..., min_length=1)
    respuesta: str = Field(..., min_length=1)
    seccion: Optional[str] = "General"
    perfil: Optional[str] = "Todos"


# -------------------------------------------------------------------------
# Autenticación admin (HTTP Basic)
# -------------------------------------------------------------------------
def _verificar_admin(credenciales: HTTPBasicCredentials = Depends(security)):
    if not ADMIN_PASSWORD:
        raise HTTPException(
            status_code=500,
            detail="El servidor no tiene configurada ADMIN_PASSWORD. Defínela en el archivo .env",
        )
    usuario_ok = secrets.compare_digest(credenciales.username, ADMIN_USER)
    password_ok = secrets.compare_digest(credenciales.password, ADMIN_PASSWORD)
    if not (usuario_ok and password_ok):
        raise HTTPException(
            status_code=401,
            detail="Credenciales inválidas",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credenciales.username


# -------------------------------------------------------------------------
# Endpoints API
# -------------------------------------------------------------------------
@app.get("/api/salud")
def salud():
    return {"estado": "ok"}


@app.post("/api/preguntar", response_model=PreguntaResponse)
def preguntar(payload: PreguntaRequest):
    coleccion = _asegurar_coleccion()

    filtros = {}
    if payload.perfil:
        filtros["perfil"] = payload.perfil
    if payload.seccion:
        filtros["seccion"] = payload.seccion

    where = None
    if len(filtros) == 1:
        where = filtros
    elif len(filtros) > 1:
        where = {"$and": [{k: v} for k, v in filtros.items()]}

    n = payload.n_resultados or N_RESULTADOS_DEFAULT

    try:
        resultados = coleccion.query(
            query_texts=[payload.pregunta],
            n_results=n,
            where=where,
        )
    except Exception as exc:  # p.ej. filtro sin coincidencias
        raise HTTPException(status_code=400, detail=str(exc))

    preguntas = resultados["documents"][0]
    metadatas = resultados["metadatas"][0]
    distancias = resultados["distances"][0]

    items = [
        ResultadoItem(
            pregunta_relacionada=p,
            respuesta=m["respuesta"],
            seccion=m.get("seccion", ""),
            perfil=m.get("perfil", ""),
            distancia=d,
        )
        for p, m, d in zip(preguntas, metadatas, distancias)
    ]

    confianza_baja = (not items) or (items[0].distancia > UMBRAL_DISTANCIA)

    return PreguntaResponse(
        pregunta_usuario=payload.pregunta,
        confianza_baja=confianza_baja,
        resultados=items,
    )


@app.post("/api/feedback")
def feedback(payload: FeedbackRequest):
    if payload.tipo not in ("positiva", "negativa"):
        raise HTTPException(status_code=400, detail="tipo debe ser 'positiva' o 'negativa'")

    if payload.tipo == "positiva":
        entrada = {
            "id": _nuevo_id(),
            "pregunta": payload.pregunta_usuario,
            "respuesta": payload.respuesta_mostrada,
            "seccion": payload.seccion or "General",
            "perfil": payload.perfil or "Todos",
            "origen": "confirmada_por_usuario",
            "fecha": _ahora_iso(),
        }
        _agregar_a_aprendido(entrada)
        _agregar_documento_a_coleccion(entrada)
        return {"mensaje": "Gracias, se reforzó la base de conocimiento."}

    # negativa: se registra para revisión, no se agrega al índice
    entrada = {
        "pregunta": payload.pregunta_usuario,
        "respuesta_mostrada": payload.respuesta_mostrada,
        "seccion": payload.seccion or "",
        "perfil": payload.perfil or "",
        "fecha": _ahora_iso(),
    }
    _agregar_a_negativas(entrada)
    return {"mensaje": "Gracias por el feedback, quedó registrado para revisión."}


@app.post("/api/respuesta-manual")
def respuesta_manual(payload: RespuestaManualRequest):
    entrada = {
        "id": _nuevo_id(),
        "pregunta": payload.pregunta,
        "respuesta": payload.respuesta,
        "seccion": payload.seccion or "General",
        "perfil": payload.perfil or "Todos",
        "origen": "manual_usuario",
        "fecha": _ahora_iso(),
    }
    _agregar_a_aprendido(entrada)
    _agregar_documento_a_coleccion(entrada)
    return {"mensaje": "Tu pregunta y respuesta fueron agregadas a la base de conocimiento."}


@app.get("/api/admin/exportar")
def admin_exportar(
    incluir_original: bool = Query(False, description="Incluye las preguntas originales del manual"),
    _usuario: str = Depends(_verificar_admin),
):
    aprendido = _cargar_aprendido()
    datos = (_cargar_referencia() + aprendido) if incluir_original else aprendido

    contenido = json.dumps(datos, ensure_ascii=False, indent=2)
    nombre_archivo = f"endch_qa_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"

    return JSONResponse(
        content=json.loads(contenido),
        headers={"Content-Disposition": f'attachment; filename="{nombre_archivo}"'},
    )


@app.get("/api/admin/negativas")
def admin_negativas(_usuario: str = Depends(_verificar_admin)):
    return _leer_json_lista(NEGATIVAS_JSON)


# -------------------------------------------------------------------------
# Front-end estático (debe ir al final para no tapar las rutas /api/*)
# -------------------------------------------------------------------------
app.mount("/", StaticFiles(directory=os.path.join(BASE_DIR, "static"), html=True), name="static")
