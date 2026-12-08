// Offline Access gate probe for tools/studio_roundtrip_drill.py (#737).
//
// node tools/studio_roundtrip_auth_probe.mjs
//
// Exercises studio-cf/lib/auth.js and studio-cf/functions/_middleware.js against
// unauthenticated requests, mismatched-email JWTs, and an authorized owner JWT.
// Serves JWKS on 127.0.0.1 only; no Cloudflare network calls. Prints one JSON object.

import { authenticate, AUTH } from '../studio-cf/lib/auth.js';
import { onRequest } from '../studio-cf/functions/_middleware.js';
import { makeKey, signRS256, claims, startJwks } from '../studio-cf/tests/helpers/jwt.mjs';

const OWNER = 'owner@fixture.test';
const STRANGER = 'stranger@fixture.test';
const AUD = 'fixture-aud';

async function middlewareStatus(request, env, nextStatus = 200) {
  const context = {
    request,
    env,
    data: {},
    next: async () => new Response(null, { status: nextStatus }),
  };
  const res = await onRequest(context);
  return res.status;
}

async function main() {
  const key = makeKey('fixture-kid');
  const jwks = await startJwks({ keys: [key] });
  const team = `127.0.0.1:${jwks.port}`;
  const env = {
    ACCESS_TEAM_DOMAIN: team,
    ACCESS_AUD: AUD,
    OWNER_EMAILS: OWNER,
    ACCESS_JWKS_URL_TEST: `http://127.0.0.1:${jwks.port}/cdn-cgi/access/certs`,
  };
  const issuer = `https://${team}`;
  const tok = email => signRS256(key, claims({ iss: issuer, aud: AUD, email }));

  const cases = [];
  try {
    const none = await authenticate(new Request('https://studio.fixture.test/index.html'), env);
    cases.push({
      name: 'authenticate-unauthenticated',
      status: none.status,
      expected: AUTH.DENIED,
      pass: none.status === AUTH.DENIED,
    });

    const stranger = await authenticate(
      new Request('https://studio.fixture.test/index.html', {
        headers: { 'Cf-Access-Jwt-Assertion': tok(STRANGER) },
      }),
      env,
    );
    cases.push({
      name: 'authenticate-mismatched-email',
      status: stranger.status,
      expected: AUTH.DENIED,
      pass: stranger.status === AUTH.DENIED,
    });

    const owner = await authenticate(
      new Request('https://studio.fixture.test/index.html', {
        headers: { 'Cf-Access-Jwt-Assertion': tok(OWNER) },
      }),
      env,
    );
    cases.push({
      name: 'authenticate-authorized',
      status: owner.status,
      expected: AUTH.OK,
      email: owner.email || null,
      canWrite: owner.canWrite === true,
      pass: owner.status === AUTH.OK && owner.email === OWNER && owner.canWrite === true,
    });

    const midNone = await middlewareStatus(new Request('https://studio.fixture.test/index.html'), env);
    cases.push({
      name: 'middleware-unauthenticated',
      status: midNone,
      expected: 403,
      pass: midNone === 403,
    });

    const midStranger = await middlewareStatus(
      new Request('https://studio.fixture.test/index.html', {
        headers: { 'Cf-Access-Jwt-Assertion': tok(STRANGER) },
      }),
      env,
    );
    cases.push({
      name: 'middleware-mismatched-email',
      status: midStranger,
      expected: 403,
      pass: midStranger === 403,
    });

    const midOwner = await middlewareStatus(
      new Request('https://studio.fixture.test/index.html', {
        headers: { 'Cf-Access-Jwt-Assertion': tok(OWNER) },
      }),
      env,
      200,
    );
    cases.push({
      name: 'middleware-authorized',
      status: midOwner,
      expected: 200,
      pass: midOwner === 200,
    });

    const midMisconfig = await middlewareStatus(new Request('https://studio.fixture.test/index.html'), {});
    cases.push({
      name: 'middleware-misconfigured',
      status: midMisconfig,
      expected: 503,
      pass: midMisconfig === 503,
    });
  } finally {
    await jwks.close();
  }

  const report = { ok: cases.every(c => c.pass), cases };
  process.stdout.write(JSON.stringify(report) + '\n');
  process.exit(report.ok ? 0 : 1);
}

main().catch(err => {
  process.stderr.write(String(err && err.stack || err) + '\n');
  process.exit(2);
});
