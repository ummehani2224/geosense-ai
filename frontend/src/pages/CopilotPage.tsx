import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  BookOpen,
  Bot,
  Check,
  Copy,
  Download,
  ExternalLink,
  MessageSquarePlus,
  Send,
  X,
} from 'lucide-react';

import { Button, Card, StatusPill } from '@/components/ui/Primitives';
import { ApiError, api } from '@/services/apiClient';
import { useAppStore } from '@/stores/appStore';

interface ChatTurn {
  role: 'user' | 'assistant';
  content: string;
  route_type?: string | null;
  citations?: Array<Record<string, unknown>>;
  tools_used?: string[];
  status?: string;
}

const SUGGESTED_PROMPTS = [
  'What will the AQI be in Bhopal over the next 10 days?',
  'Which day is predicted to have the highest pollution?',
  'What precautions should sensitive individuals take?',
  'What is the difference between satellite NO₂ and ground-level NO₂?',
  'What actions should the municipal corporation prioritize?',
  'What do WHO guidelines and CPCB standards recommend for NO₂ and PM2.5?',
];

export const CopilotPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { selectedCityId, pollutant } = useAppStore();
  const [input, setInput] = useState('');
  const [conversationId, setConversationId] = useState<number | undefined>(undefined);
  const [includeHealth, setIncludeHealth] = useState(false);
  const [messages, setMessages] = useState<ChatTurn[]>([]);
  const [drawerCitation, setDrawerCitation] = useState<Record<string, unknown> | null>(null);
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null);

  const { data: configStatus } = useQuery({
    queryKey: ['config-status'],
    queryFn: api.getConfigurationStatus,
  });

  const { data: convoList } = useQuery({
    queryKey: ['copilot-conversations'],
    queryFn: api.listCopilotConversations,
  });

  const groqState = configStatus?.services?.geosense_copilot_groq?.status || 'not_configured';

  const loadConvoMutation = useMutation({
    mutationFn: (id: number) => api.getCopilotConversation(id),
    onSuccess: (res) => {
      setConversationId(res.conversation.id);
      setMessages(
        res.messages.map((m) => ({
          role: m.role,
          content: m.content,
          route_type: m.route_type,
          citations: m.citations,
          tools_used: m.tools_used,
          status: m.status,
        }))
      );
    },
  });

  const sendMutation = useMutation({
    mutationFn: (text: string) =>
      api.chatRagCopilot({
        message: text,
        city_id: selectedCityId,
        pollutant,
        conversation_id: conversationId,
        include_health_context: includeHealth,
      }),
    onSuccess: (res) => {
      setConversationId(res.conversation_id);
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: res.reply,
          route_type: res.route_type,
          citations: res.citations,
          tools_used: res.tools_used,
          status: res.status,
        },
      ]);
      queryClient.invalidateQueries({ queryKey: ['copilot-conversations'] });
    },
    onError: (err) => {
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: err instanceof ApiError ? err.message : 'Unable to reach GeoSense Copilot endpoint.',
          status: 'temporarily_unavailable',
        },
      ]);
    },
  });

  const handleSend = (text?: string) => {
    const msg = (text ?? input).trim();
    if (!msg || sendMutation.isPending) return;
    setMessages((prev) => [...prev, { role: 'user', content: msg }]);
    setInput('');
    sendMutation.mutate(msg);
  };

  const handleCopy = async (content: string, idx: number) => {
    try {
      await navigator.clipboard.writeText(content);
      setCopiedIdx(idx);
      setTimeout(() => setCopiedIdx(null), 1500);
    } catch {
      // clipboard unavailable in non-secure test contexts
    }
  };

  const handleExportConversation = () => {
    const payload = {
      exported_at: new Date().toISOString(),
      conversation_id: conversationId ?? null,
      messages,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `geosense_copilot_conversation_${conversationId || 'draft'}.json`;
    a.click();
    window.URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-xl sm:text-2xl font-semibold text-ink flex items-center gap-2">
            <Bot className="h-5 w-5 text-accent shrink-0" /> GeoSense Copilot (RAG & Forecast Intelligence)
          </h1>
          <p className="mt-1 text-xs text-muted">
            Query-routed assistant grounded in persisted observations, validated 10-day ML forecasts, PostGIS hotspots,
            and ChromaDB + BM25 verified environmental documents.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <StatusPill
            status={groqState}
            label={groqState === 'configured' ? 'Groq LLM Configured' : 'AI Synthesis Unavailable (No Key)'}
          />
          {messages.length > 0 && (
            <Button size="sm" variant="secondary" onClick={handleExportConversation}>
              <Download className="h-3.5 w-3.5" /> Export
            </Button>
          )}
        </div>
      </div>

      {groqState !== 'configured' && (
        <Card className="border-amber-200 bg-amber-50/70 p-3.5 text-xs text-amber-900 dark:border-amber-900/60 dark:bg-amber-950/40 dark:text-amber-200">
          <p className="font-semibold">AI Service Unavailable Mode (No GROQ_API_KEY Configured)</p>
          <p className="mt-0.5">
            GeoSense Copilot will never fabricate conversational answers when <code className="font-mono">GROQ_API_KEY</code>{' '}
            is unset. It continues to route your question to verified database statistics, 10-day forecasts, and hybrid
            RAG source citations.
          </p>
        </Card>
      )}

      <div className="grid gap-4 lg:grid-cols-4">
        {/* Conversation History Sidebar */}
        <Card className="p-3 lg:col-span-1 flex flex-col h-auto max-h-52 lg:h-[580px] lg:max-h-none">
          <Button
            size="sm"
            variant="secondary"
            className="w-full mb-3"
            onClick={() => {
              setConversationId(undefined);
              setMessages([]);
            }}
          >
            <MessageSquarePlus className="h-3.5 w-3.5" /> New Session
          </Button>
          <p className="text-[11px] font-semibold text-muted uppercase tracking-wide mb-2">Recent Conversations</p>
          <div className="flex-1 overflow-y-auto space-y-1.5">
            {(convoList?.items || []).map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => loadConvoMutation.mutate(c.id)}
                className={`w-full text-left rounded-md border px-2.5 py-2 text-xs transition-colors ${
                  conversationId === c.id
                    ? 'border-accent bg-accent/10 text-ink'
                    : 'border-border bg-surface-subtle/40 text-muted hover:text-ink'
                }`}
              >
                <p className="font-medium truncate text-ink">{c.title}</p>
                <p className="text-[10px] text-muted mt-0.5">{c.message_count} messages</p>
              </button>
            ))}
          </div>
        </Card>

        {/* Main Chat Pane */}
        <Card className="lg:col-span-3 flex flex-col h-[68vh] min-h-[420px] lg:h-[580px] min-w-0">
          <div className="flex-1 overflow-y-auto p-3 sm:p-4 space-y-4">
            {messages.length === 0 ? (
              <div className="py-6 text-center space-y-4">
                <p className="text-sm font-medium text-ink">
                  Ask about 10-day forecasts, sensitive health precautions, municipal mitigation priorities, or WHO/CPCB standards.
                </p>
                <div className="grid gap-2 sm:grid-cols-2 max-w-2xl mx-auto">
                  {SUGGESTED_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => handleSend(prompt)}
                      className="rounded-md border border-border bg-surface-subtle/60 px-3 py-2 text-left text-xs text-ink hover:border-accent transition-colors"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((m, idx) => (
                <div key={idx} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                  <div
                    className={`max-w-[92%] sm:max-w-[85%] rounded-lg px-3.5 sm:px-4 py-3 text-xs leading-relaxed whitespace-pre-wrap break-words ${
                      m.role === 'user'
                        ? 'bg-accent text-white'
                        : 'border border-border bg-surface-subtle/60 text-ink'
                    }`}
                  >
                    {m.role === 'assistant' && m.route_type && (
                      <div className="mb-2 flex items-center justify-between gap-2">
                        <StatusPill status="available" label={`Route: ${m.route_type.replace(/_/g, ' ')}`} />
                        <button
                          type="button"
                          onClick={() => handleCopy(m.content, idx)}
                          aria-label="Copy response"
                          className="inline-flex items-center gap-1 text-[11px] text-muted hover:text-ink"
                        >
                          {copiedIdx === idx ? <Check className="h-3 w-3 text-emerald-700" /> : <Copy className="h-3 w-3" />}
                          {copiedIdx === idx ? 'Copied' : 'Copy'}
                        </button>
                      </div>
                    )}
                    <p>{m.content}</p>
                    {m.citations && m.citations.length > 0 && (
                      <div className="mt-3 border-t border-border/70 pt-2">
                        <p className="text-[11px] font-semibold text-ink mb-1.5 flex items-center gap-1">
                          <BookOpen className="h-3 w-3 text-accent" /> Clickable Source Citations
                        </p>
                        <div className="flex flex-wrap gap-1.5">
                          {m.citations.map((c, ci) => (
                            <button
                              key={ci}
                              type="button"
                              onClick={() => setDrawerCitation(c)}
                              className="inline-flex items-center gap-1 rounded border border-accent/30 bg-surface px-2 py-1 text-[11px] text-accent hover:bg-accent/10 transition-colors"
                            >
                              [{String(c.citation_number ?? ci + 1)}] {String(c.document_title || c.source || 'Source').slice(0, 42)}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSend();
            }}
            className="border-t border-border p-3 space-y-2"
          >
            <label className="inline-flex items-center gap-2 text-[11px] text-muted">
              <input
                type="checkbox"
                checked={includeHealth}
                onChange={(e) => setIncludeHealth(e.target.checked)}
              />
              Authorize generalized non-PII health preferences for this question (only if consent saved)
            </label>
            <div className="flex items-center gap-2">
              <input
                type="text"
                aria-label="Ask GeoSense Copilot"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Ask about 10-day AQI, highest pollution day, precautions, WHO/CPCB standards, or action plans..."
                className="h-9 min-w-0 flex-1 rounded-md border border-border bg-surface px-3 text-xs text-ink focus:outline-none focus:ring-2 focus:ring-accent/30"
              />
              <Button type="submit" size="sm" className="shrink-0" disabled={sendMutation.isPending || !input.trim()}>
                <Send className="h-3.5 w-3.5" /> {sendMutation.isPending ? 'Routing...' : 'Send'}
              </Button>
            </div>
          </form>
        </Card>
      </div>

      {/* Source Citation Drawer Modal */}
      {drawerCitation && (
        <div
          className="fixed inset-0 z-50 flex justify-end bg-black/35 backdrop-blur-[1px]"
          role="dialog"
          aria-label="Source Citation Drawer"
        >
          <div className="w-full max-w-md bg-surface h-full border-l border-border p-5 overflow-y-auto shadow-xl flex flex-col justify-between">
            <div className="space-y-4">
              <div className="flex items-start justify-between gap-2 border-b border-border pb-3">
                <div>
                  <StatusPill status="available" label={String(drawerCitation.category || 'Reference')} />
                  <h3 className="mt-1.5 font-display text-base font-semibold text-ink">
                    {String(drawerCitation.document_title || drawerCitation.source || 'Environmental Source')}
                  </h3>
                </div>
                <button
                  type="button"
                  onClick={() => setDrawerCitation(null)}
                  aria-label="Close source drawer"
                  className="rounded p-1 text-muted hover:bg-surface-subtle hover:text-ink"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              <div className="grid grid-cols-2 gap-2.5 text-xs">
                <div className="rounded bg-surface-subtle p-2.5">
                  <p className="text-[10px] text-muted">Organization</p>
                  <p className="font-medium text-ink">{String(drawerCitation.organization || 'Unknown')}</p>
                </div>
                <div className="rounded bg-surface-subtle p-2.5">
                  <p className="text-[10px] text-muted">Jurisdiction</p>
                  <p className="font-medium text-ink">{String(drawerCitation.jurisdiction || 'Global')}</p>
                </div>
                <div className="rounded bg-surface-subtle p-2.5">
                  <p className="text-[10px] text-muted">Publication Date</p>
                  <p className="font-medium text-ink">{String(drawerCitation.publication_date || 'N/A')}</p>
                </div>
                <div className="rounded bg-surface-subtle p-2.5">
                  <p className="text-[10px] text-muted">Page / Section</p>
                  <p className="font-medium text-ink">
                    {drawerCitation.page_number ? `Page ${String(drawerCitation.page_number)}` : String(drawerCitation.section_heading || 'General')}
                  </p>
                </div>
              </div>

              {Boolean(drawerCitation.source_url) && (
                <div className="text-xs">
                  <p className="text-[11px] font-semibold text-muted mb-1">Official Source URL</p>
                  <a
                    href={String(drawerCitation.source_url)}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-accent underline break-all"
                  >
                    {String(drawerCitation.source_url)} <ExternalLink className="h-3 w-3 shrink-0" />
                  </a>
                </div>
              )}

              {Boolean(drawerCitation.snippet) && (
                <div className="text-xs">
                  <p className="text-[11px] font-semibold text-muted mb-1">Retrieved Reference Excerpt</p>
                  <div className="rounded-md border border-border bg-surface-subtle/60 p-3 text-ink leading-relaxed">
                    {String(drawerCitation.snippet)}
                  </div>
                </div>
              )}
            </div>

            <Button variant="secondary" size="sm" onClick={() => setDrawerCitation(null)} className="mt-4 w-full">
              Close Source Drawer
            </Button>
          </div>
        </div>
      )}
    </div>
  );
};
