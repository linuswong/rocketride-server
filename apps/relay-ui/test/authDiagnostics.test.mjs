import { test } from 'node:test';
import assert from 'node:assert/strict';
import { accountAuthorization, authDiagnostic, getAccountAccessToken, requiresInteractiveVerification } from '../src/authDiagnostics.ts';

test('reports known errors and never echoes provider or token content', () => {
  assert.equal(authDiagnostic({error: 'unauthorized_client', message: 'private-token'}), 'unauthorized_client');
  assert.equal(authDiagnostic({error: 'secret-token', message: 'secret-token'}), 'unknown');
  assert.equal(authDiagnostic({message: 'Callback URL mismatch: secret-token'}), 'callback_url_mismatch');
  assert.equal(authDiagnostic({name: 'TypeError', message: 'secret-token'}), 'network_or_browser_error');
  assert.equal(authDiagnostic({error: 'invalid_request', error_description: 'Client not authorized to access https://example.invalid secret-token'}), 'client_not_authorized_for_resource');
  assert.equal(authDiagnostic({error_description: 'Client not authorized to access https://example.invalid'}, 'https://example.invalid'), 'client_not_authorized_for_configured_api');
  assert.equal(authDiagnostic({error: 'unmet_authentication_requirements', message: 'private-token'}), 'authentication_assurance_required');
  assert.equal(authDiagnostic({message: 'User does not meet the required authentication assurance level and cannot be challenged.'}), 'authentication_assurance_required');
  assert.equal(authDiagnostic(null), 'unknown');
});

test('My Account reauthentication stays interactive and connection status stays read only', () => {
  const domain = 'relay-test.auth0.com';
  const expected = { audience: 'https://relay-test.auth0.com/me/', scope: 'read:me:connected_accounts' };
  assert.deepEqual(accountAuthorization(domain), expected);
  assert.deepEqual(accountAuthorization(domain, { reauthenticate: true }), { ...expected, prompt: 'login' });
  assert.deepEqual(accountAuthorization(domain, { link: true, reauthenticate: true }), {
    ...expected, scope: 'read:me:connected_accounts create:me:connected_accounts', prompt: 'login',
  });
});

test('provider access asks for verification only when Auth0 reports an interactive requirement', () => {
  for (const error of [
    { error: 'login_required', error_description: 'Session is missing' },
    { error: 'consent_required' },
    { error: 'missing_refresh_token' },
    { error: 'unmet_authentication_requirements' },
  ]) assert.equal(requiresInteractiveVerification(authDiagnostic(error)), true);

  for (const error of [
    { error: 'timeout' },
    { error: 'server_error' },
    { error: 'cancelled' },
    { name: 'TypeError' },
    { error: 'unauthorized_client' },
    null,
  ]) assert.equal(requiresInteractiveVerification(authDiagnostic(error)), false);

  assert.equal(requiresInteractiveVerification('timeout', true), true);
  assert.equal(requiresInteractiveVerification('server_error', true), false);
});

test('source access renews silently even when a verification popup is available', async () => {
  const domain = 'relay-test.auth0.com';
  const auth = {
    getAccessTokenSilently: async (options) => {
      assert.deepEqual(options, { authorizationParams: accountAuthorization(domain), timeoutInSeconds: 8 });
      return 'fixture-token';
    },
    getAccessTokenWithPopup: () => assert.fail('No popup authorization is needed'),
  };
  assert.equal(await getAccountAccessToken(auth, domain, new AbortController().signal, { popup: {} }), 'fixture-token');
});

test('source verification reuses SSO and forces a fresh login only for assurance', async () => {
  const domain = 'relay-test.auth0.com';
  const args = [];
  const popup = {};
  const auth = {
    getAccessTokenSilently: async () => { throw { error: 'consent_required' }; },
    getAccessTokenWithPopup: async ({ authorizationParams }, config) => {
      assert.deepEqual(config, { popup, closePopup: false, timeoutInSeconds: 180 });
      args.push(authorizationParams);
      if (args.length === 1) throw { error: 'unmet_authentication_requirements' };
      return 'fixture-token';
    },
  };
  assert.equal(await getAccountAccessToken(auth, domain, new AbortController().signal, { popup }), 'fixture-token');
  assert.deepEqual(args, [accountAuthorization(domain), accountAuthorization(domain, { reauthenticate: true })]);
});

test('background checks and temporary failures cannot open interactive authorization', async () => {
  const auth = {
    getAccessTokenSilently: async () => { throw { error: 'server_error' }; },
    getAccessTokenWithPopup: () => assert.fail('Temporary errors should remain retryable'),
  };
  await assert.rejects(getAccountAccessToken(auth, 'relay-test.auth0.com', new AbortController().signal, { popup: {} }),
    { error: 'server_error' });
  auth.getAccessTokenSilently = async () => { throw { error: 'consent_required' }; };
  await assert.rejects(getAccountAccessToken(auth, 'relay-test.auth0.com', new AbortController().signal),
    { error: 'consent_required' });
  const rejectedRenewal = { error: 'missing_scopes', message: 'Missing requested scopes after refresh: private-token' };
  auth.getAccessTokenSilently = async () => { throw rejectedRenewal; };
  assert.equal(authDiagnostic(rejectedRenewal), 'missing_scopes (scope, missing)');
  await assert.rejects(getAccountAccessToken(auth, 'relay-test.auth0.com', new AbortController().signal, { popup: {} }),
    { error: 'missing_scopes' });
});

test('link actions only look for an existing create grant before prompting', async () => {
  const domain = 'relay-test.auth0.com';
  const expected = accountAuthorization(domain, { link: true });
  const auth = {
    getAccessTokenSilently: async (options) => {
      assert.deepEqual(options, { authorizationParams: expected, cacheMode: 'cache-only' });
    },
    getAccessTokenWithPopup: async ({ authorizationParams }) => {
      assert.deepEqual(authorizationParams, expected);
      return 'fixture-token';
    },
  };
  assert.equal(await getAccountAccessToken(auth, domain, new AbortController().signal, { link: true, popup: {} }), 'fixture-token');
});

test('disconnect scope requires an explicit verification popup', async () => {
  const domain = 'relay-test.auth0.com';
  const expected = { audience: `https://${domain}/me/`, scope: 'read:me:connected_accounts delete:me:connected_accounts' };
  let calls = 0;
  const auth = {
    getAccessTokenSilently: async (options) => {
      calls += 1;
      assert.deepEqual(options, { authorizationParams: expected, cacheMode: 'cache-only' });
    },
    getAccessTokenWithPopup: async ({ authorizationParams }) => {
      assert.deepEqual(authorizationParams, expected);
      return 'fixture-token';
    },
  };
  const signal = new AbortController().signal;
  assert.equal(await getAccountAccessToken(auth, domain, signal, { disconnect: true }), undefined);
  assert.equal(calls, 0);
  assert.equal(await getAccountAccessToken(auth, domain, signal, { disconnect: true, popup: {} }), 'fixture-token');
});
