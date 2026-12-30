import React, { useState, useEffect } from 'react';
import { HardDriveDownload, FileCode2, AlertTriangle, CheckCircle2, RefreshCw, X } from 'lucide-react';
import { getBackups, getBackupDetail, runBackupNow } from '../api';

export default function Backups() {
  const [backups, setBackups] = useState([]);
  const [running, setRunning] = useState(false);
  const [selected, setSelected] = useState(null);

  const loadBackups = async () => {
    const res = await getBackups();
    setBackups(res.data?.backups || []);
  };

  useEffect(() => {
    loadBackups();
  }, []);

  const handleRunNow = async () => {
    setRunning(true);
    try {
      await runBackupNow();
      await loadBackups();
    } finally {
      setRunning(false);
    }
  };

  const handleOpenDetail = async (id) => {
    const res = await getBackupDetail(id);
    setSelected(res.data);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-white tracking-tight">Config Backup & Drift Detection</h1>
          <p className="text-xs text-slate-400">Backup `/export terse` otomatis tiap jam 02.00 + deteksi perubahan konfigurasi</p>
        </div>

        <button
          onClick={handleRunNow}
          disabled={running}
          className="px-4 py-2.5 rounded-2xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold flex items-center gap-2 shadow-lg shadow-indigo-600/20"
        >
          <RefreshCw className={`w-4 h-4 ${running ? 'animate-spin' : ''}`} />
          <span>{running ? 'Membackup...' : 'Backup Semua Sekarang'}</span>
        </button>
      </div>

      <div className="bg-slate-900 border border-slate-800 rounded-3xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-800 text-slate-400 bg-slate-950/50">
                <th className="py-3.5 px-5">Router</th>
                <th className="py-3.5 px-4">Status Drift</th>
                <th className="py-3.5 px-4">Hash (SHA-256)</th>
                <th className="py-3.5 px-4">Waktu Backup</th>
                <th className="py-3.5 px-5 text-right">Aksi</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {backups.map((b) => (
                <tr key={b.id} className="hover:bg-slate-800/40">
                  <td className="py-3.5 px-5 font-bold text-white flex items-center gap-2.5">
                    <HardDriveDownload className="w-4 h-4 text-indigo-400" />
                    <span>{b.device_name}</span>
                  </td>
                  <td className="py-3.5 px-4">
                    {b.drift_detected ? (
                      <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-amber-500/20 text-amber-300 text-[10px] font-bold">
                        <AlertTriangle className="w-3 h-3" /> Drift Terdeteksi
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 text-[10px] font-bold">
                        <CheckCircle2 className="w-3 h-3" /> Stabil
                      </span>
                    )}
                  </td>
                  <td className="py-3.5 px-4 font-mono text-slate-400">{(b.config_hash || '').slice(0, 12)}...</td>
                  <td className="py-3.5 px-4 font-mono text-slate-400">{b.created_at}</td>
                  <td className="py-3.5 px-5 text-right">
                    <button
                      onClick={() => handleOpenDetail(b.id)}
                      className="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200 inline-flex items-center gap-1.5"
                    >
                      <FileCode2 className="w-3.5 h-3.5 text-indigo-400" />
                      <span>Lihat Config / Diff</span>
                    </button>
                  </td>
                </tr>
              ))}
              {backups.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-10 text-center text-slate-500">
                    Belum ada backup. Klik <strong className="text-indigo-400">Backup Semua Sekarang</strong> untuk menarik config via SSH.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Config / Diff Modal */}
      {selected && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-slate-900 border border-slate-800 rounded-3xl w-full max-w-4xl max-h-[85vh] flex flex-col overflow-hidden shadow-2xl">
            <div className="px-6 py-4 border-b border-slate-800 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-bold text-white">{selected.device_name} — Backup #{selected.id}</h3>
                <p className="text-[11px] text-slate-400 font-mono">{selected.created_at}</p>
              </div>
              <button onClick={() => setSelected(null)} className="p-1.5 rounded-xl text-slate-400 hover:text-white hover:bg-slate-800">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-5 overflow-y-auto space-y-4">
              {selected.diff_summary && (
                <div>
                  <p className="text-xs font-bold text-amber-400 mb-2">Perubahan Konfigurasi (Diff):</p>
                  <pre className="bg-slate-950 border border-amber-500/30 rounded-2xl p-4 text-[11px] font-mono text-amber-200 overflow-x-auto whitespace-pre-wrap">
                    {selected.diff_summary}
                  </pre>
                </div>
              )}
              <div>
                <p className="text-xs font-bold text-slate-300 mb-2">Full Export Config:</p>
                <pre className="bg-slate-950 border border-slate-800 rounded-2xl p-4 text-[11px] font-mono text-slate-300 overflow-x-auto whitespace-pre-wrap max-h-96">
                  {selected.config_text}
                </pre>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

