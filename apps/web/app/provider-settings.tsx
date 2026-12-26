"use client";

import {
  useIsMutating,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api } from "./api";

export type ConnectionCheck = { ok: boolean; at: string };
export function checkLabel(check?: ConnectionCheck | null) {
  if (!check) return "Not tested";
  return `${check.ok ? "Verified" : "Test failed"} · ${new Date(check.at).toLocaleString()}`;
}

export type ProviderEntry = {
  last_check?: ConnectionCheck | null;
  id: string;
  name: string;
  description: string;
  protocol: "openai_compatible" | "anthropic_messages" | "chatgpt_responses";
  auth_kind: "api_key" | "optional" | "oauth" | "none";
  default_base_url: string;
  default_chat_model: string;
  suggested_models: string[];
  supports_embeddings: boolean;
  default_embedding_model: string | null;
  local: boolean;
  key_url: string | null;
  env_hint: string | null;
  saved: boolean;
  configured: boolean;
  active: boolean;
  has_api_key: boolean;
  oauth_ready: boolean;
  base_url: string;
  chat_model: string;
  embedding_model: string;
};

type ProvidersResponse = {
  active_provider: string | null;
  active_provider_name: string | null;
  source: "saved" | "env" | "none";
  source_sharing: boolean;
  sharing_locked: boolean;
  chatgpt_sharing_locked: boolean;
  providers: ProviderEntry[];
  embedding_providers?: ProviderEntry[];
  embedding_sharing?: boolean;
};

type TestResponse = {
  ok: boolean;
  message: string;
  models?: string[];
};

const providersKey = ["experience-providers"];
// Override the legacy workspace's fixed cream background in both themes.
const providerField =
  "block w-full rounded-lg border border-muted/75 bg-bg! px-3 py-2 text-base md:text-sm";
type Action = "save" | "activate" | "disconnect" | "test" | "disable";
type ProviderDraft = {
  baseUrl: string;
  chatModel: string;
  sharingOff: boolean;
};

type LoginStatus = {
  state: "idle" | "pending" | "complete" | "failed";
  message?: string;
};
const loginPath = "/experience/providers/chatgpt/sign-in";
const loginKey = ["chatgpt-login"];

function ChatGPTSignIn({ ready }: { ready: boolean }) {
  const client = useQueryClient();
  const status = useQuery({
    queryKey: loginKey,
    queryFn: ({ signal }) => api<LoginStatus>(loginPath, { signal }),
    refetchInterval: (query) =>
      query.state.data?.state === "pending" ? 1000 : false,
    gcTime: 0,
    retry: 1,
  });
  const login = useMutation({
    mutationFn: (method: "POST" | "DELETE") =>
      api<LoginStatus>(loginPath, { method }),
    onMutate: () => client.cancelQueries({ queryKey: loginKey }),
    onSuccess: (result) => client.setQueryData(loginKey, result),
  });
  const state = status.data?.state;
  useEffect(() => {
    if (state === "complete") {
      client.invalidateQueries({ queryKey: providersKey });
    }
  }, [client, state]);
  const pending = state === "pending";
  const error = login.error ?? status.error;
  return (
    <div className="space-y-2 rounded-lg border border-line bg-bg p-3 text-sm">
      <p role="status">
        {pending
          ? "Complete sign-in in your browser, then return here. This may take up to three minutes."
          : ready
            ? "Signed in to ChatGPT. Test the connection before saving."
            : "Sign-in required"}
      </p>
      <button
        type="button"
        className="action"
        disabled={login.isPending || status.isPending}
        onClick={() => login.mutate(pending ? "DELETE" : "POST")}
      >
        {pending
          ? "Cancel sign-in"
          : ready
            ? "Sign in again"
            : "Sign in with ChatGPT"}
      </button>
      {(error || state === "failed") && (
        <p role="alert" className="text-warn">
          {error?.message ?? status.data?.message}
        </p>
      )}
    </div>
  );
}

