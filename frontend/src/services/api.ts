import type {
  AiAnalysis,
  AiConfigUpdatePayload,
  AiStatus,
  AppSettingsResponse,
  BackupFile,
  BackupRestoreResponse,
  BuyerDetail,
  BuyerDirectoryItem,
  CalendarEvent,
  DashboardSummary,
  DocumentDetail,
  DocumentSummary,
  FeedbackType,
  FinancialEstimate,
  FinancialEstimateUpdatePayload,
  KeywordCategory,
  KeywordExclusion,
  KeywordItem,
  MarketIntelligenceResponse,
  NotificationItem,
  NotificationPreferences,
  OpportunityDetail,
  OpportunitySummary,
  PaginatedOpportunities,
  PersonalNote,
  ProfileScenarioSimulation,
  ProposalDraft,
  ProposalGeneratePayload,
  ProposalUpdatePayload,
  ReanalyzeResponse,
  ResaleQuote,
  ResaleQuoteCreatePayload,
  SavedSearch,
  SchedulerStatus,
  Submission,
  SubmissionCreatePayload,
  SubmissionStage,
  SubmissionUpdatePayload,
  SupplierDetail,
  SupplierDirectoryItem,
  SyncOCPayload,
  SyncOCResponse,
  SyncRun,
  SyncStatusResponse,
  TaskCreatePayload,
  TaskItem,
  TaskUpdatePayload,
  TestConnectionResponse,
  UserFeedback,
  UserProfile,
} from "@/types/api";

async function requestJSON<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!response.ok) {
    let detail = `Error HTTP ${response.status}`;
    try {
      const body = await response.json();
      if (body?.detail) {
        detail = String(body.detail);
      }
    } catch {
      // keep fallback detail
    }
    throw new Error(detail);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const text = await response.text();
  if (!text) {
    return undefined as T;
  }
  return JSON.parse(text) as T;
}

export interface OpportunityQueryParams {
  q?: string;
  mechanism?: string;
  status?: string;
  region_code?: string;
  call_number?: string;
  detail_fetched?: string;
  closing_within_hours?: string;
  budget_min?: string;
  budget_max?: string;
  capital_zero_only?: string | boolean;
  capital_status?: string;
  category?: string;
  eligibility_status?: string;
  modality?: string;
  min_score?: string | number;
  favorites_only?: string | boolean;
  hide_irrelevant?: string | boolean;
  sort_by?: string;
  page?: number;
  page_size?: number;
}

