import React, { useState, useEffect } from 'react';
import { Save, Send, PlugZap, CheckCircle2, AlertCircle } from 'lucide-react';
import { getSettings, updateSettings, testTelegram, testConnectors } from '../api';

export default function Settings() {
  const [form, setForm] = useState({
    nms_url: 'http://host.docker.internal:8082/api',
    dashboard_url: 'http://host.docker.internal:8080/api',
    dashboard_token: '',
    telegram_bot_token: '',
    telegram_chat_id: '',
    ai_provider: 'builtin',
    ai_model: 'gemini-2.0-flash',
    ai_api_key: '',
    ai_base_url: '',
    poll_interval_sec: 30,
  });
  const [msg, setMsg] = useState(null);
  const [err, setErr] = useState(null);

  useEffect(() => {
    getSettings().then((res) => {
      if (res.data) setForm((prev) => ({ ...prev, ...res.data }));
    }).catch(console.error);
  }, []);

  const handleSave = async (e) => {
    e.preventDefault();
    setMsg(null);
    setErr(null);
    try {
      await updateSettings(form);
      setMsg('Pengaturan berhasil disimpan!');
    } catch (e2) {
      setErr(e2.response?.data?.detail || 'Gagal menyimpan pengaturan');
    }
  };

  const handleTestTelegram = async () => {
    setMsg(null);
    setErr(null);
    try {
      await updateSettings(form);
      await testTelegram();
      setMsg('Pesan tes berhasil dikirim ke Telegram!');
    } catch (e2) {
      setErr(e2.response?.data?.detail || 'Gagal mengirim pesan Telegram');
    }
  };

  const handleTestConnectors = async () => {
    setMsg(null);
    setErr(null);
    try {
      await updateSettings(form);
      const res = await testConnectors();
      const nmsOk = res.data?.nms?.ok ? '✅ Terhubung' : `❌ Gagal (${res.data?.nms?.error})`;
      const dashOk = res.data?.dashboard?.ok ? '✅ Terhubung' : `⚠️ ${res.data?.dashboard?.error}`;
      setMsg(`NMS: ${nmsOk} | Dashboard: ${dashOk}`);
    } catch {
      setErr('Gagal menguji connector');
    }
  };

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-extrabold text-white tracking-tight">Integrasi & Settings</h1>
        <p className="text-xs text-slate-400">Hubungkan ke mikrotik-cloud-nms, mikrotik-dashboard, Telegram Bot, & AI Provider</p>
      </div>

      {msg && (
        <div className="p-3.5 rounded-2xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4" />
          <span>{msg}</span>
        </div>
      )}
      {err && (
        <div className="p-3.5 rounded-2xl bg-red-500/10 border border-red-500/30 text-red-300 text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4" />
          <span>{err}</span>
        </div>
      )}

      <form onSubmit={handleSave} className="bg-slate-900 border border-slate-800 rounded-3xl p-6 space-y-6">
        {/* Connectors */}
        <div className="space-y-3">
          <h2 className="text-sm font-bold text-indigo-400 uppercase tracking-wider">1. Sumber Data Jaringan</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">URL API mikrotik-cloud-nms</label>
              <input
                type="text"
                className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
                value={form.nms_url || ''}
                onChange={(e) => setForm({ ...form, nms_url: e.target.value })}
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">URL API mikrotik-dashboard</label>
              <input
                type="text"
                className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
                value={form.dashboard_url || ''}
                onChange={(e) => setForm({ ...form, dashboard_url: e.target.value })}
              />
            </div>
          </div>
          <button
            type="button"
            onClick={handleTestConnectors}
            className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200 inline-flex items-center gap-1.5"
          >
            <PlugZap className="w-3.5 h-3.5 text-emerald-400" />
            <span>Tes Koneksi NMS & Dashboard</span>
          </button>
        </div>

        {/* Telegram */}
        <div className="space-y-3 pt-4 border-t border-slate-800">
          <h2 className="text-sm font-bold text-indigo-400 uppercase tracking-wider">2. Telegram NOC Bot (Alert & Approval)</h2>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">Telegram Bot Token</label>
              <input
                type="password"
                placeholder="123456:ABC-DEF..."
                className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
                value={form.telegram_bot_token || ''}
                onChange={(e) => setForm({ ...form, telegram_bot_token: e.target.value })}
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">Telegram Chat ID / Group ID</label>
              <input
                type="text"
                placeholder="-100xxxxxxxxxx"
                className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
                value={form.telegram_chat_id || ''}
                onChange={(e) => setForm({ ...form, telegram_chat_id: e.target.value })}
              />
            </div>
          </div>
          <button
            type="button"
            onClick={handleTestTelegram}
            className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200 inline-flex items-center gap-1.5"
          >
            <Send className="w-3.5 h-3.5 text-sky-400" />
            <span>Kirim Pesan Tes ke Telegram</span>
          </button>
        </div>

        {/* AI Provider */}
        <div className="space-y-3 pt-4 border-t border-slate-800">
          <h2 className="text-sm font-bold text-indigo-400 uppercase tracking-wider">3. Otak Karyawan AI & Poller</h2>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">AI Provider</label>
              <select
                className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                value={form.ai_provider || 'builtin'}
                onChange={(e) => setForm({ ...form, ai_provider: e.target.value })}
              >
                <option value="builtin">Built-in NOC Smart Fallback (Tanpa API Key)</option>
                <option value="gemini">Google Gemini API</option>
                <option value="openai">OpenAI / Groq Compatible</option>
                <option value="ollama">Ollama (LLM Lokal)</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">Model</label>
              <input
                type="text"
                className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
                value={form.ai_model || ''}
                onChange={(e) => setForm({ ...form, ai_model: e.target.value })}
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">Interval Poller (detik)</label>
              <input
                type="number"
                min={10}
                className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
                value={form.poll_interval_sec || 30}
                onChange={(e) => setForm({ ...form, poll_interval_sec: Number(e.target.value) })}
              />
            </div>
          </div>

          {form.ai_provider !== 'builtin' && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1">API Key</label>
                <input
                  type="password"
                  placeholder="Isi API key provider..."
                  className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
                  value={form.ai_api_key || ''}
                  onChange={(e) => setForm({ ...form, ai_api_key: e.target.value })}
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1">Base URL (opsional untuk Ollama/Groq)</label>
                <input
                  type="text"
                  placeholder="http://localhost:11434/v1"
                  className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
                  value={form.ai_base_url || ''}
                  onChange={(e) => setForm({ ...form, ai_base_url: e.target.value })}
                />
              </div>
            </div>
          )}
        </div>

        <div className="pt-4 border-t border-slate-800 flex justify-end">
          <button
            type="submit"
            className="px-6 py-2.5 rounded-2xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold flex items-center gap-2"
          >
            <Save className="w-4 h-4" />
            <span>Simpan Pengaturan</span>
          </button>
        </div>
      </form>
    </div>
  );
}
