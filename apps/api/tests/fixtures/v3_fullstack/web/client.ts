export function login(user: string) { return fetch("/api/account/login", {method: "POST", body: user}); }
export function listNotes() { return fetch("/api/notes", {method: "GET"}); }
export function title() { return "Notes"; }
