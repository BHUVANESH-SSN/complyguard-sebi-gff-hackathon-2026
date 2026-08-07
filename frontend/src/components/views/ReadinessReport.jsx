import { useState } from "react";

export default function ReadinessReport({ obligations = [], evidence = [], gapData = null, readiness = {} }) {
  const currentDate = new Date().toLocaleDateString("en-IN", {
    day: "numeric",
    month: "long",
    year: "numeric",
  });

  const printReport = () => {
    window.print();
  };

  const getEvidenceForObligation = (obId) => {
    return evidence.filter(e => e.obligationId === obId);
  };

  // Met obligations from gap check or items with attached evidence
  const isMet = (ob) => {
    // If gap data shows this obligation is covered
    if (gapData && gapData.met) {
      const inMet = gapData.met.some(m => m.regulatory_id === ob.id);
      if (inMet) return true;
    }
    // Or if evidence is manually attached
    const ev = getEvidenceForObligation(ob.id);
    return ev.length > 0;
  };

  const metObligations = obligations.filter(o => isMet(o));
  const openObligations = obligations.filter(o => !isMet(o));
  const complianceScore = obligations.length > 0 
    ? Math.round((metObligations.length / obligations.length) * 100) 
    : 0;

  const circularName = obligations.length > 0 ? obligations[0].circularName : "SEBI Circular";

  return (
    <div className="flex-1 space-y-6 print:p-0 print:border-none print:shadow-none">
      {/* Header controls (hidden on print) */}
      <div className="flex items-center justify-between border-b border-neutral-200 pb-5 print:hidden">
        <div>
          <h2 className="text-2xl font-bold tracking-tight text-neutral-900">
            SEBI Readiness Report
          </h2>
          <p className="mt-1 text-sm text-neutral-500">
            Generate and export a formal compliance audit report for SEBI submissions.
          </p>
        </div>
        <button
          onClick={printReport}
          className="inline-flex items-center justify-center gap-2 rounded-xl bg-violet-600 px-4 py-2 text-xs font-bold text-white shadow-md shadow-violet-200 hover:bg-violet-700 hover:scale-[1.02] active:scale-[0.98] transition-all cursor-pointer"
        >
          🖨️ Export / Print Report
        </button>
      </div>

      {/* Official Audit Document Container */}
      <div className="rounded-3xl border border-neutral-200 bg-white p-8 shadow-sm space-y-8 print:p-0 print:shadow-none print:border-none">
        
        {/* Document Header */}
        <div className="border-b-2 border-neutral-800 pb-6 text-center space-y-2 relative">
          <div className="absolute top-0 left-0 text-neutral-400 font-mono text-[9px] uppercase tracking-wider print:block">
            Internal Audit Document · RegOps AI
          </div>
          <h1 className="text-xl font-extrabold uppercase tracking-wider text-neutral-900">
            Compliance Audit & Readiness Certificate
          </h1>
          <p className="text-sm font-semibold text-neutral-500">
            Prepared under SEBI Securities Operations & Compliance Framework
          </p>
          <div className="text-xs text-neutral-400 font-mono">
            Generated on: {currentDate} · Status: {complianceScore === 100 ? "FULLY COMPLIANT" : "IN PROGRESS"}
          </div>
        </div>

        {/* Circular Context Details */}
        <div className="grid gap-4 md:grid-cols-2 rounded-2xl bg-neutral-50 p-5 text-sm border border-neutral-100 print:bg-white print:border print:p-4">
          <div>
            <span className="font-semibold text-neutral-500 uppercase text-[10px] tracking-wider block">Target Regulatory Act / Circular</span>
            <span className="font-bold text-neutral-800 text-sm mt-0.5 block">{circularName}</span>
          </div>
          <div>
            <span className="font-semibold text-neutral-500 uppercase text-[10px] tracking-wider block">Audited Compliance Intermediary</span>
            <span className="font-bold text-neutral-800 text-sm mt-0.5 block">Registered Stock Broker / Exchange Operator</span>
          </div>
        </div>

        {/* Readiness Dashboard Summary */}
        <div className="grid gap-4 sm:grid-cols-3">
          <div className="rounded-2xl border border-neutral-200 p-4 text-center space-y-1">
            <span className="text-[10px] font-semibold uppercase text-neutral-400 tracking-wider">Overall Compliance</span>
            <div className="text-3xl font-black text-neutral-800">{complianceScore}%</div>
            <div className="w-full bg-neutral-100 rounded-full h-1 mt-1">
              <div className="bg-neutral-800 h-1 rounded-full" style={{ width: `${complianceScore}%` }}></div>
            </div>
          </div>
          <div className="rounded-2xl border border-neutral-200 p-4 text-center space-y-1">
            <span className="text-[10px] font-semibold uppercase text-neutral-400 tracking-wider">Total Requirements</span>
            <div className="text-3xl font-black text-neutral-800">{obligations.length}</div>
            <span className="text-xs text-neutral-500">SEBI Extracted Obligations</span>
          </div>
          <div className="rounded-2xl border border-neutral-200 p-4 text-center space-y-1">
            <span className="text-[10px] font-semibold uppercase text-neutral-400 tracking-wider">Audit Evidence File Trails</span>
            <div className="text-3xl font-black text-neutral-800">{evidence.length}</div>
            <span className="text-xs text-neutral-500">Verified & Logged Logs</span>
          </div>
        </div>

        {/* Detailed Audit Ledger */}
        <div className="space-y-4">
          <h3 className="text-base font-bold text-neutral-900 border-b border-neutral-200 pb-2">
            Section A: Audit Compliance Status Details
          </h3>
          
          {obligations.length === 0 ? (
            <p className="text-sm text-neutral-500 text-center py-6">No compliance obligations parsed yet.</p>
          ) : (
            <div className="divide-y divide-neutral-100">
              {obligations.map((ob, idx) => {
                const met = isMet(ob);
                const evs = getEvidenceForObligation(ob.id);
                return (
                  <div key={ob.id} className="py-4 space-y-2 first:pt-0 last:pb-0">
                    <div className="flex items-start justify-between gap-4">
                      <div className="space-y-1 flex-1">
                        <span className="text-xs font-mono font-bold text-neutral-400">
                          REQ-0{idx + 1} · {ob.intermediary || "All Intermediaries"}
                        </span>
                        <p className="text-sm font-semibold text-neutral-800">{ob.obligationText}</p>
                      </div>
                      <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                        met 
                          ? "bg-emerald-50 text-emerald-700 border border-emerald-200" 
                          : "bg-amber-50 text-amber-700 border border-amber-200"
                      }`}>
                        {met ? "● Covered / Met" : "○ Open / Action Required"}
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center gap-x-6 gap-y-1 text-xs text-neutral-500 pl-4 border-l border-neutral-200">
                      <div>
                        <span className="font-semibold text-neutral-400">Timeline:</span> {ob.deadline || "Immediate"}
                      </div>
                      <div>
                        <span className="font-semibold text-neutral-400">Requirement Type:</span> {ob.evidenceType || "Operational Control"}
                      </div>
                    </div>

                    {/* Evidence verification row */}
                    {evs.length > 0 && (
                      <div className="bg-neutral-50 rounded-xl p-3 text-xs pl-4 border border-neutral-100 space-y-1 print:bg-white">
                        <span className="font-bold text-neutral-500 uppercase text-[9px] tracking-wider block">Verified Audit Evidence Trail</span>
                        {evs.map(e => (
                          <div key={e.id} className="flex justify-between text-neutral-700">
                            <span>📎 {e.description}</span>
                            <span className="font-mono text-neutral-400">{new Date(e.submittedAt).toLocaleDateString()}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Certificate Sign-off Block */}
        <div className="pt-10 border-t border-neutral-200 space-y-8">
          <p className="text-xs text-neutral-500 leading-relaxed max-w-2xl">
            <strong>Officer Compliance Declaration:</strong> I hereby certify that the security operations, compliance, and gap evidence logged above represent a complete and accurate statement of the regulatory audit status in accordance with the corresponding SEBI Circular directives.
          </p>
          
          <div className="grid grid-cols-2 gap-10 pt-4">
            <div className="space-y-4">
              <div className="border-b border-neutral-400 h-10 w-full"></div>
              <div className="text-xs space-y-0.5">
                <p className="font-bold text-neutral-800">Compliance Officer Signature</p>
                <p className="text-neutral-400 font-mono">RegOps Audit System Verification Stamp</p>
              </div>
            </div>

            <div className="space-y-4">
              <div className="border-b border-neutral-400 h-10 w-full flex items-end justify-end">
                <span className="font-mono text-xs text-neutral-600 font-semibold">{currentDate}</span>
              </div>
              <div className="text-xs space-y-0.5 text-right">
                <p className="font-bold text-neutral-800">Verification Date</p>
                <p className="text-neutral-400 font-mono">SEBI Portal Filing Timestamp</p>
              </div>
            </div>
          </div>
        </div>

      </div>
    </div>
  );
}
