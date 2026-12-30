import React, { useState, useEffect, useRef } from 'react';
import {
  Plus,
  Search,
  RefreshCw,
  Trash2,
  ArrowLeft,
  Download,
  Play,
  Square,
  X,
} from 'lucide-react';
import {
  getMonitors,
  getMonitorDetail,
  createMonitor,
  testMonitor,
  deleteMonitor,
  getDevices,
  runMtr,
} from '../api';

function MiniSparkline({ history = [] }) {
  const slots = 40;
  const padded = [
    ...Array(Math.max(0, slots - history.length)).fill(null),
    ...history.slice(-slots),
  ];
  const validLats = padded.filter((h) => h && h.latency_ms != null).map((h) => Number(h.latency_ms));
  const maxLat = Math.max(20, ...validLats);

  return (
    <div className="h-9 flex items-end gap-[2px] pt-2">
      {padded.map((item, idx) => {
        if (!item) {
          return <div key={idx} className="flex-1 h-1 bg-slate-800/70 rounded-t-[1px]" />;
        }
        const isLoss = !item.online || item.packet_loss > 0;
        const lat = Number(item.latency_ms || 0);
        const pct = isLoss ? 100 : Math.max(15, Math.min(100, Math.round((lat / maxLat) * 100)));
        const color = isLoss
          ? 'bg-red-500'
          : lat >= 100
          ? 'bg-amber-400'
          : 'bg-emerald-500';
        return (
          <div
            key={idx}
            style={{ height: `${pct}%` }}
            title={isLoss ? `Loss ${item.packet_loss}%` : `${lat} ms`}
            className={`flex-1 rounded-t-[1px] ${color} opacity-90`}
          />
        );
      })}
    </div>
  );
}

