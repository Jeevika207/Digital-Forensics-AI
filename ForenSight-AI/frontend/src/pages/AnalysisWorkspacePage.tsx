import React, { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  Play,
  ShieldCheck,
  GitCompare,
  FileDown,
  ZoomIn,
  ZoomOut,
  RotateCcw,
  Image as ImageIcon,
  Film,
  FileText,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  Flag,
  MessageSquarePlus,
  Loader2,
  Info,
} from "lucide-react";
import { api, extractErrorMessage } from "../services/api";
import type { EvidenceDetail, EvidenceSummary, FindingItem } from "../types";
import {
  formatBytes,
  formatUtc,
  severityBadgeClass,
  statusBadgeClass,
  truncateHash,
} from "../utils/format";
import { useToast } from "../components/ToastContext";
import { CompareExternalModal } from "../components/CompareExternalModal";
import { ConfirmDialog } from "../components/ConfirmDialog";

export const AnalysisWorkspacePage: React.FC<{ refreshSignal: number }> = ({ refreshSignal }) => {
  const { notify } = useToast();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const videoRef = useRef<HTMLVideoElement>(null);

  const [evidenceList, setEvidenceList] = useState<EvidenceSummary[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<EvidenceDetail | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);

  const [analysing, setAnalysing] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [generatingReport, setGeneratingReport] = useState(false);
  const [compareOpen, setCompareOpen] = useState(false);

  const [zoom, setZoom] = useState(1);
  const [imageTab, setImageTab] = useState<"original" | "ela" | "recompressed" | "side_by_side" | "exif">("original");
  const [pdfPage, setPdfPage] = useState(1);
  const [pdfTab, setPdfTab] = useState<"preview" | "text" | "metadata">("preview");

  const [noteInput, setNoteInput] = useState("");
  const [savingNote, setSavingNote] = useState(false);
  const [dismissTarget, setDismissTarget] = useState<FindingItem | null>(null);
  const [reviewingId, setReviewingId] = useState<number | null>(null);

  const loadList = useCallback(async () => {
    setLoadingList(true);
    try {
      const items = await api.listEvidence();
      setEvidenceList(items);
      const paramId = Number(searchParams.get("id"));
      if (paramId && items.some((i) => i.id === paramId)) {
        setSelectedId(paramId);
      } else if (items.length > 0 && selectedId === null) {
        setSelectedId(items[0].id);
      }
    } catch (err) {
      notify("error", "Failed to load evidence list", extractErrorMessage(err));
    } finally {
      setLoadingList(false);
    }
  }, [notify, searchParams, selectedId]);

  useEffect(() => {
    loadList();
  }, [loadList, refreshSignal]);

  const loadDetail = useCallback(
    async (id: number) => {
      setLoadingDetail(true);
      try {
        const d = await api.getEvidence(id);
        setDetail(d);
        setZoom(1);
        setPdfPage(1);
        if (d.analysis_artifacts?.ela_side_by_side) {
          setImageTab("side_by_side");
        } else {
          setImageTab("original");
        }
      } catch (err) {
        notify("error", "Failed to load evidence detail", extractErrorMessage(err));
      } finally {
        setLoadingDetail(false);
      }
    },
    [notify]
  );

  useEffect(() => {
    if (selectedId !== null) {
      loadDetail(selectedId);
    }
  }, [selectedId, loadDetail]);

  const selectEvidence = (id: number) => {
    setSelectedId(id);
    setSearchParams({ id: String(id) });
  };

  const handleVerify = async () => {
    if (!detail) return;
    setVerifying(true);
    try {
      const res = await api.verifyEvidence(detail.id);
      notify(
        res.match ? "success" : "error",
        res.match ? "Integrity Verified" : "Integrity Alert",
        res.message
      );
      await loadDetail(detail.id);
      await loadList();
    } catch (err) {
      notify("error", "Verification Failed", extractErrorMessage(err));
    } finally {
      setVerifying(false);
    }
  };

  const handleAnalyse = async () => {
    if (!detail) return;
    setAnalysing(true);
    try {
      const res = await api.analyseEvidence(detail.id);
      notify(
        "success",
        `Analysis Complete — ${detail.evidence_code}`,
        `Generated ${res.findings.length} rule-based forensic finding(s).`
      );
      await loadDetail(detail.id);
      await loadList();
    } catch (err) {
      notify("error", "Analysis Failed", extractErrorMessage(err));
      await loadDetail(detail.id);
    } finally {
      setAnalysing(false);
    }
  };

  const handleReviewFinding = async (
    finding: FindingItem,
    status: "Marked for Review" | "Dismissed" | "Confirmed"
  ) => {
    setReviewingId(finding.id);
    try {
      await api.reviewFinding(finding.id, { status });
      notify("success", `${finding.finding_code} Updated`, `Status set to "${status}".`);
      if (detail) await loadDetail(detail.id);
    } catch (err) {
      notify("error", "Review Update Failed", extractErrorMessage(err));
    } finally {
      setReviewingId(null);
      setDismissTarget(null);
    }
  };

  const handleSaveNote = async () => {
    if (!detail || !noteInput.trim()) return;
    setSavingNote(true);
    try {
      await api.addNote(detail.id, noteInput.trim());
      setNoteInput("");
      notify("success", "Note Saved", "Investigator note recorded in chain of custody.");
      await loadDetail(detail.id);
    } catch (err) {
      notify("error", "Failed to save note", extractErrorMessage(err));
    } finally {
      setSavingNote(false);
    }
  };

  const handleGenerateReport = async () => {
    if (!detail) return;
    setGeneratingReport(true);
    try {
      const rep = await api.generateReport({ evidence_id: detail.id });
      notify("success", `PDF Report ${rep.report_code} Ready`, "Opening download link.");
      window.open(api.reportDownloadUrl(rep.id), "_blank", "noopener,noreferrer");
    } catch (err) {
      notify("error", "Report Generation Failed", extractErrorMessage(err));
    } finally {
      setGeneratingReport(false);
    }
  };

  const seekVideo = (seconds: number) => {
    if (videoRef.current) {
      videoRef.current.currentTime = seconds;
      videoRef.current.focus();
    }
  };

  // Determine image preview source for centre panel
  const getImagePreviewSrc = (): string | null => {
    if (!detail) return null;
    const arts = detail.analysis_artifacts || {};
    if (imageTab === "ela" && arts.ela_visualization) {
      return api.artifactUrl(detail.id, arts.ela_visualization);
    }
    if (imageTab === "recompressed" && arts.ela_recompressed) {
      return api.artifactUrl(detail.id, arts.ela_recompressed);
    }
    if (imageTab === "side_by_side" && arts.ela_side_by_side) {
      return api.artifactUrl(detail.id, arts.ela_side_by_side);
    }
    return api.evidencePreviewUrl(detail.id);
  };

  const pdfPages: any[] = detail?.analysis_artifacts?.pages || [];
  const activePdfPageObj = pdfPages.find((p) => p.page_number === pdfPage) || pdfPages[0];
  const videoFrames: any[] = detail?.analysis_artifacts?.sampled_frames || [];
  const videoRepeated: any[] = detail?.analysis_artifacts?.repeated_candidates || [];
  const videoSceneChanges: any[] = detail?.analysis_artifacts?.scene_changes || [];

  return (
    <div className="flex h-[calc(100vh-104px)] min-h-[580px] flex-col gap-3">
      {/* Top Action Toolbar */}
      <div className="panel-card flex flex-wrap items-center justify-between gap-2.5 px-4 py-2.5 shrink-0">
        <div className="flex items-center gap-2.5 min-w-0">
          {detail ? (
            <>
              <span className="font-mono text-sm font-semibold text-accent">{detail.evidence_code}</span>
              <span className="truncate max-w-[240px] text-sm text-textPrimary">{detail.original_filename}</span>
              <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${statusBadgeClass(detail.integrity_status)}`}>
                {detail.integrity_status}
              </span>
            </>
          ) : (
            <span className="text-sm text-textSecondary">Select an evidence item to begin analysis</span>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            className="btn-primary !py-1.5 !text-xs"
            onClick={handleAnalyse}
            disabled={!detail || analysing || detail.integrity_status === "Alert"}
            title={detail?.integrity_status === "Alert" ? "Analysis blocked due to integrity alert" : "Run deterministic forensic analysis"}
          >
            {analysing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
            {analysing ? "Analysing…" : "Run Analysis"}
          </button>
          <button
            type="button"
            className="btn-secondary !py-1.5 !text-xs"
            onClick={handleVerify}
            disabled={!detail || verifying}
          >
            {verifying ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />}
            Verify Integrity
          </button>
          <button
            type="button"
            className="btn-secondary !py-1.5 !text-xs"
            onClick={() => setCompareOpen(true)}
            disabled={!detail}
          >
            <GitCompare className="h-3.5 w-3.5 text-sky-400" />
            Compare External File
          </button>
          <button
            type="button"
            className="btn-secondary !py-1.5 !text-xs"
            onClick={handleGenerateReport}
            disabled={!detail || generatingReport}
          >
            {generatingReport ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FileDown className="h-3.5 w-3.5 text-ai" />}
            Generate Report
          </button>
        </div>
      </div>

      {/* Three-Panel Workspace */}
      <div className="grid min-h-0 flex-1 grid-cols-1 gap-3 lg:grid-cols-12">
        {/* LEFT PANEL: Evidence List & File Info */}
        <div className="panel-card flex min-h-0 flex-col overflow-hidden lg:col-span-3">
          <div className="border-b border-borderSubtle px-3.5 py-2.5 text-xs font-semibold uppercase tracking-wider text-textSecondary">
            Evidence Queue ({evidenceList.length})
          </div>
          <div className="flex-1 overflow-y-auto divide-y divide-borderSubtle">
            {loadingList ? (
              <div className="p-3 space-y-2">
                <div className="skeleton h-12 w-full" />
                <div className="skeleton h-12 w-full" />
              </div>
            ) : evidenceList.length === 0 ? (
              <div className="p-4 text-center text-xs text-textSecondary">
                No evidence uploaded yet. Use the top-right Upload button to add files.
              </div>
            ) : (
              evidenceList.map((ev) => {
                const Icon =
                  ev.evidence_type === "image" ? ImageIcon : ev.evidence_type === "video" ? Film : FileText;
                const active = ev.id === selectedId;
                return (
                  <button
                    key={ev.id}
                    type="button"
                    onClick={() => selectEvidence(ev.id)}
                    className={`w-full px-3.5 py-2.5 text-left transition ${
                      active ? "bg-accent/12 border-l-2 border-l-accent" : "hover:bg-cardHover border-l-2 border-l-transparent"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono text-[11px] font-semibold text-accent">{ev.evidence_code}</span>
                      <span className={`rounded-full border px-1.5 py-0.5 text-[9px] font-medium ${statusBadgeClass(ev.integrity_status)}`}>
                        {ev.integrity_status}
                      </span>
                    </div>
                    <div className="mt-1 flex items-center gap-1.5">
                      <Icon className="h-3.5 w-3.5 shrink-0 text-textSecondary" />
                      <span className="truncate text-xs text-textPrimary">{ev.original_filename}</span>
                    </div>
                    <div className="mt-0.5 text-[10px] text-slate-500">
                      {ev.analysis_status} • {formatBytes(ev.file_size_bytes)}
                    </div>
                  </button>
                );
              })
            )}
          </div>

          {/* Selected File Summary */}
          {detail && (
            <div className="border-t border-borderSubtle bg-[#0a1220] p-3 text-[11px] space-y-1.5">
              <div className="font-semibold text-textPrimary">Preserved File Details</div>
              <div className="flex justify-between gap-2">
                <span className="text-textSecondary">Case:</span>
                <span className="truncate text-textPrimary">{detail.case_name}</span>
              </div>
              <div className="flex justify-between gap-2">
                <span className="text-textSecondary">Source:</span>
                <span className="truncate text-textPrimary">{detail.source}</span>
              </div>
              <div className="flex justify-between gap-2">
                <span className="text-textSecondary">Cipher:</span>
                <span className="font-mono text-emerald-300">{detail.encryption_algorithm}</span>
              </div>
              <div className="flex justify-between gap-2">
                <span className="text-textSecondary">Key ID:</span>
                <span className="font-mono text-slate-300">{detail.encryption_key_id}</span>
              </div>
              <div>
                <span className="text-textSecondary">SHA-256:</span>
                <div className="mt-0.5 break-all rounded bg-canvas p-1.5 font-mono text-[10px] text-slate-300 border border-borderSubtle">
                  {detail.sha256_hash}
                </div>
              </div>
            </div>
          )}
        </div>

        {/* CENTRE PANEL: Interactive Evidence Preview & Forensic Visualizations */}
        <div className="panel-card flex min-h-0 flex-col overflow-hidden lg:col-span-5">
          {!detail ? (
            <div className="flex flex-1 items-center justify-center p-6 text-center text-sm text-textSecondary">
              Select an evidence item from the left queue to inspect its preview and forensic artifacts.
            </div>
          ) : loadingDetail ? (
            <div className="p-4 space-y-3">
              <div className="skeleton h-8 w-2/3" />
              <div className="skeleton h-64 w-full" />
            </div>
          ) : (
            <>
              {/* Integrity Alert Banner */}
              {detail.integrity_status === "Alert" && (
                <div className="flex items-start gap-2 border-b border-red-500/40 bg-red-500/15 px-3.5 py-2.5 text-xs text-red-200">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-red-400" />
                  <div>
                    <strong>INTEGRITY ALERT:</strong> {detail.last_verification_message} Automated analysis is blocked.
                  </div>
                </div>
              )}

              {/* Evidence-type specific tabs + zoom controls */}
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-borderSubtle bg-[#0b1320] px-3 py-2">
                {detail.evidence_type === "image" && (
                  <div className="flex flex-wrap items-center gap-1">
                    {[
                      { id: "original", label: "Original" },
                      { id: "side_by_side", label: "Side-by-Side", req: detail.analysis_artifacts?.ela_side_by_side },
                      { id: "ela", label: "ELA Heatmap", req: detail.analysis_artifacts?.ela_visualization },
                      { id: "recompressed", label: "Recompressed", req: detail.analysis_artifacts?.ela_recompressed },
                      { id: "exif", label: "EXIF & Meta" },
                    ].map((t) => (
                      <button
                        key={t.id}
                        type="button"
                        disabled={t.id !== "original" && t.id !== "exif" && !t.req}
                        onClick={() => setImageTab(t.id as any)}
                        className={`rounded-md px-2.5 py-1 text-[11px] font-medium transition disabled:opacity-35 ${
                          imageTab === t.id
                            ? "bg-accent/20 text-accent"
                            : "text-textSecondary hover:bg-cardHover hover:text-textPrimary"
                        }`}
                      >
                        {t.label}
                      </button>
                    ))}
                  </div>
                )}

                {detail.evidence_type === "document" && (
                  <div className="flex items-center gap-1">
                    {[
                      { id: "preview", label: "Page Preview" },
                      { id: "text", label: "Extracted Text" },
                      { id: "metadata", label: "Metadata & Fonts" },
                    ].map((t) => (
                      <button
                        key={t.id}
                        type="button"
                        onClick={() => setPdfTab(t.id as any)}
                        className={`rounded-md px-2.5 py-1 text-[11px] font-medium transition ${
                          pdfTab === t.id
                            ? "bg-accent/20 text-accent"
                            : "text-textSecondary hover:bg-cardHover hover:text-textPrimary"
                        }`}
                      >
                        {t.label}
                      </button>
                    ))}
                  </div>
                )}

                {detail.evidence_type === "video" && (
                  <span className="text-[11px] font-medium text-textSecondary">
                    Video Player & Frame Timeline
                  </span>
                )}

                {(detail.evidence_type === "image" || (detail.evidence_type === "document" && pdfTab === "preview")) && (
                  <div className="flex items-center gap-1">
                    <button
                      type="button"
                      onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
                      className="rounded p-1 text-textSecondary hover:bg-cardHover hover:text-textPrimary"
                      title="Zoom out"
                    >
                      <ZoomOut className="h-3.5 w-3.5" />
                    </button>
                    <span className="w-10 text-center font-mono text-[10px] text-textSecondary">
                      {Math.round(zoom * 100)}%
                    </span>
                    <button
                      type="button"
                      onClick={() => setZoom((z) => Math.min(3, Number((z + 0.25).toFixed(2))))}
                      className="rounded p-1 text-textSecondary hover:bg-cardHover hover:text-textPrimary"
                      title="Zoom in"
                    >
                      <ZoomIn className="h-3.5 w-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => setZoom(1)}
                      className="rounded p-1 text-textSecondary hover:bg-cardHover hover:text-textPrimary"
                      title="Reset zoom"
                    >
                      <RotateCcw className="h-3.5 w-3.5" />
                    </button>
                  </div>
                )}
              </div>

              {/* Main viewer body */}
              <div className="flex-1 overflow-auto p-3.5 space-y-3">
                {/* IMAGE VIEW */}
                {detail.evidence_type === "image" && (
                  <>
                    {imageTab === "exif" ? (
                      <div className="space-y-3">
                        <div className="rounded-lg border border-borderSubtle bg-[#09111e] p-3 text-xs space-y-1.5">
                          <div className="font-semibold text-textPrimary mb-2">Extracted Image Properties</div>
                          {detail.extracted_metadata ? (
                            Object.entries(detail.extracted_metadata)
                              .filter(([k]) => k !== "exif" && k !== "ela" && k !== "png_text_chunks")
                              .map(([k, v]) => (
                                <div key={k} className="flex justify-between gap-4 border-b border-borderSubtle/50 py-1">
                                  <span className="text-textSecondary capitalize">{k.replace(/_/g, " ")}</span>
                                  <span className="font-mono text-textPrimary text-right break-all">
                                    {v === null || v === undefined ? "—" : String(v)}
                                  </span>
                                </div>
                              ))
                          ) : (
                            <p className="text-textSecondary">Run Analysis to extract image metadata and EXIF tags.</p>
                          )}
                        </div>
                        {detail.extracted_metadata?.exif && Object.keys(detail.extracted_metadata.exif).length > 0 && (
                          <div className="rounded-lg border border-borderSubtle bg-[#09111e] p-3 text-xs">
                            <div className="font-semibold text-textPrimary mb-2">Raw EXIF Tags</div>
                            <div className="space-y-1 max-h-60 overflow-y-auto">
                              {Object.entries(detail.extracted_metadata.exif).map(([k, v]) => (
                                <div key={k} className="flex justify-between gap-3 border-b border-borderSubtle/40 py-1">
                                  <span className="font-mono text-accent/90">{k}</span>
                                  <span className="font-mono text-slate-300 text-right break-all">{String(v)}</span>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    ) : (
                      <>
                        <div className="flex min-h-[280px] items-center justify-center overflow-auto rounded-lg border border-borderSubtle bg-[#050911] p-2">
                          <img
                            src={getImagePreviewSrc() || ""}
                            alt={detail.original_filename}
                            style={{ transform: `scale(${zoom})`, transformOrigin: "center top" }}
                            className="max-h-[420px] rounded transition-transform duration-150"
                          />
                        </div>
                        {detail.extracted_metadata?.ela?.supported === false && (
                          <div className="flex items-start gap-2 rounded-lg border border-sky-500/30 bg-sky-500/10 p-2.5 text-[11px] text-sky-200">
                            <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                            <span>{detail.extracted_metadata.ela.reason}</span>
                          </div>
                        )}
                        {detail.extracted_metadata?.ela?.supported === true && (
                          <div className="rounded-lg border border-amber-500/25 bg-amber-500/10 p-2.5 text-[11px] text-amber-200">
                            <strong>ELA Note:</strong> Error Level Analysis cannot independently prove manipulation.
                            Mean error: <span className="font-mono">{detail.extracted_metadata.ela.mean_error}</span>,
                            High-diff pixels: <span className="font-mono">{detail.extracted_metadata.ela.high_difference_percent}%</span>.
                          </div>
                        )}
                      </>
                    )}
                  </>
                )}

                {/* VIDEO VIEW */}
                {detail.evidence_type === "video" && (
                  <div className="space-y-3">
                    <video
                      ref={videoRef}
                      src={api.evidencePreviewUrl(detail.id)}
                      controls
                      className="w-full max-h-[280px] rounded-lg border border-borderSubtle bg-black"
                    />
                    {detail.extracted_metadata && (
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px]">
                        <div className="rounded-lg border border-borderSubtle bg-[#09111e] p-2">
                          <div className="text-textSecondary">Duration</div>
                          <div className="font-mono text-textPrimary">{detail.extracted_metadata.duration_label}</div>
                        </div>
                        <div className="rounded-lg border border-borderSubtle bg-[#09111e] p-2">
                          <div className="text-textSecondary">Resolution</div>
                          <div className="font-mono text-textPrimary">{detail.extracted_metadata.resolution}</div>
                        </div>
                        <div className="rounded-lg border border-borderSubtle bg-[#09111e] p-2">
                          <div className="text-textSecondary">FPS / Frames</div>
                          <div className="font-mono text-textPrimary">
                            {detail.extracted_metadata.fps} / {detail.extracted_metadata.frame_count}
                          </div>
                        </div>
                        <div className="rounded-lg border border-borderSubtle bg-[#09111e] p-2">
                          <div className="text-textSecondary">Codec</div>
                          <div className="font-mono text-textPrimary">{detail.extracted_metadata.codec}</div>
                        </div>
                      </div>
                    )}

                    {/* Flagged Timestamps Timeline */}
                    {(videoRepeated.length > 0 || videoSceneChanges.length > 0) && (
                      <div className="rounded-lg border border-borderSubtle bg-[#09111e] p-2.5 space-y-2">
                        <div className="text-[11px] font-semibold text-textPrimary">
                          Interactive Event Timeline (Click to seek)
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {videoRepeated.map((r, i) => (
                            <button
                              key={`rep-${i}`}
                              type="button"
                              onClick={() => seekVideo(r.timestamp_sec)}
                              className="rounded border border-sky-500/40 bg-sky-500/10 px-2 py-0.5 font-mono text-[10px] text-sky-300 hover:bg-sky-500/20"
                              title={`Candidate repeated frame (MAE=${r.mae})`}
                            >
                              Repeat @ {r.timestamp_label}
                            </button>
                          ))}
                          {videoSceneChanges.map((s, i) => (
                            <button
                              key={`sc-${i}`}
                              type="button"
                              onClick={() => seekVideo(s.timestamp_sec)}
                              className="rounded border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 font-mono text-[10px] text-amber-300 hover:bg-amber-500/20"
                              title={`Abrupt scene change (MAE=${s.mae})`}
                            >
                              Scene Cut @ {s.timestamp_label}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Sampled Frame Thumbnails */}
                    {videoFrames.length > 0 && (
                      <div>
                        <div className="mb-1.5 text-[11px] font-semibold text-textSecondary">
                          Sampled Frames ({videoFrames.length}) — {detail.extracted_metadata?.sampling_strategy}
                        </div>
                        <div className="grid grid-cols-3 sm:grid-cols-4 gap-2">
                          {videoFrames.map((fr) => (
                            <button
                              key={fr.index}
                              type="button"
                              onClick={() => seekVideo(fr.timestamp_sec)}
                              className={`group overflow-hidden rounded-lg border text-left transition ${
                                fr.flag === "scene_change"
                                  ? "border-amber-500/60"
                                  : fr.flag === "repeated_candidate"
                                  ? "border-sky-500/60"
                                  : "border-borderSubtle hover:border-slate-500"
                              }`}
                            >
                              <img
                                src={api.artifactUrl(detail.id, fr.thumbnail)}
                                alt={`Frame ${fr.frame_number}`}
                                className="h-16 w-full object-cover"
                              />
                              <div className="bg-[#09111e] px-1.5 py-1 font-mono text-[9px] text-textSecondary flex justify-between">
                                <span>{fr.timestamp_label}</span>
                                <span>{fr.similarity_from_prev !== null ? `${Math.round(fr.similarity_from_prev * 100)}%` : "—"}</span>
                              </div>
                            </button>
                          ))}
                        </div>
                      </div>
                    )}
                    <div className="rounded-lg border border-borderSubtle bg-[#09111e] p-2.5 text-[11px] text-textSecondary">
                      Static scenes and normal editing can trigger repeated-frame or scene-change indicators.
                      No deepfake model is loaded in this MVP.
                    </div>
                  </div>
                )}

                {/* DOCUMENT (PDF) VIEW */}
                {detail.evidence_type === "document" && (
                  <div className="space-y-3">
                    {detail.extracted_metadata?.ocr_required && (
                      <div className="flex items-start gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 p-2.5 text-[11px] text-amber-200">
                        <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                        <span>No extractable text layer detected. This PDF appears scanned — <strong>OCR is required</strong> for automated text review.</span>
                      </div>
                    )}

                    {pdfPages.length > 0 && pdfTab !== "metadata" && (
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="text-[11px] text-textSecondary mr-1">Page:</span>
                        {pdfPages.map((p) => (
                          <button
                            key={p.page_number}
                            type="button"
                            onClick={() => setPdfPage(p.page_number)}
                            className={`rounded px-2 py-0.5 font-mono text-[11px] border ${
                              pdfPage === p.page_number
                                ? "border-accent bg-accent/20 text-accent"
                                : "border-borderSubtle bg-[#09111e] text-textSecondary hover:text-textPrimary"
                            }`}
                          >
                            {p.page_number}
                          </button>
                        ))}
                      </div>
                    )}

                    {pdfTab === "preview" && (
                      activePdfPageObj?.preview_image ? (
                        <div className="flex justify-center overflow-auto rounded-lg border border-borderSubtle bg-[#050911] p-2">
                          <img
                            src={api.artifactUrl(detail.id, activePdfPageObj.preview_image)}
                            alt={`PDF Page ${activePdfPageObj.page_number}`}
                            style={{ transform: `scale(${zoom})`, transformOrigin: "center top" }}
                            className="max-h-[480px] rounded bg-white transition-transform duration-150"
                          />
                        </div>
                      ) : (
                        <iframe
                          src={api.evidencePreviewUrl(detail.id)}
                          title={detail.original_filename}
                          className="h-[460px] w-full rounded-lg border border-borderSubtle bg-white"
                        />
                      )
                    )}

                    {pdfTab === "text" && (
                      <div className="rounded-lg border border-borderSubtle bg-[#09111e] p-3">
                        <div className="mb-2 text-[11px] font-semibold text-textSecondary">
                          Extracted Text — Page {activePdfPageObj?.page_number || 1}
                        </div>
                        <pre className="whitespace-pre-wrap break-words font-mono text-[11px] leading-relaxed text-slate-200 max-h-[420px] overflow-y-auto">
                          {activePdfPageObj?.text_preview || "(No extractable text on this page. Run Analysis or apply OCR if scanned.)"}
                        </pre>
                      </div>
                    )}

                    {pdfTab === "metadata" && (
                      <div className="space-y-3 text-xs">
                        <div className="rounded-lg border border-borderSubtle bg-[#09111e] p-3 space-y-1.5">
                          <div className="font-semibold text-textPrimary mb-2">PDF Document Metadata</div>
                          {detail.extracted_metadata ? (
                            Object.entries(detail.extracted_metadata)
                              .filter(([k]) => k !== "fonts")
                              .map(([k, v]) => (
                                <div key={k} className="flex justify-between gap-4 border-b border-borderSubtle/50 py-1">
                                  <span className="text-textSecondary capitalize">{k.replace(/_/g, " ")}</span>
                                  <span className="font-mono text-textPrimary text-right break-all">
                                    {v === null || v === undefined ? "—" : String(v)}
                                  </span>
                                </div>
                              ))
                          ) : (
                            <p className="text-textSecondary">Run Analysis to inspect PDF metadata, dates, and fonts.</p>
                          )}
                        </div>
                        {detail.extracted_metadata?.fonts?.length > 0 && (
                          <div className="rounded-lg border border-borderSubtle bg-[#09111e] p-3">
                            <div className="font-semibold text-textPrimary mb-2">
                              Detected Fonts ({detail.extracted_metadata?.fonts?.length})
                            </div>
                            <div className="flex flex-wrap gap-1.5">
                              {(detail.extracted_metadata?.fonts || []).map((f: string) => (
                                <span key={f} className="rounded border border-borderSubtle bg-card px-2 py-0.5 font-mono text-[10px] text-slate-300">
                                  {f}
                                </span>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )}
              </div>
            </>
          )}
        </div>

        {/* RIGHT PANEL: Explainable Findings & Investigator Notes */}
        <div className="panel-card flex min-h-0 flex-col overflow-hidden lg:col-span-4">
          <div className="flex items-center justify-between border-b border-borderSubtle px-3.5 py-2.5">
            <span className="text-xs font-semibold uppercase tracking-wider text-textSecondary">
              Forensic Findings ({detail?.findings?.length || 0})
            </span>
            <span className="rounded border border-ai/30 bg-ai/10 px-1.5 py-0.5 text-[9px] font-medium text-ai">
              Rule-Based Analysis
            </span>
          </div>

          <div className="flex-1 overflow-y-auto p-3 space-y-2.5">
            {!detail ? (
              <p className="p-2 text-xs text-textSecondary">No evidence selected.</p>
            ) : detail.findings.length === 0 ? (
              <div className="rounded-lg border border-dashed border-borderSubtle p-5 text-center">
                <p className="text-xs text-textSecondary">
                  No forensic findings yet. Click <strong className="text-accent">Run Analysis</strong> in the top toolbar.
                </p>
              </div>
            ) : (
              detail.findings.map((f) => (
                <div
                  key={f.id}
                  className="rounded-xl border border-borderSubtle bg-[#0b1320] p-3 space-y-2 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-1.5">
                    <div className="flex items-center gap-1.5">
                      <span className="font-mono text-[10px] font-semibold text-accent">{f.finding_code}</span>
                      <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${severityBadgeClass(f.severity)}`}>
                        {f.severity}
                      </span>
                    </div>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${statusBadgeClass(f.review_status)}`}>
                      {f.review_status}
                    </span>
                  </div>

                  <div>
                    <div className="font-semibold text-textPrimary">{f.category}</div>
                    <p className="mt-0.5 text-slate-200 leading-relaxed">{f.observation}</p>
                  </div>

                  <div className="space-y-1 rounded-lg bg-canvas/70 p-2 text-[11px] text-textSecondary border border-borderSubtle/60">
                    <div>
                      <strong className="text-slate-300">Explanation:</strong> {f.explanation}
                    </div>
                    <div>
                      <strong className="text-slate-300">Limitations:</strong> {f.known_limitations}
                    </div>
                    <div>
                      <strong className="text-slate-300">Action:</strong> {f.recommended_action}
                    </div>
                    <div className="text-[10px] text-slate-500 pt-0.5">
                      Method: {f.analysis_method} • {f.finding_source_type}
                    </div>
                  </div>

                  <div className="flex flex-wrap gap-1.5 pt-1">
                    <button
                      type="button"
                      disabled={reviewingId === f.id}
                      onClick={() => handleReviewFinding(f, "Marked for Review")}
                      className="inline-flex items-center gap-1 rounded border border-amber-500/35 bg-amber-500/10 px-2 py-1 text-[10px] font-medium text-amber-300 hover:bg-amber-500/20"
                    >
                      <Flag className="h-3 w-3" /> Mark for Review
                    </button>
                    <button
                      type="button"
                      disabled={reviewingId === f.id}
                      onClick={() => handleReviewFinding(f, "Confirmed")}
                      className="inline-flex items-center gap-1 rounded border border-emerald-500/35 bg-emerald-500/10 px-2 py-1 text-[10px] font-medium text-emerald-300 hover:bg-emerald-500/20"
                    >
                      <CheckCircle2 className="h-3 w-3" /> Confirm
                    </button>
                    <button
                      type="button"
                      disabled={reviewingId === f.id}
                      onClick={() => setDismissTarget(f)}
                      className="inline-flex items-center gap-1 rounded border border-slate-600/50 bg-slate-800/60 px-2 py-1 text-[10px] font-medium text-slate-300 hover:bg-slate-700"
                    >
                      <XCircle className="h-3 w-3" /> Dismiss
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>

          {/* Investigator Notes Section */}
          {detail && (
            <div className="border-t border-borderSubtle bg-[#0a1220] p-3 space-y-2">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-textPrimary">
                <MessageSquarePlus className="h-3.5 w-3.5 text-accent" />
                Investigator Notes ({detail.notes.length})
              </div>
              {detail.notes.length > 0 && (
                <div className="max-h-24 overflow-y-auto space-y-1.5 pr-1">
                  {detail.notes.map((n) => (
                    <div key={n.id} className="rounded border border-borderSubtle bg-canvas p-2 text-[11px]">
                      <div className="flex justify-between text-[10px] text-slate-500">
                        <span>{n.investigator_name}</span>
                        <span className="font-mono">{formatUtc(n.created_at).slice(0, 16)}</span>
                      </div>
                      <p className="mt-0.5 text-slate-200">{n.content}</p>
                    </div>
                  ))}
                </div>
              )}
              <textarea
                rows={2}
                className="input-field resize-none !text-xs"
                placeholder="Record observations, caveats, or verification remarks..."
                value={noteInput}
                onChange={(e) => setNoteInput(e.target.value)}
              />
              <button
                type="button"
                className="btn-primary w-full !py-1.5 !text-xs"
                onClick={handleSaveNote}
                disabled={savingNote || !noteInput.trim()}
              >
                {savingNote ? "Saving…" : "Save Notes"}
              </button>
            </div>
          )}
        </div>
      </div>

      <CompareExternalModal evidence={compareOpen ? detail : null} onClose={() => setCompareOpen(false)} />

      <ConfirmDialog
        open={dismissTarget !== null}
        title="Dismiss Forensic Finding?"
        description={`Are you sure you want to mark ${dismissTarget?.finding_code || "this finding"} as Dismissed? This decision will be logged in the chain-of-custody audit history.`}
        confirmLabel="Dismiss Finding"
        loading={reviewingId !== null}
        onCancel={() => setDismissTarget(null)}
        onConfirm={() => {
          if (dismissTarget) handleReviewFinding(dismissTarget, "Dismissed");
        }}
      />
    </div>
  );
};
