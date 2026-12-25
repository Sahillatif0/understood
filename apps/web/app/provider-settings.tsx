"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { api } from "./api";

export type ProviderEntry = {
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
};

type TestResponse = {
  ok: boolean;
  message: string;
  models?: string[];
};

export function ProviderSettingsDialog({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const client = useQueryClient();
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [selectedId, setSelectedId] = useState<string>("openai");
  const [baseUrl, setBaseUrl] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [chatModel, setChatModel] = useState("");
  const [embeddingModel, setEmbeddingModel] = useState("");
  const [allowSharing, setAllowSharing] = useState(false);
  const [testResult, setTestResult] = useState<TestResponse | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  const query = useQuery({
    queryKey: ["experience-providers"],
    queryFn: () => api<ProvidersResponse>("/experience/providers"),
    enabled: open,
  });

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (open && !dialog.open) {
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  const providers = query.data?.providers ?? [];
  const selected =
    providers.find((entry) => entry.id === selectedId) ?? providers[0];

  // Sync active provider into selection when first loaded.
  const initializedRef = useRef(false);
  useEffect(() => {
    if (!open) {
      initializedRef.current = false;
      setApiKey("");
      return;
    }
    if (query.data && !initializedRef.current) {
      initializedRef.current = true;
      const initial =
        query.data.providers.find((p) => p.active) ??
        query.data.providers.find((p) => p.configured) ??
        query.data.providers[0];
      if (initial) {
        setSelectedId(initial.id);
        setBaseUrl(initial.base_url);
        setChatModel(initial.chat_model);
        setEmbeddingModel(initial.embedding_model);
        setApiKey("");
      }
      setAllowSharing(query.data.source_sharing);
      setTestResult(null);
      setStatusMessage(null);
    }
  }, [open, query.data]);

  function selectProvider(entry: ProviderEntry) {
    setAllowSharing(entry.active && !!query.data?.source_sharing);
    setSelectedId(entry.id);
    setBaseUrl(entry.base_url);
    setChatModel(entry.chat_model);
    setEmbeddingModel(entry.embedding_model);
    setApiKey("");
    setTestResult(null);
    setStatusMessage(null);
  }

  function syncAfterMutation(data: ProvidersResponse, message: string) {
    client.setQueryData(["experience-providers"], data);
    client.invalidateQueries({ queryKey: ["experience-settings"] });
    const updated = data.providers.find((entry) => entry.id === selectedId);
    if (updated) selectProvider(updated);
    setAllowSharing(!!updated?.active && data.source_sharing);
    setApiKey("");
    setStatusMessage(message);
  }

  const sharingLocked =
    selected?.auth_kind === "oauth"
      ? query.data?.chatgpt_sharing_locked
      : query.data?.sharing_locked;
  const sharingEnabled = !sharingLocked && allowSharing;

  const saveMutation = useMutation({
    mutationFn: (entry: ProviderEntry) =>
      api<ProvidersResponse>(`/experience/providers/${entry.id}`, {
        method: "POST",
        body: JSON.stringify({
          base_url: baseUrl.trim() || undefined,
          api_key: apiKey.trim() || undefined,
          chat_model: chatModel.trim() || undefined,
          embedding_model: entry.supports_embeddings
            ? embeddingModel.trim() || undefined
            : undefined,
          allow_source_sharing: sharingEnabled,
          activate: true,
        }),
      }),
    onSuccess: (data, entry) => {
      syncAfterMutation(data, `Connected ${entry.name}.`);
    },
  });

  const activateMutation = useMutation({
    mutationFn: (entry: ProviderEntry) =>
      api<ProvidersResponse>(`/experience/providers/${entry.id}/activate`, {
        method: "POST",
        body: JSON.stringify({ enabled: sharingEnabled }),
      }),
    onSuccess: (data, entry) => {
      syncAfterMutation(data, `Switched active provider to ${entry.name}.`);
    },
  });

  const disconnectMutation = useMutation({
    mutationFn: (entry: ProviderEntry) =>
      api<ProvidersResponse>(`/experience/providers/${entry.id}`, {
        method: "DELETE",
      }),
    onSuccess: (data, entry) => {
      syncAfterMutation(data, `Disconnected ${entry.name}.`);
    },
  });

  const testMutation = useMutation({
    mutationFn: (entry: ProviderEntry) =>
      api<TestResponse>(`/experience/providers/${entry.id}/test`, {
        method: "POST",
        body: JSON.stringify({
          base_url: baseUrl.trim() || undefined,
          api_key: apiKey.trim() || undefined,
          chat_model: chatModel.trim() || undefined,
        }),
      }),
    onSuccess: (result) => {
      setTestResult(result);
    },
  });

  const busy =
    saveMutation.isPending ||
    activateMutation.isPending ||
    disconnectMutation.isPending ||
    testMutation.isPending;

  const modelSuggestions = Array.from(
    new Set([
      ...(selected?.suggested_models ?? []),
      ...(testResult?.models ?? []),
    ]),
  ).slice(0, 12);

  return (
    <dialog
      ref={dialogRef}
      aria-label="Connect AI provider"
      className="m-auto max-h-[90dvh] w-[min(92vw,760px)] overflow-y-auto rounded-xl border border-line bg-panel p-0 text-sm text-ink shadow-xl backdrop:bg-black/45"
      onCancel={(event) => {
        event.preventDefault();
        onClose();
      }}
      onClose={onClose}
    >
      <div className="flex items-center justify-between border-b border-line px-5 py-4">
        <div>
          <h2 className="text-base font-semibold">AI Providers</h2>
          <p className="text-xs text-muted">
            Connect any AI provider. Keys are stored privately on this machine
            and never returned to the browser.
          </p>
        </div>
        <button
          type="button"
          className="action text-xs"
          onClick={onClose}
          aria-label="Close AI providers dialog"
        >
          Close
        </button>
      </div>

      {query.isPending && (
        <p className="p-6 text-xs text-muted" role="status">
          Loading providers…
        </p>
      )}

      {query.error && (
        <div className="space-y-2 p-6">
          <p className="text-xs text-warn" role="alert">
            {query.error instanceof Error
              ? query.error.message
              : "Could not load providers."}
          </p>
          <button
            type="button"
            className="action text-xs"
            onClick={() => query.refetch()}
          >
            Retry
          </button>
        </div>
      )}

      {query.data && selected && (
        <div className="grid gap-0 md:grid-cols-[240px_1fr]">
          <nav
            aria-label="Supported AI providers"
            className="max-h-44 md:max-h-[420px] space-y-1 overflow-y-auto border-b border-line p-3 md:border-r md:border-b-0"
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
                  className={`flex w-full items-center justify-between gap-2 rounded-lg border px-3 py-2 text-left text-xs transition-colors ${
                    isSelected
                      ? "border-accent bg-bg font-medium"
                      : "border-transparent hover:border-line hover:bg-bg/60"
                  }`}
                >
                  <span className="truncate">{entry.name}</span>
                  <span className="flex shrink-0 items-center gap-1">
                    {entry.active ? (
                      <span className="rounded bg-accent/15 px-1.5 py-0.5 text-[10px] font-semibold text-accent">
                        Active
                      </span>
                    ) : entry.configured ? (
                      <span className="rounded border border-line px-1.5 py-0.5 text-[10px] text-muted">
                        Ready
                      </span>
                    ) : entry.local ? (
                      <span className="rounded border border-line px-1.5 py-0.5 text-[10px] text-muted">
                        Local
                      </span>
                    ) : null}
                  </span>
                </button>
              );
            })}
          </nav>

          <form
            className="min-w-0 space-y-4 p-5 [overflow-wrap:anywhere]"
            onSubmit={(event) => {
              event.preventDefault();
              setStatusMessage(null);
              saveMutation.mutate(selected);
            }}
          >
            <div className="space-y-1">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-semibold">{selected.name}</h3>
                {selected.key_url && (
                  <a
                    href={selected.key_url}
                    target="_blank"
                    rel="noreferrer"
                    className="text-xs text-accent underline underline-offset-2"
                  >
                    Get API key
                  </a>
                )}
              </div>
              <p className="text-xs text-muted">{selected.description}</p>
            </div>

            {selected.auth_kind === "oauth" && (
              <div className="space-y-2 rounded-lg border border-line bg-bg p-3 text-xs">
                <p>
                  Local ChatGPT session:{" "}
                  <strong>
                    {selected.oauth_ready ? "Signed in" : "Not signed in"}
                  </strong>
                </p>
                {!selected.oauth_ready && selected.env_hint && (
                  <p className="text-muted">
                    Run in a terminal first:{" "}
                    <code className="rounded border border-line px-1.5 py-0.5 font-mono text-[11px]">
                      {selected.env_hint}
                    </code>
                  </p>
                )}
              </div>
            )}

            {selected.protocol !== "chatgpt_responses" && (
              <label className="block space-y-1 text-xs">
                <span className="font-medium">Base URL</span>
                <input
                  type="url"
                  value={baseUrl}
                  onChange={(event) => {
                    setBaseUrl(event.target.value);
                    setApiKey("");
                    setAllowSharing(false);
                    setTestResult(null);
                  }}
                  placeholder={
                    selected.default_base_url || "https://example.com/v1"
                  }
                  className="w-full rounded-lg border border-line bg-bg px-3 py-2 font-mono text-xs"
                  required
                />
              </label>
            )}

            {(selected.auth_kind === "api_key" ||
              selected.auth_kind === "optional") && (
              <label className="block space-y-1 text-xs">
                <span className="font-medium">
                  API Key
                  {selected.auth_kind === "optional" ? " (optional)" : ""}
                </span>
                <input
                  type="password"
                  autoComplete="off"
                  value={apiKey}
                  onChange={(event) => setApiKey(event.target.value)}
                  placeholder={
                    selected.has_api_key && baseUrl === selected.base_url
                      ? "Saved — leave blank to keep existing key"
                      : "Paste your API key"
                  }
                  className="w-full rounded-lg border border-line bg-bg px-3 py-2 font-mono text-xs"
                />
              </label>
            )}

            <div className="space-y-1.5">
              <label className="block space-y-1 text-xs">
                <span className="font-medium">Chat Model</span>
                <input
                  type="text"
                  value={chatModel}
                  onChange={(event) => setChatModel(event.target.value)}
                  placeholder={selected.default_chat_model || "model-id"}
                  className="w-full rounded-lg border border-line bg-bg px-3 py-2 font-mono text-xs"
                  required
                />
              </label>
              {modelSuggestions.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {modelSuggestions.map((model) => (
                    <button
                      key={model}
                      type="button"
                      className="rounded border border-line px-2 py-0.5 font-mono text-[11px] hover:bg-bg"
                      onClick={() => setChatModel(model)}
                    >
                      {model}
                    </button>
                  ))}
                </div>
              )}
            </div>

            {selected.supports_embeddings && (
              <label className="block space-y-1 text-xs">
                <span className="font-medium">Embedding Model (optional)</span>
                <input
                  type="text"
                  value={embeddingModel}
                  onChange={(event) => setEmbeddingModel(event.target.value)}
                  placeholder={
                    selected.default_embedding_model ?? "Leave blank to skip"
                  }
                  className="w-full rounded-lg border border-line bg-bg px-3 py-2 font-mono text-xs"
                />
              </label>
            )}

            <label className="flex items-start gap-2 rounded-lg border border-line bg-bg/60 p-3 text-xs">
              <input
                type="checkbox"
                checked={sharingEnabled}
                disabled={busy || sharingLocked}
                onChange={(event) => setAllowSharing(event.target.checked)}
                className="mt-0.5"
              />
              <span>
                {sharingLocked
                  ? "Source sharing is disabled by your environment settings."
                  : "Allow this provider to receive questions and indexed source for answers and optional embeddings. Local projects also require project permission."}
              </span>
            </label>

            {testResult && (
              <p
                role="status"
                className={`text-xs ${testResult.ok ? "text-accent" : "text-warn"}`}
              >
                {testResult.message}
              </p>
            )}

            {statusMessage && (
              <p role="status" className="text-xs text-accent">
                {statusMessage}
              </p>
            )}

            {(saveMutation.error ||
              activateMutation.error ||
              disconnectMutation.error ||
              testMutation.error) && (
              <p role="alert" className="text-xs text-warn">
                {(
                  saveMutation.error ??
                  activateMutation.error ??
                  disconnectMutation.error ??
                  testMutation.error
                )?.message ?? "Request failed."}
              </p>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
              <div className="flex flex-wrap gap-2">
                <button
                  type="submit"
                  className="action fg-primary text-xs"
                  disabled={
                    busy ||
                    (selected.auth_kind === "oauth" && !selected.oauth_ready)
                  }
                >
                  {saveMutation.isPending ? "Saving…" : "Save & Connect"}
                </button>
                <button
                  type="button"
                  className="action text-xs"
                  disabled={busy}
                  onClick={() => {
                    setTestResult(null);
                    testMutation.mutate(selected);
                  }}
                >
                  {testMutation.isPending ? "Testing…" : "Test connection"}
                </button>
                {selected.configured && !selected.active && (
                  <button
                    type="button"
                    className="action text-xs"
                    disabled={busy}
                    onClick={() => activateMutation.mutate(selected)}
                  >
                    Make active
                  </button>
                )}
              </div>
              {selected.saved && (
                <button
                  type="button"
                  className="action text-xs text-warn"
                  disabled={busy}
                  onClick={() => disconnectMutation.mutate(selected)}
                >
                  Disconnect
                </button>
              )}
            </div>
          </form>
        </div>
      )}
    </dialog>
  );
}
