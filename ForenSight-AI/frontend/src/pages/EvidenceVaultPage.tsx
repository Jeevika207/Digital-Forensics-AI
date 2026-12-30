import React, { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Search,
  Upload,
  ShieldCheck,
  GitCompare,
  ScanSearch,
  Image as ImageIcon,
  Film,
  FileText,
  AlertTriangle,
  Copy,
  RefreshCw,
} from "lucide-react";
import { api, extractErrorMessage } from "../services/api";
import type { EvidenceSummary } from "../types";
import { formatBytes, formatUtc, statusBadgeClass, truncateHash } from "../utils/format";
import { useToast } from "../components/ToastContext";
import { CompareExternalModal } from "../components/CompareExternalModal";

interface EvidenceVaultPageProps {
  onOpenUpload: () => void;
  refreshSignal: number;
}

export const EvidenceVaultPage: React.FC<EvidenceVaultPageProps> = ({ onOpenUpload, refreshSignal }) => {
  const navigate = useNavigate();
  const { notify } = useToast();
  const [items, setItems] = useState<EvidenceSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("all");
  const [integrityFilter, setIntegrityFilter] = useState("all");
  const [verifyingId, setVerifyingId] = useState<number | null>(null);
  const [compareTarget, setCompareTarget] = useState<EvidenceSummary | null>(null);

  const loadItems = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api.listEvidence({
        search: search || undefined,
        evidence_type: typeFilter,
        integrity_status: integrityFilter,
      });
      setItems(data);
    } catch (err) {
      notify("error", "Failed to load Evidence Vault", extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [search, typeFilter, integrityFilter, notify]);

  useEffect(() => {
    const t = window.setTimeout(loadItems, 180);
    return () => window.clearTimeout(t);
  }, [loadItems, refreshSignal]);

  const handleVerify = async (ev: EvidenceSummary) => {
    setVerifyingId(ev.id);
    try {
      const res = await api.verifyEvidence(ev.id);
      notify(
        res.match ? "success" : "error",
        res.match ? `${ev.evidence_code} Integrity Verified` : `${ev.evidence_code} Integrity Alert`,
        res.message
      );
      await loadItems();
    } catch (err) {
      notify("error", "Verification Failed", extractErrorMessage(err));
    } finally {
      setVerifyingId(null);
    }
  };

  const copyHash = (hash: string) => {
    navigator.clipboard.writeText(hash).then(
      () => notify("info", "SHA-256 Copied", truncateHash(hash, 12, 10)),
      () => notify("error", "Copy Failed")
    );
  };

  return (
    <div className="space-y-4">
      {/* Filters Bar */}
      <div className="panel-card flex flex-wrap items-center gap-3 p-3.5">
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by EV ID, filename, case, or SHA-256..."
            className="input-field pl-9"
          />
        </div>
        <select
          className="input-field w-auto min-w-[140px]"
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
        >
          <option value="all">All Formats</option>
          <option value="image">Images</option>
          <option value="video">Videos</option>
          <option value="document">Documents</option>
        </select>
        <select
          className="input-field w-auto min-w-[150px]"
          value={integrityFilter}
          onChange={(e) => setIntegrityFilter(e.target.value)}
        >
          <option value="all">All Integrity</option>
          <option value="Verified">Verified</option>
          <option value="Alert">Integrity Alert</option>
        </select>
        <button type="button" className="btn-secondary" onClick={loadItems}>
          <RefreshCw className="h-4 w-4" />
        </button>
        <button type="button" className="btn-primary" onClick={onOpenUpload}>
          <Upload className="h-4 w-4" /> Upload Evidence
        </button>
      </div>

      {/* Evidence Table */}
      <div className="panel-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-borderSubtle bg-[#0b1320] text-[11px] uppercase tracking-wider text-textSecondary">
              <tr>
                <th className="px-4 py-3">Evidence ID</th>
                <th className="px-4 py-3">File & Case</th>
                <th className="px-4 py-3">SHA-256 Acquisition Hash</th>
                <th className="px-4 py-3">Integrity</th>
                <th className="px-4 py-3">Analysis</th>
                <th className="px-4 py-3">Uploaded (UTC)</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-borderSubtle">
              {loading ? (
                Array.from({ length: 4 }).map((_, i) => (
                  <tr key={i}>
                    <td colSpan={7} className="px-4 py-3">
                      <div className="skeleton h-6 w-full" />
                    </td>
                  </tr>
                ))
              ) : items.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-12 text-center text-sm text-textSecondary">
                    No evidence records match your current filters.
                  </td>
                </tr>
              ) : (
                items.map((ev) => {
                  const Icon =
                    ev.evidence_type === "image"
                      ? ImageIcon
                      : ev.evidence_type === "video"
                      ? Film
                      : FileText;
                  return (
                    <tr key={ev.id} className="transition hover:bg-cardHover/60">
                      <td className="px-4 py-3">
                        <div className="font-mono font-medium text-accent">{ev.evidence_code}</div>
                        <div className="text-[10px] text-slate-500 uppercase">{ev.file_extension} • {formatBytes(ev.file_size_bytes)}</div>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          <Icon className="h-4 w-4 shrink-0 text-textSecondary" />
                          <span className="max-w-[210px] truncate font-medium text-textPrimary" title={ev.original_filename}>
                            {ev.original_filename}
                          </span>
                          {ev.is_duplicate_in_case && (
                            <span
                              title={`Duplicate SHA-256 of ${ev.duplicate_of_code}`}
                              className="inline-flex items-center gap-1 rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 text-[10px] font-medium text-amber-300"
                            >
                              <AlertTriangle className="h-3 w-3" /> Dup
                            </span>
                          )}
                        </div>
                        <div className="mt-0.5 text-[11px] text-textSecondary">{ev.case_name}</div>
                      </td>
                      <td className="px-4 py-3">
                        <button
                          type="button"
                          onClick={() => copyHash(ev.sha256_hash)}
                          className="inline-flex items-center gap-1.5 rounded bg-[#09111e] px-2 py-1 font-mono text-[11px] text-slate-300 border border-borderSubtle hover:border-accent/50"
                          title={ev.sha256_hash}
                        >
                          {truncateHash(ev.sha256_hash, 10, 8)}
                          <Copy className="h-3 w-3 text-slate-500" />
                        </button>
                      </td>
                      <td className="px-4 py-3">
                        <span className={`inline-flex rounded-full border px-2.5 py-0.5 text-[10px] font-medium ${statusBadgeClass(ev.integrity_status)}`}>
                          {ev.integrity_status}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <span className={`inline-flex rounded-full border px-2.5 py-0.5 text-[10px] font-medium ${statusBadgeClass(ev.analysis_status)}`}>
                          {ev.analysis_status}
                        </span>
                      </td>
                      <td className="px-4 py-3 font-mono text-[11px] text-textSecondary">
                        {formatUtc(ev.uploaded_at)}
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex items-center justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={() => handleVerify(ev)}
                            disabled={verifyingId === ev.id}
                            className="btn-secondary !px-2.5 !py-1.5 !text-xs"
                            title="Verify AES-256-GCM & SHA-256 integrity"
                          >
                            <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
                            <span>{verifyingId === ev.id ? "Checking…" : "Verify"}</span>
                          </button>
                          <button
                            type="button"
                            onClick={() => setCompareTarget(ev)}
                            className="btn-secondary !px-2.5 !py-1.5 !text-xs"
                            title="Compare external file against acquisition hash"
                          >
                            <GitCompare className="h-3.5 w-3.5 text-sky-400" />
                          </button>
                          <button
                            type="button"
                            onClick={() => navigate(`/workspace?id=${ev.id}`)}
                            className="btn-primary !px-2.5 !py-1.5 !text-xs"
                          >
                            <ScanSearch className="h-3.5 w-3.5" /> Open
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      <CompareExternalModal evidence={compareTarget} onClose={() => setCompareTarget(null)} />
    </div>
  );
};
