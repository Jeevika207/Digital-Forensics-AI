import React, { useCallback, useEffect, useState } from "react";
import { Download, RefreshCw, Search, Shield } from "lucide-react";
import { api, extractErrorMessage } from "../services/api";
import type { AuditEventItem } from "../types";
import { formatUtc, statusBadgeClass } from "../utils/format";
import { useToast } from "../components/ToastContext";

const ACTION_OPTIONS = [
  "all",
  "Case Created",
  "Evidence Uploaded",
  "Hash Generated",
  "Encryption Completed",
  "Integrity Verification",
  "External File Comparison",
  "Analysis Started",
  "Analysis Completed",
  "Analysis Failed",
  "Analysis Blocked",
  "Finding Reviewed",
  "Notes Updated",
  "Report Generated",
];

export const AuditLogsPage: React.FC<{ refreshSignal: number }> = ({ refreshSignal }) => {
  const { notify } = useToast();
  const [events, setEvents] = useState<AuditEventItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [action, setAction] = useState("all");
  const [evidenceCode, setEvidenceCode] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const loadLogs = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.listAuditLogs({
        search: search || undefined,
        action,
        evidence_code: evidenceCode.trim() || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
      });
      setEvents(data);
    } catch (err) {
      notify("error", "Failed to load audit logs", extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [search, action, evidenceCode, dateFrom, dateTo, notify]);

  useEffect(() => {
    const t = window.setTimeout(loadLogs, 180);
    return () => window.clearTimeout(t);
  }, [loadLogs, refreshSignal]);

  const exportCsv = () => {
    const url = api.auditCsvUrl({
      search: search || undefined,
      action,
      evidence_code: evidenceCode.trim() || undefined,
      date_from: dateFrom || undefined,
      date_to: dateTo || undefined,
    });
    window.open(url, "_blank", "noopener,noreferrer");
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2 rounded-xl border border-borderSubtle bg-[#0b1423] px-4 py-2.5 text-xs text-textSecondary">
        <Shield className="h-4 w-4 text-accent shrink-0" />
        <span>
          Audit records are <strong className="text-textPrimary">append-only</strong> for chain-of-custody integrity.
          Editing and deletion controls are intentionally disabled.
        </span>
      </div>

      {/* Filters */}
      <div className="panel-card grid grid-cols-1 gap-3 p-3.5 md:grid-cols-6">
        <div className="relative md:col-span-2">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
          <input
            type="text"
            className="input-field pl-9"
            placeholder="Search event, details, investigator..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select className="input-field" value={action} onChange={(e) => setAction(e.target.value)}>
          {ACTION_OPTIONS.map((a) => (
            <option key={a} value={a}>
              {a === "all" ? "All Actions" : a}
            </option>
          ))}
        </select>
        <input
          type="text"
          className="input-field font-mono"
          placeholder="EV-0001"
          value={evidenceCode}
          onChange={(e) => setEvidenceCode(e.target.value.toUpperCase())}
        />
        <input
          type="date"
          className="input-field"
          value={dateFrom}
          onChange={(e) => setDateFrom(e.target.value)}
          title="From Date (UTC)"
        />
        <div className="flex gap-2">
          <input
            type="date"
            className="input-field min-w-0 flex-1"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            title="To Date (UTC)"
          />
          <button type="button" className="btn-secondary !px-2.5" onClick={loadLogs} title="Refresh">
            <RefreshCw className="h-4 w-4" />
          </button>
          <button type="button" className="btn-primary !px-3" onClick={exportCsv} title="Export CSV">
            <Download className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Table */}
      <div className="panel-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-borderSubtle bg-[#0b1320] text-[11px] uppercase tracking-wider text-textSecondary">
              <tr>
                <th className="px-4 py-3">Event ID</th>
                <th className="px-4 py-3">Evidence ID</th>
                <th className="px-4 py-3">Action</th>
                <th className="px-4 py-3">Investigator</th>
                <th className="px-4 py-3">Outcome</th>
                <th className="px-4 py-3">UTC Timestamp</th>
                <th className="px-4 py-3">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-borderSubtle">
              {loading ? (
                Array.from({ length: 5 }).map((_, i) => (
                  <tr key={i}>
                    <td colSpan={7} className="px-4 py-3">
                      <div className="skeleton h-5 w-full" />
                    </td>
                  </tr>
                ))
              ) : events.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-12 text-center text-sm text-textSecondary">
                    No audit events match the selected filters.
                  </td>
                </tr>
              ) : (
                events.map((ev) => (
                  <tr key={ev.id} className="hover:bg-cardHover/50">
                    <td className="px-4 py-2.5 font-mono text-slate-300">{ev.event_code}</td>
                    <td className="px-4 py-2.5 font-mono text-accent">{ev.evidence_code || "—"}</td>
                    <td className="px-4 py-2.5 font-medium text-textPrimary">{ev.action}</td>
                    <td className="px-4 py-2.5 text-textSecondary">{ev.investigator}</td>
                    <td className="px-4 py-2.5">
                      <span className={`inline-flex rounded-full border px-2 py-0.5 text-[10px] font-medium ${statusBadgeClass(ev.outcome)}`}>
                        {ev.outcome}
                      </span>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-[11px] text-textSecondary whitespace-nowrap">
                      {formatUtc(ev.timestamp_utc)}
                    </td>
                    <td className="px-4 py-2.5 text-slate-300 max-w-[340px] break-words">{ev.details || "—"}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
