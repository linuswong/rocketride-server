"""Exercise the local HTTPS callback with synthetic data only."""

from datetime import datetime, timedelta, timezone
from ipaddress import IPv4Address
from unittest.mock import Mock

import pytest
import requests
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from slack_operator_callback import PATH, PREVIEW_ORIGIN, PREVIEW_PATH, LocalConsentCallback, PreviewAuthenticationError


@pytest.fixture
def tls_files(tmp_path):
    cert, key = tmp_path / 'test.crt', tmp_path / 'test.key'
    secret = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'localhost')])
    now = datetime.now(timezone.utc)
    public = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(secret.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.DNSName('localhost'), x509.IPAddress(IPv4Address('127.0.0.1'))]),
            critical=False,
        )
        .sign(secret, hashes.SHA256())
    )
    cert.write_bytes(public.public_bytes(serialization.Encoding.PEM))
    key.write_bytes(
        secret.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
    )
    return cert, key


def test_local_https_callback_origin_bounds_and_single_use(tls_files):
    cert, key = tls_files
    session = requests.Session()
    session.trust_env = False
    with LocalConsentCallback(cert, key, port=0) as callback:
        origin = f'https://localhost:{callback._port}'
        endpoint = f'https://127.0.0.1:{callback._port}{PATH}'
        session.headers['Host'] = f'localhost:{callback._port}'
        page = session.get(endpoint, verify=str(cert), timeout=5)
        assert page.status_code == 200
        assert "default-src 'none'" in page.headers['Content-Security-Policy']
        assert 'no-store' in page.headers['Cache-Control']
        query_page = session.get(
            endpoint, params={'state': 'synthetic-state', 'connect_code': 'synthetic-code'}, verify=str(cert), timeout=5
        )
        assert query_page.status_code == 200
        assert b'location.search' in query_page.content and b'location.hash' in query_page.content
        assert b'history.replaceState' in query_page.content
        content = {'state': 'synthetic-state', 'connect_code': 'synthetic-code'}
        assert session.post(endpoint, json=content, verify=str(cert), timeout=5).status_code == 400
        headers = {'Origin': origin}
        assert (
            session.post(
                endpoint + '?unexpected=1', json=content, headers=headers, verify=str(cert), timeout=5
            ).status_code
            == 400
        )
        assert session.post(endpoint, json=content, headers=headers, verify=str(cert), timeout=5).status_code == 204
        assert callback.wait(1) == ('synthetic-state', 'synthetic-code')
        assert session.post(endpoint, json=content, headers=headers, verify=str(cert), timeout=5).status_code == 400


def test_preview_api_requires_exact_browser_origin_and_two_tokens(tls_files):
    cert, key = tls_files
    preview = Mock()
    preview.operation.return_value = {'slack': 'connected', 'drive': 'not_connected'}
    data = {'action': 'status'}
    session = requests.Session()
    session.trust_env = False
    with LocalConsentCallback(cert, key, port=0, preview=preview) as callback:
        endpoint = f'https://127.0.0.1:{callback._port}{PREVIEW_PATH}'
        session.headers['Host'] = f'localhost:{callback._port}'
        options = {'verify': str(cert), 'timeout': 5}
        headers = {'Origin': PREVIEW_ORIGIN, 'Access-Control-Request-Method': 'POST'}
        response = session.options(endpoint, headers=headers, **options)
        assert response.status_code == 204
        assert response.headers['Access-Control-Allow-Origin'] == PREVIEW_ORIGIN
        assert (
            session.post(endpoint, json=data, headers={'Origin': 'http://localhost:3703'}, **options).status_code == 400
        )
        assert session.post(endpoint, json=data, headers={'Origin': PREVIEW_ORIGIN}, **options).status_code == 401
        preview.operation.assert_not_called()
        headers = {
            'Origin': PREVIEW_ORIGIN,
            'Authorization': 'Bearer synthetic-api',
            'X-Relay-My-Account': 'synthetic-account',
        }
        response = session.post(endpoint, json=data, headers=headers, **options)
        assert response.status_code == 200
        assert response.json() == {'slack': 'connected', 'drive': 'not_connected'}
        assert response.headers['Cache-Control'] == 'no-store'
        preview.operation.assert_called_once_with(data, 'synthetic-api', 'synthetic-account')
        preview.operation.side_effect = PreviewAuthenticationError('internal authentication diagnostic')
        rejected = session.post(endpoint, json=data, headers=headers, **options)
        assert rejected.status_code == 401
        assert rejected.json() == {}
        assert rejected.headers['Cache-Control'] == 'no-store'
        del headers['X-Relay-My-Account']
        question = 'What are the rule changes?'
        document = {'action': 'ask_document', 'question': question}
        preview.answer_document.return_value = {'answer': 'The prepared rules answer.'}
        assert session.post(endpoint, json=data, headers=headers, **options).status_code == 401
        assert session.post(endpoint, json={**document, 'extra': True}, headers=headers, **options).status_code == 401
        response = session.post(endpoint, json=document, headers=headers, **options)
        assert response.status_code == 200
        assert response.json() == {'answer': 'The prepared rules answer.'}
        preview.answer_document.assert_called_once_with(question, 'synthetic-api')
