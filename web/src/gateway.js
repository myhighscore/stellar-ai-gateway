// Calls to the gateway's own HTTP interface.

export class GatewayUnreachable extends Error {}

export async function call(path, { token, body } = {}) {
  const headers = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body) headers['Content-Type'] = 'application/json';
  let response;
  try {
    response = await fetch(path, {
      method: body ? 'POST' : 'GET', headers, body: body && JSON.stringify(body),
    });
  } catch {
    throw new GatewayUnreachable('The gateway cannot be reached. Check that it is running.');
  }
  const reply = await response.json();
  if (!response.ok) {
    throw Object.assign(new Error(reply.error.message), { status: response.status });
  }
  return reply;
}