export function ProviderSettingsDialog({ onClose }: { onClose: () => void }) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const busy = useIsMutating({ mutationKey: providersKey }) > 0;
  const query = useQuery({
    queryKey: providersKey,
    queryFn: ({ signal }) =>
      api<ProvidersResponse>("/experience/providers", { signal }),
    enabled: !busy,
    gcTime: 0,
    refetchOnWindowFocus: false,
  });
  useEffect(() => {
    dialogRef.current?.showModal();
  }, []);

  const [embedding, setEmbedding] = useState(false);
  const providers =
    (embedding ? query.data?.embedding_providers : query.data?.providers) ?? [];
  const initial =
    providers.find((p) => p.active) ??
    providers.find((p) => p.configured) ??
    providers[0];

  return (
    <dialog
      ref={dialogRef}
      aria-label="Connect AI provider"
      className="m-auto max-h-[94dvh] w-[min(96vw,860px)] max-w-[calc(100%-1rem)] scroll-pt-24 overflow-y-auto overscroll-contain rounded-2xl border border-line bg-panel p-0 text-sm text-ink shadow-xl backdrop:bg-black/45 [scrollbar-width:thin]"
      onClose={onClose}
    >
      <div className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-line bg-panel px-4 py-3">
        <div className="min-w-0 sm:flex sm:items-baseline sm:gap-4">
          <h2 className="text-lg font-semibold">AI providers</h2>
          {query.data && !query.error && (
            <p role="status" className="text-xs text-muted sm:text-sm">
              Global source sharing ·{" "}
              <strong className="text-ink">
                {query.data.source_sharing || query.data.embedding_sharing
                  ? "Enabled"
                  : "Off"}
              </strong>
            </p>
          )}
        </div>
        <button
          type="button"
          className="action"
          onClick={() => dialogRef.current?.close()}
          aria-label="Close AI providers dialog"
        >
          Close
        </button>
      </div>
      {query.isPending && (
        <p className="p-5" role="status">
          Loading providers…
        </p>
      )}
      {query.error ? (
        <div className="space-y-2 p-5">
          <p role="alert">{query.error.message}</p>
          <button
            type="button"
            className="action"
            onClick={() => query.refetch()}
          >
            Retry
          </button>
        </div>
      ) : query.data && initial ? (
        <>
          {query.data.embedding_providers?.length ? (
            <div className="grid grid-cols-2 gap-2 px-4 pt-3">
              {[false, true].map((vectors) => {
                const active = (
                  vectors
                    ? query.data?.embedding_providers
                    : query.data?.providers
                )?.find((p) => p.active);
                return (
                  <button
                    type="button"
                    key={String(vectors)}
                    disabled={busy}
                    aria-pressed={embedding === vectors}
                    className="rounded-lg border border-line px-3 py-2 text-left aria-pressed:border-accent aria-pressed:bg-accent/10"
                    onClick={() => setEmbedding(vectors)}
                  >
                    <strong>{vectors ? "Embeddings" : "Chat"}</strong>
                    <span className="block text-xs text-muted">
                      {active?.name ?? "Choose provider"}
                    </span>
                  </button>
                );
              })}
            </div>
          ) : null}
          <ProviderEditor
            key={String(embedding)}
            embedding={embedding}
            data={query.data}
            initial={initial}
          />
        </>
      ) : query.data ? (
        <p role="alert" className="p-5">
          No providers available.
        </p>
      ) : null}
    </dialog>
  );
}

