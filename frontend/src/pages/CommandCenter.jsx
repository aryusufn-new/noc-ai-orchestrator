import React, { useState, useEffect } from 'react';
import { useOutletContext } from 'react-router-dom';
import {
  RefreshCw,
  Server,
  AlertTriangle,
  ShieldAlert,
  CheckCircle2,
  XCircle,
  Bot,
  Clock,
  Search,
  Wifi,
  Radio,
  FileText,
} from 'lucide-react';
import { getOverview, runPollNow, ackIncident, resolveIncident, decideApproval, diagnoseCustomer, proposeKickPppoe, sendDailyReport } from '../api';

export default function CommandCenter() {
  const { refreshBadge } = useOutletContext() || {};
  const [data, setData] = useState(null);
  const [polling, setPolling] = useState(false);
  const [reportSending, setReportSending] = useState(false);
  const [reportStatus, setReportStatus] = useState(null);
  const [diagQuery, setDiagQuery] = useState('');
  const [diagResult, setDiagResult] = useState(null);
  const [diagLoading, setDiagLoading] = useState(false);

  const loadData = async () => {
    try {
      const res = await getOverview();
      setData(res.data);
      if (refreshBadge) refreshBadge();
    } catch (e) {
      console.error(e);
    }
  };

  useEffect(() => {
    loadData();
    const timer = setInterval(loadData, 10000);
    return () => clearInterval(timer);
  }, []);

  const handlePollNow = async () => {
    setPolling(true);
    try {
      await runPollNow();
      await loadData();
    } finally {
      setPolling(false);
    }
  };

  const handleDecide = async (id, decision) => {
    await decideApproval(id, decision);
    loadData();
  };

  const handleAck = async (id) => {
    await ackIncident(id);
    loadData();
  };

  const handleResolve = async (id) => {
    await resolveIncident(id);
    loadData();
  };

  const handleDiagnose = async (e) => {
    e.preventDefault();
    if (diagQuery.trim().length < 2) return;
    setDiagLoading(true);
    try {
      const res = await diagnoseCustomer(diagQuery.trim());
      setDiagResult(res.data);
    } finally {
      setDiagLoading(false);
    }
  };

  const handleProposeKick = async (deviceId, username) => {
    await proposeKickPppoe(deviceId, username);
    loadData();
  };

  const handleSendReport = async () => {
    setReportSending(true);
    setReportStatus(null);
    try {
      const res = await sendDailyReport();
      const tgOk = res.data?.telegram?.ok;
      setReportStatus(tgOk ? 'Laporan shift harian berhasil dikirim ke Telegram!' : 'Laporan dibuat (Telegram belum dikonfigurasi/gagal kirim).');
      loadData();
    } finally {
      setReportSending(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-white tracking-tight">NOC Command Center</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Poller terakhir: {data?.poller?.last_run_at || 'Belum dijalankan'} • Total poll: {data?.poller?.total_polls ?? 0}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={handleSendReport}
            disabled={reportSending}
            className="px-4 py-2.5 rounded-2xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-bold flex items-center gap-2 border border-slate-700 transition-all"
          >
            <FileText className="w-4 h-4 text-emerald-400" />
            <span>{reportSending ? 'Mengirim...' : 'Kirim Laporan Harian'}</span>
          </button>
          <button
            onClick={handlePollNow}
            disabled={polling}
            className="px-4 py-2.5 rounded-2xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold flex items-center gap-2 shadow-lg shadow-indigo-600/20 transition-all"
          >
            <RefreshCw className={`w-4 h-4 ${polling ? 'animate-spin' : ''}`} />
            <span>{polling ? 'Memeriksa...' : 'Jalankan Poll Sekarang'}</span>
          </button>
        </div>
      </div>

      {reportStatus && (
        <div className="p-3 rounded-2xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs">
          {reportStatus}
        </div>
      )}

      {/* KPI Grid */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <div className="bg-slate-900 border border-slate-800 rounded-3xl p-5">
          <div className="flex items-center justify-between text-slate-400 text-xs font-semibold">
            <span>Armada Router</span>
            <Server className="w-4 h-4 text-emerald-400" />
          </div>
          <p className="text-2xl font-black text-white mt-2">
            {data?.online_routers ?? 0} / {data?.total_routers ?? 0}
          </p>
          <p className="text-[11px] text-slate-400 mt-1">
            Direct RouterOS API Poller
          </p>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-3xl p-5">
          <div className="flex items-center justify-between text-slate-400 text-xs font-semibold">
            <span>Insiden Terbuka</span>
            <AlertTriangle className="w-4 h-4 text-amber-400" />
          </div>
          <p className="text-2xl font-black text-amber-400 mt-2">{data?.open_incidents_count ?? 0}</p>
          <p className="text-[11px] text-slate-400 mt-1">Auto-triage aktif</p>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-3xl p-5">
          <div className="flex items-center justify-between text-slate-400 text-xs font-semibold">
            <span>Menunggu Approval</span>
            <ShieldAlert className="w-4 h-4 text-indigo-400" />
          </div>
          <p className="text-2xl font-black text-indigo-400 mt-2">{data?.pending_approvals_count ?? 0}</p>
          <p className="text-[11px] text-slate-400 mt-1">Aksi AI butuh ACC admin</p>
        </div>

        <div className="bg-slate-900 border border-slate-800 rounded-3xl p-5">
          <div className="flex items-center justify-between text-slate-400 text-xs font-semibold">
            <span>MTTR (Rata-rata Perbaikan)</span>
            <Clock className="w-4 h-4 text-sky-400" />
          </div>
          <p className="text-2xl font-black text-sky-400 mt-2">
            {data?.mttr_minutes !== null && data?.mttr_minutes !== undefined ? `${data.mttr_minutes} mnt` : '-'}
          </p>
          <p className="text-[11px] text-slate-400 mt-1">
            {data?.resolved_incidents_count ?? 0} insiden selesai • Poller {data?.poller?.last_status || 'idle'}
          </p>
        </div>
      </div>

      {/* Quick Customer Diagnostics: PPPoE <-> OLT */}
      <div className="bg-slate-900 border border-slate-800 rounded-3xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-bold text-white">Diagnosa Cepat Pelanggan (PPPoE MikroTik ↔ ONU OLT)</h2>
            <p className="text-[11px] text-slate-400">Cari username PPPoE, nama pelanggan, IP, atau SN ONU</p>
          </div>
          <form onSubmit={handleDiagnose} className="flex items-center gap-2 w-full md:w-auto">
            <div className="relative flex-1 md:w-72">
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                placeholder="mis. tira@100124 atau HWTC..."
                className="w-full bg-slate-950 border border-slate-700 rounded-xl pl-8 pr-3 py-2 text-xs text-white focus:outline-none focus:border-indigo-500"
                value={diagQuery}
                onChange={(e) => setDiagQuery(e.target.value)}
              />
            </div>
            <button
              type="submit"
              disabled={diagLoading}
              className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold"
            >
              {diagLoading ? 'Mencari...' : 'Diagnosa'}
            </button>
          </form>
        </div>

        {diagResult && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2 border-t border-slate-800">
            <div className="space-y-2">
              <p className="text-xs font-bold text-indigo-400 flex items-center gap-1.5">
                <Wifi className="w-3.5 h-3.5" /> PPPoE MikroTik ({diagResult.pppoe?.length || 0})
              </p>
              {(diagResult.pppoe || []).map((p, idx) => (
                <div key={idx} className="p-3 rounded-2xl bg-slate-950 border border-slate-800 text-xs flex items-center justify-between gap-2">
                  <div>
                    <p className="font-bold text-white">
                      {p.username}{' '}
                      <span className={`ml-1 px-2 py-0.5 rounded-full text-[10px] ${p.online ? 'bg-emerald-500/20 text-emerald-300' : 'bg-red-500/20 text-red-300'}`}>
                        {p.online ? 'Online' : 'Offline'}
                      </span>
                    </p>
                    <p className="text-[11px] text-slate-400 font-mono mt-0.5">
                      {p.device_name} • IP {p.ip_address} • Uptime {p.uptime} • {p.profile}
                    </p>
                  </div>
                  {p.online && (
                    <button
                      onClick={() => handleProposeKick(p.device_id, p.username)}
                      className="px-2.5 py-1.5 rounded-lg bg-amber-500/15 hover:bg-amber-500/25 text-amber-300 border border-amber-500/30 text-[11px] font-bold"
                    >
                      Usulkan Kick
                    </button>
                  )}
                </div>
              ))}
              {(!diagResult.pppoe || diagResult.pppoe.length === 0) && (
                <p className="text-xs text-slate-500">Tidak ditemukan di PPPoE MikroTik.</p>
              )}
            </div>

            <div className="space-y-2">
              <p className="text-xs font-bold text-emerald-400 flex items-center gap-1.5">
                <Radio className="w-3.5 h-3.5" /> ONU di OLT ({diagResult.onus?.length || 0})
              </p>
              {(diagResult.onus || []).map((o, idx) => (
                <div key={idx} className="p-3 rounded-2xl bg-slate-950 border border-slate-800 text-xs">
                  <p className="font-bold text-white">
                    {o.name || o.sn || 'ONU'}{' '}
                    <span className="text-[11px] font-mono text-slate-400">({o.olt_name} • {o.pon_port}:{o.onu_id})</span>
                  </p>
                  <p className="text-[11px] text-slate-400 font-mono mt-0.5">
                    SN: {o.sn || '-'} • Status: <span className="text-white">{o.status}</span> • RX: <span className={Number(o.rx_power) < -27 ? 'text-red-400 font-bold' : 'text-emerald-400 font-bold'}>{o.rx_power ?? '-'} dBm</span>
                  </p>
                </div>
              ))}
              {(!diagResult.onus || diagResult.onus.length === 0) && (
                <p className="text-xs text-slate-500">Tidak ditemukan di data OLT.</p>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Main Split: Incidents + Pending Approvals */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Incidents Feed */}
        <div className="lg:col-span-7 bg-slate-900 border border-slate-800 rounded-3xl p-6 space-y-4">
          <h2 className="text-base font-bold text-white">Insiden & AI Triage Terbaru</h2>
          <div className="space-y-3">
            {(data?.recent_incidents || []).map((inc) => (
              <div key={inc.id} className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                      inc.severity === 'critical' ? 'bg-red-500/20 text-red-400 border border-red-500/30' : 'bg-amber-500/20 text-amber-400 border border-amber-500/30'
                    }`}>
                      {inc.severity}
                    </span>
                    <span className="text-xs font-bold text-white">{inc.device_name}</span>
                  </div>
                  <span className="text-[11px] text-slate-500 font-mono">{inc.created_at}</span>
                </div>

                <p className="text-xs text-slate-300">{inc.summary}</p>

                {inc.ai_diagnosis && (
                  <div className="p-3 rounded-xl bg-indigo-950/40 border border-indigo-500/20 text-xs text-indigo-200 flex items-start gap-2">
                    <Bot className="w-4 h-4 text-indigo-400 flex-shrink-0 mt-0.5" />
                    <span>{inc.ai_diagnosis}</span>
                  </div>
                )}

                <div className="flex items-center justify-between pt-1">
                  <span className={`text-[11px] font-semibold uppercase ${
                    inc.status === 'resolved' ? 'text-emerald-400' : inc.status === 'acknowledged' ? 'text-sky-400' : 'text-amber-400'
                  }`}>
                    Status: {inc.status}
                  </span>
                  {inc.status !== 'resolved' && (
                    <div className="flex items-center gap-2">
                      {inc.status === 'open' && (
                        <button
                          onClick={() => handleAck(inc.id)}
                          className="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-[11px] font-semibold text-slate-200"
                        >
                          Acknowledge
                        </button>
                      )}
                      <button
                        onClick={() => handleResolve(inc.id)}
                        className="px-2.5 py-1 rounded-lg bg-emerald-600/20 hover:bg-emerald-600/30 text-[11px] font-semibold text-emerald-300 border border-emerald-500/30"
                      >
                        Tandai Selesai
                      </button>
                    </div>
                  )}
                </div>
              </div>
            ))}
            {(!data?.recent_incidents || data.recent_incidents.length === 0) && (
              <p className="text-xs text-slate-500 py-8 text-center">Belum ada insiden.</p>
            )}
          </div>
        </div>

        {/* Pending AI Approvals */}
        <div className="lg:col-span-5 bg-slate-900 border border-slate-800 rounded-3xl p-6 space-y-4">
          <h2 className="text-base font-bold text-white">Usulan Aksi Karyawan AI (Approval Gate)</h2>
          <div className="space-y-3">
            {(data?.pending_approvals || []).map((apr) => (
              <div key={apr.id} className="p-4 rounded-2xl bg-slate-950/70 border border-indigo-500/30 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-mono font-bold text-indigo-400">{apr.tool_name}</span>
                  <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-300 font-bold">PENDING</span>
                </div>
                <p className="text-xs text-slate-300">{apr.requested_reason}</p>
                <div className="text-[11px] font-mono text-slate-400 bg-slate-900 p-2 rounded-lg">
                  {JSON.stringify(apr.tool_args)}
                </div>
                <div className="flex items-center gap-2 pt-1">
                  <button
                    onClick={() => handleDecide(apr.id, 'approve')}
                    className="flex-1 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold flex items-center justify-center gap-1.5"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    <span>Approve & Eksekusi</span>
                  </button>
                  <button
                    onClick={() => handleDecide(apr.id, 'reject')}
                    className="px-4 py-2 rounded-xl bg-red-600/20 hover:bg-red-600/30 text-red-300 border border-red-500/30 text-xs font-bold flex items-center justify-center gap-1.5"
                  >
                    <XCircle className="w-3.5 h-3.5" />
                    <span>Tolak</span>
                  </button>
                </div>
              </div>
            ))}
            {(!data?.pending_approvals || data.pending_approvals.length === 0) && (
              <p className="text-xs text-slate-500 py-8 text-center">Tidak ada aksi yang menunggu persetujuan.</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