export const api = {
  getHealth: () =>
    requestJSON<{
      status: string;
      database_ok: boolean;
      ticket_configured: boolean;
      timezone: string;
    }>("/api/health"),

  getDashboardSummary: () => requestJSON<DashboardSummary>("/api/dashboard/summary"),

  listOpportunities: (params: OpportunityQueryParams) => {
    const search = new URLSearchParams();
    Object.entries(params).forEach(([key, val]) => {
      if (val !== undefined && val !== null && val !== "" && val !== false) {
        search.set(key, String(val));
      }
    });
    return requestJSON<PaginatedOpportunities>(`/api/opportunities?${search.toString()}`);
  },

  getOpportunity: (id: number | string) =>
    requestJSON<OpportunityDetail>(`/api/opportunities/${id}`),

  enrichOpportunity: (id: number | string) =>
    requestJSON<OpportunityDetail>(`/api/opportunities/${id}/enrich`, {
      method: "POST",
    }),

  reanalyzeOpportunities: () =>
    requestJSON<ReanalyzeResponse>("/api/analysis/reanalyze", {
      method: "POST",
    }),

  testConnections: () =>
    requestJSON<TestConnectionResponse>("/api/integrations/test-connection", {
      method: "POST",
    }),

  runSync: (body: {
    source: "all" | "compra_agil" | "licitaciones";
    max_pages?: number;
    enrich_limit?: number;
    region?: number | null;
  }) =>
    requestJSON<SyncRun>("/api/sync/run", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  getSyncStatus: () => requestJSON<SyncStatusResponse>("/api/sync/status"),

  getProfile: () => requestJSON<UserProfile>("/api/profile"),

  updateProfile: (profile: UserProfile) =>
    requestJSON<UserProfile>("/api/profile", {
      method: "PUT",
      body: JSON.stringify(profile),
    }),

  simulateProfileScenarios: () =>
    requestJSON<ProfileScenarioSimulation[]>("/api/profile/simulate", {
      method: "POST",
    }),

  getSettings: () => requestJSON<AppSettingsResponse>("/api/settings"),

  updateSettings: (payload: {
    daily_request_budget: number;
    manual_request_reserve: number;
    sync_compra_agil_minutes: number;
    sync_licitaciones_minutes: number;
    honorarios_retention_rates: Record<string, string>;
  }) =>
    requestJSON<AppSettingsResponse>("/api/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  // Keywords & Exclusions
  listKeywordCategories: () => requestJSON<KeywordCategory[]>("/api/keywords/categories"),

  createKeyword: (payload: {
    category_id: number;
    term: string;
    concept_group?: string;
    match_mode?: string;
    weight?: number;
  }) =>
    requestJSON<KeywordItem>("/api/keywords", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateKeyword: (
    id: number,
    payload: {
      term?: string;
      concept_group?: string;
      match_mode?: string;
      weight?: number;
      is_active?: boolean;
    }
  ) =>
    requestJSON<KeywordItem>(`/api/keywords/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  deleteKeyword: (id: number) =>
    requestJSON<void>(`/api/keywords/${id}`, {
      method: "DELETE",
    }),

  listKeywordExclusions: () => requestJSON<KeywordExclusion[]>("/api/keywords/exclusions"),

  createKeywordExclusion: (payload: {
    term: string;
    reason?: string;
    is_contextual?: boolean;
    override_categories?: string[];
  }) =>
    requestJSON<KeywordExclusion>("/api/keywords/exclusions", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteKeywordExclusion: (id: number) =>
    requestJSON<void>(`/api/keywords/exclusions/${id}`, {
      method: "DELETE",
    }),

  exportKeywords: () => requestJSON<unknown>("/api/keywords/export"),

  importKeywords: (payload: unknown) =>
    requestJSON<{ imported_keywords?: number; imported_exclusions?: number; status?: string }>(
      "/api/keywords/import",
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),

  // Favorites
  listFavorites: async (): Promise<OpportunitySummary[]> => {
    const res = await requestJSON<
      OpportunitySummary[] | { items: OpportunitySummary[] }
    >("/api/favorites");
    return Array.isArray(res) ? res : (res?.items ?? []);
  },

  toggleFavorite: (id: number | string) =>
    requestJSON<{ opportunity_id?: number; is_favorite: boolean }>(
      `/api/favorites/${id}/toggle`,
      { method: "POST" }
    ),

  // Saved Searches
  listSavedSearches: () => requestJSON<SavedSearch[]>("/api/saved-searches"),

  createSavedSearch: (payload: { name: string; filters: Record<string, string> }) =>
    requestJSON<SavedSearch>("/api/saved-searches", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteSavedSearch: (id: number) =>
    requestJSON<void>(`/api/saved-searches/${id}`, {
      method: "DELETE",
    }),

  // Notes, Feedback & Financial Override
  createOpportunityNote: (opportunityId: number | string, content: string) =>
    requestJSON<PersonalNote>(`/api/opportunities/${opportunityId}/notes`, {
      method: "POST",
      body: JSON.stringify({ content }),
    }),

  deleteOpportunityNote: async (opportunityId: number | string, noteId: number) => {
    try {
      return await requestJSON<void>(`/api/opportunities/${opportunityId}/notes/${noteId}`, {
        method: "DELETE",
      });
    } catch {
      return requestJSON<void>(`/api/opportunities/${opportunityId}/notes?note_id=${noteId}`, {
        method: "DELETE",
      });
    }
  },

  submitOpportunityFeedback: (
    opportunityId: number | string,
    payload: { feedback_type: FeedbackType | string; comment?: string }
  ) =>
    requestJSON<UserFeedback>(`/api/opportunities/${opportunityId}/feedback`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  resetFeedbackCalibration: () =>
    requestJSON<{ status?: string; deleted?: number }>("/api/feedback/reset", {
      method: "DELETE",
    }),

  updateFinancialEstimate: (
    opportunityId: number | string,
    payload: FinancialEstimateUpdatePayload
  ) =>
    requestJSON<FinancialEstimate>(`/api/opportunities/${opportunityId}/financial-estimate`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  // --- Hito 3: Submissions & Tasks ---
  listSubmissions: () => requestJSON<Submission[]>("/api/submissions"),

  createSubmission: (payload: SubmissionCreatePayload) =>
    requestJSON<Submission>("/api/submissions", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateSubmission: (id: number, payload: SubmissionUpdatePayload) =>
    requestJSON<Submission>(`/api/submissions/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  changeSubmissionStage: (id: number, payload: { stage: SubmissionStage; comment?: string }) =>
    requestJSON<Submission>(`/api/submissions/${id}/stage`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteSubmission: (id: number) =>
    requestJSON<void>(`/api/submissions/${id}`, {
      method: "DELETE",
    }),

  listTasks: () => requestJSON<TaskItem[]>("/api/tasks"),

  createTask: (payload: TaskCreatePayload) =>
    requestJSON<TaskItem>("/api/tasks", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateTask: (id: number, payload: TaskUpdatePayload) =>
    requestJSON<TaskItem>(`/api/tasks/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  deleteTask: (id: number) =>
    requestJSON<void>(`/api/tasks/${id}`, {
      method: "DELETE",
    }),

  // --- Hito 3: Calendar ---
  listCalendarEvents: () => requestJSON<CalendarEvent[]>("/api/calendar/events"),

  // --- Hito 3: Notifications & Scheduler ---
  listNotifications: (unreadOnly = false, limit = 30) =>
    requestJSON<NotificationItem[]>(
      `/api/notifications?unread_only=${unreadOnly ? "true" : "false"}&limit=${limit}`
    ),

  getUnreadNotificationsCount: () =>
    requestJSON<{ unread_count: number }>("/api/notifications/unread-count"),

  markNotificationRead: (id: number) =>
    requestJSON<NotificationItem | { status?: string }>(`/api/notifications/${id}/read`, {
      method: "POST",
    }),

  markAllNotificationsRead: () =>
    requestJSON<{ marked?: number; status?: string }>("/api/notifications/read-all", {
      method: "POST",
    }),

  scanNotifications: () =>
    requestJSON<{ created?: number; scanned?: number; status?: string }>(
      "/api/notifications/scan",
      { method: "POST" }
    ),

  getNotificationPreferences: () =>
    requestJSON<NotificationPreferences>("/api/notifications/preferences"),

  updateNotificationPreferences: (payload: NotificationPreferences) =>
    requestJSON<NotificationPreferences>("/api/notifications/preferences", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  getSchedulerStatus: () => requestJSON<SchedulerStatus>("/api/scheduler/status"),

  pauseScheduler: () =>
    requestJSON<SchedulerStatus>("/api/scheduler/pause", {
      method: "POST",
    }),

  resumeScheduler: () =>
    requestJSON<SchedulerStatus>("/api/scheduler/resume", {
      method: "POST",
    }),

  // --- Hito 3: Market Intelligence, Buyers, Suppliers & Resale Quotes ---
  syncPurchaseOrders: (payload: SyncOCPayload) =>
    requestJSON<SyncOCResponse>("/api/market/sync-oc", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getMarketIntelligence: (params: {
    q?: string;
    region_code?: string;
    year?: string;
    include_cancelled?: boolean;
  }) => {
    const search = new URLSearchParams();
    if (params.q) search.set("q", params.q);
    if (params.region_code) search.set("region_code", params.region_code);
    if (params.year) search.set("year", params.year);
    search.set("include_cancelled", params.include_cancelled ? "true" : "false");
    return requestJSON<MarketIntelligenceResponse>(`/api/market/intelligence?${search.toString()}`);
  },

  listBuyers: (params: { q?: string; watched_only?: boolean }) => {
    const search = new URLSearchParams();
    if (params.q) search.set("q", params.q);
    search.set("watched_only", params.watched_only ? "true" : "false");
    return requestJSON<BuyerDirectoryItem[]>(`/api/market/buyers?${search.toString()}`);
  },

  getBuyer: (id: number) => requestJSON<BuyerDetail>(`/api/market/buyers/${id}`),

  toggleBuyerWatch: (id: number) =>
    requestJSON<{ id: number; is_watched: boolean }>(`/api/market/buyers/${id}/watch`, {
      method: "POST",
    }),

  listSuppliers: (params: { q?: string }) => {
    const search = new URLSearchParams();
    if (params.q) search.set("q", params.q);
    return requestJSON<SupplierDirectoryItem[]>(`/api/market/suppliers?${search.toString()}`);
  },

  getSupplier: (id: number) => requestJSON<SupplierDetail>(`/api/market/suppliers/${id}`),

  listResaleQuotes: () => requestJSON<ResaleQuote[]>("/api/market/resale-quotes"),

  createResaleQuote: (payload: ResaleQuoteCreatePayload) =>
    requestJSON<ResaleQuote>("/api/market/resale-quotes", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteResaleQuote: (id: number) =>
    requestJSON<void>(`/api/market/resale-quotes/${id}`, {
      method: "DELETE",
    }),

  // --- Hito 4: Documentos, IA Local, Borradores y Respaldos ---
  listDocuments: (params?: { opportunity_id?: number | string; q?: string }) => {
    const search = new URLSearchParams();
    if (params?.opportunity_id !== undefined && params.opportunity_id !== null && params.opportunity_id !== "") {
      search.set("opportunity_id", String(params.opportunity_id));
    }
    if (params?.q) {
      search.set("q", params.q);
    }
    const qs = search.toString();
    return requestJSON<DocumentSummary[]>(`/api/documents${qs ? `?${qs}` : ""}`);
  },

  uploadDocument: async (formData: FormData): Promise<DocumentDetail> => {
    const response = await fetch("/api/documents/upload", {
      method: "POST",
      body: formData,
    });
    if (!response.ok) {
      let detail = `Error HTTP ${response.status}`;
      try {
        const body = await response.json();
        if (body?.detail) {
          detail = String(body.detail);
        }
      } catch {
        // keep fallback detail
      }
      throw new Error(detail);
    }
    return response.json() as Promise<DocumentDetail>;
  },

  downloadOfficialDocument: (id: number | string) =>
    requestJSON<DocumentDetail>(`/api/documents/${id}/download-official`, {
      method: "POST",
    }),

  getDocument: (id: number | string) => requestJSON<DocumentDetail>(`/api/documents/${id}`),

  getDocumentFileUrl: (id: number | string) => `/api/documents/${id}/file`,

  deleteDocument: (id: number | string) =>
    requestJSON<void>(`/api/documents/${id}`, {
      method: "DELETE",
    }),

  getAiStatus: () => requestJSON<AiStatus>("/api/ai/status"),

  updateAiConfig: (payload: AiConfigUpdatePayload) =>
    requestJSON<AiStatus>("/api/ai/config", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  analyzeOpportunityWithAi: (
    opportunityId: number | string,
    payload: { document_id?: number | null; use_ollama?: boolean } = {}
  ) =>
    requestJSON<AiAnalysis>(`/api/ai/opportunities/${opportunityId}/analyze`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listOpportunityAiAnalyses: (opportunityId: number | string) =>
    requestJSON<AiAnalysis[]>(`/api/ai/opportunities/${opportunityId}/analyses`),

  listProposals: (params?: { opportunity_id?: number | string }) => {
    const search = new URLSearchParams();
    if (params?.opportunity_id !== undefined && params.opportunity_id !== null && params.opportunity_id !== "") {
      search.set("opportunity_id", String(params.opportunity_id));
    }
    const qs = search.toString();
    return requestJSON<ProposalDraft[]>(`/api/proposals${qs ? `?${qs}` : ""}`);
  },

  generateProposal: (payload: ProposalGeneratePayload) =>
    requestJSON<ProposalDraft>("/api/proposals/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  updateProposal: (id: number, payload: ProposalUpdatePayload) =>
    requestJSON<ProposalDraft>(`/api/proposals/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  deleteProposal: (id: number) =>
    requestJSON<void>(`/api/proposals/${id}`, {
      method: "DELETE",
    }),

  getProposalExportUrl: (id: number, format: "md" | "docx" | "pdf" | "xlsx") =>
    `/api/proposals/${id}/export?format=${format}`,

  listBackups: () => requestJSON<BackupFile[]>("/api/backups"),

  createBackup: () =>
    requestJSON<BackupFile>("/api/backups", {
      method: "POST",
    }),

  getBackupDownloadUrl: (filename: string) =>
    `/api/backups/${encodeURIComponent(filename)}/download`,

  restoreBackup: (filename: string) =>
    requestJSON<BackupRestoreResponse>(`/api/backups/${encodeURIComponent(filename)}/restore`, {
      method: "POST",
    }),

  deleteBackup: (filename: string) =>
    requestJSON<void>(`/api/backups/${encodeURIComponent(filename)}`, {
      method: "DELETE",
    }),
};
