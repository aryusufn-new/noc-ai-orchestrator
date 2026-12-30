import React, { useState, useEffect, useRef } from 'react';
import { Plus, Wifi, RefreshCw, Trash2, Activity, Play, Square } from 'lucide-react';
import { getMonitors, createMonitor, testMonitor, deleteMonitor, getDevices, runMtr } from '../api';

export default function Monitors() {
  const [monitors, setMonitors] = useState([]);
  const [devices, setDevices] = useState([]);
  const [name, setName] = useState('');
  const [category, setCategory] = useState('upstream');
  const [host, setHost] = useState('');
  const [port, setPort] = useState(0);
  const [testingId, setTestingId] = useState(null);

  // Live MTR state
  const [mtrTarget, setMtrTarget] = useState('8.8.8.8');
  const [mtrSourceId, setMtrSourceId] = useState('');
  const [mtrData, setMtrData] = useState(null);
  const [mtrLoading, setMtrLoading] = useState(false);
  const [mtrLive, setMtrLive] = useState(false);
  const mtrTimerRef = useRef(null);

  const loadMonitors = async () => {
    const res = await getMonitors();
    setMonitors(res.data?.monitors || []);
  };

  useEffect(() => {
    loadMonitors();
    getDevices().then((r) => setDevices(r.data?.devices || [])).catch(() => {});
    return () => {
      if (mtrTimerRef.current) clearInterval(mtrTimerRef.current);
    };
  }, []);

  const executeMtr = async () => {
    if (!mtrTarget.trim()) return;
    setMtrLoading(true);
    try {
      const res = await runMtr({
        target: mtrTarget.trim(),
        device_id: mtrSourceId ? Number(mtrSourceId) : null,
        count: 3,
      });
      setMtrData(res.data);
    } finally {
      setMtrLoading(false);
    }
  };

  useEffect(() => {
    if (mtrLive) {
      executeMtr();
      mtrTimerRef.current = setInterval(executeMtr, 4000);
    } else if (mtrTimerRef.current) {
      clearInterval(mtrTimerRef.current);
      mtrTimerRef.current = null;
    }
    return () => {
      if (mtrTimerRef.current) clearInterval(mtrTimerRef.current);
    };
  }, [mtrLive, mtrTarget, mtrSourceId]);

  const handleAdd = async (e) => {
    e.preventDefault();
    if (!name.trim() || !host.trim()) return;
    await createMonitor({ name, category, host, port: Number(port || 0) });
    setName('');
    setHost('');
    setPort(0);
    loadMonitors();
  };

  const handleTest = async (id) => {
    setTestingId(id);
    try {
      await testMonitor(id);
      await loadMonitors();
    } finally {
      setTestingId(null);
    }
  };

  const handleDelete = async (id, mName) => {
    if (window.confirm(`Hapus monitor "${mName}"?`)) {
      await deleteMonitor(id);
      loadMonitors();
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-white tracking-tight">Ping & Uptime Monitor</h1>
        <p className="text-xs text-slate-400">Pantau AP/BTS, Switch, Server Billing, & IP Upstream via ICMP Ping atau TCP Port</p>
      </div>

      {/* Add Monitor Form */}
      <form onSubmit={handleAdd} className="bg-slate-900 border border-slate-800 rounded-3xl p-5 grid grid-cols-1 md:grid-cols-6 gap-3 items-end">
        <div className="md:col-span-2">
          <label className="block text-[11px] font-semibold text-slate-400 mb-1">Nama Target *</label>
          <input
            type="text"
            required
            placeholder="mis. Gateway Upstream / AP Sector 1"
            className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </div>
        <div>
          <label className="block text-[11px] font-semibold text-slate-400 mb-1">Kategori</label>
          <select
            className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
          >
            <option value="upstream">Upstream / ISP</option>
            <option value="ap">AP / BTS</option>
            <option value="switch">Switch</option>
            <option value="server">Server / Billing</option>
          </select>
        </div>
        <div>
          <label className="block text-[11px] font-semibold text-slate-400 mb-1">IP / Host *</label>
          <input
            type="text"
            required
            placeholder="8.8.8.8 / 10.0.0.5"
            className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
            value={host}
            onChange={(e) => setHost(e.target.value)}
          />
        </div>
        <div>
          <label className="block text-[11px] font-semibold text-slate-400 mb-1">Port (0 = Ping)</label>
          <input
            type="number"
            min={0}
            className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
            value={port}
            onChange={(e) => setPort(e.target.value)}
          />
        </div>
        <button
          type="submit"
          className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold flex items-center justify-center gap-1.5"
        >
          <Plus className="w-4 h-4" />
          <span>Tambah</span>
        </button>
      </form>

      {/* Monitors Table */}
      <div className="bg-slate-900 border border-slate-800 rounded-3xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400 bg-slate-950/50">
                <th className="py-3.5 px-5">Nama Target</th>
                <th className="py-3.5 px-4">Kategori</th>
                <th className="py-3.5 px-4">Host / Metode</th>
                <th className="py-3.5 px-4">Status</th>
                <th className="py-3.5 px-4">Latency</th>
                <th className="py-3.5 px-4">Packet Loss</th>
                <th className="py-3.5 px-5 text-right">Aksi</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {monitors.map((m) => {
                const isUp = (m.status || '').toLowerCase() === 'online';
                return (
                  <tr key={m.id} className="hover:bg-slate-800/40">
                    <td className="py-3.5 px-5 font-bold text-white flex items-center gap-2.5">
                      <Wifi className={`w-4 h-4 ${isUp ? 'text-emerald-400' : 'text-red-400'}`} />
                      <span>{m.name}</span>
                    </td>
                    <td className="py-3.5 px-4 uppercase text-[10px] font-bold text-indigo-300">{m.category}</td>
                    <td className="py-3.5 px-4 font-mono text-slate-300">
                      {m.host} <span className="text-slate-500">({m.port > 0 ? `TCP:${m.port}` : 'ICMP'})</span>
                    </td>
                    <td className="py-3.5 px-4">
                      <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                        isUp ? 'bg-emerald-500/20 text-emerald-300' : 'bg-red-500/20 text-red-300'
                      }`}>
                        {isUp ? 'Online' : 'Offline'}
                      </span>
                    </td>
                    <td className="py-3.5 px-4 font-mono text-slate-200">
                      {m.latency_ms !== null && m.latency_ms !== undefined ? `${m.latency_ms} ms` : '-'}
                    </td>
                    <td className={`py-3.5 px-4 font-mono font-bold ${m.packet_loss > 0 ? 'text-amber-400' : 'text-emerald-400'}`}>
                      {m.packet_loss ?? 0}%
                    </td>
                    <td className="py-3.5 px-5 text-right">
                      <div className="inline-flex items-center gap-1.5">
                        <button
                          onClick={() => handleTest(m.id)}
                          disabled={testingId === m.id}
                          title="Ping / Test Sekarang"
                          className="p-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-emerald-300"
                        >
                          <RefreshCw className={`w-3.5 h-3.5 ${testingId === m.id ? 'animate-spin' : ''}`} />
                        </button>
                        <button
                          onClick={() => handleDelete(m.id, m.name)}
                          className="p-2 rounded-xl bg-red-500/10 hover:bg-red-500/20 text-red-400"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
              {monitors.length === 0 && (
                <tr>
                  <td colSpan={7} className="py-10 text-center text-slate-500">
                    Belum ada target Ping/Uptime. Tambahkan IP Upstream (`8.8.8.8`), AP, Switch, atau Server di atas.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Live MTR / Traceroute Real-Time */}
      <div className="bg-slate-900 border border-slate-800 rounded-3xl p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <Activity className="w-5 h-5 text-indigo-400" />
            <div>
              <h2 className="text-base font-bold text-white">MTR / Traceroute Real-time</h2>
              <p className="text-[11px] text-slate-400">Lacak packet loss & latency per-hop dari Server NOC atau langsung dari Router MikroTik</p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              className="bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
              value={mtrSourceId}
              onChange={(e) => setMtrSourceId(e.target.value)}
            >
              <option value="">Sumber: Server NOC (MTR)</option>
              {devices.map((d) => (
                <option key={d.id} value={d.id}>Router: {d.name}</option>
              ))}
            </select>
            <input
              type="text"
              placeholder="Target IP/Domain (mis. 8.8.8.8)"
              className="bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono w-48"
              value={mtrTarget}
              onChange={(e) => setMtrTarget(e.target.value)}
            />
            <button
              type="button"
              onClick={executeMtr}
              disabled={mtrLoading}
              className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-bold text-white"
            >
              {mtrLoading ? 'Tracing...' : 'Trace 1x'}
            </button>
            <button
              type="button"
              onClick={() => setMtrLive((v) => !v)}
              className={`px-4 py-2 rounded-xl text-xs font-bold flex items-center gap-1.5 ${
                mtrLive ? 'bg-red-600 hover:bg-red-500 text-white' : 'bg-indigo-600 hover:bg-indigo-500 text-white'
              }`}
            >
              {mtrLive ? <Square className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
              <span>{mtrLive ? 'Stop Live' : 'Live MTR (4s)'}</span>
            </button>
          </div>
        </div>

        {mtrData && !mtrData.ok && (
          <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-red-300 text-xs">
            {mtrData.error}
          </div>
        )}

        {mtrData?.hops?.length > 0 && (
          <div className="overflow-x-auto rounded-2xl border border-slate-800">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-950 text-slate-400">
                <tr>
                  <th className="py-2.5 px-4">Hop</th>
                  <th className="py-2.5 px-4">IP Address</th>
                  <th className="py-2.5 px-4">Loss %</th>
                  <th className="py-2.5 px-4">Last</th>
                  <th className="py-2.5 px-4">Avg</th>
                  <th className="py-2.5 px-4">Best</th>
                  <th className="py-2.5 px-4">Worst</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800 font-mono">
                {mtrData.hops.map((h) => (
                  <tr key={h.hop} className="hover:bg-slate-800/40">
                    <td className="py-2.5 px-4 text-slate-400">{h.hop}</td>
                    <td className="py-2.5 px-4 text-white font-semibold">{h.address}</td>
                    <td className={`py-2.5 px-4 font-bold ${h.loss > 0 ? 'text-red-400' : 'text-emerald-400'}`}>
                      {h.loss}%
                    </td>
                    <td className="py-2.5 px-4 text-slate-300">{h.last}</td>
                    <td className="py-2.5 px-4 text-indigo-300">{h.avg}</td>
                    <td className="py-2.5 px-4 text-slate-400">{h.best}</td>
                    <td className="py-2.5 px-4 text-slate-400">{h.worst}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

