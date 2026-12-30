import React, { useCallback, useEffect, useState } from "react";
import { FileText, Download, Plus, Loader2, RefreshCw } from "lucide-react";
import { api, extractErrorMessage } from "../services/api";
import type { EvidenceSummary, ReportItem } from "../types";
import { formatBytes, formatUtc, truncateHash } from "../utils/format";
import { useToast } from "../components/ToastContext";

export const ReportsPage: React.FC<{ refreshSignal: number }> = ({ refreshSignal }) => {
  const { notify } = useToast();
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [evidenceList, setEvidenceList] = useState<EvidenceSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedEvidenceId, setSelectedEvidenceId] = useState<string>("");
  const [title, setTitle] = useState("");
  const [remarks, setRemarks] = useState("");
  const [generating, setGenerating] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [rList, eList] = await Promise.all([api.listReports(), api.listEvidence()]);
      setReports(rList);
      setEvidenceList(eList);
      if (eList.length > 0 && !selectedEvidenceId) {
        setSelectedEvidenceId(String(eList[0].id));
      }
    } catch (err) {
      notify("error", "Failed to load reports", extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [notify, selectedEvidenceId]);

  useEffect(() => {
    loadData();
  }, [loadData, refreshSignal]);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedEvidenceId) return;
    setGenerating(true);
    try {
      const rep = await api.generateReport({
        evidence_id: Number(selectedEvidenceId),
        title: title.trim() || undefined,
        investigator_remarks: remarks.trim() || undefined,
      });
      notify("success", `Report ${rep.report_code} Generated`, "Ready for PDF download.");
      setTitle("");
      setRemarks("");
      await loadData();
    } catch (err) {
      notify("error", "Report Generation Failed", extractErrorMessage(err));
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* Generate Report Panel */}
      <form onSubmit={handleGenerate} className="panel-card p-5 space-y-4">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-accent/10 text-accent border border-accent/25">
            <Plus className="h-4 w-4" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-textPrimary">Generate Forensic PDF Report</h2>
            <p className="text-xs text-textSecondary">
              Produces a clean white court-ready summary with SHA-256 hash, metadata, findings, visualizations, and chain-of-custody log.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-textSecondary">Select Evidence *</label>
            <select
              className="input-field"
              value={selectedEvidenceId}
              onChange={(e) => setSelectedEvidenceId(e.target.value)}
              required
            >
              {evidenceList.length === 0 ? (
                <option value="">No evidence available</option>
              ) : (
                evidenceList.map((ev) => (
                  <option key={ev.id} value={ev.id}>
                    {ev.evidence_code} — {ev.original_filename} ({ev.case_name})
                  </option>
                ))
              )}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-textSecondary">Report Title (optional)</label>
            <input
              type="text"
              className="input-field"
              placeholder="Forensic Examination Summary"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </div>
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-textSecondary">Investigator Remarks</label>
          <textarea
            rows={2}
            className="input-field resize-none"
            placeholder="Optional summary remarks to include in the generated PDF..."
            value={remarks}
            onChange={(e) => setRemarks(e.target.value)}
          />
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            className="btn-primary"
            disabled={generating || evidenceList.length === 0}
          >
            {generating ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileText className="h-4 w-4" />}
            {generating ? "Building PDF…" : "Generate PDF Report"}
          </button>
        </div>
      </form>

      {/* Generated Reports Table */}
      <div className="panel-card overflow-hidden">
        <div className="flex items-center justify-between border-b border-borderSubtle px-4 py-3">
          <h3 className="text-sm font-semibold text-textPrimary">Generated Reports Archive</h3>
          <button type="button" className="btn-secondary !px-2.5 !py-1.5" onClick={loadData}>
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-borderSubtle bg-[#0b1320] text-[11px] uppercase tracking-wider text-textSecondary">
              <tr>
                <th className="px-4 py-3">Report ID</th>
                <th className="px-4 py-3">Evidence</th>
                <th className="px-4 py-3">Title & Case</th>
                <th className="px-4 py-3">PDF SHA-256</th>
                <th className="px-4 py-3">Generated (UTC)</th>
                <th className="px-4 py-3 text-right">Download</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-borderSubtle">
              {loading ? (
                <tr>
                  <td colSpan={6} className="px-4 py-4">
                    <div className="skeleton h-6 w-full" />
                  </td>
                </tr>
              ) : reports.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-12 text-center text-sm text-textSecondary">
                    No reports generated yet. Select an evidence item above to generate your first PDF report.
                  </td>
                </tr>
              ) : (
                reports.map((r) => (
                  <tr key={r.id} className="hover:bg-cardHover/50">
                    <td className="px-4 py-3 font-mono font-medium text-accent">{r.report_code}</td>
                    <td className="px-4 py-3">
                      <div className="font-mono text-textPrimary">{r.evidence_code}</div>
                      <div className="max-w-[180px] truncate text-[11px] text-textSecondary">{r.original_filename}</div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-textPrimary">{r.title}</div>
                      <div className="text-[11px] text-textSecondary">
                        {r.case_name} • {formatBytes(r.file_size_bytes)}
                      </div>
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-slate-300" title={r.sha256_hash}>
                      {truncateHash(r.sha256_hash, 10, 8)}
                    </td>
                    <td className="px-4 py-3 font-mono text-[11px] text-textSecondary whitespace-nowrap">
                      {formatUtc(r.generated_at)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <a
                        href={api.reportDownloadUrl(r.id)}
                        className="btn-primary !px-3 !py-1.5 !text-xs"
                        download
                      >
                        <Download className="h-3.5 w-3.5" /> PDF
                      </a>
                    </td>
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
