import React, { useState, useEffect, useRef, useCallback } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { MessageSquare, Database, Wrench, Send, Upload, Plus, UserCircle, FileText, CheckCircle, AlertCircle } from 'lucide-react';
import axios from 'axios';
import './index.css';

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api';

let _msgId = 0;
const nextMsgId = () => ++_msgId;

const DEFAULT_USER = 'emp_123';
const getUserId = () => localStorage.getItem('copilot_user_id') || DEFAULT_USER;
const saveUserId = (id) => {
  const clean = id.trim() || DEFAULT_USER;
  localStorage.setItem('copilot_user_id', clean);
  return clean;
};

// ---------------------------------------------------------------------------
// App root
// ---------------------------------------------------------------------------
const App = () => {
  const [activeTab, setActiveTab] = useState('chat');
  const [userId, setUserIdState] = useState(getUserId);
  const [editingUser, setEditingUser] = useState(false);
  const [userInput, setUserInput] = useState(getUserId);

  // Shared messages state — lives here so it survives tab switches
  const [messages, setMessages] = useState([
    { id: nextMsgId(), role: 'assistant', content: 'Welcome to the Enterprise AI Copilot. How can I assist you today?' }
  ]);

  const handleUserSave = (e) => {
    e.preventDefault();
    const saved = saveUserId(userInput);
    setUserIdState(saved);
    setUserInput(saved);
    setEditingUser(false);
  };

  return (
    <div className="app-container" style={{ display: 'flex', height: '100%', width: '100%' }}>
      {/* Sidebar */}
      <aside className="sidebar" style={{
        width: '280px', backgroundColor: 'var(--sidebar-bg)', borderRight: '1px solid var(--border-color)',
        backdropFilter: 'blur(12px)', display: 'flex', flexDirection: 'column', padding: '24px', zIndex: 10, flexShrink: 0
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginBottom: '40px' }}>
          <div style={{
            width: '28px', height: '28px', background: 'linear-gradient(135deg, #3b82f6, #8b5cf6)',
            borderRadius: '8px', boxShadow: '0 0 15px rgba(59, 130, 246, 0.5)', flexShrink: 0
          }} />
          <h1 style={{ fontSize: '1.25rem', fontWeight: 600, background: 'linear-gradient(135deg, #f1f5f9, #94a3b8)', WebkitBackgroundClip: 'text', WebkitTextFillColor: 'transparent' }}>
            Copilot AI
          </h1>
        </div>

        <nav style={{ display: 'flex', flexDirection: 'column', gap: '8px', flexGrow: 1 }}>
          <NavItem active={activeTab === 'chat'} onClick={() => setActiveTab('chat')} icon={<MessageSquare size={18} />} label="Chat" />
          <NavItem active={activeTab === 'docs'} onClick={() => setActiveTab('docs')} icon={<Database size={18} />} label="Knowledge Base" />
          <NavItem active={activeTab === 'tools'} onClick={() => setActiveTab('tools')} icon={<Wrench size={18} />} label="Tools & Skills" />
        </nav>

        {/* User identity */}
        <div style={{ paddingTop: '24px', borderTop: '1px solid var(--border-color)' }}>
          {editingUser ? (
            <form onSubmit={handleUserSave} style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
              <label style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>User ID</label>
              <input
                className="custom-input"
                style={{ padding: '8px 12px', fontSize: '0.85rem' }}
                value={userInput}
                onChange={e => setUserInput(e.target.value)}
                autoFocus
              />
              <div style={{ display: 'flex', gap: '8px' }}>
                <button type="submit" className="custom-button" style={{ flex: 1, padding: '8px', fontSize: '0.82rem' }}>Save</button>
                <button type="button" onClick={() => setEditingUser(false)} style={{ flex: 1, padding: '8px', fontSize: '0.82rem', background: 'transparent', border: '1px solid var(--border-color)', borderRadius: '8px', color: 'var(--text-secondary)', cursor: 'pointer' }}>Cancel</button>
              </div>
            </form>
          ) : (
            <button
              onClick={() => { setUserInput(userId); setEditingUser(true); }}
              style={{ display: 'flex', alignItems: 'center', gap: '10px', width: '100%', background: 'transparent', border: 'none', cursor: 'pointer', textAlign: 'left', padding: '6px 0' }}
              title="Click to change user ID"
            >
              <div style={{ width: '36px', height: '36px', background: 'linear-gradient(135deg, #10b981, #3b82f6)', borderRadius: '50%', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
                <UserCircle size={20} color="white" />
              </div>
              <div style={{ overflow: 'hidden' }}>
                <div style={{ fontSize: '0.85rem', fontWeight: 500, color: 'var(--text-primary)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{userId}</div>
                <div style={{ fontSize: '0.72rem', color: 'var(--text-secondary)' }}>Click to change</div>
              </div>
            </button>
          )}
        </div>
      </aside>

      {/* Main Content — all three views stay mounted; only the active one is visible */}
      <main style={{ flexGrow: 1, display: 'flex', flexDirection: 'column', position: 'relative', overflow: 'hidden' }}>
        <div style={{ display: activeTab === 'chat' ? 'flex' : 'none', flexDirection: 'column', height: '100%' }}>
          <ChatView userId={userId} messages={messages} setMessages={setMessages} />
        </div>
        <div style={{ display: activeTab === 'docs' ? 'flex' : 'none', flexDirection: 'column', height: '100%', overflowY: 'auto' }}>
          <DocsView />
        </div>
        <div style={{ display: activeTab === 'tools' ? 'flex' : 'none', flexDirection: 'column', height: '100%', overflowY: 'auto' }}>
          <ToolsView />
        </div>
      </main>
    </div>
  );
};

/* --- Shared --- */

const NavItem = ({ active, onClick, icon, label }) => (
  <button
    onClick={onClick}
    style={{
      display: 'flex', alignItems: 'center', gap: '12px', padding: '12px 16px', borderRadius: '8px',
      backgroundColor: active ? 'rgba(59, 130, 246, 0.1)' : 'transparent',
      color: active ? 'var(--text-primary)' : 'var(--text-secondary)',
      border: 'none', cursor: 'pointer', textAlign: 'left', fontWeight: 500, fontSize: '0.95rem',
      transition: 'all 0.3s ease', width: '100%'
    }}
  >
    {icon}
    {label}
  </button>
);

/* --- Markdown renderer config --- */

const mdComponents = {
  code({ inline, children, ...props }) {
    return inline
      ? <code style={{ background: 'rgba(255,255,255,0.08)', padding: '2px 6px', borderRadius: '4px', fontSize: '0.88em', fontFamily: 'monospace' }} {...props}>{children}</code>
      : <pre style={{ background: 'rgba(0,0,0,0.35)', padding: '12px 16px', borderRadius: '8px', overflowX: 'auto', margin: '8px 0' }}><code style={{ fontFamily: 'monospace', fontSize: '0.88em' }} {...props}>{children}</code></pre>;
  },
  p({ children }) { return <p style={{ margin: '4px 0', lineHeight: 1.6 }}>{children}</p>; },
  ul({ children }) { return <ul style={{ paddingLeft: '20px', margin: '4px 0' }}>{children}</ul>; },
  ol({ children }) { return <ol style={{ paddingLeft: '20px', margin: '4px 0' }}>{children}</ol>; },
  li({ children }) { return <li style={{ marginBottom: '2px' }}>{children}</li>; },
  strong({ children }) { return <strong style={{ color: 'var(--text-primary)' }}>{children}</strong>; },
  a({ href, children }) { return <a href={href} target="_blank" rel="noopener noreferrer" style={{ color: 'var(--accent-color)', textDecoration: 'underline' }}>{children}</a>; },
};

/* --- Chat --- */

const ChatView = ({ userId, messages, setMessages }) => {
  const [input, setInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const scrollRef = useRef(null);

  useEffect(() => {
    if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
  }, [messages]);

  const handleSend = useCallback(async (e) => {
    e.preventDefault();
    if (!input.trim() || isLoading) return;

    const query = input.trim();
    setMessages(prev => [...prev, { id: nextMsgId(), role: 'user', content: query }]);
    setInput('');
    setIsLoading(true);

    try {
      const { data } = await axios.post(`${API_URL}/chat`, { user_id: userId, query });
      setMessages(prev => [...prev, { id: nextMsgId(), role: 'assistant', content: data.response }]);
    } catch (err) {
      const status = err.response?.status;
      const detail = status === 429
        ? 'Rate limit reached — please wait a moment before sending another message.'
        : err.response?.data?.detail || 'Error communicating with the backend.';
      setMessages(prev => [...prev, { id: nextMsgId(), role: 'assistant', content: detail }]);
    } finally {
      setIsLoading(false);
    }
  }, [input, isLoading, userId, setMessages]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', padding: '32px 48px', maxWidth: '1000px', margin: '0 auto', width: '100%' }}>
      <div style={{ paddingBottom: '24px', borderBottom: '1px solid var(--border-color)', marginBottom: '24px' }}>
        <h2 style={{ fontSize: '1.75rem' }}>AI Assistant</h2>
      </div>

      <div ref={scrollRef} style={{ flexGrow: 1, overflowY: 'auto', paddingRight: '16px', display: 'flex', flexDirection: 'column', gap: '24px', paddingBottom: '20px' }}>
        {messages.map((msg) => (
          <div key={msg.id} style={{ display: 'flex', flexDirection: 'column', maxWidth: '80%', alignSelf: msg.role === 'user' ? 'flex-end' : 'flex-start' }}>
            <div style={{
              padding: '16px 20px', borderRadius: '12px', lineHeight: 1.5, fontSize: '0.95rem',
              backgroundColor: msg.role === 'user' ? 'var(--user-msg-bg)' : 'var(--system-msg-bg)',
              borderBottomRightRadius: msg.role === 'user' ? '4px' : '12px',
              borderBottomLeftRadius: msg.role === 'assistant' ? '4px' : '12px',
              border: msg.role === 'assistant' ? '1px solid var(--glass-border)' : 'none',
              boxShadow: msg.role === 'user' ? '0 4px 15px rgba(30, 58, 138, 0.3)' : '0 4px 15px rgba(0,0,0,0.2)'
            }}>
              {msg.role === 'assistant'
                ? <ReactMarkdown remarkPlugins={[remarkGfm]} components={mdComponents}>{msg.content}</ReactMarkdown>
                : msg.content
              }
            </div>
          </div>
        ))}
        {isLoading && (
          <div style={{ alignSelf: 'flex-start', color: 'var(--text-secondary)', fontSize: '0.9rem', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <span style={{ display: 'inline-block', animation: 'pulse 1.2s ease-in-out infinite' }}>●</span> Thinking...
          </div>
        )}
      </div>

      <div style={{ paddingTop: '24px' }}>
        <form onSubmit={handleSend} style={{ position: 'relative', display: 'flex', alignItems: 'center' }}>
          <input
            className="custom-input"
            style={{ padding: '16px 56px 16px 24px', borderRadius: '16px', fontSize: '0.95rem', backdropFilter: 'blur(8px)', boxShadow: '0 4px 20px rgba(0,0,0,0.2)' }}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask your copilot anything..."
            autoComplete="off"
            disabled={isLoading}
          />
          <button type="submit" disabled={isLoading || !input.trim()} style={{
            position: 'absolute', right: '12px', background: 'transparent', border: 'none',
            color: input.trim() ? 'var(--accent-color)' : 'var(--text-secondary)',
            cursor: input.trim() ? 'pointer' : 'default', padding: '8px', borderRadius: '8px', transition: 'all 0.2s',
          }}>
            <Send size={20} />
          </button>
        </form>
      </div>
    </div>
  );
};

/* --- Knowledge Base --- */

const DocsView = () => {
  const [file, setFile] = useState(null);
  const [status, setStatus] = useState(null); // { msg, type: 'success'|'error'|'info' }
  const [isUploading, setIsUploading] = useState(false);
  const [documents, setDocuments] = useState([]);
  const [loadingDocs, setLoadingDocs] = useState(true);
  const fileInputRef = useRef(null);

  const fetchDocs = useCallback(async () => {
    try {
      const { data } = await axios.get(`${API_URL}/documents`);
      setDocuments(data.documents);
    } catch {
      // non-critical — docs list just stays empty
    } finally {
      setLoadingDocs(false);
    }
  }, []);

  useEffect(() => { fetchDocs(); }, [fetchDocs]);

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!file) return;

    setStatus({ msg: 'Uploading and processing document...', type: 'info' });
    setIsUploading(true);

    const formData = new FormData();
    formData.append('file', file);

    try {
      const { data } = await axios.post(`${API_URL}/documents/upload`, formData);
      setStatus({ msg: data.status, type: 'success' });
      setFile(null);
      if (fileInputRef.current) fileInputRef.current.value = '';
      fetchDocs(); // refresh the list
    } catch (err) {
      const httpStatus = err.response?.status;
      const detail = httpStatus === 429
        ? 'Rate limit reached — please wait before uploading again.'
        : err.response?.data?.detail || 'Upload failed. Please try again.';
      setStatus({ msg: detail, type: 'error' });
    } finally {
      setIsUploading(false);
    }
  };

  const fmtDate = (iso) => new Date(iso).toLocaleString();

  return (
    <div style={{ padding: '32px 48px', maxWidth: '1000px', margin: '0 auto', width: '100%' }}>
      <div style={{ marginBottom: '32px' }}>
        <h2 style={{ fontSize: '1.75rem', marginBottom: '8px' }}>Knowledge Base</h2>
        <p style={{ color: 'var(--text-secondary)' }}>Upload documents to enrich the copilot's RAG knowledge. Ask questions about them in Chat.</p>
      </div>

      {/* Upload panel */}
      <div className="glass-panel" style={{ padding: '32px', marginBottom: '32px' }}>
        <form onSubmit={handleUpload}>
          <div style={{
            display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '16px', padding: '48px 40px',
            border: `2px dashed ${file ? 'var(--accent-color)' : 'var(--border-color)'}`, borderRadius: '12px',
            transition: 'all 0.3s ease', backgroundColor: file ? 'rgba(59, 130, 246, 0.05)' : 'transparent'
          }}>
            <Upload size={40} color={file ? 'var(--accent-color)' : 'var(--text-secondary)'} />
            <p style={{ color: file ? 'var(--text-primary)' : 'var(--text-secondary)', fontWeight: file ? 500 : 400 }}>
              {file ? file.name : 'Select a PDF or TXT file'}
            </p>
            <input ref={fileInputRef} type="file" id="file-upload" accept=".pdf,.txt" style={{ display: 'none' }}
              onChange={(e) => { setFile(e.target.files[0] || null); setStatus(null); }} />
            <label htmlFor="file-upload" className="custom-button" style={{ fontSize: '0.9rem', padding: '10px 20px' }}>Browse Files</label>
          </div>

          {/* Status banner */}
          {status && (
            <div style={{
              marginTop: '16px', padding: '12px 16px', borderRadius: '10px', display: 'flex', alignItems: 'center', gap: '10px',
              backgroundColor: status.type === 'error' ? 'rgba(239,68,68,0.12)' : status.type === 'success' ? 'rgba(16,185,129,0.12)' : 'rgba(59,130,246,0.12)',
              border: `1px solid ${status.type === 'error' ? 'rgba(239,68,68,0.3)' : status.type === 'success' ? 'rgba(16,185,129,0.3)' : 'rgba(59,130,246,0.3)'}`,
              color: status.type === 'error' ? '#f87171' : status.type === 'success' ? '#34d399' : '#60a5fa'
            }}>
              {status.type === 'success' ? <CheckCircle size={18} /> : status.type === 'error' ? <AlertCircle size={18} /> : null}
              <span style={{ fontSize: '0.9rem', fontWeight: 500 }}>{status.msg}</span>
            </div>
          )}

          <div style={{ marginTop: '16px', display: 'flex', justifyContent: 'flex-end' }}>
            <button type="submit" className="custom-button" disabled={!file || isUploading}>
              {isUploading ? 'Uploading...' : 'Upload & Ingest'}
            </button>
          </div>
        </form>
      </div>

      {/* Ingested documents list */}
      <div className="glass-panel" style={{ padding: '24px 32px' }}>
        <h3 style={{ fontSize: '1.1rem', fontWeight: 600, marginBottom: '16px', color: 'var(--text-primary)' }}>
          Ingested Documents {documents.length > 0 && <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)', fontWeight: 400, marginLeft: '8px' }}>({documents.length})</span>}
        </h3>

        {loadingDocs ? (
          <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem' }}>Loading...</p>
        ) : documents.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '32px', color: 'var(--text-secondary)' }}>
            <Database size={32} style={{ marginBottom: '12px', opacity: 0.4 }} />
            <p style={{ fontSize: '0.9rem' }}>No documents ingested yet. Upload a PDF or TXT file above.</p>
          </div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {documents.map((doc) => (
              <div key={doc.id} style={{
                display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                padding: '12px 16px', borderRadius: '8px', backgroundColor: 'rgba(255,255,255,0.03)',
                border: '1px solid var(--glass-border)'
              }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                  <FileText size={16} color="var(--accent-color)" />
                  <span style={{ fontSize: '0.9rem', fontWeight: 500 }}>{doc.filename}</span>
                </div>
                <span style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>{fmtDate(doc.timestamp)}</span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};

/* --- Tool Learning --- */

const ToolsView = () => {
  const [formData, setFormData] = useState({ name: '', description: '', endpoint: '', method: 'GET', schema_payload: '' });
  const [status, setStatus] = useState(null);
  const [isLoading, setIsLoading] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setStatus({ msg: 'Learning tool...', type: 'info' });
    setIsLoading(true);

    try {
      const payload = { ...formData, schema_payload: formData.schema_payload || '{}' };
      const { data } = await axios.post(`${API_URL}/tools/learn`, payload);
      setStatus({ msg: data.status, type: 'success' });
      setFormData({ name: '', description: '', endpoint: '', method: 'GET', schema_payload: '' });
    } catch (err) {
      const httpStatus = err.response?.status;
      const detail = httpStatus === 429
        ? 'Rate limit reached — please wait before adding another tool.'
        : err.response?.data?.detail || 'Failed to learn tool';
      setStatus({ msg: detail, type: 'error' });
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div style={{ padding: '32px 48px', maxWidth: '1000px', margin: '0 auto', width: '100%' }}>
      <div style={{ marginBottom: '40px' }}>
        <h2 style={{ fontSize: '1.75rem', marginBottom: '8px' }}>Tool Learning</h2>
        <p style={{ color: 'var(--text-secondary)' }}>Teach the copilot new API tools dynamically.</p>
      </div>

      <div className="glass-panel" style={{ padding: '40px' }}>
        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            <label style={{ fontSize: '0.9rem', color: 'var(--text-secondary)' }}>Tool Name (no spaces)</label>
            <input className="custom-input" value={formData.name} onChange={e => setFormData({ ...formData, name: e.target.value.replace(/\s+/g, '_') })} placeholder="e.g. get_weather" required />
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            <label style={{ fontSize: '0.9rem', color: 'var(--text-secondary)' }}>Description</label>
            <textarea className="custom-input" value={formData.description} onChange={e => setFormData({ ...formData, description: e.target.value })} style={{ minHeight: '80px', resize: 'vertical' }} placeholder="What does this tool do?" required />
          </div>

          <div style={{ display: 'flex', gap: '20px' }}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', flexGrow: 1 }}>
              <label style={{ fontSize: '0.9rem', color: 'var(--text-secondary)' }}>API Endpoint URL</label>
              <input className="custom-input" type="url" value={formData.endpoint} onChange={e => setFormData({ ...formData, endpoint: e.target.value })} placeholder="https://api.example.com/data" required />
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', width: '150px' }}>
              <label style={{ fontSize: '0.9rem', color: 'var(--text-secondary)' }}>HTTP Method</label>
              <select className="custom-input" value={formData.method} onChange={e => setFormData({ ...formData, method: e.target.value })}>
                <option value="GET">GET</option>
                <option value="POST">POST</option>
                <option value="PUT">PUT</option>
              </select>
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            <label style={{ fontSize: '0.9rem', color: 'var(--text-secondary)' }}>JSON Payload (optional)</label>
            <textarea className="custom-input" value={formData.schema_payload} onChange={e => setFormData({ ...formData, schema_payload: e.target.value })} style={{ minHeight: '80px', resize: 'vertical', fontFamily: 'monospace' }} placeholder="{}" />
          </div>

          {status && (
            <div style={{
              padding: '12px 16px', borderRadius: '10px', display: 'flex', alignItems: 'center', gap: '10px',
              backgroundColor: status.type === 'error' ? 'rgba(239,68,68,0.12)' : status.type === 'success' ? 'rgba(16,185,129,0.12)' : 'rgba(59,130,246,0.12)',
              border: `1px solid ${status.type === 'error' ? 'rgba(239,68,68,0.3)' : status.type === 'success' ? 'rgba(16,185,129,0.3)' : 'rgba(59,130,246,0.3)'}`,
              color: status.type === 'error' ? '#f87171' : status.type === 'success' ? '#34d399' : '#60a5fa', fontSize: '0.9rem'
            }}>
              {status.type === 'success' ? <CheckCircle size={16} /> : status.type === 'error' ? <AlertCircle size={16} /> : null}
              {status.msg}
            </div>
          )}

          <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
            <button type="submit" className="custom-button" disabled={isLoading} style={{ gap: '8px' }}>
              <Plus size={18} /> {isLoading ? 'Learning...' : 'Learn Tool'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

export default App;
