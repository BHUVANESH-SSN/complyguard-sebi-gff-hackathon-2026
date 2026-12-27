import { useState, useRef, useEffect } from "react";
import { queryCopilot } from "../../api";

const SUGGESTED_QUERIES = [
  "What are the cybersecurity requirements in this circular?",
  "What backup and redundancy policies are mandated?",
  "What is the timeline/deadline to comply with these rules?",
  "Which entities are affected by this SEBI framework?"
];

export default function SebiCopilot() {
  const [query, setQuery] = useState("");
  const [messages, setMessages] = useState([
    {
      id: "welcome",
      sender: "bot",
      text: "Hello! I am your SEBI Compliance Copilot. I can search through the ingested regulatory circulars in real-time using local vector embeddings and answer compliance queries. How can I help you today?",
      sources: []
    }
  ]);
  const [loading, setLoading] = useState(false);
  const [lastProvider, setLastProvider] = useState(null);
  const [lastLocalOnly, setLastLocalOnly] = useState(null);
  const chatEndRef = useRef(null);

  const scrollToBottom = () => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, loading]);

  const handleSend = async (textToSend) => {
    const text = textToSend || query;
    if (!text.trim()) return;

    setQuery("");
    // Add user message
    const userMsgId = Date.now().toString();
    setMessages(prev => [
      ...prev,
      { id: userMsgId, sender: "user", text: text }
    ]);

    setLoading(true);

    try {
      const response = await queryCopilot(text);
      if (response.provider) setLastProvider(response.provider);
      if (typeof response.local_only === "boolean") setLastLocalOnly(response.local_only);
      setMessages(prev => [
        ...prev,
        {
          id: (Date.now() + 1).toString(),
          sender: "bot",
          text: response.answer,
          sources: response.sources || [],
          provider: response.provider || null
        }
      ]);
    } catch (err) {
      console.error("Copilot query failed:", err);
      setMessages(prev => [
        ...prev,
        {
          id: (Date.now() + 1).toString(),
          sender: "bot",
          text: "I encountered an error querying the backend. Please verify the API service and configured LLM provider.",
          sources: []
        }
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex flex-col h-[650px] rounded-3xl border border-neutral-200 bg-white shadow-sm overflow-hidden flex-1">
      {/* Copilot Header */}
      <div className="bg-gradient-to-r from-violet-700 to-indigo-800 p-5 text-white flex items-center justify-between shadow-sm">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-white/20 text-lg font-bold backdrop-blur-md">
            🤖
          </div>
          <div>
            <h3 className="font-extrabold text-sm tracking-tight leading-none">RegOps Copilot</h3>
            <span className="text-[10px] text-violet-200 font-mono mt-1 inline-block">
              RAG Engine · {lastProvider || "Qdrant + Configured LLM"}
            </span>
          </div>
        </div>
        <div className={`flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[10px] font-mono ${
          lastLocalOnly || (lastProvider && lastProvider.startsWith("local:"))
            ? "bg-emerald-500/20 border-emerald-400/30 text-emerald-300"
            : "bg-amber-500/20 border-amber-300/30 text-amber-200"
        }`}>
          <span className={`h-1.5 w-1.5 rounded-full animate-pulse ${
            lastLocalOnly || (lastProvider && lastProvider.startsWith("local:")) ? "bg-emerald-400" : "bg-amber-300"
          }`} />
          {lastLocalOnly || (lastProvider && lastProvider.startsWith("local:"))
            ? "Local Inference"
            : lastProvider && lastProvider.startsWith("cloud:")
              ? "Cloud LLM Mode"
              : "Hybrid Mode"}
        </div>
      </div>

      {/* Messages area */}
      <div className="flex-1 overflow-y-auto p-5 space-y-4 bg-neutral-50/50">
        {messages.map(msg => (
          <div key={msg.id} className={`flex flex-col ${msg.sender === "user" ? "items-end" : "items-start"}`}>
            {/* Bubble */}
            <div className={`max-w-[80%] rounded-2xl p-4 text-sm leading-relaxed shadow-xs ${
              msg.sender === "user" 
                ? "bg-violet-600 text-white rounded-br-none" 
                : "bg-white text-neutral-800 border border-neutral-200/80 rounded-bl-none"
            }`}>
              {msg.text}
            </div>

            {/* Citations / Sources for bot replies */}
            {msg.sender === "bot" && msg.sources && msg.sources.length > 0 && (
              <div className="mt-2 w-[80%] space-y-1.5">
                <span className="text-[10px] font-bold text-neutral-400 uppercase tracking-wider pl-1">
                  📚 Grounded Sources ({msg.sources.length} matching clauses)
                </span>
                <div className="grid gap-2">
                  {msg.sources.map(src => (
                    <div key={src.index} className="rounded-xl border border-neutral-200 bg-white p-3 text-[11px] text-neutral-600 space-y-1 shadow-2xs">
                      <div className="flex items-center justify-between text-neutral-400 font-semibold uppercase text-[9px]">
                        <span>Source [{src.index}] · {src.circular_id}</span>
                        <span className="text-violet-600">{(src.score * 100).toFixed(1)}% match</span>
                      </div>
                      <p className="italic text-neutral-700 font-medium">"{src.text}"</p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        ))}

        {loading && (
          <div className="flex items-start gap-3">
            <div className="bg-white border border-neutral-200 rounded-2xl p-4 text-xs text-neutral-500 flex items-center gap-2">
              <span className="flex h-2 w-2 rounded-full bg-violet-600 animate-bounce [animation-delay:-0.3s]"></span>
              <span className="flex h-2 w-2 rounded-full bg-violet-600 animate-bounce [animation-delay:-0.15s]"></span>
              <span className="flex h-2 w-2 rounded-full bg-violet-600 animate-bounce"></span>
              Copilot is searching vectors and drafting compliance advice...
            </div>
          </div>
        )}

        <div ref={chatEndRef} />
      </div>

      {/* Suggested prompts (shown if conversation is short) */}
      {messages.length <= 2 && (
        <div className="p-4 border-t border-neutral-100 bg-white space-y-2">
          <span className="text-[10px] font-bold text-neutral-400 uppercase tracking-wider block mb-1">
            Suggested Queries
          </span>
          <div className="flex flex-wrap gap-2">
            {SUGGESTED_QUERIES.map(q => (
              <button
                key={q}
                onClick={() => handleSend(q)}
                disabled={loading}
                className="text-xs text-neutral-600 bg-neutral-100 hover:bg-violet-50 hover:text-violet-700 border border-neutral-200 rounded-xl px-3 py-1.5 transition-all text-left cursor-pointer disabled:opacity-50"
              >
                💡 {q}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Input Form */}
      <form 
        onSubmit={(e) => { e.preventDefault(); handleSend(); }} 
        className="p-4 border-t border-neutral-200 bg-white flex items-center gap-3"
      >
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Ask Copilot about cybersecurity backup rules, compliance timelines..."
          disabled={loading}
          className="flex-1 bg-neutral-50 border border-neutral-200 rounded-xl px-4 py-2.5 text-sm focus:outline-none focus:border-violet-600 focus:bg-white disabled:opacity-50"
        />
        <button
          type="submit"
          disabled={loading || !query.trim()}
          className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-violet-600 text-white hover:bg-violet-700 active:scale-95 transition-all disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
        >
          ➔
        </button>
      </form>
    </div>
  );
}
