from langchain_community.vectorstores import FAISS
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.document_loaders import PyPDFLoader, TextLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
import os
import logging
import threading
import shutil
import io
from contextlib import redirect_stdout, redirect_stderr

logger = logging.getLogger(__name__)

VECTOR_DB_PATH = "faiss_index"

_embeddings: HuggingFaceEmbeddings | None = None
_embeddings_lock = threading.Lock()

# Module-level singleton — loaded once, reused on every query
_store: FAISS | None = None
_store_lock = threading.Lock()  # Thread safety


def _get_embeddings() -> HuggingFaceEmbeddings:
    """Lazily load embeddings and silence noisy library startup output."""
    global _embeddings
    if _embeddings is None:
        with _embeddings_lock:
            if _embeddings is None:
                sink = io.StringIO()
                with redirect_stdout(sink), redirect_stderr(sink):
                    _embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")
    return _embeddings


def _init_store() -> FAISS:
    """Load from disk if it exists, otherwise create and persist a seed index."""
    try:
        if os.path.exists(VECTOR_DB_PATH):
            logger.info("Loading FAISS index from disk")
            return FAISS.load_local(
                VECTOR_DB_PATH, _get_embeddings(), allow_dangerous_deserialization=True
            )
        logger.info("Creating new FAISS index")
        db = FAISS.from_texts(
            ["Enterprise AI Copilot initialization document."], _get_embeddings()
        )
        db.save_local(VECTOR_DB_PATH)
        return db
    except Exception as e:
        logger.error(f"FAISS initialization failed: {str(e)}", exc_info=True)
        raise


def get_vector_store() -> FAISS:
    """Return the cached FAISS index, initialising it on first call (thread-safe)."""
    global _store
    if _store is None:
        with _store_lock:
            # Double-check lock pattern for thread safety
            if _store is None:
                _store = _init_store()
    return _store


def ingest_document(file_path: str) -> bool:
    global _store
    try:
        if file_path.endswith(".pdf"):
            loader = PyPDFLoader(file_path)
        elif file_path.endswith(".txt"):
            loader = TextLoader(file_path)
        else:
            logger.warning(f"Unsupported file type: {file_path}")
            return False

        documents = loader.load()
        if not documents:
            logger.warning(f"No documents loaded from {file_path}")
            return False

        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000, chunk_overlap=200, length_function=len
        )
        docs = text_splitter.split_documents(documents)
        if not docs:
            logger.warning(f"No document chunks created from {file_path}")
            return False

        db = get_vector_store()
        db.add_documents(docs)
        db.save_local(VECTOR_DB_PATH)
        # Keep singleton in sync with the updated on-disk index
        _store = db
        
        logger.info(f"Successfully ingested {len(docs)} chunks from {file_path}")
        return True
    except Exception as e:
        logger.error(f"Document ingestion failed for {file_path}: {str(e)}", exc_info=True)
        return False


def reset_vector_store() -> None:
    """Clear FAISS index and reset in-memory singleton."""
    global _store
    with _store_lock:
        if os.path.exists(VECTOR_DB_PATH):
            shutil.rmtree(VECTOR_DB_PATH)
        _store = None
    logger.info("Vector store reset completed")


def search_documents(query: str, k: int = 4) -> list[str]:
    db = get_vector_store()
    # Use Maximal Marginal Relevance (MMR) for better accuracy and diversity
    # Fetch 15 documents initially, then select the best 'k' to minimize redundant information
    results = db.max_marginal_relevance_search(query, k=k, fetch_k=15, lambda_mult=0.7)
    return [doc.page_content for doc in results]


def search_documents_with_relevance(query: str, k: int = 5) -> list[tuple[str, float]]:
    """Return document chunks. Dummy scores are returned to avoid LangChain UserWarnings."""
    db = get_vector_store()
    # Use max_marginal_relevance_search directly to avoid FAISS relevance score scale warnings
    docs = db.max_marginal_relevance_search(query, k=k, fetch_k=15, lambda_mult=0.7)
    return [(doc.page_content, 1.0) for doc in docs]
