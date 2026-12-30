import React, { useState, useEffect, useRef } from 'react';
import { useOutletContext } from 'react-router-dom';
import { Bot, Send, Wrench, Loader2 } from 'lucide-react';
import { getChatHistory, sendChatMessage } from '../api';

export default function AiChat() {
  const { refreshBadge } = useOutletContext() || {};
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const bottomRef = useRef(null);

  useEffect(() => {
    getChatHistory().then((res) => {
      setMessages(res.data?.messages || []);
    }).catch(console.error);
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const handleSend = async (e) => {
    e.preventDefault();
    if (!input.trim() || sending) return;
    const text = input.trim();
    setInput('');
    setMessages((prev) => [...prev, { id: Date.now(), role: 'user', content: text, tools_called: [] }]);
    setSending(true);
    try {
      const res = await sendChatMessage(text);
      if (res.data?.message) {
        setMessages((prev) => [...prev, res.data.message]);
      }
      if (refreshBadge) refreshBadge();
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="h-full flex flex-col space-y-4">
      <div>
        <h1 className="text-2xl font-extrabold text-white tracking-tight">Karyawan AI NOC (ChatOps)</h1>
        <p className="text-xs text-slate-400">Tanyakan kondisi router, insiden, atau minta diagnosa langsung</p>
      </div>

      <div className="flex-1 bg-slate-900 border border-slate-800 rounded-3xl p-5 flex flex-col overflow-hidden">
        <div className="flex-1 overflow-y-auto space-y-4 pr-2">
          {messages.length === 0 && (
            <div className="text-center py-12 text-slate-500 text-xs space-y-2">
              <Bot className="w-10 h-10 text-indigo-400 mx-auto" />
              <p className="font-semibold text-slate-300">Halo! Saya Karyawan AI NOC Anda.</p>
              <p>Coba ketik: <span className="text-indigo-400 font-mono">"Cek status semua router"</span> atau <span className="text-indigo-400 font-mono">"Test ulang koneksi router"</span></p>
            </div>
          )}

          {messages.map((m) => (
            <div key={m.id} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              <div className={`max-w-2xl rounded-2xl p-4 text-xs leading-relaxed space-y-2 ${
                m.role === 'user'
                  ? 'bg-indigo-600 text-white'
                  : 'bg-slate-950 border border-slate-800 text-slate-200'
              }`}>
                <div className="whitespace-pre-wrap">{m.content}</div>
                {m.tools_called && m.tools_called.length > 0 && (
                  <div className="pt-2 border-t border-slate-800 flex flex-wrap items-center gap-1.5 text-[10px] text-indigo-300">
                    <Wrench className="w-3 h-3" />
                    <span>Tools:</span>
                    {m.tools_called.map((t, idx) => (
                      <span key={idx} className="px-2 py-0.5 rounded-md bg-indigo-950 border border-indigo-500/30 font-mono">
                        {t}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))}
          <div ref={bottomRef} />
        </div>

        <form onSubmit={handleSend} className="mt-4 pt-4 border-t border-slate-800 flex items-center gap-3">
          <input
            type="text"
            placeholder="Ketik perintah atau pertanyaan ke Karyawan AI NOC..."
            className="flex-1 bg-slate-950 border border-slate-700 rounded-2xl px-4 py-3 text-xs text-white focus:outline-none focus:border-indigo-500"
            value={input}
            onChange={(e) => setInput(e.target.value)}
          />
          <button
            type="submit"
            disabled={sending}
            className="px-5 py-3 rounded-2xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold flex items-center gap-2"
          >
            {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
            <span>Kirim</span>
          </button>
        </form>
      </div>
    </div>
  );
}

