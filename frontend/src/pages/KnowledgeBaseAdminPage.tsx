import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  BookOpen,
  Database,
  Globe,
  Lock,
  RefreshCw,
  Search,
  Trash2,
  Upload,
} from 'lucide-react';

import { Button, Card, EmptyState, SkeletonBlock, StatusPill } from '@/components/ui/Primitives';
import { ApiError, api } from '@/services/apiClient';
import { useAppStore } from '@/stores/appStore';
import type { KnowledgeSearchHit } from '@/types/api';

const CATEGORIES = [
  'aqi_standards',
  'health_guidance',
  'government_policy',
  'satellite_documentation',
  'research_paper',
  'platform_documentation',
];

export const KnowledgeBaseAdminPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { user } = useAppStore();
  const isAuthorized = user && ['administrator', 'environmental_analyst'].includes(user.role);

  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [title, setTitle] = useState('');
  const [organization, setOrganization] = useState('');
  const [pubDate, setPubDate] = useState('');
  const [sourceUrl, setSourceUrl] = useState('');
  const [jurisdiction, setJurisdiction] = useState('India');
  const [category, setCategory] = useState('research_paper');
  const [notice, setNotice] = useState<string | null>(null);

  const [searchQuery, setSearchQuery] = useState('What are WHO 2021 guideline limits for NO2 and PM2.5?');
  const [searchCategory, setSearchCategory] = useState('');
  const [searchJurisdiction, setSearchJurisdiction] = useState('');
  const [searchHits, setSearchHits] = useState<KnowledgeSearchHit[]>([]);

  const { data: docsData, isLoading } = useQuery({
    queryKey: ['knowledge-documents'],
    queryFn: () => api.listKnowledgeDocuments(),
    enabled: Boolean(isAuthorized),
  });

  const uploadMutation = useMutation({
    mutationFn: () => {
      const form = new FormData();
      if (uploadFile) form.append('file', uploadFile);
      if (sourceUrl) form.append('source_url', sourceUrl);
      if (title) form.append('title', title);
      form.append('organization', organization || 'Uploaded Environmental Reference');
      if (pubDate) form.append('publication_date', pubDate);
      form.append('jurisdiction', jurisdiction);
      form.append('category', category);
      return api.uploadKnowledgeDocument(form);
    },
    onSuccess: (doc) => {
      setNotice(`Indexed "${doc.title}" (${doc.chunk_count} chunks).`);
      setUploadFile(null);
      setTitle('');
      setSourceUrl('');
      queryClient.invalidateQueries({ queryKey: ['knowledge-documents'] });
    },
    onError: (err) => setNotice(err instanceof ApiError ? err.message : 'Document ingestion failed.'),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => api.deleteKnowledgeDocument(id),
    onSuccess: () => {
      setNotice('Document removed from SQL metadata and ChromaDB vector store.');
      queryClient.invalidateQueries({ queryKey: ['knowledge-documents'] });
    },
  });

  const reindexMutation = useMutation({
    mutationFn: (docId?: number) => api.reindexKnowledgeBase(docId),
    onSuccess: (res) => {
      setNotice(`Re-indexed ${String(res.reindexed_documents ?? 0)} documents (${String(res.total_chunks ?? 0)} chunks).`);
      queryClient.invalidateQueries({ queryKey: ['knowledge-documents'] });
    },
  });

  const searchMutation = useMutation({
    mutationFn: () =>
      api.searchKnowledgeBase({
        query: searchQuery,
        top_k: 5,
        category: searchCategory || undefined,
        jurisdiction: searchJurisdiction || undefined,
      }),
    onSuccess: (res) => setSearchHits(res.hits),
    onError: (err) => setNotice(err instanceof ApiError ? err.message : 'Retrieval test failed.'),
  });

  if (!isAuthorized) {
    return (
      <EmptyState
        title="Administrator or Environmental Analyst Role Required"
        description="Knowledge Base document ingestion, deletion, and vector re-indexing are restricted to authorized Administrator and Environmental Analyst accounts."
        icon={<Lock className="h-4 w-4" />}
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="font-display text-xl sm:text-2xl font-semibold text-ink flex items-center gap-2">
            <BookOpen className="h-5 w-5 text-accent shrink-0" /> RAG Knowledge Base Administration
          </h1>
          <p className="mt-1 text-xs text-muted">
            Manage verified environmental documents indexed in ChromaDB + BM25 hybrid retrieval with SSRF, upload
            validation, duplicate detection, and prompt-injection safeguards.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {docsData && (
            <StatusPill
              status="available"
              label={`${docsData.vector_backend} · ${docsData.embedding_model.split(':').pop()}`}
            />
          )}
          <Button
            size="sm"
            variant="secondary"
            disabled={reindexMutation.isPending}
            onClick={() => reindexMutation.mutate(undefined)}
          >
            <RefreshCw className="h-3.5 w-3.5" /> Re-index All
          </Button>
        </div>
      </div>

      {notice && (
        <Card className="border-emerald-200 bg-emerald-50/70 p-3 text-xs text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200">
          {notice}
        </Card>
      )}

      {/* Upload & URL Ingestion Form */}
      <Card className="p-4 space-y-3">
        <h2 className="font-display text-sm font-semibold text-ink flex items-center gap-1.5">
          <Upload className="h-4 w-4 text-accent" /> Ingest Document (PDF / TXT / Markdown or Approved Public URL)
        </h2>
        <div className="grid gap-3 sm:grid-cols-2 md:grid-cols-3 text-xs">
          <input
            type="text"
            placeholder="Document Title (optional for MD)"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className="h-8 rounded-md border border-border bg-surface px-2.5 text-ink"
          />
          <input
            type="text"
            placeholder="Publishing Organization (e.g. WHO, CPCB)"
            value={organization}
            onChange={(e) => setOrganization(e.target.value)}
            className="h-8 rounded-md border border-border bg-surface px-2.5 text-ink"
          />
          <input
            type="date"
            value={pubDate}
            onChange={(e) => setPubDate(e.target.value)}
            className="h-8 rounded-md border border-border bg-surface px-2.5 text-ink"
          />
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="h-8 rounded-md border border-border bg-surface px-2 text-ink"
          >
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c.replace(/_/g, ' ')}
              </option>
            ))}
          </select>
          <input
            type="text"
            placeholder="Jurisdiction (Global, India, Delhi NCR, Bhopal)"
            value={jurisdiction}
            onChange={(e) => setJurisdiction(e.target.value)}
            className="h-8 rounded-md border border-border bg-surface px-2.5 text-ink"
          />
          <div className="flex items-center gap-2">
            <Globe className="h-3.5 w-3.5 text-muted shrink-0" />
            <input
              type="url"
              placeholder="Approved public https:// URL (optional)"
              value={sourceUrl}
              onChange={(e) => setSourceUrl(e.target.value)}
              className="h-8 w-full rounded-md border border-border bg-surface px-2.5 text-ink"
            />
          </div>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
          <input
            type="file"
            accept=".pdf,.txt,.md,.markdown"
            onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
            className="w-full sm:w-auto max-w-full text-xs text-muted"
          />
          <Button
            size="sm"
            disabled={uploadMutation.isPending || (!uploadFile && !sourceUrl.trim())}
            onClick={() => uploadMutation.mutate()}
          >
            <Upload className="h-3.5 w-3.5" /> {uploadMutation.isPending ? 'Indexing...' : 'Ingest & Index'}
          </Button>
        </div>
      </Card>

      {/* Indexed Document Table */}
      <Card className="p-4">
        <h2 className="font-display text-sm font-semibold text-ink mb-3 flex items-center gap-1.5">
          <Database className="h-4 w-4 text-accent" /> Indexed Environmental Knowledge Corpus ({docsData?.total ?? 0})
        </h2>
        {isLoading ? (
          <SkeletonBlock className="h-36" />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="border-b border-border text-muted">
                <tr>
                  <th className="py-2 pr-3">Title & Organization</th>
                  <th className="py-2 px-3">Category</th>
                  <th className="py-2 px-3">Jurisdiction</th>
                  <th className="py-2 px-3">Pub Date</th>
                  <th className="py-2 px-3">Chunks</th>
                  <th className="py-2 px-3">Status</th>
                  <th className="py-2 pl-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {(docsData?.items || []).map((doc) => (
                  <tr key={doc.id}>
                    <td className="py-2.5 pr-3">
                      <p className="font-semibold text-ink">{doc.title}</p>
                      <p className="text-[11px] text-muted">{doc.organization}</p>
                    </td>
                    <td className="py-2.5 px-3 text-muted">{doc.category.replace(/_/g, ' ')}</td>
                    <td className="py-2.5 px-3 text-muted">{doc.jurisdiction}</td>
                    <td className="py-2.5 px-3 text-muted">{doc.publication_date || '—'}</td>
                    <td className="py-2.5 px-3 tabular-nums font-medium text-ink">{doc.chunk_count}</td>
                    <td className="py-2.5 px-3">
                      <StatusPill status={doc.status === 'indexed' ? 'available' : 'pending'} label={doc.status} />
                    </td>
                    <td className="py-2.5 pl-3 text-right space-x-1">
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => reindexMutation.mutate(doc.id)}
                        aria-label={`Reindex ${doc.title}`}
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => deleteMutation.mutate(doc.id)}
                        aria-label={`Delete ${doc.title}`}
                      >
                        <Trash2 className="h-3.5 w-3.5 text-red-700" />
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Hybrid Retrieval Testing & Citation Preview */}
      <Card className="p-4 space-y-3">
        <h2 className="font-display text-sm font-semibold text-ink flex items-center gap-1.5">
          <Search className="h-4 w-4 text-accent" /> Hybrid Retrieval Testing (ChromaDB Semantic + BM25 RRF)
        </h2>
        <div className="flex flex-wrap gap-2 text-xs">
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Test retrieval query..."
            className="h-8 w-full sm:flex-1 sm:min-w-[220px] min-w-0 rounded-md border border-border bg-surface px-2.5 text-ink"
          />
          <select
            value={searchCategory}
            onChange={(e) => setSearchCategory(e.target.value)}
            className="h-8 w-full sm:w-auto rounded-md border border-border bg-surface px-2 text-ink"
          >
            <option value="">All Categories</option>
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {c.replace(/_/g, ' ')}
              </option>
            ))}
          </select>
          <input
            type="text"
            value={searchJurisdiction}
            onChange={(e) => setSearchJurisdiction(e.target.value)}
            placeholder="Jurisdiction filter"
            className="h-8 w-full sm:w-36 rounded-md border border-border bg-surface px-2.5 text-ink"
          />
          <Button size="sm" disabled={searchMutation.isPending} onClick={() => searchMutation.mutate()}>
            <Search className="h-3.5 w-3.5" /> Test Search
          </Button>
        </div>

        {searchHits.length > 0 && (
          <div className="space-y-2 pt-2">
            {searchHits.map((hit, idx) => (
              <div key={hit.chunk_id} className="rounded-md border border-border bg-surface-subtle/50 p-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="font-semibold text-ink">
                    [{idx + 1}] {hit.document_title} — <span className="font-normal text-muted">{hit.organization}</span>
                  </p>
                  <div className="flex items-center gap-1.5">
                    <StatusPill status="available" label={`${hit.retrieval_method} (${hit.score})`} />
                    <StatusPill status="pending" label={hit.jurisdiction} />
                  </div>
                </div>
                <p className="mt-1 text-[11px] text-muted">
                  Section: {hit.section_heading || 'General'} {hit.page_number ? `· Page ${hit.page_number}` : ''}
                </p>
                <p className="mt-1.5 text-ink leading-relaxed">{hit.text}</p>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
};
