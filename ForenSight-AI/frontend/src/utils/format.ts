export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return "0 B";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

export function formatUtc(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toISOString().replace("T", " ").slice(0, 19) + " UTC";
}

export function truncateHash(hash: string, prefix = 10, suffix = 8): string {
  if (!hash || hash.length <= prefix + suffix + 3) return hash;
  return `${hash.slice(0, prefix)}…${hash.slice(-suffix)}`;
}

export function severityBadgeClass(severity: string): string {
  switch (severity) {
    case "High":
      return "border-red-500/40 bg-red-500/10 text-red-300";
    case "Medium":
      return "border-amber-500/40 bg-amber-500/10 text-amber-300";
    case "Low":
      return "border-sky-500/40 bg-sky-500/10 text-sky-300";
    default:
      return "border-slate-500/40 bg-slate-500/10 text-slate-300";
  }
}

export function statusBadgeClass(status: string): string {
  switch (status) {
    case "Verified":
    case "Completed":
    case "Success":
    case "Confirmed":
      return "border-emerald-500/40 bg-emerald-500/10 text-emerald-300";
    case "Alert":
    case "Failed":
    case "Blocked":
      return "border-red-500/40 bg-red-500/10 text-red-300";
    case "Warning":
    case "Pending":
    case "Pending Review":
    case "Marked for Review":
      return "border-amber-500/40 bg-amber-500/10 text-amber-300";
    case "Running":
      return "border-sky-500/40 bg-sky-500/10 text-sky-300";
    case "Dismissed":
      return "border-slate-500/40 bg-slate-500/10 text-slate-400";
    default:
      return "border-slate-600/40 bg-slate-700/20 text-slate-300";
  }
}
