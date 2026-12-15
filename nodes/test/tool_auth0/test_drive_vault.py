"""Verify that the Auth0 Drive adapter reads only an approved delegated file."""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest


node_root = Path(__file__).resolve().parents[2] / 'src'
spec = importlib.util.spec_from_file_location('drive_vault_test', node_root / 'nodes/tool_auth0/token_vault/drive.py')
drive = importlib.util.module_from_spec(spec)
spec.loader.exec_module(drive)


@pytest.fixture
def dependencies(monkeypatch):
    monkeypatch.syspath_prepend(str(node_root))
    monkeypatch.syspath_prepend(str(node_root.parents[1] / 'packages/rocketlib/lib'))
    from nodes.tool_google_workspace import google_client

    client = Mock()
    monkeypatch.setattr(google_client, 'build_service', Mock(return_value=client))
    metadata = {'id': 'Doc_1', 'name': 'Synthetic test', 'mimeType': drive.DOC_MIME, 'trashed': False}
    monkeypatch.setattr(google_client, 'execute', Mock(return_value=metadata))
    vault = Mock()

    def exchange(_token, _connection, operation, *, authorize):
        principal = SimpleNamespace(subject='synthetic-employee')
        if not authorize(principal):
            raise RuntimeError('Denied')
        return operation(principal, 'synthetic-provider-token')

    vault.execute.side_effect = exchange
    return vault, Mock(), client, google_client


@pytest.fixture
def download(monkeypatch):
    http = MagicMock()
    http.__enter__.return_value = http
    response = http.get.return_value.__enter__.return_value
    response.status_code = 200
    response.headers = {}
    response.raw.read.return_value = b'Excerpt'
    monkeypatch.setitem(sys.modules, 'ai.common.utils', SimpleNamespace(no_cookie_session=lambda: http))
    return http, response


def test_export_uses_the_connected_account_and_exact_read_scope(dependencies, download):
    http, response = download
    vault, accounts, service, google_client = dependencies
    result = drive.read_connected(
        vault,
        accounts,
        'api',
        'my-account',
        'selected',
        'Doc_1',
        google_client=google_client,
        authorize=lambda _, resource: resource == 'Doc_1',
    )
    accounts.select_unique.assert_called_once_with(
        'api', 'my-account', 'google-oauth2', 'selected', required_scopes=(drive.DRIVE_SCOPE,)
    )
    args = google_client.build_service.call_args.args
    assert args[1] == 'user' and args[3] == [drive.DRIVE_SCOPE]
    assert google_client.token_scope_report(args[0], args[2], args[3])[1]
    http.get.assert_called_once_with(
        'https://www.googleapis.com/drive/v3/files/Doc_1/export',
        params={'mimeType': 'text/plain'},
        headers={'Authorization': 'Bearer synthetic-provider-token', 'Accept-Encoding': 'identity'},
        stream=True,
        timeout=(5, 15),
        allow_redirects=False,
    )
    response.raw.read.assert_called_once_with(65536, decode_content=False)
    http.get.return_value.__exit__.assert_called_once()
    http.__exit__.assert_called_once()
    service.close.assert_called_once()
    assert result == {'title': 'Synthetic test', 'text': 'Excerpt'}


def test_denied_file_never_builds_a_drive_service(dependencies):
    vault, accounts, _, google_client = dependencies
    with pytest.raises(drive.DriveAccessError):
        drive.read_connected(
            vault,
            accounts,
            'api',
            'my-account',
            'selected',
            'Doc_1',
            google_client=google_client,
            authorize=lambda *_: False,
        )
    google_client.build_service.assert_not_called()
    accounts.select_unique.assert_not_called()


def test_large_plain_text_read_stops_after_one_excerpt(dependencies, download):
    vault, accounts, service, google_client = dependencies
    google_client.execute.return_value['mimeType'] = 'text/plain'
    http, response = download

    def read(size, *, decode_content):
        assert size == 65536 and not decode_content
        return b'a' * size

    response.raw.read.side_effect = read
    result = drive.read_connected(
        vault,
        accounts,
        'api',
        'my-account',
        'selected',
        'Doc_1',
        google_client=google_client,
        authorize=lambda *_: True,
    )
    assert result['text'] == 'a' * 65536
    google_client.execute.assert_called_once()
    assert http.get.call_args.args == ('https://www.googleapis.com/drive/v3/files/Doc_1',)
    assert http.get.call_args.kwargs['params'] == {'alt': 'media', 'supportsAllDrives': 'true'}
    response.raw.read.assert_called_once()
    http.get.return_value.__exit__.assert_called_once()
    service.close.assert_called_once()


@pytest.mark.parametrize('status,encoding', [(302, 'identity'), (403, 'identity'), (200, 'gzip')])
def test_failed_download_closes_stream_without_reading(dependencies, download, status, encoding):
    vault, accounts, service, google_client = dependencies
    http, response = download
    response.status_code = status
    response.headers = {'Content-Encoding': encoding}
    with pytest.raises(drive.DriveAccessError):
        drive.read_connected(
            vault,
            accounts,
            'api',
            'my-account',
            'selected',
            'Doc_1',
            google_client=google_client,
            authorize=lambda *_: True,
        )
    response.raw.read.assert_not_called()
    http.get.return_value.__exit__.assert_called_once()
    http.__exit__.assert_called_once()
    service.close.assert_called_once()
