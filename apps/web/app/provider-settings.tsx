"use client";

import {
  useIsMutating,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";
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

const providersKey = ["experience-providers"];
type Action = "save" | "activate" | "disconnect" | "test" | "disable";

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

  const providers = query.data?.providers ?? [];
  const initial =
    providers.find((p) => p.active) ??
    providers.find((p) => p.configured) ??
    providers[0];

  return (
    <dialog
      ref={dialogRef}
      aria-label="Connect AI provider"
      className="m-auto max-h-[92dvh] w-[min(94vw,820px)] overflow-y-auto overscroll-contain rounded-xl border border-line bg-panel p-0 text-sm text-ink shadow-xl backdrop:bg-black/45"
      onClose={onClose}
    >
      <div className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-line bg-panel px-4 py-3">
        <h2 className="text-base font-semibold">AI providers</h2>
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
        <ProviderEditor data={query.data} initial={initial} />
      ) : query.data ? (
        <p role="alert" className="p-5">
          No providers available.
        </p>
      ) : null}
    </dialog>
  );
}

function ProviderEditor({
  data,
  initial,
}: {
  data: ProvidersResponse;
  initial: ProviderEntry;
}) {
  const client = useQueryClient();
  const { providers } = data;
  const [selectedId, setSelectedId] = useState(initial.id);
  const selected =
    providers.find((entry) => entry.id === selectedId) ?? initial;
  const [baseUrl, setBaseUrl] = useState(initial.base_url);
  const [apiKey, setApiKey] = useState("");
  const [chatModel, setChatModel] = useState(initial.chat_model);
  const [embeddingModel, setEmbeddingModel] = useState(initial.embedding_model);
  const [allowSharing, setAllowSharing] = useState(
    initial.active && data.source_sharing,
  );
  const sharingLocked =
    data.sharing_locked ||
    (selected.auth_kind === "oauth" && data.chatgpt_sharing_locked);
  const sharingEnabled = !sharingLocked && allowSharing;

  function loadProfile(entry: ProviderEntry, sharing: boolean) {
    setSelectedId(entry.id);
    setBaseUrl(entry.base_url);
    setChatModel(entry.chat_model);
    setEmbeddingModel(entry.embedding_model);
    setApiKey("");
    setAllowSharing(entry.active && sharing);
  }

  const request = useMutation({
    mutationKey: providersKey,
    gcTime: 0,
    mutationFn: async (action: Action) => {
      const path = `/experience/providers/${selected.id}`;
      const connection = {
        base_url: baseUrl.trim() || undefined,
        api_key: apiKey.trim() || undefined,
        chat_model: chatModel.trim() || undefined,
      };
      switch (action) {
        case "test":
          return api<TestResponse>(`${path}/test`, {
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
          return api<ProvidersResponse>(`${path}/activate`, {
            method: "POST",
            body: JSON.stringify({ enabled: sharingEnabled }),
          });
        case "disconnect":
          return api<ProvidersResponse>(path, { method: "DELETE" });
        case "save":
          return api<ProvidersResponse>(path, {
            method: "POST",
            body: JSON.stringify({
              ...connection,
              embedding_model: selected.supports_embeddings
                ? embeddingModel.trim() || undefined
                : undefined,
              allow_source_sharing: sharingEnabled,
              activate: true,
            }),
          });
      }
    },
    onSuccess: (result, action) => {
      if ("ok" in result) return;
      client.setQueryData(providersKey, result);
      client.invalidateQueries({ queryKey: ["experience-settings"] });
      if (action === "disable") {
        setAllowSharing(false);
        return;
      }
      const updated = result.providers.find((entry) => entry.id === selectedId);
      if (updated) loadProfile(updated, result.source_sharing);
    },
  });
  const busy = request.isPending;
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
    loadProfile(entry, data.source_sharing);
  }

  const modelSuggestions = Array.from(
    new Set([
      ...(selected?.suggested_models ?? []),
      ...(testResult?.models ?? []),
    ]),
  ).slice(0, 12);

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-3">
        <p role="status">
          Global source sharing · {data.source_sharing ? "Enabled" : "Off"}
        </p>
        {data.source_sharing && (
          <button
            type="button"
            className="action"
            disabled={busy}
            onClick={() => request.mutate("disable")}
          >
            Turn off global sharing
          </button>
        )}
        {request.variables === "disable" && request.error && (
          <p role="alert">{request.error.message}</p>
        )}
      </div>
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
          className="min-w-0 p-5 [overflow-wrap:anywhere]"
          onChange={() => request.reset()}
          onSubmit={(event) => {
            event.preventDefault();
            if (
              !busy &&
              (selected.auth_kind !== "oauth" || selected.oauth_ready)
            )
              request.mutate("save");
          }}
        >
          <fieldset disabled={busy} className="min-w-0 space-y-4">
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
                      onClick={() => {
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

            {request.variables !== "disable" && request.error && (
              <p role="alert">{request.error.message}</p>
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
                  {busy && request.variables === "save"
                    ? "Saving…"
                    : "Save & activate"}
                </button>
                <button
                  type="button"
                  className="action text-xs"
                  disabled={busy}
                  onClick={() => request.mutate("test")}
                >
                  {busy && request.variables === "test"
                    ? "Testing…"
                    : "Test connection"}
                </button>
                {selected.configured && !selected.active && (
                  <button
                    type="button"
                    className="action text-xs"
                    disabled={busy}
                    onClick={() => request.mutate("activate")}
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
