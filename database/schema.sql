-- ClaimKit AI - Supabase (PostgreSQL) schema with Row Level Security.
-- Run in: Supabase Dashboard > SQL Editor. Safe to run once on a fresh project.
-- NOTE: The FastAPI backend currently uses a local JSON repository (backend/app/db/store.py).
-- This schema is the production target: implement SupabaseRepository against the same interface (docs/ROADMAP.md).
-- The backend must use the service role key server-side ONLY (never in frontend code); RLS below protects direct client access.

create extension if not exists "pgcrypto";

-- Profile table mirrors auth.users (Supabase Auth owns credentials; we never store passwords).
create table if not exists public.users (
  id          uuid primary key references auth.users (id) on delete cascade,
  email       text,
  full_name   text,
  language    text not null default 'en' check (language in ('en', 'ta')),
  created_at  timestamptz not null default now()
);

create table if not exists public.cases (
  id               uuid primary key default gen_random_uuid(),
  user_id          uuid not null references public.users (id) on delete cascade,
  title            text not null check (char_length(title) between 3 and 120),
  product_name     text not null default '',
  seller_name      text not null default '',
  description      text not null default '' check (char_length(description) <= 2000),
  status           text not null default 'open' check (status in ('open', 'analyzed', 'report_ready')),
  last_analyzed_at timestamptz,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now()
);
create index if not exists cases_user_idx on public.cases (user_id, created_at desc);

create table if not exists public.documents (
  id                        uuid primary key default gen_random_uuid(),
  case_id                   uuid not null references public.cases (id) on delete cascade,
  user_id                   uuid not null references public.users (id) on delete cascade,
  filename                  text not null,
  storage_path              text not null,           -- key in the PRIVATE 'case-documents' bucket
  mime_type                 text not null,
  size_bytes                bigint not null check (size_bytes > 0),
  sha256                    char(64) not null,       -- integrity at upload; does NOT prove authenticity
  doc_type                  text not null default 'other' check (doc_type in
    ('invoice','warranty_certificate','payment_proof','seller_response','complaint_record','defect_evidence','chat_screenshot','product_listing','other')),
  classification_confidence real not null default 0,
  status                    text not null default 'uploaded' check (status in ('uploaded','processing','processed','needs_text','failed')),
  status_detail             text not null default '',
  page_count                int not null default 0,
  pages                     jsonb not null default '[]'::jsonb,  -- extracted text per page
  text_source               text not null default 'none' check (text_source in ('pdf_text','ocr','manual','none')),
  uploaded_at               timestamptz not null default now()
);
create index if not exists documents_case_idx on public.documents (case_id);

-- Evidence ledger: every extracted fact keeps its source reference.
create table if not exists public.extracted_facts (
  id                uuid primary key default gen_random_uuid(),
  case_id           uuid not null references public.cases (id) on delete cascade,
  document_id       uuid not null references public.documents (id) on delete cascade,
  field             text not null,
  value             text not null,
  normalized_value  text,
  supporting_text   text not null,
  page              int not null default 1 check (page >= 1),
  char_start        int,
  char_end          int,
  confidence        real not null default 0.9 check (confidence between 0 and 1),
  status            text not null default 'unverified' check (status in
    ('verified','seller_claim','user_claim','unverified','contradicted','user_corrected')),
  asserted_by       text not null default 'record' check (asserted_by in ('record','seller','user')),
  extraction_method text not null default 'rule' check (extraction_method in ('rule','gemini','manual')),
  created_at        timestamptz not null default now()
);
create index if not exists facts_case_idx on public.extracted_facts (case_id);
create index if not exists facts_doc_idx on public.extracted_facts (document_id);

create table if not exists public.findings (
  id                  uuid primary key default gen_random_uuid(),
  case_id             uuid not null references public.cases (id) on delete cascade,
  type                text not null,
  severity            text not null check (severity in ('high','medium','low','info')),
  title               text not null,
  explanation         text not null,
  verification_status text not null default 'rule_verified' check (verification_status in ('rule_verified','needs_review')),
  created_at          timestamptz not null default now()
);
create index if not exists findings_case_idx on public.findings (case_id);

