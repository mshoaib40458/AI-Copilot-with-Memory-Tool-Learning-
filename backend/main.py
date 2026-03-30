from fastapi import FastAPI, HTTPException, UploadFile, File, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from pydantic import BaseModel
import shutil
import os
import re
import logging
import socket
import warnings

# Reduce noisy low-level runtime logs before heavy ML imports happen.
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")

# ---------------------------------------------------------------------------
# Setup logging BEFORE creating any loggers
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler("copilot.log"),
        logging.StreamHandler()
    ]
)

# Keep app logs visible, silence very noisy dependency logs.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logging.getLogger("huggingface_hub").setLevel(logging.ERROR)
logging.getLogger("sentence_transformers").setLevel(logging.WARNING)
logging.getLogger("tensorflow").setLevel(logging.ERROR)
logging.getLogger("urllib3").setLevel(logging.WARNING)
logging.getLogger("transformers").setLevel(logging.ERROR)
logging.getLogger("faiss").setLevel(logging.ERROR)
logging.getLogger("faiss.loader").setLevel(logging.ERROR)
logging.getLogger("uvicorn.access").setLevel(logging.WARNING)

try:
    from requests.exceptions import RequestsDependencyWarning
    warnings.filterwarnings("ignore", category=RequestsDependencyWarning)
except Exception:
    pass

warnings.filterwarnings(
    "ignore",
    message=r"Warning: You are sending unauthenticated requests to the HF Hub.*",
)

logger = logging.getLogger(__name__)

from llm_agent import generate_response
from tools_engine import add_new_tool
from vector_store import ingest_document, reset_vector_store
from memory import get_short_term_memory
from database import SessionLocal, IngestedDocument, Interaction

# ---------------------------------------------------------------------------
# Rate limiter
# ---------------------------------------------------------------------------
from contextlib import asynccontextmanager

# ---------------------------------------------------------------------------
# Lifespan: Initialize on startup, cleanup on shutdown
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Just validate DB and vector store exist
    logger.info("Backend startup: validating storage")
    yield
    # Shutdown: cleanup happens here if needed
    logger.info("Backend shutdown")


# ---------------------------------------------------------------------------
# App + rate limiter
# ---------------------------------------------------------------------------
limiter = Limiter(key_func=get_remote_address)

app = FastAPI(title="Enterprise AI Copilot API", lifespan=lifespan)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# ---------------------------------------------------------------------------
# CORS
# ---------------------------------------------------------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


UPLOAD_DIR = "uploads"
DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 8000


def _pick_port(host: str, preferred_port: int, max_attempts: int = 20) -> int:
    """Return preferred_port if free, otherwise the next available port."""
    for port in range(preferred_port, preferred_port + max_attempts):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((host, port))
                return port
            except OSError:
                continue
    raise RuntimeError(
        f"No available port found in range {preferred_port}-{preferred_port + max_attempts - 1}"
    )


# ---------------------------------------------------------------------------
# Request models
# ---------------------------------------------------------------------------
class ChatRequest(BaseModel):
    user_id: str
    query: str


class ToolRequest(BaseModel):
    name: str
    description: str
    endpoint: str
    method: str
    schema_payload: str


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _sanitize_filename(filename: str) -> str:
    name = os.path.basename(filename)
    name = re.sub(r"[^\w.\-]", "_", name)
    return name


def _record_ingested(filename: str):
    db = SessionLocal()
    try:
        db.add(IngestedDocument(filename=filename))
        db.commit()
        logger.info(f"Document ingested: {filename}")
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to record ingested document {filename}: {str(e)}", exc_info=True)
        raise
    finally:
        db.close()


def _reset_knowledge_base() -> None:
    """Ensure each upload becomes the active source of truth for RAG."""
    db = SessionLocal()
    try:
        db.query(IngestedDocument).delete()
        db.query(Interaction).delete()
        db.commit()
        reset_vector_store()
        logger.info("Knowledge base reset: previous documents and chat memory cleared")
    except Exception as e:
        db.rollback()
        logger.error("Failed to reset knowledge base: %s", str(e), exc_info=True)
        raise
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.get("/")
async def health_check():
    current_port = getattr(app.state, "server_port", DEFAULT_PORT)
    return {
        "status": " Enterprise AI Copilot API is running",
        "docs": f"http://localhost:{current_port}/docs",
        "version": "1.0.0"
    }


