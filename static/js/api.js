/* Calls the JSON API. */

/* Returns {ok, status, data}; data is the JSON answer, or null.
 * Never throws: when the server cannot be reached, status is 0. */
export async function api(method, url, body) {
  const options = { method, headers: { Accept: "application/json" } };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    return { ok: false, status: 0, data: null }; // offline, or the server is down
  }
  const data = await response.json().catch(() => null);
  return { ok: response.ok, status: response.status, data };
}

const CONTACT = "If the problem continues, please contact the site administrator.";

/* The {field: [messages]} of a failed call, even when the server sent no JSON.
 * Errors without JSON get three messages, like the API's own (api/__init__.py):
 * what happened, its possible causes, and who to ask. */
export function errorsOf(result) {
  if (result.data?.errors) return result.data.errors;
  if (result.status === 0) {
    return { _form: [
      "The server could not be reached.",
      "Possible causes: the server is not running, or the network connection is down.",
      CONTACT,
    ] };
  }
  return { _form: [
    `The server sent an unexpected response (error ${result.status}).`,
    "Possible causes: the server is restarting, or a fault in the application.",
    CONTACT,
  ] };
}

/* Every message of a failed call as one line. */
export function errorText(result) {
  return Object.values(errorsOf(result)).flat().join(" ");
}
