const STEPS = [
  { id: "landing", label: "Overview" },
  { id: "upload", label: "Upload" },
  { id: "review", label: "Review Workspace" },
  { id: "obligations", label: "Obligations" },
  { id: "dashboard", label: "Gap Dashboard" },
  { id: "report", label: "SEBI Report" },
  { id: "copilot", label: "SEBI Copilot" },
  { id: "audit", label: "Audit Trail" },
];

export default function Nav({ view, setView, unlocked }) {
  return (
    <header className="sticky top-0 z-50 bg-white/80 backdrop-blur-md border-b border-neutral-200/60 shadow-xs">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-3.5">
        <button
          onClick={() => unlocked.includes("landing") && setView("landing")}
          className="flex items-center gap-2.5 group cursor-pointer"
        >
          <div className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-violet-600 to-indigo-800 text-xs font-bold text-white shadow-md shadow-violet-200 group-hover:scale-105 transition-transform duration-200">
            ◆
          </div>
          <span className="text-[15px] font-bold tracking-tight text-neutral-900 group-hover:text-violet-700 transition-colors duration-200">
            RegOps AI
          </span>
        </button>
        <div className="flex items-center gap-4 font-mono text-xs text-neutral-400">
          <span className="hidden sm:inline font-semibold">SEBI x RegOps Copilot</span>
          <span className="rounded-full bg-violet-100/50 border border-violet-200/50 px-2.5 py-0.5 font-mono text-[10px] font-bold text-violet-700">
            PROTOTYPE v2.0
          </span>
        </div>
      </div>
      <div className="border-t border-neutral-100 bg-white/30">
        <nav className="mx-auto flex max-w-6xl items-center gap-6 overflow-x-auto px-6">
          {STEPS.map((step) => {
            const isUnlocked = unlocked.includes(step.id);
            const isActive = view === step.id;
            return (
              <button
                key={step.id}
                disabled={!isUnlocked}
                onClick={() => setView(step.id)}
                className={`whitespace-nowrap border-b-2 py-3 text-xs font-bold tracking-wide uppercase transition-all duration-200 ${isActive
                    ? "border-violet-600 text-violet-700"
                    : isUnlocked
                      ? "border-transparent text-neutral-400 hover:text-neutral-900 hover:border-neutral-300 cursor-pointer"
                      : "cursor-not-allowed border-transparent text-neutral-300"
                  }`}
              >
                {step.label}
              </button>
            );
          })}
        </nav>
      </div>
    </header>
  );
}
