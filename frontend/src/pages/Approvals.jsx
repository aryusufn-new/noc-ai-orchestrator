import React, { useState, useEffect } from 'react';
import { useOutletContext } from 'react-router-dom';
import { CheckCircle2, XCircle, History } from 'lucide-react';
import { getApprovals, decideApproval, getAuditLogs } from '../api';

export default function Approvals() {
  const { refreshBadge } = useOutletContext() || {};
  const [approvals, setApprovals] = useState([]);
  const [logs, setLogs] = useState([]);

  const loadData = async () => {
    const [aRes, lRes] = await Promise.all([getApprovals('all'), getAuditLogs()]);
    setApprovals(aRes.data?.approvals || []);
    setLogs(lRes.data?.logs || []);
    if (refreshBadge) refreshBadge();
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleDecide = async (id, decision) => {
    await decideApproval(id, decision);
    loadData();
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-white tracking-tight">Approval Queue & Audit Log</h1>
        <p className="text-xs text-slate-400">Semua aksi berisiko butuh persetujuan manusia dan tercatat lengkap</p>
      </div>

      {/* Approvals */}
      <div className="bg-slate-900 border border-slate-800 rounded-3xl p-6 space-y-4">
        <h2 className="text-base font-bold text-white">Riwayat Approval</h2>
        <div className="space-y-3">
          {approvals.map((apr) => (
            <div key={apr.id} className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 flex flex-wrap items-center justify-between gap-4">
              <div className="space-y-1 max-w-2xl">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-mono font-bold text-indigo-400">{apr.tool_name}</span>
                  <span className={`text-[10px] px-2 py-0.5 rounded-full font-bold uppercase ${
                    apr.status === 'approved' ? 'bg-emerald-500/20 text-emerald-300' :
                    apr.status === 'rejected' ? 'bg-red-500/20 text-red-300' :
                    'bg-amber-500/20 text-amber-300'
                  }`}>
                    {apr.status}
                  </span>
                </div>
                <p className="text-xs text-slate-300">{apr.requested_reason}</p>
                {apr.execution_result && (
                  <p className="text-[11px] font-mono text-emerald-400">Hasil: {apr.execution_result}</p>
                )}
              </div>

              {apr.status === 'pending' ? (
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => handleDecide(apr.id, 'approve')}
                    className="px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold flex items-center gap-1.5"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    <span>Approve</span>
                  </button>
                  <button
                    onClick={() => handleDecide(apr.id, 'reject')}
                    className="px-3.5 py-2 rounded-xl bg-red-600/20 hover:bg-red-600/30 text-red-300 text-xs font-bold flex items-center gap-1.5"
                  >
                    <XCircle className="w-3.5 h-3.5" />
                    <span>Tolak</span>
                  </button>
                </div>
              ) : (
                <div className="text-right text-[11px] text-slate-500">
                  <p>Oleh: {apr.decided_by || '-'}</p>
                  <p className="font-mono">{apr.executed_at || apr.created_at}</p>
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* Audit Log */}
      <div className="bg-slate-900 border border-slate-800 rounded-3xl p-6 space-y-4">
        <div className="flex items-center gap-2">
          <History className="w-4 h-4 text-indigo-400" />
          <h2 className="text-base font-bold text-white">Audit Log Karyawan AI</h2>
        </div>
        <div className="divide-y divide-slate-800 text-xs">
          {logs.map((l) => (
            <div key={l.id} className="py-3 flex flex-wrap items-center justify-between gap-3">
              <div>
                <span className="font-mono text-indigo-400 font-bold">[{l.actor}]</span>{' '}
                <span className="text-slate-300 font-semibold">{l.prompt_or_event}</span>
                <p className="text-[11px] text-slate-400 mt-0.5">{l.response_summary}</p>
              </div>
              <span className="text-[11px] text-slate-500 font-mono">{l.created_at}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

