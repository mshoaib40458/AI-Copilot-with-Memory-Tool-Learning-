# 🤖 Enterprise AI Copilot

A production-oriented Full-Stack Enterprise AI Copilot that combines Retrieval-Augmented Generation (RAG), agentic reasoning, and dynamic tool learning to deliver accurate, context-aware responses from private knowledge bases.

Built using a modular architecture with a FastAPI backend and React frontend, the system integrates LangGraph-based agents, FAISS-powered semantic retrieval, and runtime tool execution, enabling intelligent, extensible, and real-time AI interactions.

Designed not just as a prototype but as a scalable full-stack system, it demonstrates how modern LLM applications can be structured for practical enterprise use cases with clean separation of concerns across agent logic, retrieval pipelines, memory, and API layers.

---

## ✨ Features

| Feature | Description |
|---|---|
| 💬 **AI Chat** | Conversational AI powered by Groq LLM (Llama 3.3 70B) |
| 📚 **RAG Knowledge Base** | Upload PDF/TXT documents; AI answers questions from their content |
| 🧠 **Persistent Memory** | Short-term and long-term memory per user via SQLite |
| 🔧 **Dynamic Tool Learning** | Teach the AI new API skills at runtime — no code changes needed |
| ⚡ **FAISS Vector Search** | Fast semantic document retrieval with HuggingFace embeddings |
| 🛡️ **Rate Limiting** | Per-IP rate limiting on all endpoints via slowapi |
| 🎨 **Modern UI** | Dark-themed React frontend with Markdown rendering |

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────┐
│                  React Frontend                      │
│  Chat │ Knowledge Base │ Tools & Skills              │
└───────────────────┬─────────────────────────────────┘
                    │ HTTP (axios)
┌───────────────────▼─────────────────────────────────┐
│              FastAPI Backend                         │
│                                                      │
│  /api/chat  ──►  LangGraph ReAct Agent               │
│                     │                                │
│              ┌──────┴────────┐                       │
│              ▼               ▼                       │
│         FAISS RAG       Dynamic Tools                │
│      (Vector Search)   (External APIs)               │
│              │                                       │
│         HuggingFace                                  │
│         Embeddings                                   │
│                                                      │
│  /api/documents  ──►  PyPDF/TextLoader → FAISS       │
│  /api/tools      ──►  SQLite ToolDefinition          │
│  /api/memory     ──►  SQLite Interaction History     │
└─────────────────────────────────────────────────────┘
```

---

## 🚀 Getting Started

### Prerequisites

- Python 3.10+
- Node.js 18+
- A free [Groq API key](https://console.groq.com)

---

### Backend Setup

```bash
cd backend

# Install dependencies
pip install -r requirements.txt

# Add your Groq API key
echo GROQ_API_KEY=your_key_here > .env

# Start the server
python main.py
```

Backend runs at: `http://localhost:8000`

---

### Frontend Setup

```bash
cd frontend

# Install dependencies
npm install

# Start dev server
npm run dev
```

Frontend runs at: `http://localhost:5173`

---

## 📁 Project Structure

```
AI Copilot/
├── backend/
│   ├── main.py            # FastAPI app, routes, rate limiting
│   ├── llm_agent.py       # LangGraph ReAct agent + RAG pipeline
│   ├── vector_store.py    # FAISS vector store (singleton)
│   ├── memory.py          # Short/long-term memory (SQLite)
│   ├── tools_engine.py    # Dynamic tool loader + executor
│   ├── database.py        # SQLAlchemy models
│   ├── requirements.txt
│   └── .env               # GROQ_API_KEY (never commit)
│
└── frontend/
    ├── src/
    │   ├── App.jsx         # Main UI (Chat, Knowledge Base, Tools)
    │   └── index.css       # Global styles + CSS variables
    ├── .env                # VITE_API_URL
    └── package.json
```

---

## 🔌 API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/chat` | Send a message to the AI |
| `POST` | `/api/documents/upload` | Upload a PDF or TXT file |
| `GET` | `/api/documents` | List all ingested documents |
| `POST` | `/api/tools/learn` | Register a new external API tool |
| `GET` | `/api/memory/{user_id}` | View conversation history |

---

## 🔧 Dynamic Tool Learning

Teach the copilot new skills without touching any code:

1. Go to **Tools & Skills** in the UI
2. Fill in the tool name, description, API endpoint, and HTTP method
3. Click **Learn Tool**

**Example — Live Weather:**
- **Name:** `get_karachi_weather`
- **Description:** `Gets current temperature and wind speed in Karachi`
- **Endpoint:** `https://api.open-meteo.com/v1/forecast?latitude=24.86&longitude=67.01&current_weather=true`
- **Method:** `GET`

Then in Chat: *"What is the current weather in Karachi?"* — the AI calls the API automatically.

---

## ⚙️ Configuration

### Backend — `backend/.env`
```env
GROQ_API_KEY=your_groq_api_key_here
```

### Frontend — `frontend/.env`
```env
VITE_API_URL=http://localhost:8000/api
```

---

## 🛡️ Rate Limits

| Endpoint | Limit |
|---|---|
| `/api/chat` | 10 requests / minute |
| `/api/documents/upload` | 5 requests / minute |
| `/api/tools/learn` | 20 requests / minute |

---

## 🧰 Tech Stack

**Backend:** FastAPI · LangChain · LangGraph · FAISS · HuggingFace Embeddings · Groq · SQLAlchemy · slowapi

**Frontend:** React 19 · Vite · Axios · react-markdown · lucide-react

---

## 📝 Notes

- Each **backend restart** clears the document list and FAISS index — documents must be re-uploaded each session (by design)
- Duplicate document uploads are blocked automatically
