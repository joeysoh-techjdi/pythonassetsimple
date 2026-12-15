/* Calls the JSON API. */

/* Returns {ok, status, data}; data is the JSON answer, or null. */
export async function api(method, url, body) {
  const options = { method, headers: { Accept: "application/json" } };
  if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(url, options);
  const data = await response.json().catch(() => null);
  return { ok: response.ok, status: response.status, data };
}

/* The {field: [messages]} of a failed call, even when the server sent no JSON. */
export function errorsOf(result) {
  return result.data?.errors ?? { _form: [`Something went wrong (error ${result.status}).`] };
}

/* Every message of a failed call as one line. */
export function errorText(result) {
  return Object.values(errorsOf(result)).flat().join(" ");
}
