// fetch() wrapper with the Django CSRF token and loading / empty / error states (Constitution III).

export class ApiError extends Error {
  constructor(status, code, message, data) {
    super(message || code || `HTTP ${status}`);
    this.status = status;
    this.code = code;
    this.data = data;
  }
}

export function csrfToken() {
  const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  if (match) return decodeURIComponent(match[1]);
  const input = document.querySelector("input[name=csrfmiddlewaretoken]");
  return input ? input.value : "";
}

export async function fetchJSON(url, { method = "GET", body, signal } = {}) {
  const headers = { Accept: "application/json", "X-Requested-With": "XMLHttpRequest" };
  let payload = body;
  if (method !== "GET") headers["X-CSRFToken"] = csrfToken();
  if (body && !(body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  const response = await fetch(url, { method, headers, body: payload, signal, credentials: "same-origin" });
  let data = null;
  try {
    data = await response.json();
  } catch {
    data = null;
  }
  if (!response.ok) {
    const err = (data && data.error) || {};
    throw new ApiError(response.status, err.code, err.message, data);
  }
  return data;
}

// GET a server-rendered page as text, so a module can swap one part of it in place.
export async function fetchHTML(url, { signal } = {}) {
  const headers = { Accept: "text/html", "X-Requested-With": "XMLHttpRequest" };
  const response = await fetch(url, { headers, signal, credentials: "same-origin" });
  if (!response.ok) throw new ApiError(response.status);
  return response.text();
}

// Show exactly one of the .js-loading / .js-empty / .js-error helpers inside `container`.
export function setState(container, state) {
  if (!container) return;
  container.dataset.state = state;
  ["loading", "empty", "error"].forEach((name) => {
    container.querySelectorAll(`:scope > .js-${name}`).forEach((node) => {
      node.hidden = name !== state;
    });
  });
}