@app.post("/api/chat")
@limiter.limit("10/minute")
async def chat(request: Request, body: ChatRequest):
    if not body.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty")

    response_text = generate_response(body.user_id, body.query)
    return {
        "user_id": body.user_id,
        "query": body.query,
        "response": response_text
    }


@app.post("/api/documents/upload")
@limiter.limit("5/minute")
async def upload_document(request: Request, file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided")

    safe_name = _sanitize_filename(file.filename)
    ext = os.path.splitext(safe_name)[1].lower()
    if ext not in (".pdf", ".txt"):
        raise HTTPException(status_code=400, detail="Only PDF and TXT files are supported")

    if ext == ".pdf":
        try:
            import pypdf  # noqa: F401
        except Exception:
            raise HTTPException(
                status_code=500,
                detail="PDF ingestion dependency missing: install 'pypdf' in the backend environment.",
            )

    os.makedirs(UPLOAD_DIR, exist_ok=True)
    file_path = os.path.join(UPLOAD_DIR, safe_name)

    # Replace previous RAG content with the new upload
    _reset_knowledge_base()


    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        success = ingest_document(file_path)
    except Exception as e:
        logger.error(f"Error during file processing {safe_name}: {str(e)}", exc_info=True)
        if os.path.exists(file_path):
            os.remove(file_path)
        raise HTTPException(status_code=500, detail=f"File processing error: {str(e)}")
    finally:
        if os.path.exists(file_path):
            os.remove(file_path)

    if success:
        try:
            _record_ingested(safe_name)
        except Exception as e:
            logger.warning(f"Document ingested to FAISS but DB record failed: {safe_name}")
            # Continue anyway - FAISS has it, just missing metadata
        return {
            "filename": safe_name,
            "status": f'"{safe_name}" is now the active knowledge base document (previous data cleared).'
        }
    logger.error(f"FAISS ingestion failed for {safe_name}")
    raise HTTPException(
        status_code=400,
        detail="Failed to ingest document. Check file format/encoding and backend logs for the exact cause.",
    )


@app.get("/api/documents")
async def list_documents():
    db = SessionLocal()
    try:
        docs = db.query(IngestedDocument).order_by(IngestedDocument.timestamp.desc()).all()
    finally:
        db.close()
    return {"documents": [{"id": d.id, "filename": d.filename, "timestamp": d.timestamp.isoformat()} for d in docs]}


@app.post("/api/tools/learn")
@limiter.limit("20/minute")
async def learn_tool(request: Request, tool: ToolRequest):
    result = add_new_tool(
        name=tool.name,
        desc=tool.description,
        endpoint=tool.endpoint,
        method=tool.method,
        schema=tool.schema_payload,
    )
    return {"status": result}


@app.get("/api/memory/{user_id}")
async def get_memory(user_id: str):
    history = get_short_term_memory(user_id, limit=10)
    return {"user_id": user_id, "history": history}


if __name__ == "__main__":
    import uvicorn
    import sys

    host = os.getenv("APP_HOST", DEFAULT_HOST)
    preferred_port = int(os.getenv("APP_PORT", str(DEFAULT_PORT)))
    selected_port = _pick_port(host, preferred_port)
    app.state.server_port = selected_port

    # Ensure output is not buffered
    sys.stdout.flush()
    print("\n" + "="*70, flush=True)
    print("🚀 Enterprise AI Copilot Backend Starting...", flush=True)
    print("="*70, flush=True)
    print(f"📍 Server: http://{host}:{selected_port}", flush=True)
    print(f"📖 Docs:   http://localhost:{selected_port}/docs", flush=True)
    print("📊 Logs:   copilot.log", flush=True)
    print("="*70 + "\n", flush=True)

    if selected_port != preferred_port:
        logger.warning(
            "Preferred port %s is busy. Using port %s instead.",
            preferred_port,
            selected_port,
        )

    logger.info("Starting Enterprise AI Copilot API on %s:%s", host, selected_port)

    # Run uvicorn server
    uvicorn.run(
        app,
        host=host,
        port=selected_port,
        log_level="info",
        access_log=False,
    )