function ProviderEditor({
  embedding,
  data,
  initial,
}: {
  embedding: boolean;
  data: ProvidersResponse;
  initial: ProviderEntry;
}) {
  const client = useQueryClient();
  const entries = (response: ProvidersResponse) =>
    embedding ? (response.embedding_providers ?? []) : response.providers;
  const sharing = (response: ProvidersResponse) =>
    embedding ? !!response.embedding_sharing : response.source_sharing;
  const modelFor = (entry: ProviderEntry) =>
    embedding
      ? entry.embedding_model || entry.default_embedding_model || ""
      : entry.chat_model;
  const providers = entries(data);
  const [selectedId, setSelectedId] = useState(initial.id);
  const drafts = useRef(new Map<string, ProviderDraft>());
  const selected =
    providers.find((entry) => entry.id === selectedId) ?? initial;
  const [baseUrl, setBaseUrl] = useState(initial.base_url);
  const [apiKey, setApiKey] = useState("");
  const [chatModel, setChatModel] = useState(modelFor(initial));
  const chatModelRef = useRef<HTMLInputElement>(null);
  const [allowSharing, setAllowSharing] = useState(
    initial.active && sharing(data),
  );
  const sharingLocked =
    data.sharing_locked ||
    (selected.auth_kind === "oauth" && data.chatgpt_sharing_locked);
  const sharingEnabled = !sharingLocked && allowSharing;

  function loadProfile(
    entry: ProviderEntry,
    sharing: boolean,
    draft?: ProviderDraft,
  ) {
    setSelectedId(entry.id);
    setBaseUrl(draft?.baseUrl ?? entry.base_url);
    setChatModel(draft?.chatModel ?? modelFor(entry));
    setApiKey("");
    setAllowSharing(
      entry.active &&
        sharing &&
        !draft?.sharingOff &&
        (!draft || draft.baseUrl.trim() === entry.base_url),
    );
  }

  const request = useMutation({
    mutationKey: providersKey,
    gcTime: 0,
    mutationFn: async (action: Action) => {
      const path = (suffix = "") =>
        `/experience/providers/${selected.id}${suffix}${embedding ? "?role=embedding" : ""}`;
      const connection = {
        base_url: baseUrl.trim() || undefined,
        api_key: apiKey.trim() || undefined,
        [embedding ? "embedding_model" : "chat_model"]:
          chatModel.trim() || undefined,
      };
      switch (action) {
        case "test":
          return api<TestResponse>(path("/test"), {
            method: "POST",
            body: JSON.stringify(connection),
          });
        case "disable":
          return api<ProvidersResponse>(
            "/experience/providers/source-sharing",
            {
              method: "POST",
              body: JSON.stringify({ enabled: false }),
            },
          );
        case "activate":
          return api<ProvidersResponse>(path("/activate"), {
            method: "POST",
            body: JSON.stringify({ enabled: sharingEnabled }),
          });
        case "disconnect":
          return api<ProvidersResponse>(path(), { method: "DELETE" });
        case "save":
          return api<ProvidersResponse>(path(), {
            method: "POST",
            body: JSON.stringify({
              ...connection,
              allow_source_sharing: sharingEnabled,
              activate: true,
            }),
          });
      }
    },
    onSuccess: (result, action) => {
      if ("ok" in result) {
        client.invalidateQueries({ queryKey: providersKey });
        client.invalidateQueries({ queryKey: ["experience-settings"] });
        return;
      }
      client.setQueryData(providersKey, result);
      client.invalidateQueries({ queryKey: ["experience-settings"] });
      if (action === "disable") {
        setAllowSharing(false);
        return;
      }
      const updated = entries(result).find((entry) => entry.id === selectedId);
      if (updated) loadProfile(updated, sharing(result));
    },
  });
  const busy = request.isPending;
  const needsSignIn = selected.auth_kind === "oauth" && !selected.oauth_ready;
  const endpointChanged = baseUrl.trim() !== selected.base_url;
  const edited =
    endpointChanged || !!apiKey.trim() || chatModel !== modelFor(selected);
  const keyOptional =
    selected.auth_kind === "optional" || selected.id === "custom";
  const needsFreshKey = endpointChanged && selected.has_api_key;
  const keyRequired =
    needsFreshKey ||
    (selected.auth_kind === "api_key" && !keyOptional && !selected.has_api_key);
  const incomplete =
    needsSignIn ||
    !chatModel.trim() ||
    (selected.auth_kind !== "oauth" && !baseUrl.trim()) ||
    (keyRequired && !apiKey.trim());
  const testResult = request.data && "ok" in request.data ? request.data : null;
  const statusMessage =
    request.isSuccess && request.variables !== "test"
      ? {
          save: `Saved ${selected.name} as the active provider.`,
          activate: `Made ${selected.name} active.`,
          disconnect: `Disconnected ${selected.name}.`,
          disable: "Global source sharing is off.",
        }[request.variables]
      : null;

  function selectProvider(entry: ProviderEntry) {
    if (entry.id === selectedId) return;
    request.reset();
    // Keep edits only while the dialog is open. Never restore keys or a new opt-in.
    drafts.current.set(selected.id, {
      baseUrl,
      chatModel,
      sharingOff: !sharingEnabled,
    });
    loadProfile(entry, sharing(data), drafts.current.get(entry.id));
    drafts.current.delete(entry.id);
  }

  const feedbackRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (request.isError || request.isSuccess) {
      feedbackRef.current?.focus({ preventScroll: true });
      feedbackRef.current?.scrollIntoView({ block: "nearest" });
    }
  }, [request.isError, request.isSuccess]);

  const modelSuggestions = Array.from(
    new Set([
      ...(embedding
        ? selected.default_embedding_model
          ? [selected.default_embedding_model]
          : []
        : selected.suggested_models),
      ...(testResult?.models ?? []),
    ]),
  ).slice(0, 12);

  return (
    <div>
      <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-3 [overflow-wrap:anywhere] empty:hidden">
        {(data.source_sharing || data.embedding_sharing) && (
          <button
            type="button"
            className="action"
            disabled={busy}
            onClick={() => request.mutate("disable")}
          >
            Turn off global sharing
          </button>
        )}
        {request.variables === "disable" && (
          <div ref={feedbackRef} tabIndex={-1}>
            {request.error && <p role="alert">{request.error.message}</p>}
            {statusMessage && <p role="status">{statusMessage}</p>}
          </div>
        )}
      </div>
      <div className="grid grid-cols-1 md:grid-cols-[240px_minmax(0,1fr)]">
        <label className="block min-w-0 px-4 pt-4 text-sm font-medium md:hidden">
          Provider
          <select
            value={selected.id}
            disabled={busy}
            className={`mt-1 ${providerField}`}
            onChange={(event) =>
              selectProvider(providers[event.target.selectedIndex])
            }
          >
            {providers.map((entry) => (
              <option key={entry.id} value={entry.id}>
                {entry.name}
                {entry.active ? " (active)" : entry.saved ? " (saved)" : ""}
              </option>
            ))}
          </select>
        </label>
        <nav
          aria-label="Supported AI providers"
          className="hidden space-y-1 border-r border-line bg-bg/50 p-3 md:block"
        >
          {providers.map((entry) => {
            const isSelected = entry.id === selected.id;
            return (
              <button
                key={entry.id}
                type="button"
                disabled={busy}
                onClick={() => selectProvider(entry)}
                aria-current={isSelected ? "true" : undefined}
                className={`flex min-h-10 w-full items-center justify-between gap-2 rounded-lg border px-3 py-2 text-left text-sm transition-colors ${
                  isSelected
                    ? "border-accent bg-accent/10 font-semibold"
                    : "border-transparent hover:border-line hover:bg-bg/60"
                }`}
              >
                <span className="min-w-0 [overflow-wrap:anywhere]">
                  {entry.name}
                </span>
                <span className="flex shrink-0 items-center gap-1">
                  {entry.active ? (
                    <span className="rounded bg-accent/15 px-1.5 py-0.5 text-[10px] font-semibold text-accent">
                      Active
                    </span>
                  ) : entry.saved ? (
                    <span className="rounded border border-line px-1.5 py-0.5 text-[10px] text-muted">
                      Saved
                    </span>
                  ) : null}
                </span>
              </button>
            );
          })}
        </nav>

        <form
          className="min-w-0 p-4 [overflow-wrap:anywhere] md:px-5 max-md:[&_button]:min-h-10"
          onChange={() => request.reset()}
          onSubmit={(event) => {
            event.preventDefault();
            if (!busy && !incomplete) request.mutate("save");
          }}
        >
          <fieldset disabled={busy} className="min-w-0 space-y-3.5">
            <div className="space-y-1">
              <h3 className="text-base font-semibold">{selected.name}</h3>
              <p className="text-sm text-muted">{selected.description}</p>
              {!testResult && (
                <p className="text-xs text-muted">
                  Connection ·{" "}
                  {edited
                    ? "Untested changes"
                    : checkLabel(selected.last_check)}
                </p>
              )}
            </div>

            {selected.auth_kind === "oauth" && (
              <ChatGPTSignIn ready={selected.oauth_ready} />
            )}

            {selected.protocol !== "chatgpt_responses" && (
              <label className="grid min-w-0 gap-1">
                <span className="font-medium">Base URL</span>
                <input
                  type="url"
                  value={baseUrl}
                  onChange={(event) => {
                    setBaseUrl(event.target.value);
                    setApiKey("");
                    setAllowSharing(false);
                  }}
                  placeholder={
                    selected.default_base_url || "https://example.com/v1"
                  }
                  className={`${providerField} md:font-mono`}
                  required
                />
              </label>
            )}

            {(selected.auth_kind === "api_key" ||
              selected.auth_kind === "optional") && (
              <div className="space-y-1">
                <div className="flex flex-wrap items-center justify-between gap-x-2">
                  <label htmlFor="provider-key" className="font-medium">
                    API Key
                    {keyRequired
                      ? " (required)"
                      : keyOptional
                        ? " (optional)"
                        : ""}
                  </label>
                  {selected.key_url && (
                    <a
                      href={selected.key_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex min-h-6 items-center text-accent underline underline-offset-2"
                    >
                      Get API key
                    </a>
                  )}
                </div>
                <input
                  id="provider-key"
                  type="password"
                  autoComplete="off"
                  required={keyRequired}
                  aria-describedby="provider-key-help"
                  value={apiKey}
                  onChange={(event) => setApiKey(event.target.value)}
                  placeholder={
                    selected.has_api_key && !endpointChanged
                      ? "Saved key"
                      : "Paste your API key"
                  }
                  className={`${providerField} font-mono`}
                />
                <span
                  id="provider-key-help"
                  className="block text-[13px] leading-snug text-muted"
                >
                  {needsFreshKey
                    ? "Enter a new key for this URL. The saved key stays with the previous URL."
                    : selected.has_api_key
                      ? "Leave blank to keep the key saved on this machine."
                      : "Keys are saved on this machine. Only enter a key for a URL you trust."}
                </span>
              </div>
            )}

            <div className="space-y-1.5">
              <label className="grid min-w-0 gap-1">
                <span className="font-medium">
                  {embedding ? "Embedding Model" : "Chat Model"}
                </span>
                <input
                  ref={chatModelRef}
                  type="text"
                  value={chatModel}
                  onChange={(event) => setChatModel(event.target.value)}
                  placeholder={
                    (embedding
                      ? selected.default_embedding_model
                      : selected.default_chat_model) || "model-id"
                  }
                  className={`${providerField} font-mono`}
                  required
                />
              </label>
              {!embedding && selected.id === "openrouter" && (
                <p className="text-xs text-muted">
                  {chatModel.trim() === "openrouter/free" ||
                  chatModel.trim().endsWith(":free")
                    ? "Free routing uses available providers. Model availability and daily limits vary."
                    : "This model may cost credits. Choose openrouter/free for free routing."}
                </p>
              )}
              {!embedding && selected.id === "groq" && (
                <p className="text-xs text-muted">
                  Use a Groq Free Plan key to avoid charges. Your account sets
                  the rate limits.
                </p>
              )}
              {modelSuggestions.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {modelSuggestions.map((model) => (
                    <button
                      key={model}
                      type="button"
                      aria-pressed={model === chatModel}
                      className="min-h-8 max-w-full rounded-md border border-line px-2 py-1 font-mono text-xs hover:bg-bg aria-pressed:border-accent aria-pressed:bg-accent/10"
                      onClick={(event) => {
                        // Test-only suggestions disappear when the request resets.
                        if (event.detail === 0 && testResult) {
                          chatModelRef.current?.focus();
                        }
                        request.reset();
                        setChatModel(model);
                      }}
                    >
                      {model}
                    </button>
                  ))}
                </div>
              )}
            </div>

            <label className="flex items-start gap-2.5 rounded-lg border border-line bg-bg/60 p-3 text-[13px] leading-snug">
              <input
                type="checkbox"
                checked={sharingEnabled}
                disabled={busy || sharingLocked}
                onChange={(event) => setAllowSharing(event.target.checked)}
                className="mt-0.5 size-4 shrink-0"
              />
              <span>
                {sharingLocked
                  ? "Source sharing is disabled by your environment settings."
                  : embedding
                    ? "Allow this embedding provider to receive indexed code and search queries. Local projects also need permission in Settings."
                    : "Allow this provider to receive questions and indexed code after you save or activate it. Local projects also need permission in Settings."}
              </span>
            </label>

            <p className="text-[13px] leading-snug text-muted">
              Testing sends a short sample to the selected model and may use
              paid quota. Tests never send project code.
            </p>
            {request.variables !== "disable" && !request.isIdle && (
              <div ref={feedbackRef} tabIndex={-1}>
                {testResult && (
                  <p
                    role={testResult.ok ? "status" : "alert"}
                    className="text-sm font-medium"
                  >
                    {testResult.message}
                  </p>
                )}

                {statusMessage && (
                  <p role="status" className="text-xs text-accent">
                    {statusMessage}
                  </p>
                )}

                {request.error && <p role="alert">{request.error.message}</p>}
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3 max-sm:flex-col max-sm:items-stretch max-sm:[&_button]:min-h-11!">
              <div className="flex flex-wrap gap-2 max-sm:flex-col">
                <button
                  type="submit"
                  className="action fg-primary text-xs"
                  disabled={busy || incomplete}
                >
                  {busy && request.variables === "save"
                    ? "Saving…"
                    : "Save & activate"}
                </button>
                <button
                  type="button"
                  className="action text-xs"
                  disabled={busy || incomplete}
                  onClick={(event) => {
                    if (event.currentTarget.form?.reportValidity())
                      request.mutate("test");
                  }}
                >
                  {busy && request.variables === "test"
                    ? "Testing…"
                    : "Test connection"}
                </button>
                {selected.configured && !selected.active && !edited && (
                  <button
                    type="button"
                    className="action text-xs"
                    disabled={busy || needsSignIn}
                    onClick={() => request.mutate("activate")}
                  >
                    Make active
                  </button>
                )}
              </div>
              {selected.saved && (
                <button
                  type="button"
                  className="action text-xs"
                  disabled={busy}
                  onClick={() => request.mutate("disconnect")}
                >
                  Disconnect
                </button>
              )}
            </div>
          </fieldset>
        </form>
      </div>
    </div>
  );
}
