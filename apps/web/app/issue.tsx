export function Issue({ error }: { error: Error | null }) {
  return error ? (
    <p className="text-sm text-warn" role="alert">
      {error.message}
    </p>
  ) : null;
}
