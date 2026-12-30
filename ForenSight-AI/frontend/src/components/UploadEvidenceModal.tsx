import React, { useRef, useState } from "react";
import { Upload, X, FileCheck2, AlertTriangle, Loader2, ShieldCheck } from "lucide-react";
import { api, extractErrorMessage } from "../services/api";
import type { EvidenceSummary } from "../types";
import { formatBytes } from "../utils/format";
import { useToast } from "./ToastContext";

interface UploadEvidenceModalProps {
  open: boolean;
  onClose: () => void;
  onUploaded: (ev: EvidenceSummary) => void;
  defaultInvestigator?: string;
}

const ACCEPTED_EXT = [".jpg", ".jpeg", ".png", ".mp4", ".pdf"];

export const UploadEvidenceModal: React.FC<UploadEvidenceModalProps> = ({
  open,
  onClose,
  onUploaded,
  defaultInvestigator = "Dr. Elena Vance",
}) => {
  const { notify } = useToast();
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [caseName, setCaseName] = useState("");
  const [source, setSource] = useState("");
  const [description, setDescription] = useState("");
  const [investigator, setInvestigator] = useState(defaultInvestigator);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const validateAndPick = (picked: File | undefined) => {
    setError(null);
    if (!picked) return;
    const dot = picked.name.lastIndexOf(".");
    const ext = dot >= 0 ? picked.name.slice(dot).toLowerCase() : "";
    if (!ACCEPTED_EXT.includes(ext)) {
      setError(`Unsupported file extension "${ext || "none"}". Allowed formats: JPG, JPEG, PNG, MP4, PDF.`);
      setFile(null);
      return;
    }
    if (picked.size > 100 * 1024 * 1024) {
      setError("File exceeds the 100 MB maximum upload limit.");
      setFile(null);
      return;
    }
    setFile(picked);
  };

  const reset = () => {
    setFile(null);
    setCaseName("");
    setSource("");
    setDescription("");
    setInvestigator(defaultInvestigator);
    setProgress(0);
    setError(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) {
      setError("Please select a supported evidence file.");
      return;
    }
    if (!caseName.trim()) {
      setError("Please enter a case name.");
      return;
    }
    setUploading(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("case_name", caseName.trim());
      fd.append("source", source.trim() || "Direct Upload");
      fd.append("description", description.trim());
      fd.append("investigator_name", investigator.trim() || defaultInvestigator);

      const created = await api.uploadEvidence(fd, setProgress);
      if (created.is_duplicate_in_case) {
        notify(
          "warning",
          `Uploaded ${created.evidence_code} (Duplicate Hash)`,
          `Matches existing evidence ${created.duplicate_of_code} in "${created.case_name}". Separate record preserved.`
        );
      } else {
        notify(
          "success",
          `Evidence ${created.evidence_code} Secured`,
          "SHA-256 hash recorded and encrypted with AES-256-GCM."
        );
      }
      onUploaded(created);
      reset();
      onClose();
    } catch (err) {
      const msg = extractErrorMessage(err);
      setError(msg);
      notify("error", "Upload Rejected", msg);
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[70] flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="panel-card w-full max-w-xl shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between border-b border-borderSubtle px-5 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent/10 text-accent">
              <ShieldCheck className="h-4 w-4" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-textPrimary">Ingest Digital Evidence</h2>
              <p className="text-xs text-textSecondary">Validated by magic bytes, hashed (SHA-256) & encrypted (AES-256-GCM).</p>
            </div>
          </div>
          <button type="button" onClick={onClose} className="text-slate-500 hover:text-slate-300" disabled={uploading}>
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4">
          {/* Drag and drop zone */}
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              validateAndPick(e.dataTransfer.files[0]);
            }}
            onClick={() => inputRef.current?.click()}
            className={`cursor-pointer rounded-xl border-2 border-dashed p-5 text-center transition ${
              dragging
                ? "border-accent bg-accent/10"
                : file
                ? "border-emerald-500/50 bg-emerald-500/5"
                : "border-borderSubtle bg-[#09111e] hover:border-slate-500"
            }`}
          >
            <input
              ref={inputRef}
              type="file"
              accept=".jpg,.jpeg,.png,.mp4,.pdf"
              className="hidden"
              onChange={(e) => validateAndPick(e.target.files?.[0])}
            />
            {file ? (
              <div className="flex items-center justify-center gap-3 text-left">
                <FileCheck2 className="h-7 w-7 text-emerald-400 shrink-0" />
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-textPrimary">{file.name}</p>
                  <p className="text-xs text-textSecondary">
                    {formatBytes(file.size)} • Click to replace file
                  </p>
                </div>
              </div>
            ) : (
              <div>
                <Upload className="mx-auto h-7 w-7 text-slate-400" />
                <p className="mt-2 text-sm font-medium text-textPrimary">
                  Drop evidence file here, or <span className="text-accent">browse</span>
                </p>
                <p className="mt-1 text-xs text-textSecondary">
                  Supported: JPG, JPEG, PNG, MP4, PDF (Max 100 MB)
                </p>
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-textSecondary">Case Name *</label>
              <input
                type="text"
                className="input-field"
                placeholder="e.g., Case 2026-041 Financial Audit"
                value={caseName}
                onChange={(e) => setCaseName(e.target.value)}
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-textSecondary">Evidence Source *</label>
              <input
                type="text"
                className="input-field"
                placeholder="e.g., USB Drive A, Email Attachment"
                value={source}
                onChange={(e) => setSource(e.target.value)}
                required
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-textSecondary">Investigator Name</label>
            <input
              type="text"
              className="input-field"
              value={investigator}
              onChange={(e) => setInvestigator(e.target.value)}
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-textSecondary">Evidence Description</label>
            <textarea
              rows={2}
              className="input-field resize-none"
              placeholder="Brief acquisition context or chain-of-custody remarks..."
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </div>

          {error && (
            <div className="flex items-start gap-2 rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {uploading && (
            <div className="space-y-1.5">
              <div className="flex justify-between text-xs text-textSecondary">
                <span>Uploading, hashing & encrypting…</span>
                <span>{progress}%</span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                <div className="h-full bg-accent transition-all" style={{ width: `${progress}%` }} />
              </div>
            </div>
          )}

          <div className="flex justify-end gap-2.5 pt-2 border-t border-borderSubtle">
            <button type="button" className="btn-secondary" onClick={onClose} disabled={uploading}>
              Cancel
            </button>
            <button type="submit" className="btn-primary" disabled={uploading || !file}>
              {uploading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" /> Securing Evidence…
                </>
              ) : (
                <>
                  <ShieldCheck className="h-4 w-4" /> Hash, Encrypt & Store
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
