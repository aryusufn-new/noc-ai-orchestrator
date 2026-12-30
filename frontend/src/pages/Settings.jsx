import React, { useState, useEffect } from 'react';
import { Save, Send, CheckCircle2, AlertCircle, KeyRound, UserPlus, Trash2 } from 'lucide-react';
import { getSettings, updateSettings, testTelegram, changePassword, getUsers, createUser, deleteUser } from '../api';

export default function Settings() {
  const [form, setForm] = useState({
    telegram_bot_token: '',
    telegram_chat_id: '',
    ai_provider: 'builtin',
    ai_model: 'gemini-3.5-flash-lite',
    ai_api_key: '',
    ai_base_url: '',
    poll_interval_sec: 30,
  });
  const [msg, setMsg] = useState(null);
  const [err, setErr] = useState(null);

  const [pwdForm, setPwdForm] = useState({ old_password: '', new_password: '' });
  const [users, setUsers] = useState([]);
  const [newUser, setNewUser] = useState({ username: '', full_name: '', password: '', role: 'noc' });

  const loadUsers = () => {
    getUsers().then((res) => setUsers(res.data?.users || [])).catch(() => {});
  };

  useEffect(() => {
    getSettings().then((res) => {
      if (res.data) setForm((prev) => ({ ...prev, ...res.data }));
    }).catch(console.error);
    loadUsers();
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

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-2xl font-extrabold text-white tracking-tight">Settings & Telegram Bot</h1>
        <p className="text-xs text-slate-400">Konfigurasi notifikasi Telegram NOC, AI Provider, & interval poller mandiri</p>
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
        <div className="space-y-3">
          <h2 className="text-sm font-bold text-indigo-400 uppercase tracking-wider">1. Telegram NOC Bot (Alert & Approval)</h2>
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

        <div className="space-y-3 pt-4 border-t border-slate-800">
          <h2 className="text-sm font-bold text-indigo-400 uppercase tracking-wider">2. Otak Karyawan AI & Poller</h2>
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

      {/* Change Password */}
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          setMsg(null);
          setErr(null);
          try {
            await changePassword(pwdForm.old_password, pwdForm.new_password);
            setPwdForm({ old_password: '', new_password: '' });
            setMsg('Password berhasil diubah!');
          } catch (e2) {
            setErr(e2.response?.data?.detail || 'Gagal mengubah password');
          }
        }}
        className="bg-slate-900 border border-slate-800 rounded-3xl p-6 space-y-4"
      >
        <div className="flex items-center gap-2">
          <KeyRound className="w-4 h-4 text-indigo-400" />
          <h2 className="text-sm font-bold text-indigo-400 uppercase tracking-wider">3. Ganti Password Akun Saya</h2>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 items-end">
          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1">Password Lama</label>
            <input
              type="password"
              required
              className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
              value={pwdForm.old_password}
              onChange={(e) => setPwdForm({ ...pwdForm, old_password: e.target.value })}
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1">Password Baru (min. 6 karakter)</label>
            <input
              type="password"
              required
              className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
              value={pwdForm.new_password}
              onChange={(e) => setPwdForm({ ...pwdForm, new_password: e.target.value })}
            />
          </div>
          <button type="submit" className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-bold text-white">
            Update Password
          </button>
        </div>
      </form>

      {/* User Management */}
      <div className="bg-slate-900 border border-slate-800 rounded-3xl p-6 space-y-4">
        <div className="flex items-center gap-2">
          <UserPlus className="w-4 h-4 text-indigo-400" />
          <h2 className="text-sm font-bold text-indigo-400 uppercase tracking-wider">4. Manajemen User (Admin / NOC / CS)</h2>
        </div>

        <form
          onSubmit={async (e) => {
            e.preventDefault();
            setMsg(null);
            setErr(null);
            try {
              await createUser(newUser);
              setNewUser({ username: '', full_name: '', password: '', role: 'noc' });
              setMsg('User baru berhasil ditambahkan!');
              loadUsers();
            } catch (e2) {
              setErr(e2.response?.data?.detail || 'Gagal menambah user');
            }
          }}
          className="grid grid-cols-1 md:grid-cols-5 gap-3 items-end"
        >
          <input
            type="text"
            required
            placeholder="Username"
            className="bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
            value={newUser.username}
            onChange={(e) => setNewUser({ ...newUser, username: e.target.value })}
          />
          <input
            type="text"
            required
            placeholder="Nama Lengkap"
            className="bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
            value={newUser.full_name}
            onChange={(e) => setNewUser({ ...newUser, full_name: e.target.value })}
          />
          <input
            type="password"
            required
            placeholder="Password (min 6)"
            className="bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
            value={newUser.password}
            onChange={(e) => setNewUser({ ...newUser, password: e.target.value })}
          />
          <select
            className="bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
            value={newUser.role}
            onChange={(e) => setNewUser({ ...newUser, role: e.target.value })}
          >
            <option value="noc">NOC (Teknisi)</option>
            <option value="cs">CS (ChatOps)</option>
            <option value="admin">Admin</option>
          </select>
          <button type="submit" className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-xs font-bold text-white">
            + Tambah User
          </button>
        </form>

        <div className="divide-y divide-slate-800 text-xs">
          {users.map((u) => (
            <div key={u.id} className="py-2.5 flex items-center justify-between">
              <div>
                <span className="font-bold text-white">{u.full_name}</span>{' '}
                <span className="text-slate-400 font-mono">(@{u.username})</span>{' '}
                <span className="ml-2 px-2 py-0.5 rounded-full text-[10px] font-bold uppercase bg-indigo-500/20 text-indigo-300">
                  {u.role}
                </span>
              </div>
              {u.username !== 'admin' && (
                <button
                  onClick={() => deleteUser(u.id).then(loadUsers)}
                  className="p-1.5 rounded-lg bg-red-500/10 hover:bg-red-500/20 text-red-400"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
