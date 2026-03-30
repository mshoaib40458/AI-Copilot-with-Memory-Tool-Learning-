import time
import os
import logging
import re

from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langgraph.prebuilt import create_react_agent
from langchain_core.messages import HumanMessage, SystemMessage

from vector_store import search_documents_with_relevance
from memory import get_short_term_memory, get_long_term_memory_query, save_interaction
from tools_engine import get_dynamic_tools

logger = logging.getLogger(__name__)

load_dotenv()

# Use the high-capacity model for original quality
llm = ChatGroq(model="llama-3.3-70b-versatile", temperature=0)
RAG_RELEVANCE_THRESHOLD = 0.35


def _remove_icons(text: str) -> str:
    """Remove emoji-like decorative symbols from model output."""
    return re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", "", text)


def generate_response(user_id: str, query: str) -> str:
    start_time = time.time()

    try:
        # 1. Retrieve RAG Context with relevance scores and bypass low-signal context gating.
        scored_hits = search_documents_with_relevance(query, k=5)
        rag_context_list = [text for text, score in scored_hits] # Threshold removed to fix False Positives
        rag_context = "\n\n---\n\n".join(rag_context_list) if rag_context_list else ""
        best_score = max((score for _, score in scored_hits), default=0.0)
        logger.debug(
            "RAG retrieved=%s relevant=%s best_score=%.3f",
            len(scored_hits),
            len(rag_context_list),
            best_score,
        )
    except Exception as e:
        logger.error(f"RAG search failed for user {user_id}: {str(e)}", exc_info=True)
        rag_context = ""
        best_score = 0.0

    try:
        # 2. Retrieve Memory
        short_term_memory = get_short_term_memory(user_id)
        long_term_memory = get_long_term_memory_query(user_id)
    except Exception as e:
        logger.error(f"Memory retrieval failed for user {user_id}: {str(e)}", exc_info=True)
        short_term_memory = ""
        long_term_memory = ""

    has_rag = bool(rag_context.strip())

    system_prompt = f"""You are an Enterprise AI Copilot. 

### INSTRUCTIONS:
- Prefer the "Reference Context" below when it is relevant to the user question.
- If the user uses a short command like "summarize the document" or "explain this", ALWAYS assume they mean the Reference Context and provide a comprehensive response. Do NOT treat it as ambiguous.
- If the reference context is missing or not relevant, answer using your general knowledge.
- Do not force document-grounded phrasing when relevance is low.
- Keep answers concise but complete; avoid vague one-line replies for technical questions.
- If a question is ambiguous, ask one short clarifying question instead of guessing.
- If you are uncertain, say so briefly and provide the most likely answer.
- Use an available tool ONLY if the request explicitly requires live data (like weather, time, or jokes).
- Do NOT interpret these section headings as tools.
- Be helpful and professional.
- Do NOT use emojis, icons, or decorative symbols in the response.
- Do NOT say "there is no information available in the provided context" unless the user explicitly asks only from uploaded documents.

### Reference Context (Internal Documents):
{rag_context if has_rag else "[No documents uploaded]"}

### Memory (Previous Messages):
{short_term_memory if short_term_memory.strip() else "[Empty]"}

### Long-Term Signals (Past User Topics):
{long_term_memory if long_term_memory.strip() else "[Empty]"}
"""

    tools = get_dynamic_tools()

    try:
        agent_executor = create_react_agent(llm, tools)
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=query),
        ]
        
        response = agent_executor.invoke(
            {"messages": messages},
            config={"recursion_limit": 10}
        )
        final_answer = _remove_icons(response["messages"][-1].content)
        
        # Save to memory after invoke finishes
        latency = int((time.time() - start_time) * 1000)
        try:
            save_interaction(user_id, query, final_answer, latency)
        except Exception as e:
            logger.error(f"Failed to save interaction for user {user_id}: {str(e)}", exc_info=True)
        
        logger.info(f"Chat response for user {user_id}: {latency}ms")
        return final_answer
        
    except Exception as e:
        error_msg = f"LLM generation failed: {str(e)}"
        logger.error(error_msg, exc_info=True)
        return error_msg

