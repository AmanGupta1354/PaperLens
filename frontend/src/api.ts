export type StepStatus = "pending" | "running" | "done" | "failed";

export interface Config {
  max_upload_mb: number;
  max_pages: number;
  /** false when new accounts are closed. */
  sign_ups: boolean;
  /** Whether PaperLens can send emails, which a forgotten password needs. */
  mail: boolean;
  providers: { label: string; local: boolean }[];
}

export interface User {
  email: string;
  confirmed: boolean;
}

/** A paper on someone's own list. */
export interface ListedPaper {
  id: string;
  title: string | null;
  filename: string;
  source: "upload" | "arxiv";
  status: Status["status"];
  page_count: number;
  added_at: string;
  /** null until the review is done. */
  issues: number | null;
}

export interface Library {
  papers: ListedPaper[];
  /** New papers today. A limit of 0 means no limit. */
  today: { used: number; limit: number };
}

/** A paper as arXiv lists it. */
export interface ArxivPaper {
  id: string;
  version: number;
  title: string;
  authors: string[];
  year: number;
  category: string;
  page_url: string;
  pdf_url: string;
}

export interface SearchResult extends ArxivPaper {
  abstract: string;
}

export interface SearchPage {
  query: string;
  total: number;
  /** Where the next page starts, or null at the end. */
  next: number | null;
  results: SearchResult[];
}

export interface Status {
  id: string;
  source: "upload" | "arxiv";
  arxiv: ArxivPaper | null;
  status: "queued" | "running" | "done" | "failed";
  error: string | null;
  filename: string;
  title: string | null;
  /** 0 until an arXiv PDF has been downloaded. */
  page_count: number;
  steps: { key: string; label: string; status: StepStatus; detail: string | null }[];
}

export interface Evidence {
  page: number;
  quote: string;
}

export interface OverviewField {
  found: boolean;
  summary: string;
  evidence: Evidence[];
}

export type FieldName = "problem" | "method" | "dataset" | "results" | "limitations";

export type Severity = "high" | "medium" | "low";
export type CheckKey = "sections" | "references" | "numbers" | "clarity" | "claims" | "methodology" | "strengths";

export interface Issue {
  check: CheckKey;
  type: string;
  severity: Severity;
  problem: string;
  fix: string;
  /** Both are null when something is absent from the paper. */
  page: number | null;
  quote: string | null;
}

export interface Strength {
  title: string;
  why: string;
  page: number;
  quote: string;
}

export interface Review {
  /** Only filled for arXiv papers. Missing in the first reviews. */
  strengths?: Strength[];
  issues: Issue[];
  /** `note` says what was checked, or why the check couldn't run. */
  checks: { key: CheckKey; status: "done" | "failed"; note: string; found: number }[];
  removed: { quotes: number; second_look: number };
  second_look: "done" | "failed";
  providers: string[];
  shortened: boolean;
}

export interface Report {
  id: string;
  source: "upload" | "arxiv";
  arxiv: ArxivPaper | null;
  filename: string;
  title: string;
  page_count: number;
  overview: Record<FieldName, OverviewField>;
  quotes: { kept: number; dropped: number };
  model: { provider: string; name: string; shortened: boolean };
  /** Missing in reports made before reviews were added. */
  review?: Review;
}

export interface Statement {
  text: string;
  evidence: Evidence[];
}

export interface ChatAnswer {
  outcome: "answered" | "not_found" | "unconfirmed" | "off_topic";
  statements: Statement[];
  /** Points left out because no quote for them could be confirmed. */
  removed: number;
  read: "passages" | "part" | "whole";
  provider: string;
}

export interface Exchange {
  id: number;
  question: string;
  answer: ChatAnswer;
}

/** An error with a message that can be shown as it is. `status` is 0 when the server can't be reached. */
export class ApiError extends Error {
  status: number;
  /** A short name for the problem, such as "weak_password". Empty when the server gave none. */
  code: string;
  constructor(status: number, message: string, code = "") {
    super(message);
    this.status = status;
    this.code = code;
  }
}

/** The message to show for anything that went wrong with a request. */
export const messageOf = (reason: unknown, otherwise = "That didn't work. Try again.") =>
  reason instanceof ApiError ? reason.message : otherwise;

const listeners = new Set<() => void>();

/** Calls back when a request finds out that nobody is signed in any more. */
export function onSignedOut(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, init);
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(0, "The PaperLens server can't be reached. Check that the backend is running.");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    // The dev proxy answers with an empty 5xx when the backend is off.
    const offline = body === null && response.status >= 500;
    const code: string = body?.detail?.code ?? "";
    if (code === "signed_out") listeners.forEach((listener) => listener());
    throw new ApiError(
      offline ? 0 : response.status,
      body?.detail?.message ??
        (offline
          ? "The PaperLens server can't be reached. Check that the backend is running."
          : "The request didn't work. Try again."),
      code,
    );
  }
  return body as T;
}

export const getConfig = (signal?: AbortSignal) => request<Config>("/config", { signal });

const post = <T>(path: string, body: object = {}) =>
  request<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const getUser = (signal?: AbortSignal) => request<{ user: User | null }>("/auth/me", { signal });
export const signUp = (email: string, password: string) => post<{ user: User }>("/auth/sign-up", { email, password });
export const signIn = (email: string, password: string) => post<{ user: User }>("/auth/sign-in", { email, password });
export const signOut = () => post<null>("/auth/sign-out");
export const confirmEmail = (token: string) => post<{ confirmed: true }>("/auth/confirm", { token });
export const resendConfirmation = () => post<{ confirmed: boolean }>("/auth/resend");
export const forgotPassword = (email: string) => post<{ sent: true }>("/auth/forgot", { email });
export const resetPassword = (token: string, password: string) => post<{ changed: true }>("/auth/reset", { token, password });
export const changePassword = (current: string, next: string) =>
  post<{ changed: true }>("/auth/password", { current, new: next });
export const deleteAccount = (password: string) => post<null>("/auth/delete", { password });

export const getLibrary = (signal?: AbortSignal) => request<Library>("/papers", { signal });
export const removePaper = (id: string) => request<null>(`/papers/${encodeURIComponent(id)}`, { method: "DELETE" });

export const getStatus = (id: string, signal?: AbortSignal) =>
  request<Status>(`/status/${encodeURIComponent(id)}`, { signal });

export const getReport = (id: string, signal?: AbortSignal) =>
  request<Report>(`/report/${encodeURIComponent(id)}`, { signal });

export const getChat = (id: string, signal?: AbortSignal) =>
  request<{ messages: Exchange[] }>(`/chat/${encodeURIComponent(id)}`, { signal });

export const askQuestion = (id: string, question: string) =>
  post<Exchange>(`/chat/${encodeURIComponent(id)}`, { question });

export const searchArxiv = (query: string, start: number, signal?: AbortSignal) =>
  request<SearchPage>(`/search?${new URLSearchParams({ q: query, start: String(start) })}`, { signal });

/** Takes an arXiv ID or link. Opens the existing report when this version was analysed before. */
export function analyzeArxiv(id: string) {
  const form = new FormData();
  form.append("arxiv_id", id);
  return request<{ id: string }>("/analyze", { method: "POST", body: form });
}

export function analyzeFile(file: File) {
  const form = new FormData();
  form.append("file", file);
  return request<{ id: string }>("/analyze", { method: "POST", body: form });
}
