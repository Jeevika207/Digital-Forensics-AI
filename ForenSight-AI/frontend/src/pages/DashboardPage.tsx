import React, { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "motion/react";
import {
  FolderLock,
  ScanSearch,
  ShieldAlert,
  ClipboardCheck,
  Upload,
  ArrowRight,
  Image as ImageIcon,
  Film,
  FileText,
  RefreshCw,
} from "lucide-react";
import {
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Tooltip,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
} from "recharts";
import { api, extractErrorMessage } from "../services/api";
import type { DashboardStats } from "../types";
import { formatBytes, formatUtc, statusBadgeClass } from "../utils/format";
import { useToast } from "../components/ToastContext";

interface DashboardPageProps {
  onOpenUpload: () => void;
  refreshSignal: number;
}

export const DashboardPage: React.FC<DashboardPageProps> = ({ onOpenUpload, refreshSignal }) => {
  const navigate = useNavigate();
  const { notify } = useToast();
  const [data, setData] = useState<DashboardStats | null>(null);
  const [loading, setLoading] = useState(true);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    try {
      const stats = await api.dashboard();
      setData(stats);
    } catch (err) {
      notify("error", "Dashboard Load Failed", extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [notify]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard, refreshSignal]);

  const statCards = [
    {
      label: "Total Evidence",
      value: data?.total_evidence ?? 0,
      hint: `${data?.total_cases ?? 0} active case(s)`,
      icon: FolderLock,
      color: "text-accent",
      bg: "bg-accent/10 border-accent/25",
    },
    {
      label: "Analysed Evidence",
      value: data?.analysed_evidence ?? 0,
      hint: "Rule-based inspections completed",
      icon: ScanSearch,
      color: "text-emerald-400",
      bg: "bg-emerald-500/10 border-emerald-500/25",
    },
    {
      label: "Integrity Alerts",
      value: data?.integrity_alerts ?? 0,
      hint: "Hash or GCM tag mismatches",
      icon: ShieldAlert,
      color: "text-red-400",
      bg: "bg-red-500/10 border-red-500/25",
    },
    {
      label: "Pending Reviews",
      value: data?.pending_reviews ?? 0,
      hint: "Findings awaiting investigator decision",
      icon: ClipboardCheck,
      color: "text-amber-400",
      bg: "bg-amber-500/10 border-amber-500/25",
    },
  ];

  const hasEvidence = (data?.total_evidence ?? 0) > 0;
  const distData = (data?.evidence_distribution || []).filter((d) => d.value > 0);

  return (
    <div className="space-y-5">
      {/* KPI Stat Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {statCards.map((card, i) => {
          const Icon = card.icon;
          return (
            <motion.div
              key={card.label}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.25, delay: i * 0.04 }}
              className="panel-card p-4"
            >
              {loading && !data ? (
                <div className="space-y-3">
                  <div className="skeleton h-4 w-28" />
                  <div className="skeleton h-8 w-16" />
                  <div className="skeleton h-3 w-36" />
                </div>
              ) : (
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="text-xs font-medium uppercase tracking-wider text-textSecondary">
                      {card.label}
                    </p>
                    <p className="mt-2 text-3xl font-semibold tracking-tight text-textPrimary tabular-nums">
                      {card.value}
                    </p>
                    <p className="mt-1 text-xs text-textSecondary">{card.hint}</p>
                  </div>
                  <div className={`flex h-10 w-10 items-center justify-center rounded-lg border ${card.bg} ${card.color}`}>
                    <Icon className="h-5 w-5" />
                  </div>
                </div>
              )}
            </motion.div>
          );
        })}
      </div>

      {/* Empty state if no evidence ingested yet */}
      {!loading && data && !hasEvidence ? (
        <div className="panel-card flex flex-col items-center justify-center px-6 py-16 text-center">
          <div className="flex h-14 w-14 items-center justify-center rounded-2xl border border-accent/30 bg-accent/10 text-accent">
            <FolderLock className="h-7 w-7" />
          </div>
          <h2 className="mt-4 text-lg font-semibold text-textPrimary">Your Evidence Vault is Empty</h2>
          <p className="mt-1.5 max-w-md text-sm text-textSecondary">
            Upload a JPG, JPEG, PNG, MP4, or PDF file to start a forensic investigation. Files are verified by
            magic-byte signature, hashed with SHA-256, and encrypted with AES-256-GCM locally.
          </p>
          <div className="mt-6 flex items-center gap-3">
            <button type="button" className="btn-primary" onClick={onOpenUpload}>
              <Upload className="h-4 w-4" /> Upload First Evidence
            </button>
            <button type="button" className="btn-secondary" onClick={loadDashboard}>
              <RefreshCw className="h-4 w-4" /> Refresh
            </button>
          </div>
        </div>
      ) : (
        <>
          {/* Charts Row */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <div className="panel-card p-4 lg:col-span-1">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-sm font-semibold text-textPrimary">Evidence Distribution</h3>
                <span className="text-[11px] text-textSecondary">Live SQLite</span>
              </div>
              {distData.length > 0 ? (
                <div className="flex items-center gap-4">
                  <div className="h-48 w-48 shrink-0">
                    <ResponsiveContainer width="100%" height="100%">
                      <PieChart>
                        <Pie
                          data={distData}
                          dataKey="value"
                          nameKey="name"
                          innerRadius={48}
                          outerRadius={74}
                          paddingAngle={3}
                          stroke="none"
                        >
                          {distData.map((entry) => (
                            <Cell key={entry.name} fill={entry.color} />
                          ))}
                        </Pie>
                        <Tooltip
                          contentStyle={{
                            backgroundColor: "#0D1420",
                            borderColor: "#1E2D45",
                            borderRadius: "8px",
                            color: "#F1F5F9",
                            fontSize: "12px",
                          }}
                        />
                      </PieChart>
                    </ResponsiveContainer>
                  </div>
                  <div className="flex-1 space-y-2.5">
                    {(data?.evidence_distribution || []).map((d) => (
                      <div key={d.name} className="flex items-center justify-between text-xs">
                        <div className="flex items-center gap-2">
                          <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: d.color }} />
                          <span className="text-textSecondary">{d.name}</span>
                        </div>
                        <span className="font-semibold text-textPrimary tabular-nums">{d.value}</span>
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="flex h-48 items-center justify-center text-xs text-textSecondary">
                  No evidence data available.
                </div>
              )}
            </div>

            <div className="panel-card p-4 lg:col-span-2">
              <div className="mb-3 flex items-center justify-between">
                <h3 className="text-sm font-semibold text-textPrimary">7-Day Investigation Activity</h3>
                <div className="flex items-center gap-4 text-[11px] text-textSecondary">
                  <span className="flex items-center gap-1.5">
                    <span className="h-2 w-2 rounded-full bg-accent" /> Uploads
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="h-2 w-2 rounded-full bg-ai" /> Analyses
                  </span>
                </div>
              </div>
              <div className="h-48 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={data?.activity_series || []}>
                    <defs>
                      <linearGradient id="uploadsGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#38BDF8" stopOpacity={0.32} />
                        <stop offset="95%" stopColor="#38BDF8" stopOpacity={0} />
                      </linearGradient>
                      <linearGradient id="analysesGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#A78BFA" stopOpacity={0.3} />
                        <stop offset="95%" stopColor="#A78BFA" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid stroke="#1E2D45" strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="date" stroke="#64748B" fontSize={11} tickLine={false} axisLine={false} />
                    <YAxis allowDecimals={false} stroke="#64748B" fontSize={11} tickLine={false} axisLine={false} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#0D1420",
                        borderColor: "#1E2D45",
                        borderRadius: "8px",
                        color: "#F1F5F9",
                        fontSize: "12px",
                      }}
                    />
                    <Area type="monotone" dataKey="uploads" stroke="#38BDF8" fill="url(#uploadsGrad)" strokeWidth={2} />
                    <Area type="monotone" dataKey="analyses" stroke="#A78BFA" fill="url(#analysesGrad)" strokeWidth={2} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Bottom Row: Recent Evidence & Recent Audit */}
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
            <div className="panel-card overflow-hidden xl:col-span-2">
              <div className="flex items-center justify-between border-b border-borderSubtle px-4 py-3">
                <h3 className="text-sm font-semibold text-textPrimary">Recent Evidence</h3>
                <button
                  type="button"
                  onClick={() => navigate("/vault")}
                  className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline"
                >
                  View Vault <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-borderSubtle bg-[#0b1320] text-[11px] uppercase tracking-wider text-textSecondary">
                    <tr>
                      <th className="px-4 py-2.5">ID</th>
                      <th className="px-4 py-2.5">File</th>
                      <th className="px-4 py-2.5">Case</th>
                      <th className="px-4 py-2.5">Integrity</th>
                      <th className="px-4 py-2.5">Analysis</th>
                      <th className="px-4 py-2.5 text-right">Size</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-borderSubtle">
                    {(data?.recent_evidence || []).map((ev) => {
                      const TypeIcon =
                        ev.evidence_type === "image"
                          ? ImageIcon
                          : ev.evidence_type === "video"
                          ? Film
                          : FileText;
                      return (
                        <tr
                          key={ev.id}
                          onClick={() => navigate(`/workspace?id=${ev.id}`)}
                          className="cursor-pointer transition hover:bg-cardHover"
                        >
                          <td className="px-4 py-2.5 font-mono text-accent">{ev.evidence_code}</td>
                          <td className="px-4 py-2.5">
                            <div className="flex items-center gap-2 max-w-[210px]">
                              <TypeIcon className="h-3.5 w-3.5 shrink-0 text-textSecondary" />
                              <span className="truncate text-textPrimary">{ev.original_filename}</span>
                            </div>
                          </td>
                          <td className="px-4 py-2.5 text-textSecondary truncate max-w-[140px]">{ev.case_name}</td>
                          <td className="px-4 py-2.5">
                            <span className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-medium ${statusBadgeClass(ev.integrity_status)}`}>
                              {ev.integrity_status}
                            </span>
                          </td>
                          <td className="px-4 py-2.5">
                            <span className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-medium ${statusBadgeClass(ev.analysis_status)}`}>
                              {ev.analysis_status}
                            </span>
                          </td>
                          <td className="px-4 py-2.5 text-right text-textSecondary tabular-nums">
                            {formatBytes(ev.file_size_bytes)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="panel-card overflow-hidden">
              <div className="flex items-center justify-between border-b border-borderSubtle px-4 py-3">
                <h3 className="text-sm font-semibold text-textPrimary">Recent Audit Activity</h3>
                <button
                  type="button"
                  onClick={() => navigate("/audit-logs")}
                  className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline"
                >
                  All Logs <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>
              <div className="divide-y divide-borderSubtle">
                {(data?.recent_audit || []).length === 0 ? (
                  <p className="p-4 text-xs text-textSecondary">No audit events recorded yet.</p>
                ) : (
                  (data?.recent_audit || []).map((a) => (
                    <div key={a.id} className="px-4 py-2.5 hover:bg-cardHover/60">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-medium text-textPrimary">{a.action}</span>
                        <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${statusBadgeClass(a.outcome)}`}>
                          {a.outcome}
                        </span>
                      </div>
                      <p className="mt-0.5 text-[11px] text-textSecondary line-clamp-1">
                        {a.evidence_code ? `${a.evidence_code} • ` : ""}
                        {a.details}
                      </p>
                      <p className="mt-0.5 font-mono text-[10px] text-slate-500">{formatUtc(a.timestamp_utc)}</p>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
};