export default function Monitors() {
  const [monitors, setMonitors] = useState([]);
  const [devices, setDevices] = useState([]);
  const [search, setSearch] = useState('');
  const [catFilter, setCatFilter] = useState('all');
  const [showAdd, setShowAdd] = useState(false);

  // Add form
  const [name, setName] = useState('');
  const [category, setCategory] = useState('dns');
  const [host, setHost] = useState('');
  const [port, setPort] = useState(0);

  // Selected Host Detail View (Foto 2)
  const [selectedMonitor, setSelectedMonitor] = useState(null);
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
    const pollUi = setInterval(loadMonitors, 10000);
    return () => clearInterval(pollUi);
  }, []);

  const openHostDetail = async (mon) => {
    setSelectedMonitor(mon);
    setMtrData(null);
    setMtrLive(false);
    setMtrLoading(true);
    try {
      const [detRes, mtrRes] = await Promise.all([
        getMonitorDetail(mon.id),
        runMtr({
          target: mon.host,
          device_id: mtrSourceId ? Number(mtrSourceId) : null,
          count: 1,
        }),
      ]);
      if (detRes?.data) setSelectedMonitor(detRes.data);
      setMtrData(mtrRes.data);
    } finally {
      setMtrLoading(false);
    }
  };

  const executeMtr = async (targetHost, srcId) => {
    if (!targetHost) return;
    setMtrLoading(true);
    try {
      const [mtrRes, monRes] = await Promise.all([
        runMtr({
          target: targetHost,
          device_id: srcId ? Number(srcId) : null,
          count: 2,
        }),
        selectedMonitor ? getMonitorDetail(selectedMonitor.id) : Promise.resolve(null),
      ]);
      setMtrData(mtrRes.data);
      if (monRes?.data) setSelectedMonitor(monRes.data);
    } finally {
      setMtrLoading(false);
    }
  };

  useEffect(() => {
    if (mtrLive && selectedMonitor) {
      mtrTimerRef.current = setInterval(() => {
        executeMtr(selectedMonitor.host, mtrSourceId);
      }, 4000);
    } else if (mtrTimerRef.current) {
      clearInterval(mtrTimerRef.current);
      mtrTimerRef.current = null;
    }
    return () => {
      if (mtrTimerRef.current) clearInterval(mtrTimerRef.current);
    };
  }, [mtrLive, selectedMonitor?.id, mtrSourceId]);

  const handleAdd = async (e) => {
    e.preventDefault();
    if (!name.trim() || !host.trim()) return;
    await createMonitor({ name, category, host, port: Number(port || 0) });
    setName('');
    setHost('');
    setPort(0);
    setShowAdd(false);
    loadMonitors();
  };

  const handleDelete = async (e, id, mName) => {
    e.stopPropagation();
    if (window.confirm(`Hapus target "${mName}"?`)) {
      await deleteMonitor(id);
      if (selectedMonitor?.id === id) setSelectedMonitor(null);
      loadMonitors();
    }
  };

  const handleExportCsv = () => {
    if (!mtrData?.hops?.length) return;
    const header = 'Hop,Count,IP,Avg,Min,Cur,Max,Jitter,PL%\n';
    const rows = mtrData.hops
      .map((h) => `${h.hop},${h.sent},${h.address},${h.avg},${h.best},${h.last},${h.worst},${h.jitter ?? 0},${h.loss}`)
      .join('\n');
    const blob = new Blob([header + rows], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `mtr-${selectedMonitor.host}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  // ── DETAIL VIEW (Foto 2) ──
  if (selectedMonitor) {
    const isOk = (selectedMonitor.status || '').toLowerCase() === 'online';
    const hist = selectedMonitor.history || [];
    const validLats = hist.filter((h) => h.latency_ms != null).map((h) => Number(h.latency_ms));
    const maxChartLat = Math.max(100, ...validLats);

    return (
      <div className="space-y-5">
        {/* Header Bar */}
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              onClick={() => { setMtrLive(false); setSelectedMonitor(null); }}
              className="p-2 rounded-xl bg-slate-900 border border-slate-800 hover:bg-slate-800 text-slate-300"
            >
              <ArrowLeft className="w-4 h-4" />
            </button>
            <div>
              <div className="flex items-center gap-2.5">
                <h1 className="text-xl font-extrabold text-white">{selectedMonitor.name}</h1>
                <span className="text-xs font-mono text-slate-400">({selectedMonitor.host})</span>
                <span className="px-2 py-0.5 rounded-md bg-slate-800 text-slate-300 text-[10px] font-bold uppercase">
                  {selectedMonitor.category}
                </span>
                <span className={`px-2 py-0.5 rounded-md text-[10px] font-bold uppercase ${
                  isOk ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30' : 'bg-red-500/20 text-red-300 border border-red-500/30'
                }`}>
                  {isOk ? 'OK' : 'DOWN'}
                </span>
              </div>
              <p className="text-[11px] text-slate-400 mt-0.5">
                Last: {selectedMonitor.latency_ms ?? '-'} ms • Avg: {selectedMonitor.avg_ms ?? '-'} ms • Base: {selectedMonitor.base_ms ?? '-'} ms
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              className="bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
              value={mtrSourceId}
              onChange={(e) => setMtrSourceId(e.target.value)}
            >
              <option value="">Sumber: Server NOC (MTR)</option>
              {devices.map((d) => (
                <option key={d.id} value={d.id}>Router: {d.name}</option>
              ))}
            </select>
            <button
              onClick={() => executeMtr(selectedMonitor.host, mtrSourceId)}
              disabled={mtrLoading}
              className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-bold text-white flex items-center gap-1.5"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${mtrLoading ? 'animate-spin' : ''}`} />
              <span>Trace</span>
            </button>
            <button
              onClick={() => setMtrLive((v) => !v)}
              className={`px-3.5 py-2 rounded-xl text-xs font-bold flex items-center gap-1.5 ${
                mtrLive ? 'bg-red-600 hover:bg-red-500 text-white' : 'bg-indigo-600 hover:bg-indigo-500 text-white'
              }`}
            >
              {mtrLive ? <Square className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
              <span>{mtrLive ? 'Stop Live' : 'Live (4s)'}</span>
            </button>
            <button
              onClick={handleExportCsv}
              className="px-3.5 py-2 rounded-xl bg-slate-900 border border-slate-700 hover:bg-slate-800 text-xs font-bold text-slate-200 flex items-center gap-1.5"
            >
              <Download className="w-3.5 h-3.5" />
              <span>Export CSV</span>
            </button>
          </div>
        </div>

        {/* MTR Hop Table (Foto 2) */}
        <div className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden">
          {mtrData && !mtrData.ok && (
            <div className="p-4 text-xs text-red-300 bg-red-500/10 border-b border-red-500/20">
              {mtrData.error}
            </div>
          )}
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-950 text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2.5 px-4">Hop</th>
                  <th className="py-2.5 px-3">Count</th>
                  <th className="py-2.5 px-4">IP</th>
                  <th className="py-2.5 px-3 text-right">Avg</th>
                  <th className="py-2.5 px-3 text-right">Min</th>
                  <th className="py-2.5 px-3 text-right">Cur</th>
                  <th className="py-2.5 px-3 text-right">Max</th>
                  <th className="py-2.5 px-3 text-right">Jitter</th>
                  <th className="py-2.5 px-3 text-right">PL%</th>
                  <th className="py-2.5 px-4 w-56">Latency (0 – 100 ms)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80 font-mono">
                {(mtrData?.hops || []).map((h) => {
                  const minV = parseFloat(h.best) || 0;
                  const maxV = parseFloat(h.worst) || 0;
                  const avgV = parseFloat(h.avg) || 0;
                  const leftPct = Math.min(95, Math.max(0, minV));
                  const widthPct = Math.min(100 - leftPct, Math.max(2, maxV - minV));
                  const avgPct = Math.min(98, Math.max(1, avgV));

                  return (
                    <tr key={h.hop} className="hover:bg-slate-800/40">
                      <td className="py-2.5 px-4 text-slate-400">{h.hop}</td>
                      <td className="py-2.5 px-3 text-slate-400">{h.sent}</td>
                      <td className="py-2.5 px-4 text-white font-semibold">{h.address}</td>
                      <td className="py-2.5 px-3 text-right text-slate-200">{h.avg}</td>
                      <td className="py-2.5 px-3 text-right text-slate-400">{h.best}</td>
                      <td className="py-2.5 px-3 text-right text-emerald-300">{h.last}</td>
                      <td className="py-2.5 px-3 text-right text-slate-400">{h.worst}</td>
                      <td className="py-2.5 px-3 text-right text-slate-400">{h.jitter ?? '-'}</td>
                      <td className={`py-2.5 px-3 text-right font-bold ${
                        h.loss > 0 ? 'bg-red-600/80 text-white' : 'text-slate-300'
                      }`}>
                        {Number(h.loss).toFixed(1)}
                      </td>
                      <td className="py-2.5 px-4">
                        <div className="relative h-3 bg-slate-950 rounded-full overflow-hidden border border-slate-800">
                          <div
                            className="absolute top-0.5 bottom-0.5 bg-emerald-600/60 rounded-full"
                            style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                          />
                          <div
                            className="absolute top-0 bottom-0 w-0.5 bg-emerald-300"
                            style={{ left: `${avgPct}%` }}
                          />
                        </div>
                      </td>
                    </tr>
                  );
                })}
                {(!mtrData?.hops || mtrData.hops.length === 0) && (
                  <tr>
                    <td colSpan={10} className="py-8 text-center text-slate-500 font-sans">
                      {mtrLoading ? 'Menjalankan MTR traceroute...' : 'Belum ada data hop. Klik Trace untuk memulai.'}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Destination Latency History Chart (Foto 2 bottom) */}
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-3">
              <h3 className="text-xs font-bold text-white">
                Destination latency — {selectedMonitor.port > 0 ? `TCP:${selectedMonitor.port}` : 'ICMP'}
              </h3>
              <span className="text-[11px] font-mono text-slate-400">
                baseline {selectedMonitor.base_ms ?? '-'} ms
              </span>
            </div>
            <div className="flex items-center gap-4 text-[11px] text-slate-400">
              <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-sm bg-emerald-500" /> &lt; 100 ms</span>
              <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-sm bg-amber-400" /> &lt; 200 ms</span>
              <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-sm bg-red-500" /> higher / loss</span>
            </div>
          </div>

          <div className="h-44 bg-slate-950 border border-slate-800 rounded-xl p-3 flex items-end gap-[3px] relative">
            {(() => {
              const slots = 80;
              const padded = [
                ...Array(Math.max(0, slots - hist.length)).fill(null),
                ...hist.slice(-slots),
              ];
              return padded.map((h, i) => {
                if (!h) {
                  return <div key={i} className="flex-1 h-[2px] bg-slate-800/50 rounded-t-[1px]" />;
                }
                const isLoss = !h.online || h.packet_loss > 0;
                const lat = Number(h.latency_ms || 0);
                const pct = isLoss ? 100 : Math.max(8, Math.min(100, Math.round((lat / maxChartLat) * 100)));
                const color = isLoss ? 'bg-red-500/80' : lat >= 100 ? 'bg-amber-400' : 'bg-emerald-500';
                return (
                  <div
                    key={i}
                    style={{ height: `${pct}%` }}
                    title={`${h.created_at}: ${isLoss ? `Loss ${h.packet_loss}%` : `${lat} ms`}`}
                    className={`flex-1 rounded-t-[2px] ${color}`}
                  />
                );
              });
            })()}
          </div>
        </div>
      </div>
    );
  }

  // ── WALLBOARD TILE GRID VIEW (Foto 1) ──
  const filtered = monitors.filter((m) => {
    const matchCat = catFilter === 'all' || (m.category || '').toLowerCase() === catFilter;
    const q = search.toLowerCase();
    const matchSearch =
      !q ||
      (m.name || '').toLowerCase().includes(q) ||
      (m.host || '').toLowerCase().includes(q) ||
      (m.category || '').toLowerCase().includes(q);
    return matchCat && matchSearch;
  });

  const grouped = filtered.reduce((acc, m) => {
    const cat = (m.category || 'other').toUpperCase();
    if (!acc[cat]) acc[cat] = [];
    acc[cat].push(m);
    return acc;
  }, {});

  const totalOk = monitors.filter((m) => (m.status || '').toLowerCase() === 'online').length;
  const totalDown = monitors.length - totalOk;
  const categories = ['all', ...Array.from(new Set(monitors.map((m) => (m.category || 'other').toLowerCase())))];

  return (
    <div className="space-y-5">
      {/* Top Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <button
            onClick={() => setShowAdd(!showAdd)}
            className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold flex items-center gap-1.5"
          >
            <Plus className="w-4 h-4" />
            <span>Add Target</span>
          </button>

          <div className="relative w-64">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Filter name / host / group..."
              className="w-full bg-slate-900 border border-slate-700 rounded-xl pl-8 pr-3 py-2 text-xs text-white focus:outline-none focus:border-indigo-500"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          <div className="text-xs text-slate-400 font-mono">
            <span className="text-white font-bold">{monitors.length}</span> targets •{' '}
            <span className="text-emerald-400 font-bold">{totalOk} ok</span> •{' '}
            <span className="text-red-400 font-bold">{totalDown} down</span>
          </div>
        </div>

        {/* Category Filter Pills */}
        <div className="flex flex-wrap items-center gap-1.5">
          {categories.map((c) => (
            <button
              key={c}
              onClick={() => setCatFilter(c)}
              className={`px-3 py-1.5 rounded-xl text-[11px] font-bold uppercase transition-all ${
                catFilter === c
                  ? 'bg-indigo-600 text-white'
                  : 'bg-slate-900 border border-slate-800 text-slate-400 hover:text-white'
              }`}
            >
              {c === 'all' ? 'All' : c}
            </button>
          ))}
        </div>
      </div>

      {/* Add Target Modal / Inline Form */}
      {showAdd && (
        <form onSubmit={handleAdd} className="bg-slate-900 border border-slate-800 rounded-2xl p-5 grid grid-cols-1 md:grid-cols-6 gap-3 items-end">
          <div className="md:col-span-2">
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">Nama Target *</label>
            <input
              type="text"
              required
              placeholder="mis. Google DNS / AP Sector 1"
              className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </div>
          <div>
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">Group / Kategori</label>
            <select
              className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
            >
              <option value="dns">DNS</option>
              <option value="upstream">UPSTREAM</option>
              <option value="ap">AP / BTS</option>
              <option value="switch">SWITCH</option>
              <option value="server">SERVER</option>
            </select>
          </div>
          <div>
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">IP / Host *</label>
            <input
              type="text"
              required
              placeholder="8.8.8.8"
              className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
              value={host}
              onChange={(e) => setHost(e.target.value)}
            />
          </div>
          <div>
            <label className="block text-[11px] font-semibold text-slate-400 mb-1">Port (0 = ICMP)</label>
            <input
              type="number"
              min={0}
              className="w-full bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-xs text-white font-mono"
              value={port}
              onChange={(e) => setPort(e.target.value)}
            />
          </div>
          <div className="flex items-center gap-2">
            <button type="submit" className="flex-1 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold">
              Simpan
            </button>
            <button type="button" onClick={() => setShowAdd(false)} className="p-2 rounded-xl bg-slate-800 text-slate-400">
              <X className="w-4 h-4" />
            </button>
          </div>
        </form>
      )}

      {/* Grouped 4-Column Wallboard Tiles */}
      {Object.entries(grouped).map(([catName, items]) => {
        const okCount = items.filter((i) => (i.status || '').toLowerCase() === 'online').length;
        return (
          <div key={catName} className="space-y-2.5">
            <div className="flex items-center justify-between px-1">
              <div className="flex items-center gap-2">
                <span className="w-2.5 h-2.5 rounded-sm bg-indigo-500" />
                <h2 className="text-xs font-extrabold tracking-wider text-slate-300 uppercase">{catName}</h2>
              </div>
              <div className="text-[11px] font-mono text-slate-400">
                {items.length} targets • <span className="text-emerald-400 font-bold">{okCount} ok</span>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              {items.map((m) => {
                const isUp = (m.status || '').toLowerCase() === 'online';
                return (
                  <div
                    key={m.id}
                    onClick={() => openHostDetail(m)}
                    className={`group bg-slate-900/90 border rounded-2xl p-3.5 cursor-pointer transition-all hover:shadow-lg ${
                      isUp
                        ? 'border-slate-800 hover:border-emerald-500/60'
                        : 'border-red-500/50 hover:border-red-400'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 truncate">
                        <span className={`w-2 h-2 rounded-full flex-shrink-0 ${isUp ? 'bg-emerald-400' : 'bg-red-500'}`} />
                        <span className="text-xs font-bold text-white truncate">{m.name}</span>
                      </div>
                      <div className="flex items-center gap-1.5">
                        {m.port > 0 && (
                          <span className="text-[9px] font-mono px-1.5 py-0.5 rounded bg-indigo-500/20 text-indigo-300">
                            tcp/{m.port}
                          </span>
                        )}
                        <button
                          onClick={(e) => handleDelete(e, m.id, m.name)}
                          className="opacity-0 group-hover:opacity-100 p-1 rounded text-slate-500 hover:text-red-400 transition-opacity"
                          title="Hapus target"
                        >
                          <Trash2 className="w-3 h-3" />
                        </button>
                      </div>
                    </div>

                    <p className="text-[10px] font-mono text-slate-500 mt-0.5">{m.host}</p>

                    <div className="mt-2 flex items-baseline gap-2 font-mono">
                      <span className={`text-lg font-extrabold ${isUp ? 'text-white' : 'text-red-400'}`}>
                        {isUp && m.latency_ms != null ? m.latency_ms : 'DOWN'}
                      </span>
                      {isUp && m.latency_ms != null && <span className="text-[10px] text-slate-400">ms</span>}
                      <span className="text-[10px] text-slate-400 truncate">
                        AVG <strong className="text-slate-200">{m.avg_ms ?? '-'}</strong>{' '}
                        LOSS <strong className={m.avg_loss > 0 ? 'text-red-400' : 'text-slate-200'}>{m.avg_loss ?? 0}%</strong>{' '}
                        BASE <strong className="text-slate-200">{m.base_ms ?? '-'}</strong>
                      </span>
                    </div>

                    <MiniSparkline history={m.history} />
                  </div>
                );
              })}
            </div>
          </div>
        );
      })}

      {filtered.length === 0 && (
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-10 text-center text-xs text-slate-500">
          Belum ada target monitoring. Klik <strong className="text-emerald-400">+ Add Target</strong> untuk menambahkan IP/Domain (mis. `8.8.8.8`, `1.1.1.1`, AP, atau Switch).
        </div>
      )}
    </div>
  );
}
