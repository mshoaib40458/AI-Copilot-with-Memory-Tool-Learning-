import logging
from database import Interaction, SessionLocal

logger = logging.getLogger(__name__)


def save_interaction(user_id: str, query: str, response: str, latency: int = 0):
    db = SessionLocal()
    try:
        new_interaction = Interaction(
            user_id=user_id,
            query=query,
            response=response,
            latency_ms=latency,
        )
        db.add(new_interaction)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_short_term_memory(user_id: str, limit: int = 3) -> str:
    db = SessionLocal()
    try:
        interactions = (
            db.query(Interaction)
            .filter(Interaction.user_id == user_id)
            .order_by(Interaction.timestamp.desc())
            .limit(limit)
            .all()
        )
    finally:
        db.close()

    # Reverse to return chronological order
    interactions.reverse()
    memory_str = ""
    for interaction in interactions:
        memory_str += f"User: {interaction.query}\nCopilot: {interaction.response}\n"
    return memory_str


def get_long_term_memory_query(user_id: str, limit: int = 5) -> str:
    """Retrieve past queries for user context (parameter current_query removed - was unused)."""
    db = SessionLocal()
    try:
        interactions = (
            db.query(Interaction)
            .filter(Interaction.user_id == user_id)
            .order_by(Interaction.timestamp.desc())
            .limit(limit)
            .all()
        )
    except Exception as e:
        logger.error(f"Long-term memory retrieval failed for user {user_id}: {str(e)}", exc_info=True)
        return ""
    finally:
        db.close()

    context = ""
    for interaction in interactions:
        context += f"- Past Q: {interaction.query}\n"
    return context
