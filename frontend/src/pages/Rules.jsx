import React, { useState, useEffect } from 'react';
import { Plus, Trash2, Power } from 'lucide-react';
import { getRules, createRule, toggleRule, deleteRule } from '../api';

export default function Rules() {
  const [rules, setRules] = useState([]);
  const [name, setName] = useState('');
  const [metric, setMetric] = useState('router_status');
  const [threshold, setThreshold] = useState('== offline');
  const [actionType, setActionType] = useState('ai_triage_notify');
  const [cooldown, setCooldown] = useState(10);

  const loadRules = async () => {
    const res = await getRules();
    setRules(res.data?.rules || []);
  };

  useEffect(() => {
    loadRules();
  }, []);

  const handleCreate = async (e) => {
    e.preventDefault();
    if (!name.trim()) return;
    await createRule({
      name,
      metric,
      threshold,
      action_type: actionType,
      cooldown_minutes: Number(cooldown),
      require_approval: true,
    });
    setName('');
    loadRules();
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-white tracking-tight">Rule Engine (IF-THEN Automation)</h1>
        <p className="text-xs text-slate-400">Atur kondisi otomatis, cooldown anti-flap, dan notifikasi Telegram</p>
      </div>

      {/* Add Rule Form */}
      <form onSubmit={handleCreate} className="bg-slate-900 border border-slate-800 rounded-3xl p-5 grid grid-cols-1 md:grid-cols-6 gap-3 items-end">
        <div className="md:col-span-2">
          <label className="block text-[11px] font-semibold text-slate-400 mb-1">Nama Rule</label>
          <input
            type="text"
            required
            placeholder="mis. Alert Router Down"
            className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </div>
        <div>
          <label className="block text-[11px] font-semibold text-slate-400 mb-1">Metric</label>
          <select
            className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
            value={metric}
            onChange={(e) => setMetric(e.target.value)}
          >
            <option value="router_status">router_status</option>
            <option value="cpu_usage">cpu_usage</option>
            <option value="olt_pon_los">olt_pon_los</option>
            <option value="pppoe_stuck">pppoe_stuck</option>
          </select>
        </div>
        <div>
          <label className="block text-[11px] font-semibold text-slate-400 mb-1">Threshold</label>
          <input
            type="text"
            className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
            value={threshold}
            onChange={(e) => setThreshold(e.target.value)}
          />
        </div>
        <div>
          <label className="block text-[11px] font-semibold text-slate-400 mb-1">Cooldown (mnt)</label>
          <input
            type="number"
            className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
            value={cooldown}
            onChange={(e) => setCooldown(e.target.value)}
          />
        </div>
        <button
          type="submit"
          className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold flex items-center justify-center gap-1.5"
        >
          <Plus className="w-4 h-4" />
          <span>Tambah Rule</span>
        </button>
      </form>

      {/* Rules List */}
      <div className="bg-slate-900 border border-slate-800 rounded-3xl divide-y divide-slate-800">
        {rules.map((r) => (
          <div key={r.id} className="p-5 flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="flex items-center gap-2">
                <span className="text-sm font-bold text-white">{r.name}</span>
                <span className={`text-[10px] px-2 py-0.5 rounded-full font-bold ${
                  r.is_active ? 'bg-emerald-500/20 text-emerald-300' : 'bg-slate-800 text-slate-400'
                }`}>
                  {r.is_active ? 'AKTIF' : 'NONAKTIF'}
                </span>
              </div>
              <p className="text-xs text-slate-400 font-mono mt-1">
                IF {r.metric} {r.threshold} → {r.action_type} (Cooldown {r.cooldown_minutes} mnt)
              </p>
            </div>

            <div className="flex items-center gap-2">
              <button
                onClick={() => toggleRule(r.id).then(loadRules)}
                className="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200 flex items-center gap-1.5"
              >
                <Power className="w-3.5 h-3.5" />
                <span>{r.is_active ? 'Matikan' : 'Aktifkan'}</span>
              </button>
              <button
                onClick={() => deleteRule(r.id).then(loadRules)}
                className="p-2 rounded-xl bg-red-500/10 hover:bg-red-500/20 text-red-400"
              >
                <Trash2 className="w-4 h-4" />
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}

