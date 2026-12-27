import { useState } from "react";
import StatusBadge from "../shared/StatusBadge";
import { analyzeObligation } from "../../api";

const INTERMEDIARY_COLORS = {
  stockbroker: "bg-blue-50 text-blue-700 border-blue-200",
  depository: "bg-cyan-50 text-cyan-700 border-cyan-200",
  asset_management_company: "bg-amber-50 text-amber-700 border-amber-200",
  registrar_and_transfer_agent: "bg-teal-50 text-teal-700 border-teal-200",
  investment_adviser: "bg-purple-50 text-purple-700 border-purple-200",
  market_infrastructure_institution: "bg-rose-50 text-rose-700 border-rose-200",
};

const INTERMEDIARY_LABELS = {
  stockbroker: "Stock Broker",
  depository: "Depository",
  asset_management_company: "Asset Management Company (AMC)",
  registrar_and_transfer_agent: "RTA",
  investment_adviser: "Investment Adviser (IA)",
  market_infrastructure_institution: "Market Infrastructure Institution (MII)",
};

export default function ObligationList({ obligations, evidence, onAttachEvidence }) {
  const [expandedId, setExpandedId] = useState(null);
  const [evidenceForId, setEvidenceForId] = useState(null);
  const [draft, setDraft] = useState("");
  
  // SLM states
  const [slmData, setSlmData] = useState({});
  const [slmLoading, setSlmLoading] = useState({});
  const [slmError, setSlmError] = useState({});

  async function handleRunSLM(id, sourceChunk, obligationText) {
    if (!sourceChunk || !obligationText) return;
    setSlmLoading(prev => ({ ...prev, [id]: true }));
    setSlmError(prev => ({ ...prev, [id]: null }));
    try {
      const result = await analyzeObligation(sourceChunk, obligationText);
      setSlmData(prev => ({ ...prev, [id]: result }));
    } catch (e) {
      console.error(e);
      setSlmError(prev => ({ ...prev, [id]: "Failed to run SLM analysis. Ensure the backend is running." }));
    } finally {
      setSlmLoading(prev => ({ ...prev, [id]: false }));
    }
  }

  function submitEvidence(id) {
    if (!draft.trim()) return;
    onAttachEvidence(id, draft.trim());
    setDraft("");
    setEvidenceForId(null);
  }

  return (
    <div className="flex-1">
      <div className="flex items-baseline justify-between">
        <h2 className="text-2xl font-bold tracking-tight text-neutral-900">
          Obligations
        </h2>
        <p className="font-mono text-xs text-neutral-400">
          {obligations[0]?.circularName || "SEBI Circular"}
        </p>
      </div>
      <p className="mt-2 text-sm text-neutral-500">
        Extracted compliance obligations checklist across securities market intermediaries.
        Click a row to see the exact source text and attach fulfillment evidence.
      </p>

      <div className="mt-6 space-y-4">
        {obligations.map((ob) => {
          const isOpen = expandedId === ob.id;
          const obEvidence = evidence.filter((e) => e.obligationId === ob.id);
          return (
            <div key={ob.id} className="rounded-2xl border border-neutral-200 p-5">
              <button
                className="flex w-full items-start justify-between gap-4 text-left"
                onClick={() => setExpandedId(isOpen ? null : ob.id)}
              >
                <p className="text-sm font-medium text-neutral-900">
                  {ob.obligationText}
                </p>
                <StatusBadge status={ob.status} />
              </button>

              <div className="mt-3 flex flex-wrap items-center gap-2">
                {ob.intermediary && (
                  <span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-semibold ${
                    INTERMEDIARY_COLORS[ob.intermediary] || "bg-neutral-50 text-neutral-600 border-neutral-200"
                  }`}>
                    🏢 {INTERMEDIARY_LABELS[ob.intermediary] || ob.intermediary}
                  </span>
                )}
                <span className="inline-flex items-center gap-1.5 rounded-full bg-violet-50 px-2.5 py-1 font-mono text-[11px] font-medium text-violet-700">
                  {ob.evidenceType}
                </span>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-neutral-100 px-2.5 py-1 font-mono text-[11px] font-medium text-neutral-500">
                  ⏱ {ob.deadline ?? "No deadline"}
                </span>
              </div>

              {isOpen && (
                <div className="mt-4 space-y-4 border-t border-neutral-100 pt-4">
                  <div className="rounded-xl bg-neutral-50 p-4">
                    <p className="font-mono text-[11px] font-medium tracking-wide text-neutral-400">
                      SOURCE TEXT (TRACEABILITY)
                    </p>
                    <p className="mt-1.5 text-sm italic leading-relaxed text-neutral-600">
                      {ob.sourceChunk}
                    </p>
                  </div>

                  {/* SLM Analysis Section */}
                  <div className="rounded-2xl border border-violet-100 bg-violet-50/10 p-4 mt-2">
                    {!slmData[ob.id] && !slmLoading[ob.id] && (
                      <div className="flex items-center justify-between gap-4">
                        <div className="text-xs text-neutral-500 leading-relaxed max-w-md">
                          Need plain English reasoning or operational steps? Run a local Small Language Model (SLM) analysis to explain the compliance impact and get word attribution details.
                        </div>
                        <button
                          onClick={() => handleRunSLM(ob.id, ob.sourceChunk, ob.obligationText)}
                          className="flex items-center gap-2 rounded-xl bg-gradient-to-r from-violet-600 to-indigo-700 hover:from-violet-700 hover:to-indigo-800 px-4 py-2.5 text-xs font-semibold text-white transition-all shadow-sm flex-shrink-0 cursor-pointer active:scale-95"
                        >
                          🤖 Run local SLM Analysis
                        </button>
                      </div>
                    )}

                    {slmLoading[ob.id] && (
                      <div className="flex flex-col items-center justify-center text-center py-6">
                        <div className="h-6 w-6 animate-spin rounded-full border-2 border-solid border-violet-600 border-r-transparent mb-3" />
                        <p className="font-mono text-[11px] text-neutral-500 animate-pulse">Running local SLM (FLAN-T5-small) & sentence similarity scoring...</p>
                      </div>
                    )}

                    {slmError[ob.id] && (
                      <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-xs text-red-700 flex justify-between items-center">
                        <span>{slmError[ob.id]}</span>
                        <button
                          onClick={() => handleRunSLM(ob.id, ob.sourceChunk, ob.obligationText)}
                          className="underline font-semibold hover:text-red-950 ml-3"
                        >
                          Retry
                        </button>
                      </div>
                    )}

                    {slmData[ob.id] && (
                      <div className="space-y-5">
                        {/* Section Header */}
                        <div className="flex items-center justify-between border-b border-neutral-100 pb-2.5">
                          <h4 className="text-[11px] font-bold tracking-wider text-violet-700 uppercase font-mono flex items-center gap-1.5">
                            <span>🤖</span> Local SLM Audit & Explainable AI
                          </h4>
                          <span className="text-[10px] text-neutral-400 font-mono">
                            Provider: {slmData[ob.id].provider || "configured-model"}
                          </span>
                        </div>

                        {/* Rationale */}
                        <div>
                          <p className="font-mono text-[9px] font-bold text-neutral-400 uppercase tracking-wider mb-1">
                            Compliance Purpose (SLM Generated)
                          </p>
                          <div className="bg-white border border-neutral-100 p-3 rounded-xl text-xs text-neutral-700 shadow-xs leading-relaxed">
                            {slmData[ob.id].rationale}
                          </div>
                        </div>

                        {/* Complexity & Checklist Grid */}
                        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                          {/* Complexity Card */}
                          <div className="bg-white border border-neutral-100 p-3.5 rounded-xl shadow-xs flex flex-col justify-between">
                            <div>
                              <p className="font-mono text-[9px] font-bold text-neutral-400 uppercase tracking-wider mb-1.5">
                                Complexity Score
                              </p>
                              <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-[10px] font-bold font-mono tracking-wide border ${
                                slmData[ob.id].complexity === 'Low' 
                                  ? 'bg-emerald-50 text-emerald-700 border-emerald-200' 
                                  : slmData[ob.id].complexity === 'High' 
                                    ? 'bg-rose-50 text-rose-700 border-rose-200' 
                                    : 'bg-amber-50 text-amber-700 border-amber-200'
                              }`}>
                                {slmData[ob.id].complexity} Complexity
                              </span>
                            </div>
                            <p className="text-[11px] text-neutral-500 mt-2.5 leading-relaxed">
                              {slmData[ob.id].complexity_explanation}
                            </p>
                          </div>

                          {/* Action Items Card */}
                          <div className="md:col-span-2 bg-white border border-neutral-100 p-3.5 rounded-xl shadow-xs">
                            <p className="font-mono text-[9px] font-bold text-neutral-400 uppercase tracking-wider mb-2">
                              Operational Actions Checklist
                            </p>
                            <ul className="space-y-2">
                              {slmData[ob.id].key_actions.map((act, idx) => (
                                <li key={idx} className="flex items-start gap-2 text-[11px] text-neutral-600">
                                  <span className="flex h-4 w-4 items-center justify-center rounded-full bg-violet-50 text-[9px] font-bold text-violet-700 flex-shrink-0 mt-0.5">
                                    {idx + 1}
                                  </span>
                                  <span className="leading-relaxed">{act}</span>
                                </li>
                              ))}
                            </ul>
                          </div>
                        </div>

                        {/* Explainable AI Attribution Highlights */}
                        {slmData[ob.id].attribution && slmData[ob.id].attribution.sentences && (
                          <div className="border-t border-neutral-100 pt-3">
                            <div className="flex items-baseline justify-between mb-2">
                              <p className="font-mono text-[9px] font-bold text-neutral-400 uppercase tracking-wider">
                                Explainable AI: Source Text Sentence Attribution
                              </p>
                              <span className="text-[10px] text-violet-600 font-semibold font-mono">
                                Match: {Math.round(slmData[ob.id].attribution.score * 100)}% Confidence
                              </span>
                            </div>
                            <div className="bg-white border border-neutral-100 p-3.5 rounded-xl text-xs leading-relaxed text-neutral-600 shadow-xs space-y-2">
                              {slmData[ob.id].attribution.sentences.map((sent, index) => {
                                const isTopMatch = index === slmData[ob.id].attribution.sentence_index;
                                const confidence = Math.round(sent.score * 100);
                                return (
                                  <div 
                                    key={index} 
                                    className={`relative p-2 rounded-lg border transition-all ${
                                      isTopMatch 
                                        ? 'bg-violet-50/60 border-violet-200 text-neutral-900 shadow-xs' 
                                        : 'bg-transparent border-transparent hover:bg-neutral-50/40 text-neutral-500'
                                    }`}
                                  >
                                    <div className="flex justify-between items-baseline gap-4">
                                      <span className={isTopMatch ? 'font-medium' : ''}>{sent.text}</span>
                                      <span className={`text-[8px] font-mono font-bold px-1 py-0.5 rounded flex-shrink-0 ${
                                        isTopMatch 
                                          ? 'bg-violet-100 text-violet-700 border border-violet-200' 
                                          : 'bg-neutral-100 text-neutral-400'
                                      }`}>
                                        {confidence}% match
                                      </span>
                                    </div>
                                    {isTopMatch && (
                                      <span className="absolute -top-2 left-2 bg-violet-600 text-white font-mono text-[7px] font-extrabold uppercase px-1 py-0.2 rounded tracking-wider shadow-sm">
                                        Trigger Clause
                                      </span>
                                    )}
                                  </div>
                                );
                              })}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>

                  {obEvidence.length > 0 && (
                    <div className="space-y-2">
                      <p className="font-mono text-[11px] font-medium tracking-wide text-neutral-400">
                        EVIDENCE ON FILE
                      </p>
                      {obEvidence.map((e) => (
                        <div key={e.id} className="rounded-xl border border-neutral-200 p-3">
                          <p className="text-sm text-neutral-700">{e.description}</p>
                          <p className="mt-1 font-mono text-xs text-neutral-400">
                            Submitted {new Date(e.submittedAt).toLocaleDateString()}
                          </p>
                        </div>
                      ))}
                    </div>
                  )}

                  {evidenceForId === ob.id ? (
                    <div className="space-y-2">
                      <textarea
                        autoFocus
                        value={draft}
                        onChange={(e) => setDraft(e.target.value)}
                        placeholder="Describe the evidence, e.g. link or filename of the supporting document..."
                        className="w-full rounded-xl border border-neutral-200 p-3 text-sm text-neutral-900 outline-none focus:border-violet-400"
                        rows={3}
                      />
                      <div className="flex gap-2">
                        <button
                          onClick={() => submitEvidence(ob.id)}
                          className="rounded-full bg-emerald-300 px-4 py-2 text-xs font-semibold text-emerald-950 hover:bg-emerald-400"
                        >
                          Submit evidence
                        </button>
                        <button
                          onClick={() => {
                            setEvidenceForId(null);
                            setDraft("");
                          }}
                          className="rounded-full px-4 py-2 text-xs font-medium text-neutral-500 hover:bg-neutral-100"
                        >
                          Cancel
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="flex gap-3">
                      <button
                        onClick={() => setEvidenceForId(ob.id)}
                        className="rounded-full border border-neutral-200 px-4 py-2 text-xs font-medium text-neutral-700 hover:bg-neutral-50"
                      >
                        + Attach evidence
                      </button>
                      {ob.status !== "met" && (
                        <button
                          onClick={() => onAttachEvidence(ob.id, "Verified and marked as compliant by compliance officer")}
                          className="rounded-full bg-emerald-500 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-600"
                        >
                          ✓ Mark as Met
                        </button>
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
