import React, { useState, useEffect, useRef } from 'react';
import {
  Plus,
  Search,
  Trash2,
  ArrowLeft,
  Download,
  Play,
  Pause,
  RotateCcw,
  X,
} from 'lucide-react';
import {
  getMonitors,
  getMonitorDetail,
  createMonitor,
  deleteMonitor,
  resetMonitorStats,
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
        const color = isLoss ? 'bg-red-500' : lat >= 100 ? 'bg-amber-400' : 'bg-emerald-500';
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

function DestinationLatencyChart({ history = [], baseMs }) {
  const slots = 100;
  const data = history.slice(-slots);
  const validLats = data.filter((h) => h.latency_ms != null).map((h) => Number(h.latency_ms));
  const maxLat = Math.max(25, Math.ceil((Math.max(0, ...validLats) * 1.25) / 5) * 5);

  const width = 900;
  const height = 170;
  const padLeft = 42;
  const padRight = 10;
  const padTop = 10;
  const padBottom = 18;
  const plotW = width - padLeft - padRight;
  const plotH = height - padTop - padBottom;

  const yTicks = [0, Math.round(maxLat * 0.25), Math.round(maxLat * 0.5), Math.round(maxLat * 0.75), maxLat];
  const baseVal = baseMs != null ? Number(baseMs) : null;
  const baseY = baseVal != null ? padTop + plotH - Math.min(1, Math.max(0, baseVal / maxLat)) * plotH : null;

  // Build polyline points for valid latency samples (right-aligned over `slots`)
  const offset = slots - data.length;
  const points = [];
  const lossX = [];
  data.forEach((h, idx) => {
    const x = padLeft + ((offset + idx) / Math.max(1, slots - 1)) * plotW;
    const isLoss = !h.online || h.packet_loss > 0 || h.latency_ms == null;
    if (isLoss) {
      lossX.push(x);
    } else {
      const y = padTop + plotH - Math.min(1, Math.max(0, Number(h.latency_ms) / maxLat)) * plotH;
      points.push(`${x.toFixed(1)},${y.toFixed(1)}`);
    }
  });

  return (
    <div className="w-full bg-slate-950 border border-slate-800 rounded-xl p-2">
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-44 overflow-visible">
        {/* Horizontal Gridlines & Y Labels */}
        {yTicks.map((t, i) => {
          const y = padTop + plotH - (t / maxLat) * plotH;
          return (
            <g key={i}>
              <line x1={padLeft} y1={y} x2={width - padRight} y2={y} stroke="#1e293b" strokeWidth="1" />
              <text x={padLeft - 6} y={y + 3} textAnchor="end" fill="#64748b" fontSize="9" fontFamily="monospace">
                {t} ms
              </text>
            </g>
          );
        })}

        {/* Baseline Dashed Line */}
        {baseY !== null && (
          <g>
            <line
              x1={padLeft}
              y1={baseY}
              x2={width - padRight}
              y2={baseY}
              stroke="#475569"
              strokeWidth="1"
              strokeDasharray="3 3"
            />
            <text x={padLeft + 6} y={baseY - 4} fill="#94a3b8" fontSize="9" fontFamily="monospace">
              baseline {baseVal} ms
            </text>
          </g>
        )}

        {/* Red Vertical Loss Lines */}
        {lossX.map((x, idx) => (
          <line key={idx} x1={x} y1={padTop} x2={x} y2={padTop + plotH} stroke="#ef4444" strokeWidth="1.5" opacity="0.7" />
        ))}

        {/* Latency Curve */}
        {points.length > 1 && (
          <polyline
            fill="none"
            stroke="#4ade80"
            strokeWidth="1.6"
            strokeLinejoin="round"
            points={points.join(' ')}
          />
        )}
      </svg>
    </div>
  );
}

export default function Monitors() {
  const [monitors, setMonitors] = useState([]);
  const [devices, setDevices] = useState([]);
  const [search, setSearch] = useState('');
  const [catFilter, setCatFilter] = useState('all');
  const [showAdd, setShowAdd] = useState(false);

  const [name, setName] = useState('');
  const [category, setCategory] = useState('dns');
  const [host, setHost] = useState('');
  const [port, setPort] = useState(0);

  // Detail view state
  const [selectedMonitor, setSelectedMonitor] = useState(null);
  const [mtrSourceId, setMtrSourceId] = useState('');
  const [mtrHops, setMtrHops] = useState([]);
  const [mtrError, setMtrError] = useState(null);
  const [mtrLive, setMtrLive] = useState(true);
  const [intervalSec, setIntervalSec] = useState(2);
  const mtrTimerRef = useRef(null);
  const inFlightRef = useRef(null);
  const activeMonitorIdRef = useRef(null);
  const mtrReqSeqRef = useRef(0);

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

  const executeMtrTick = async (mon, srcId) => {
    if (!mon || activeMonitorIdRef.current !== mon.id) return;
    if (inFlightRef.current === mon.id) return;
    const targetId = mon.id;
    const reqSeq = ++mtrReqSeqRef.current;
    inFlightRef.current = targetId;
    try {
      const [mtrRes, monRes] = await Promise.all([
        runMtr({
          target: mon.host,
          monitor_id: targetId,
          device_id: srcId ? Number(srcId) : null,
          count: 1,
        }),
        getMonitorDetail(targetId),
      ]);
      if (activeMonitorIdRef.current !== targetId || mtrReqSeqRef.current !== reqSeq) {
        return;
      }
      if (mtrRes.data?.ok) {
        setMtrHops(mtrRes.data.hops || []);
        setMtrError(null);
      } else if (mtrRes.data?.error) {
        setMtrError(mtrRes.data.error);
      }
      if (monRes?.data) {
        setSelectedMonitor(monRes.data);
        if (!mtrRes.data?.hops?.length && monRes.data.mtr_hops?.length) {
          setMtrHops(monRes.data.mtr_hops);
        }
      }
    } finally {
      if (inFlightRef.current === targetId && mtrReqSeqRef.current === reqSeq) {
        inFlightRef.current = null;
      }
    }
  };

  const closeHostDetail = () => {
    activeMonitorIdRef.current = null;
    mtrReqSeqRef.current += 1;
    inFlightRef.current = null;
    setMtrLive(false);
    setSelectedMonitor(null);
  };

  const openHostDetail = async (mon) => {
    activeMonitorIdRef.current = mon.id;
    mtrReqSeqRef.current += 1;
    inFlightRef.current = null;
    setSelectedMonitor(mon);
    setMtrHops([]);
    setMtrError(null);
    setMtrLive(true);
    // Immediately load stored accumulated MTR hops (0ms!)
    const det = await getMonitorDetail(mon.id);
    if (activeMonitorIdRef.current !== mon.id) return;
    if (det?.data) {
      setSelectedMonitor(det.data);
      setMtrHops(det.data.mtr_hops || []);
    }
    executeMtrTick(mon, mtrSourceId);
  };

  useEffect(() => {
    if (mtrLive && selectedMonitor) {
      mtrTimerRef.current = setInterval(() => {
        executeMtrTick(selectedMonitor, mtrSourceId);
      }, intervalSec * 1000);
    } else if (mtrTimerRef.current) {
      clearInterval(mtrTimerRef.current);
      mtrTimerRef.current = null;
    }
    return () => {
      if (mtrTimerRef.current) clearInterval(mtrTimerRef.current);
    };
  }, [mtrLive, selectedMonitor?.id, mtrSourceId, intervalSec]);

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
    if (e) e.stopPropagation();
    if (window.confirm(`Hapus target "${mName}"?`)) {
      await deleteMonitor(id);
      if (selectedMonitor?.id === id) {
        closeHostDetail();
      }
      loadMonitors();
    }
  };

  const handleResetStats = async () => {
    if (!selectedMonitor) return;
    const res = await resetMonitorStats(selectedMonitor.id);
    setSelectedMonitor(res.data);
    setMtrHops([]);
  };

  const handleExportCsv = () => {
    if (!mtrHops.length) return;
    const header = 'Hop,Count,IP,Avg,Min,Cur,Max,Jitter,PL%\n';
    const rows = mtrHops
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

  // ── DETAIL VIEW (Exact dumPing style) ──
  if (selectedMonitor) {
    const isOk = (selectedMonitor.status || '').toLowerCase() === 'online';
    const hist = selectedMonitor.history || [];
    const maxHopMs = Math.max(
      25,
      ...mtrHops.map((h) => parseFloat(h.worst) || 0)
    );
    const scaleMax = Math.ceil(maxHopMs / 25) * 25;

    return (
      <div className="space-y-4">
        {/* Top Title */}
        <div className="flex items-center gap-3">
          <button
            onClick={closeHostDetail}
            className="p-2 rounded-xl bg-slate-900 border border-slate-800 hover:bg-slate-800 text-slate-300"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-xl font-extrabold text-white">{selectedMonitor.name}</h1>
            <span className="text-xs font-mono text-slate-400">{selectedMonitor.host}</span>
            <span className="px-2 py-0.5 rounded-md bg-slate-800 text-slate-300 text-[10px] font-bold uppercase">
              {selectedMonitor.category}
            </span>
            <span className={`px-2 py-0.5 rounded-md text-[10px] font-bold uppercase ${
              isOk ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30' : 'bg-red-500/20 text-red-300 border border-red-500/30'
            }`}>
              {isOk ? 'OK' : 'DOWN'}
            </span>
          </div>
        </div>

        {/* Controls Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => setMtrLive((v) => !v)}
              className="px-3.5 py-1.5 rounded-xl bg-slate-900 border border-slate-700 hover:bg-slate-800 text-xs font-bold text-white flex items-center gap-1.5"
            >
              {mtrLive ? <Pause className="w-3.5 h-3.5 text-amber-400" /> : <Play className="w-3.5 h-3.5 text-emerald-400" />}
              <span>{mtrLive ? 'Pause' : 'Resume'}</span>
            </button>

            <div className="flex items-center gap-1.5 bg-slate-900 border border-slate-700 rounded-xl px-2.5 py-1.5 text-xs">
              <span className="text-slate-400">Interval</span>
              <select
                className="bg-transparent text-white font-bold focus:outline-none"
                value={intervalSec}
                onChange={(e) => setIntervalSec(Number(e.target.value))}
              >
                <option value={1} className="bg-slate-900">1 s</option>
                <option value={2} className="bg-slate-900">2 s</option>
                <option value={4} className="bg-slate-900">4 s</option>
                <option value={10} className="bg-slate-900">10 s</option>
              </select>
            </div>

            <select
              className="bg-slate-900 border border-slate-700 rounded-xl px-3 py-1.5 text-xs text-white"
              value={mtrSourceId}
              onChange={(e) => {
                mtrReqSeqRef.current += 1;
                inFlightRef.current = null;
                setMtrSourceId(e.target.value);
              }}
            >
              <option value="">Sumber: Server NOC (MTR)</option>
              {devices.map((d) => (
                <option key={d.id} value={d.id}>Router: {d.name}</option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={handleResetStats}
              className="px-3 py-1.5 rounded-xl bg-slate-900 border border-slate-700 hover:bg-slate-800 text-xs font-semibold text-slate-200 flex items-center gap-1.5"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Reset stats</span>
            </button>
            <button
              onClick={handleExportCsv}
              className="px-3 py-1.5 rounded-xl bg-slate-900 border border-slate-700 hover:bg-slate-800 text-xs font-semibold text-slate-200 flex items-center gap-1.5"
            >
              <Download className="w-3.5 h-3.5" />
              <span>Export CSV</span>
            </button>
            <button
              onClick={(e) => handleDelete(e, selectedMonitor.id, selectedMonitor.name)}
              className="px-3 py-1.5 rounded-xl bg-red-500/10 border border-red-500/30 hover:bg-red-500/20 text-xs font-semibold text-red-300"
            >
              Delete
            </button>
          </div>
        </div>

        {/* MTR Hop Table */}
        <div className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden">
          {mtrError && (
            <div className="p-3 text-xs text-red-300 bg-red-500/10 border-b border-red-500/20">
              {mtrError}
            </div>
          )}
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-950 text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="py-2 px-4">Hop</th>
                  <th className="py-2 px-3">Count</th>
                  <th className="py-2 px-4">IP</th>
                  <th className="py-2 px-3 text-right">Avg</th>
                  <th className="py-2 px-3 text-right">Min</th>
                  <th className="py-2 px-3 text-right">Cur</th>
                  <th className="py-2 px-3 text-right">Max</th>
                  <th className="py-2 px-3 text-right">Jitter</th>
                  <th className="py-2 px-3 text-right">PL%</th>
                  <th className="py-2 px-4 w-56">Latency (0 – {scaleMax} ms)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 font-mono">
                {mtrHops.map((h) => {
                  const minV = parseFloat(h.best) || 0;
                  const maxV = parseFloat(h.worst) || 0;
                  const avgV = parseFloat(h.avg) || 0;
                  const leftPct = Math.min(96, Math.max(0, (minV / scaleMax) * 100));
                  const widthPct = Math.min(100 - leftPct, Math.max(2, ((maxV - minV) / scaleMax) * 100));
                  const avgPct = Math.min(98, Math.max(1, (avgV / scaleMax) * 100));
                  const pl = Number(h.loss || 0);

                  return (
                    <tr key={h.hop} className="hover:bg-slate-800/40">
                      <td className="py-2 px-4 text-slate-400">{h.hop}</td>
                      <td className="py-2 px-3 text-slate-400">{h.sent}</td>
                      <td className="py-2 px-4">
                        {h.hostname ? (
                          <div>
                            <span className="text-white font-semibold">{h.hostname}</span>{' '}
                            <span className="text-slate-400">({h.address})</span>
                          </div>
                        ) : (
                          <span className="text-white font-semibold">{h.address}</span>
                        )}
                      </td>
                      <td className="py-2 px-3 text-right text-slate-200">{h.avg}</td>
                      <td className="py-2 px-3 text-right text-slate-400">{h.best}</td>
                      <td className="py-2 px-3 text-right text-emerald-300">{h.last}</td>
                      <td className="py-2 px-3 text-right text-slate-400">{h.worst}</td>
                      <td className="py-2 px-3 text-right text-slate-400">{h.jitter ?? 0}</td>
                      <td className={`py-2 px-3 text-right font-bold ${
                        pl >= 30 ? 'bg-red-600/80 text-white' : pl > 0 ? 'bg-red-900/50 text-red-200' : 'text-slate-300'
                      }`}>
                        {pl.toFixed(1)}
                      </td>
                      <td className="py-2 px-4">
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
                {mtrHops.length === 0 && (
                  <tr>
                    <td colSpan={10} className="py-8 text-center text-slate-500 font-sans">
                      Mengumpulkan data hop MTR...
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Destination Latency Line Chart */}
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-3">
              <h3 className="text-xs font-bold text-white">
                Destination latency — {selectedMonitor.port > 0 ? `TCP:${selectedMonitor.port}` : 'ICMP'}
              </h3>
              <span className="text-[11px] font-mono text-slate-400">
                ({hist.length} samples)
              </span>
            </div>
            <div className="flex items-center gap-4 text-[11px] text-slate-400">
              <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-sm bg-emerald-500" /> &lt; 100 ms</span>
              <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-sm bg-amber-400" /> &lt; 200 ms</span>
              <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-sm bg-red-500" /> higher / loss</span>
            </div>
          </div>

          <DestinationLatencyChart history={hist} baseMs={selectedMonitor.base_ms} />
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
