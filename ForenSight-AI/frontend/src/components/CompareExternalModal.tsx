import React, { useRef, useState } from "react";
import { GitCompare, X, Upload, CheckCircle2, XCircle, Loader2 } from "lucide-react";
import { api, extractErrorMessage } from "../services/api";
import type { EvidenceSummary, ExternalComparisonResult } from "../types";
import { formatBytes } from "../utils/format";
import { useToast } from "./ToastContext";

interface CompareExternalModalProps {
  evidence: EvidenceSummary | null;
  onClose: () => void;
}

export const CompareExternalModal: React.FC<CompareExternalModalProps> = ({ evidence, onClose }) => {
  const { notify } = useToast();
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [comparing, setComparing] = useState(false);
  const [result, setResult] = useState<ExternalComparisonResult | null>(null);

  if (!evidence) return null;

  const runCompare = async () => {
    if (!file) return;
    setComparing(true);
    setResult(null);
    try {
      const res = await api.compareExternalFile(evidence.id, file);
      setResult(res);
      notify(
        res.match ? "success" : "warning",
        res.match ? "Hashes Match" : "Hash Mismatch Detected",
        res.message
      );
    } catch (err) {
      notify("error", "Comparison Failed", extractErrorMessage(err));
    } finally {
      setComparing(false);
    }
  };

  const handleClose = () => {
    setFile(null);
    setResult(null);
    onClose();
  };

  return (
    <div className="fixed inset-0 z-[75] flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="panel-card w-full max-w-lg shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between border-b border-borderSubtle px-5 py-4">
          <div className="flex items-center gap-2.5">
            <GitCompare className="h-5 w-5 text-accent" />
            <div>
              <h2 className="text-base font-semibold text-textPrimary">Compare External File</h2>
              <p className="text-xs text-textSecondary">
                Against preserved original <span className="font-mono text-accent">{evidence.evidence_code}</span>
              </p>
            </div>
          </div>
          <button type="button" onClick={handleClose} className="text-slate-500 hover:text-slate-300">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          <div className="rounded-lg border border-borderSubtle bg-[#09111e] p-3">
            <p className="text-[11px] uppercase tracking-wider text-textSecondary">Stored Acquisition SHA-256</p>
            <p className="mt-1 break-all font-mono text-xs text-emerald-300">{evidence.sha256_hash}</p>
          </div>

          <div
            onClick={() => inputRef.current?.click()}
            className="cursor-pointer rounded-xl border border-dashed border-borderSubtle bg-[#09111e] p-4 text-center transition hover:border-accent/60"
          >
            <input
              ref={inputRef}
              type="file"
              className="hidden"
              onChange={(e) => {
                setFile(e.target.files?.[0] || null);
                setResult(null);
              }}
            />
            <Upload className="mx-auto h-6 w-6 text-slate-400" />
            {file ? (
              <p className="mt-1.5 text-sm font-medium text-textPrimary">
                {file.name} <span className="text-xs text-textSecondary">({formatBytes(file.size)})</span>
              </p>
            ) : (
              <p className="mt-1.5 text-sm text-textSecondary">Click to select an external file to compare</p>
            )}
          </div>

          {result && (
            <div
              className={`rounded-xl border p-3.5 ${
                result.match
                  ? "border-emerald-500/40 bg-emerald-500/10"
                  : "border-red-500/40 bg-red-500/10"
              }`}
            >
              <div className="flex items-center gap-2">
                {result.match ? (
                  <CheckCircle2 className="h-5 w-5 text-emerald-400" />
                ) : (
                  <XCircle className="h-5 w-5 text-red-400" />
                )}
                <span className={`text-sm font-semibold ${result.match ? "text-emerald-300" : "text-red-300"}`}>
                  {result.match ? "MATCH — Identical Bit-for-Bit" : "MISMATCH — File Differs"}
                </span>
              </div>
              <p className="mt-1.5 text-xs text-slate-200">{result.message}</p>
              <div className="mt-2.5">
                <p className="text-[10px] uppercase tracking-wider text-textSecondary">External File SHA-256</p>
                <p className="break-all font-mono text-[11px] text-textPrimary">{result.external_sha256}</p>
              </div>
            </div>
          )}

          <div className="flex justify-end gap-2.5 pt-2 border-t border-borderSubtle">
            <button type="button" className="btn-secondary" onClick={handleClose}>
              Close
            </button>
            <button type="button" className="btn-primary" disabled={!file || comparing} onClick={runCompare}>
              {comparing ? <Loader2 className="h-4 w-4 animate-spin" /> : <GitCompare className="h-4 w-4" />}
              {comparing ? "Computing Hash…" : "Compare SHA-256"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
