export interface OpportunityItem {
  id: number;
  correlative: number | null;
  product_code: string | null;
  category_code: string | null;
  category_name: string | null;
  name: string;
  description: string | null;
  unit_of_measure: string | null;
  quantity: string | number | null;
}

export interface OpportunityDocument {
  id: number;
  external_doc_id: string | null;
  filename: string;
  doc_type: string | null;
  source_url: string | null;
  is_manual_upload: boolean;
}

export interface OpportunityVersion {
  id: number;
  change_summary: string;
  previous_status: string | null;
  new_status: string | null;
  previous_closing_at: string | null;
  new_closing_at: string | null;
  detected_at: string;
}

export interface OpportunityAnalysis {
  total_score: number;
  relevance_score: number;
  technical_score: number;
  financial_score: number;
  admin_tax_score: number;
  individual_score: number;
  profitability_score: number;
  location_score: number;
  time_score: number;
  priority_tier: string;
  acquisition_type: string;
  modality: string;
  categories: string[];
  primary_category: string | null;
  eligibility_status: string;
  has_hard_blocker: boolean;
  capital_status: "verde" | "amarillo" | "rojo";
  capital_zero_eligible: boolean;
  estimated_capital_required_clp: string | number | null;
  estimated_profit_min_clp: string | number | null;
  estimated_profit_likely_clp: string | number | null;
  estimated_profit_max_clp: string | number | null;
  estimated_hours_likely: number | null;
  explanation_summary: string;
  blockers: string[];
  warnings: string[];
}

export interface OpportunityEvidence {
  id: number;
  evidence_type: string;
  source_field: string;
  snippet: string;
  rule_code: string;
  impact: "positive" | "warning" | "blocker" | "neutral" | string;
  created_at?: string;
}

export interface FinancialScenario {
  gross_income_clp?: string | number | null;
  net_cash_received_clp?: string | number | null;
  direct_costs_clp?: string | number | null;
  estimated_profit_clp?: string | number | null;
  estimated_hours?: number | null;
  effective_hourly_income_clp?: string | number | null;
  working_capital_clp?: string | number | null;
  proposed_offer_clp?: string | number | null;
  retention_amount_clp?: string | number | null;
}

export interface FinancialEstimate {
  id?: number;
  opportunity_id?: number;
  is_manual_override: boolean;
  budget_includes_tax?: boolean | null;
  proposed_offer_clp: string | number | null;
  materials_cost_clp: string | number | null;
  merchandise_cost_clp: string | number | null;
  licenses_cost_clp: string | number | null;
  tools_cost_clp: string | number | null;
  transport_cost_clp: string | number | null;
  parking_tolls_clp: string | number | null;
  shipping_cost_clp: string | number | null;
  subcontract_cost_clp: string | number | null;
  guarantee_cost_clp: string | number | null;
  contingency_reserve_clp: string | number | null;
  estimated_hours: string | number | null;
  hourly_rate_clp: string | number | null;
  payment_days_estimated: number | null;
  retention_rate_pct: string | number | null;
  tax_doc_type: string;
  max_working_capital_clp: string | number | null;
  gross_income_clp: string | number | null;
  retention_amount_clp: string | number | null;
  vat_amount_clp: string | number | null;
  net_cash_received_clp: string | number | null;
  direct_costs_clp: string | number | null;
  estimated_profit_clp: string | number | null;
  effective_hourly_income_clp: string | number | null;
  scenarios?: Record<string, FinancialScenario> | null;
  scenarios_json?: string | null;
  uncertainty_level: string;
  is_incomplete: boolean;
  updated_at?: string;
}

export interface FinancialEstimateUpdatePayload {
  proposed_offer_clp?: number | null;
  materials_cost_clp?: number | null;
  merchandise_cost_clp?: number | null;
  licenses_cost_clp?: number | null;
  tools_cost_clp?: number | null;
  transport_cost_clp?: number | null;
  parking_tolls_clp?: number | null;
  shipping_cost_clp?: number | null;
  subcontract_cost_clp?: number | null;
  guarantee_cost_clp?: number | null;
  contingency_reserve_clp?: number | null;
  estimated_hours?: number | null;
  tax_doc_type?: string;
}

