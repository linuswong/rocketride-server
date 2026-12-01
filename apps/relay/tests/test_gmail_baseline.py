"""Offline checks for decoding Gmail's inline MIME payloads."""

import base64

from gmail_baseline import extract_text


def test_nested_inline_text_and_attachment_omission():
    encoded = base64.urlsafe_b64encode('RELAY-GMAIL-9362 $5,000'.encode()).decode().rstrip('=')
    payload = {
        'mimeType': 'multipart/alternative',
        'parts': [
            {'mimeType': 'text/plain', 'body': {'data': encoded}},
            {'mimeType': 'application/pdf', 'body': {'data': encoded}},
            {'mimeType': 'text/plain', 'body': {'attachmentId': 'not-fetched'}},
        ],
    }
    assert extract_text(payload) == ['RELAY-GMAIL-9362 $5,000']


def test_declared_text_charset():
    data = base64.urlsafe_b64encode('café'.encode('latin-1')).decode().rstrip('=')
    payload = {
        'mimeType': 'text/plain',
        'headers': [{'name': 'Content-Type', 'value': 'text/plain; charset="iso-8859-1"'}],
        'body': {'data': data},
    }
    assert extract_text(payload) == ['café']
