// Cliente de la API del cerebro. El token se guarda solo en este navegador.

const KEY = "white_token";

export class ErrorAccess extends Error {}

export const token = {
  read: () => localStorage.getItem(KEY) || "",
  save: (t) => localStorage.setItem(KEY, t.trim()),
  erase: () => localStorage.removeItem(KEY),
};

export async function api(path, { method = "GET", body } = {}) {
  const options = {
    method: method,
    headers: { Authorization: `Bearer ${token.read()}` },
  };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const r = await fetch(path, options);
  if (r.status === 401) throw new ErrorAccess("Token no válido");
  if (!r.ok) {
    let detail = r.statusText;
    try { detail = (await r.json()).detail || detail; } catch { /* sin cuerpo */ }
    throw new Error(detail);
  }
  return r.json();
}