export interface PersonalNote {
  id: number;
  opportunity_id?: number;
  content: string;
  created_at: string;
  updated_at?: string;
}

export type FeedbackType =
  | "acertada"
  | "poco_relevante"
  | "demasiado_costosa"
  | "incompatible"
  | "falso_positivo"
  | "futuro";

export interface UserFeedback {
  id: number;
  opportunity_id?: number;
  feedback_type: FeedbackType | string;
  comment: string | null;
  created_at: string;
}

export interface OpportunitySummary {
  id: number;
  source: string;
  mechanism: "compra_agil" | "licitacion" | string;
  external_code: string;
  process_type: string | null;
  title: string;
  description: string | null;
  status_code: string;
  status_label: string | null;
  call_number: number | null;
  call_label: string | null;
  buyer_name: string | null;
  buyer_rut: string | null;
  region_code: number | null;
  region_name: string | null;
  commune: string | null;
  published_at: string | null;
  closing_at: string | null;
  currency: string | null;
  budget_type: string | null;
  budget_amount: string | number | null;
  budget_amount_clp: string | number | null;
  budget_visible: boolean | null;
  offers_count: number | null;
  related_oc_id: number | null;
  related_oc_code: string | null;
  official_url: string;
  detail_fetched: boolean;
  last_synced_at: string;
  is_favorite?: boolean;
  analysis?: OpportunityAnalysis | null;
}

export interface OpportunityDetail extends OpportunitySummary {
  delivery_address: string | null;
  delivery_days: number | null;
  questions_start_at: string | null;
  questions_end_at: string | null;
  answers_at: string | null;
  source_updated_at: string | null;
  payment_terms_raw: string | null;
  related_oc_internal_id: number | null;
  items: OpportunityItem[];
  documents: OpportunityDocument[];
  versions: OpportunityVersion[];
  missing_fields: string[];
  evidences?: OpportunityEvidence[];
  financial_estimate?: FinancialEstimate | null;
  notes?: PersonalNote[];
  feedbacks?: UserFeedback[];
}