create table if not exists public.events (
  id            uuid primary key default gen_random_uuid(),
  case_id       uuid not null references public.cases (id) on delete cascade,
  event_date    date,                                  -- null = unknown date
  date_certain  boolean not null default true,
  kind          text not null,
  title         text not null,
  detail        text not null default '',
  party         text not null default 'record' check (party in ('record','seller','user','system')),
  disputed      boolean not null default false
);
create index if not exists events_case_idx on public.events (case_id, event_date);

-- Links findings and events to the facts that support them (the "source-linked" guarantee).
create table if not exists public.evidence_links (
  id          uuid primary key default gen_random_uuid(),
  case_id     uuid not null references public.cases (id) on delete cascade,
  fact_id     uuid not null references public.extracted_facts (id) on delete cascade,
  finding_id  uuid references public.findings (id) on delete cascade,
  event_id    uuid references public.events (id) on delete cascade,
  check (finding_id is not null or event_id is not null)
);
create index if not exists evidence_links_fact_idx on public.evidence_links (fact_id);

create table if not exists public.case_exports (
  id          uuid primary key default gen_random_uuid(),
  case_id     uuid not null references public.cases (id) on delete cascade,
  user_id     uuid not null references public.users (id) on delete cascade,
  language    text not null default 'en' check (language in ('en','ta','both')),
  redacted    boolean not null default false,
  storage_path text,
  created_at  timestamptz not null default now()
);

-- Auto-create a profile row when someone signs up.
create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into public.users (id, email) values (new.id, new.email) on conflict (id) do nothing;
  return new;
end $$;
drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users for each row execute function public.handle_new_user();

-- ---------------------------------------------------------------------------
-- Row Level Security: a user can only see and change their own data.
-- ---------------------------------------------------------------------------
alter table public.users            enable row level security;
alter table public.cases            enable row level security;
alter table public.documents        enable row level security;
alter table public.extracted_facts  enable row level security;
alter table public.findings         enable row level security;
alter table public.events           enable row level security;
alter table public.evidence_links   enable row level security;
alter table public.case_exports     enable row level security;

create policy users_self on public.users for all using (id = auth.uid()) with check (id = auth.uid());
create policy cases_owner on public.cases for all using (user_id = auth.uid()) with check (user_id = auth.uid());
create policy documents_owner on public.documents for all using (user_id = auth.uid())
  with check (user_id = auth.uid() and exists (select 1 from public.cases c where c.id = case_id and c.user_id = auth.uid()));
create policy case_exports_owner on public.case_exports for all using (user_id = auth.uid()) with check (user_id = auth.uid());

-- Child tables are checked through the owning case.
create policy facts_owner on public.extracted_facts for all
  using (exists (select 1 from public.cases c where c.id = case_id and c.user_id = auth.uid()))
  with check (exists (select 1 from public.cases c where c.id = case_id and c.user_id = auth.uid()));
create policy findings_owner on public.findings for all
  using (exists (select 1 from public.cases c where c.id = case_id and c.user_id = auth.uid()))
  with check (exists (select 1 from public.cases c where c.id = case_id and c.user_id = auth.uid()));
create policy events_owner on public.events for all
  using (exists (select 1 from public.cases c where c.id = case_id and c.user_id = auth.uid()))
  with check (exists (select 1 from public.cases c where c.id = case_id and c.user_id = auth.uid()));
create policy evidence_links_owner on public.evidence_links for all
  using (exists (select 1 from public.cases c where c.id = case_id and c.user_id = auth.uid()))
  with check (exists (select 1 from public.cases c where c.id = case_id and c.user_id = auth.uid()));

-- ---------------------------------------------------------------------------
-- Private storage bucket. Files are namespaced <user_id>/<case_id>/<file>.
-- ---------------------------------------------------------------------------
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('case-documents', 'case-documents', false, 10485760, array['application/pdf','image/png','image/jpeg'])
on conflict (id) do nothing;

create policy storage_select_own on storage.objects for select
  using (bucket_id = 'case-documents' and (storage.foldername(name))[1] = auth.uid()::text);
create policy storage_insert_own on storage.objects for insert
  with check (bucket_id = 'case-documents' and (storage.foldername(name))[1] = auth.uid()::text);
create policy storage_delete_own on storage.objects for delete
  using (bucket_id = 'case-documents' and (storage.foldername(name))[1] = auth.uid()::text);
