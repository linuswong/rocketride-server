"""Trusted read-only Drive adapter for a user-owned Vault connection."""

import json
import re


DRIVE_SCOPE = 'https://www.googleapis.com/auth/drive.readonly'
DOC_MIME = 'application/vnd.google-apps.document'
MAX_EXCERPT_BYTES = 64 * 1024


class DriveAccessError(RuntimeError):
    """A sanitized authorization or Drive failure."""


def _excerpt(file_id, mime, provider_token):
    """Read at most one excerpt, including when an export cannot serve byte ranges."""
    from ai.common.utils import no_cookie_session

    url = f'https://www.googleapis.com/drive/v3/files/{file_id}'
    if mime == DOC_MIME:
        url += '/export'
        params = {'mimeType': 'text/plain'}
    elif mime == 'text/plain':
        params = {'alt': 'media', 'supportsAllDrives': 'true'}
    else:
        raise DriveAccessError('Drive file must be a Google Doc or plain text.')

    # Ask for uncompressed bytes and close the stream after the prefix. The
    # discovery client's execute() otherwise buffers the complete response.
    headers = {'Authorization': 'Bearer ' + provider_token, 'Accept-Encoding': 'identity'}
    with no_cookie_session() as http:
        with http.get(
            url, params=params, headers=headers, stream=True, timeout=(5, 15), allow_redirects=False
        ) as response:
            if (
                response.status_code != 200
                or response.headers.get('Content-Encoding', 'identity').lower() != 'identity'
            ):
                raise DriveAccessError('Drive file is unavailable.')
            data = response.raw.read(MAX_EXCERPT_BYTES, decode_content=False)
            return data.decode('utf-8-sig', errors='replace')


def read_connected(vault, accounts, api_token, account_token, account_id, file_id, *, authorize, google_client):
    """Read one approved text file with the verified employee's delegated grant."""
    if not isinstance(file_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,150}', file_id):
        raise ValueError('Invalid Drive file ID.')
    connection = 'google-oauth2'

    def permitted(principal):
        if authorize(principal, file_id) is not True:
            return False
        accounts.select_unique(api_token, account_token, connection, account_id, required_scopes=(DRIVE_SCOPE,))
        return True

    def read(_principal, provider_token):
        profile = google_client.GoogleService(product='Google Drive', api='drive', version='v3')
        config = {'userAuth': json.dumps({'access_token': provider_token, 'scope': DRIVE_SCOPE})}
        service = google_client.build_service(profile, 'user', config, [DRIVE_SCOPE])
        try:
            files = service.files()
            metadata = google_client.execute(
                profile, files.get(fileId=file_id, fields='id,name,mimeType,trashed', supportsAllDrives=True)
            )
            if metadata.get('id') != file_id or metadata.get('trashed') is not False:
                raise DriveAccessError('Drive file is unavailable.')
            text = _excerpt(file_id, metadata.get('mimeType'), provider_token)
            return {'title': metadata['name'], 'text': text}
        finally:
            service.close()

    try:
        return vault.execute(api_token, connection, read, authorize=permitted)
    except Exception:
        raise DriveAccessError('Drive request failed or is not authorized.') from None