export interface PaginatedOpportunities {
  items: OpportunitySummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface QuotaSummary {
  usage_date: string;
  daily_budget: number;
  manual_reserve: number;
  requests_used: number;
  requests_remaining: number;
  retries_count: number;
  errors_count: number;
  is_any_suspended: boolean;
  suspended_apis: Array<{ api_name: string; rate_limited_until: string | null }>;
}

export interface DashboardSummary {
  ticket_configured: boolean;
  last_sync_at: string | null;
  quota: QuotaSummary;
  kpis: {
    total_opportunities: number;
    active_count: number;
    new_today: number;
    compra_agil_active: number;
    licitaciones_active: number;
    second_call_active: number;
    closing_24h: number;
    closing_72h: number;
    pending_detail: number;
    days_to_accreditation: number | null;
    compatible_count?: number;
    capital_zero_count?: number;
    irrelevant_count?: number;
  };
  today_priority?: OpportunitySummary[];
  recommended: OpportunitySummary[];
  attention_items: Array<{
    severity: "info" | "warning" | "danger";
    title: string;
    description: string;
    action_path: string;
  }>;
  charts: {
    by_mechanism: Array<{ mechanism: string; count: number }>;
    by_region: Array<{ region: string; count: number }>;
    by_category?: Array<{ category: string; count: number }>;
  };
}

export interface ConnectionDiagnostic {
  api_key_name: string;
  label: string;
  status: string;
  http_status: number | null;
  latency_ms: number | null;
  sample_count: number | null;
  message: string;
}

export interface TestConnectionResponse {
  ticket_configured: boolean;
  results: ConnectionDiagnostic[];
  quota_summary: QuotaSummary;
}

export interface SyncRun {
  id: number;
  source: string;
  trigger: string;
  status: string;
  stage?: string | null;
  progress_message?: string | null;
  records_fetched: number;
  records_created: number;
  records_updated: number;
  details_enriched: number;
  api_requests_used: number;
  error_message: string | null;
  started_at: string;
  finished_at: string | null;
}

export interface SyncStatusResponse {
  last_effective_sync_at: string | null;
  quota: QuotaSummary;
  active_run?: SyncRun | null;
  checkpoints: Array<{
    source: string;
    last_successful_at: string | null;
    cursor_iso: string | null;
    last_page_processed: number | null;
  }>;
  recent_runs: SyncRun[];
}

export interface ReanalyzeResponse {
  analyzed: number;
  relevant: number;
  capital_zero: number;
}

export interface KeywordItem {
  id: number;
  category_id: number;
  term: string;
  normalized_term?: string;
  concept_group: string;
  match_mode: "word" | "exact" | "partial" | string;
  weight: number;
  is_active: boolean;
  is_system?: boolean;
}

export interface KeywordCategory {
  id: number;
  slug: string;
  name: string;
  description: string | null;
  default_weight: number;
  is_service_category: boolean;
  requires_merchandise: boolean;
  requires_special_tools: boolean;
  is_active: boolean;
  display_order: number;
  keywords: KeywordItem[];
}

export interface KeywordExclusion {
  id: number;
  term: string;
  normalized_term?: string;
  reason: string | null;
  is_contextual: boolean;
  override_categories?: string[];
  override_categories_json?: string;
  is_active: boolean;
  is_system?: boolean;
}

export interface SavedSearch {
  id: number;
  name: string;
  filters?: Record<string, string>;
  filters_json?: string;
  created_at: string;
}

export interface ProfileScenarioSimulation {
  scenario_id: string;
  name: string;
  description: string;
  capital_clp: number;
  has_first_category: boolean;
  has_emt: boolean;
  compatible_count: number;
  capital_zero_count: number;
}

export interface UserSkill {
  id?: number;
  name: string;
  category: string;
  proficiency_level: string;
  is_verified: boolean;
  is_active: boolean;
  notes?: string | null;
}

export interface UserResource {
  id?: number;
  name: string;
  resource_type: string;
  is_available: boolean;
  notes?: string | null;
}

export interface TaxActivity {
  id?: number;
  sii_code: string;
  name: string;
  tax_category: string;
  vat_exempt: boolean;
  is_active: boolean;
}

export interface GeographicPreference {
  id?: number;
  zone_priority: number;
  region_code: number | null;
  region_name: string;
  commune: string | null;
  modality: string;
  is_active: boolean;
}

export interface UserProfile {
  id: number;
  display_name: string;
  profession: string;
  years_experience: number;
  region_code: number;
  region_name: string;
  commune: string;
  employment_status: string;
  available_capital_clp: string | number;
  merchandise_capital_clp: string | number;
  hourly_rate_target_clp: string | number;
  weekly_available_hours: number;
  prefers_individual_execution: boolean;
  has_vehicle: boolean;
  person_type: string;
  tax_regime: string;
  can_issue_boleta_honorarios: boolean;
  can_issue_factura: boolean;
  has_first_category: boolean;
  has_emt_classification: boolean;
  is_mp_registered: boolean;
  is_mp_habil: boolean;
  mp_accreditation_valid_until: string | null;
  mp_rubros: string[];
  skills: UserSkill[];
  resources: UserResource[];
  tax_activities: TaxActivity[];
  geographic_preferences: GeographicPreference[];
}

export interface AppSettingsResponse {
  ticket: { configured: boolean; masked_hint: string | null };
  timezone: string;
  ai_enabled: boolean;
  ollama_base_url: string;
  sync_enabled: boolean;
  daily_request_budget: number;
  manual_request_reserve: number;
  sync_compra_agil_minutes: number;
  sync_licitaciones_minutes: number;
  honorarios_retention_rates: Record<string, string>;
  score_weights: Record<string, number>;
  quota_summary: QuotaSummary;
}

// --- Hito 3: Postulaciones, Tareas, Calendario, Notificaciones, Scheduler y Mercado ---

export type SubmissionStage =
  | "detectada"
  | "en_evaluacion"
  | "revisando_requisitos"
  | "pendiente_antecedentes"
  | "preparando_propuesta"
  | "lista_para_postular"
  | "postulada"
  | "esperando_resultado"
  | "adjudicada"
  | "no_adjudicada"
  | "en_ejecucion"
  | "entregada"
  | "pendiente_de_pago"
  | "pagada"
  | "descartada";

export interface SubmissionChecklistItem {
  id: string;
  label: string;
  done: boolean;
}

export interface SubmissionHistoryItem {
  id: number;
  from_stage: SubmissionStage | string | null;
  to_stage: SubmissionStage | string;
  comment: string | null;
  changed_at: string;
}

export interface Submission {
  id: number;
  opportunity_id: number | null;
  title: string;
  stage: SubmissionStage;
  deadline_at: string | null;
  published_budget_clp: string | number | null;
  offered_amount_clp: string | number | null;
  estimated_cost_clp: string | number | null;
  actual_cost_clp: string | number | null;
  estimated_hours: string | number | null;
  actual_hours: string | number | null;
  income_received_clp: string | number | null;
  payment_status: "pendiente" | "parcial" | "pagada" | "no_aplica" | string;
  expected_payment_at: string | null;
  loss_reason: string | null;
  notes: string | null;
  checklist: SubmissionChecklistItem[];
  history: SubmissionHistoryItem[];
  created_at: string;
  updated_at: string;
}

export interface SubmissionCreatePayload {
  opportunity_id?: number | null;
  title: string;
  stage?: SubmissionStage;
  deadline_at?: string | null;
  published_budget_clp?: number | null;
  offered_amount_clp?: number | null;
  notes?: string | null;
}

export interface SubmissionUpdatePayload {
  title?: string;
  stage?: SubmissionStage;
  deadline_at?: string | null;
  published_budget_clp?: number | null;
  offered_amount_clp?: number | null;
  estimated_cost_clp?: number | null;
  actual_cost_clp?: number | null;
  estimated_hours?: number | null;
  actual_hours?: number | null;
  income_received_clp?: number | null;
  payment_status?: string;
  expected_payment_at?: string | null;
  loss_reason?: string | null;
  notes?: string | null;
  checklist?: SubmissionChecklistItem[];
}

export interface TaskItem {
  id: number;
  opportunity_id: number | null;
  submission_id: number | null;
  title: string;
  due_at: string | null;
  is_completed: boolean;
  priority: "baja" | "media" | "alta" | string;
  notes: string | null;
  created_at: string;
}

export interface TaskCreatePayload {
  title: string;
  due_at?: string | null;
  priority?: "baja" | "media" | "alta";
  notes?: string | null;
  opportunity_id?: number | null;
  submission_id?: number | null;
}

export interface TaskUpdatePayload {
  title?: string;
  due_at?: string | null;
  is_completed?: boolean;
  priority?: "baja" | "media" | "alta";
  notes?: string | null;
}

export type CalendarEventType =
  | "closing"
  | "questions"
  | "answers"
  | "delivery"
  | "payment"
  | "task"
  | "accreditation";

export interface CalendarEvent {
  id: string;
  title: string;
  start_at: string;
  end_at?: string | null;
  all_day?: boolean;
  event_type: CalendarEventType;
  severity: "info" | "warning" | "danger" | "success" | string;
  opportunity_id?: number | null;
  submission_id?: number | null;
  task_id?: number | null;
  action_path?: string | null;
  description?: string | null;
}

export interface NotificationItem {
  id: number;
  event_type: string;
  severity: "info" | "warning" | "danger" | "success" | string;
  title: string;
  message: string;
  opportunity_id?: number | null;
  action_path?: string | null;
  is_read: boolean;
  created_at: string;
}

export interface NotificationPreferences {
  quiet_hours_enabled: boolean;
  quiet_hours_start: string;
  quiet_hours_end: string;
}

export interface SchedulerJob {
  id: string;
  name: string;
  next_run_time: string | null;
  interval_minutes: number | null;
}

export interface SchedulerStatus {
  running: boolean;
  paused: boolean;
  jobs: SchedulerJob[];
}

export interface SyncOCPayload {
  fecha_ddmmaaaa?: string | null;
  enrich_limit?: number;
}

export interface SyncOCResponse {
  fecha: string;
  fetched: number;
  created: number;
  updated: number;
  enriched: number;
}

export interface PurchaseOrderSummary {
  id: number;
  oc_code: string;
  tender_code?: string | null;
  title: string;
  status_code: string;
  status_label?: string | null;
  buyer_id?: number | null;
  buyer_name?: string | null;
  supplier_id?: number | null;
  supplier_rut?: string | null;
  supplier_name?: string | null;
  region_name?: string | null;
  currency?: string | null;
  total_amount?: string | number | null;
  total_amount_clp?: string | number | null;
  created_at_source?: string | null;
  accepted_at?: string | null;
  sent_at?: string | null;
  cancelled_at?: string | null;
}

export interface MarketIntelligenceResponse {
  sample_size: number;
  accepted_count: number;
  pending_count: number;
  cancelled_count: number;
  average_clp: number | string | null;
  median_clp: number | string | null;
  min_clp: number | string | null;
  max_clp: number | string | null;
  p25_clp: number | string | null;
  p75_clp: number | string | null;
  insufficient_sample: boolean;
  sample_warning: string | null;
  monthly_trend: Array<{
    month: string;
    order_count: number;
    total_clp: number | string;
    average_clp: number | string | null;
    median_clp?: number | string | null;
  }>;
  top_buyers: Array<{
    buyer_id: number | null;
    buyer_name: string;
    buyer_rut: string | null;
    order_count: number;
    total_clp: number | string;
    average_clp?: number | string | null;
  }>;
  top_suppliers: Array<{
    supplier_id: number | null;
    supplier_rut: string | null;
    supplier_name: string;
    order_count: number;
    total_clp: number | string;
    average_clp?: number | string | null;
  }>;
  orders: PurchaseOrderSummary[];
}

export interface BuyerDirectoryItem {
  id: number;
  name: string;
  rut: string | null;
  region_name: string | null;
  commune: string | null;
  is_watched: boolean;
  opportunities_count: number;
  purchase_orders_count: number;
  total_amount_clp: number | string;
  average_amount_clp?: number | string | null;
}

export interface BuyerDetail extends BuyerDirectoryItem {
  organism_code?: string | null;
  unit_name?: string | null;
  address?: string | null;
  opportunities?: OpportunitySummary[];
  recent_opportunities?: OpportunitySummary[];
  purchase_orders?: PurchaseOrderSummary[];
  recent_orders?: PurchaseOrderSummary[];
}

export interface SupplierDirectoryItem {
  id: number;
  rut: string | null;
  name: string;
  activity: string | null;
  region_name: string | null;
  commune: string | null;
  purchase_orders_count: number;
  accepted_orders_count: number;
  total_amount_clp: number | string;
  average_amount_clp?: number | string | null;
}

export interface SupplierDetail extends SupplierDirectoryItem {
  code?: string | null;
  purchase_orders?: PurchaseOrderSummary[];
  recent_orders?: PurchaseOrderSummary[];
}

export interface ResaleQuote {
  id: number;
  opportunity_id: number | null;
  product_name: string;
  brand: string | null;
  model: string | null;
  sku: string | null;
  quantity: number;
  distributor: string | null;
  reference_url: string | null;
  unit_cost_clp: number | string;
  includes_vat: boolean;
  has_stock: boolean;
  shipping_cost_clp: number | string;
  installation_cost_clp: number | string;
  warranty_cost_clp: number | string;
  target_margin_pct: number | string;
  supplier_payment_days: number;
  buyer_payment_days: number;
  confirmed_credit: boolean;
  notes: string | null;
  created_at: string;
  // Optional computed fields if returned by backend
  total_cost_clp?: number | string;
  suggested_offer_clp?: number | string;
  min_price_clp?: number | string;
  projected_margin_clp?: number | string;
  working_capital_needed_clp?: number | string;
  financing_days?: number;
  risk_level?: string;
}

export interface ResaleQuoteCreatePayload {
  opportunity_id?: number | null;
  product_name: string;
  brand?: string | null;
  model?: string | null;
  sku?: string | null;
  quantity: number;
  distributor?: string | null;
  reference_url?: string | null;
  unit_cost_clp: number;
  includes_vat: boolean;
  has_stock: boolean;
  shipping_cost_clp: number;
  installation_cost_clp: number;
  warranty_cost_clp: number;
  target_margin_pct: number;
  supplier_payment_days: number;
  buyer_payment_days: number;
  confirmed_credit: boolean;
  notes?: string | null;
}

// --- Hito 4: Documentos, IA Local, Borradores de Propuestas y Respaldos ---

export interface DocumentChunk {
  id: number;
  document_id: number;
  opportunity_id: number | null;
  page_number: number;
  chunk_index: number;
  content: string;
  char_count: number;
  created_at: string;
}

export interface DocumentFinding {
  id: number;
  document_id: number;
  opportunity_id: number | null;
  finding_type: string;
  severity: "info" | "warning" | "blocker" | string;
  page_number: number;
  snippet: string;
  matched_rule: string;
  created_at: string;
}

export interface DocumentSummary {
  id: number;
  opportunity_id: number | null;
  opportunity_code?: string | null;
  opportunity_title?: string | null;
  filename: string;
  doc_type: string | null;
  source_url: string | null;
  is_manual_upload: boolean;
  mime_type: string | null;
  file_size_bytes: number | null;
  sha256_hash: string | null;
  extraction_status: string;
  page_count: number | null;
  has_prompt_injection_flag: boolean;
  extraction_error: string | null;
  processed_at: string | null;
  created_at: string;
  findings_count: number;
  blocker_findings_count: number;
}

export interface DocumentDetail extends DocumentSummary {
  chunks: DocumentChunk[];
  findings: DocumentFinding[];
}

export interface RecommendedModel {
  name: string;
  vram_gb: number;
  description: string;
  pull_command: string;
  installed?: boolean;
}

export interface GpuInfo {
  available: boolean;
  name: string | null;
  memory_total_mb: number | null;
  memory_free_mb: number | null;
  error: string | null;
}

export interface AiStatus {
  ai_enabled: boolean;
  ollama_base_url: string;
  ollama_model: string;
  ollama_reachable: boolean;
  ollama_error: string | null;
  installed_models: string[];
  recommended_models: RecommendedModel[];
  gpu: GpuInfo;
  tesseract_available: boolean;
  tesseract_path?: string | null;
}

export interface AiConfigUpdatePayload {
  ai_enabled: boolean;
  ollama_base_url: string;
  ollama_model: string;
}

export interface AiStructuredResult {
  que_solicitan: string | string[];
  que_entregar: string | string[];
  requisitos_obligatorios: string[] | string;
  cuanto_invertir: string | string[];
  cuanto_ganar: string | string[];
  tiempo_estimado: string | string[];
  informacion_faltante: string[] | string;
  por_que_interesa: string | string[];
  que_impide_participar: string[] | string;
  riesgos_detectados: string[] | string;
  resumen_ejecutivo: string;
}

export interface AiEvidence {
  finding_type?: string;
  severity?: string;
  source?: string;
  page_number: number | null;
  snippet: string;
}

export interface AiInjectionFlag {
  page_number?: number;
  matched_rule?: string;
  snippet?: string;
}

export interface AiAnalysis {
  id: number;
  opportunity_id: number;
  document_id: number | null;
  analysis_mode: string;
  model_name: string | null;
  prompt_version: string;
  confidence: number;
  injection_detected: boolean;
  injection_flags: Array<AiInjectionFlag | string>;
  structured_result: AiStructuredResult;
  evidences: AiEvidence[];
  created_at: string;
}

export type ProposalDraftType =
  | "propuesta_tecnica"
  | "cotizacion"
  | "propuesta_economica"
  | "carta_presentacion"
  | "plan_trabajo"
  | "cronograma"
  | "metodologia"
  | "checklist_antecedentes"
  | "consultas_organismo";

export interface ProposalDraft {
  id: number;
  opportunity_id: number | null;
  submission_id: number | null;
  draft_type: ProposalDraftType | string;
  title: string;
  content_markdown: string;
  incomplete_fields: string[];
  generation_mode: string;
  model_name: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProposalGeneratePayload {
  opportunity_id?: number | null;
  submission_id?: number | null;
  draft_type: ProposalDraftType | string;
  title?: string;
  use_ai?: boolean;
}

export interface ProposalUpdatePayload {
  title?: string;
  content_markdown?: string;
}

export interface BackupFile {
  filename: string;
  size_bytes: number;
  sha256_short: string;
  created_at: string;
}

export interface BackupRestoreResponse {
  status: string;
  restored_filename: string;
  pre_restore_backup: string | null;
  integrity_check: string;
  size_bytes: number;
}
