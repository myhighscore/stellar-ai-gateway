// Calls to the gateway's own HTTP interface.

export class GatewayUnreachable extends Error {}

export async function call(path, { token, body } = {}) {
  const headers = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body) headers['Content-Type'] = 'application/json';
  let response;
  let reply;
  try {
    response = await fetch(path, {
      method: body ? 'POST' : 'GET', headers, body: body && JSON.stringify(body),
    });
    // Every answer of the gateway is JSON. A plain file server answers with HTML.
    reply = await response.json();
  } catch {
    throw new GatewayUnreachable('The gateway cannot be reached. Check that it is running.');
  }
  if (!response.ok) {
    throw Object.assign(new Error(reply.error.message), { status: response.status });
  }
  return reply;
}
