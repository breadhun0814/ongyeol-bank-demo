"""Synthetic malformed MIME must not become trusted remittance text."""
from base64 import b64encode
from email.message import EmailMessage

import pytest

from test_api import bank, login, ok, post


BODY = "INV-204: 700\r\nINV-205: 500"
MESSAGE = "메일의 본문 구조나 형식이 모호합니다. 적용할 원문을 직접 복사해 주세요."


def import_mail(client, token, raw):
    return post(client, token, 'advice-mail', {'payload': b64encode(raw).decode('ascii')})


def assert_not_saved(client, token, before):
    after = ok(client, token, 'state')
    for key in ('invoices', 'deposits', 'settlements'):
        assert after[key] == before[key]


@pytest.mark.parametrize('nested', [False, True])
@pytest.mark.parametrize('header', ['Content-Type', 'Content-Transfer-Encoding', 'Content-Disposition'])
def test_duplicate_body_interpretation_headers_require_manual_copy(bank, header, nested):
    token = login(bank, 'business'); before = ok(bank, token, 'state')
    headers = {
        'Content-Type': ['Content-Type: text/plain; charset=utf-8', 'Content-Type: text/html; charset=utf-8'],
        'Content-Transfer-Encoding': ['Content-Type: text/plain; charset=utf-8', 'Content-Transfer-Encoding: 7bit', 'Content-Transfer-Encoding: base64'],
        'Content-Disposition': ['Content-Type: text/plain; charset=utf-8', 'Content-Disposition: inline', 'Content-Disposition: attachment'],
    }[header]
    part = '\r\n'.join([*headers, '', BODY, ''])
    raw = ('Subject: synthetic\r\nMIME-Version: 1.0\r\n' +
           ('Content-Type: multipart/mixed; boundary=outer\r\n\r\n--outer\r\n' + part + '--outer--\r\n' if nested else part)).encode()
    response = import_mail(bank, token, raw)
    assert response.status_code == 400 and MESSAGE in response.json()['error']
    assert_not_saved(bank, token, before)


@pytest.mark.parametrize('container', ['mixed', 'related'])
def test_nested_truncated_body_container_is_not_silently_accepted(bank, container):
    token = login(bank, 'business'); before = ok(bank, token, 'state')
    raw = ('Subject: synthetic\r\nMIME-Version: 1.0\r\nContent-Type: multipart/' + container + '; boundary=outer\r\n\r\n'
           '--outer\r\nContent-Type: multipart/alternative; boundary=inner\r\n\r\n'
           '--inner\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n' + BODY + '\r\n--outer--\r\n').encode()
    response = import_mail(bank, token, raw)
    assert response.status_code == 400 and MESSAGE in response.json()['error']
    assert_not_saved(bank, token, before)


def test_conflicting_charset_parameters_require_manual_copy(bank):
    token = login(bank, 'business'); before = ok(bank, token, 'state')
    raw = ('Subject: synthetic\r\nContent-Type: text/plain; charset=utf-8; charset=us-ascii\r\n\r\n' + BODY).encode()
    response = import_mail(bank, token, raw)
    assert response.status_code == 400 and MESSAGE in response.json()['error']
    assert_not_saved(bank, token, before)


@pytest.mark.parametrize('nested', [False, True])
@pytest.mark.parametrize('header', ['Content-Transfer-Encoding: x-unknown',
                                  'Content-Transfer-Encoding: quoted-printable (legacy)',
                                  'Content-Disposition: x-custom'])
def test_unsupported_body_declarations_do_not_fall_back_to_raw_text(bank, nested, header):
    token = login(bank, 'business'); before = ok(bank, token, 'state')
    part = 'Content-Type: text/plain; charset=utf-8\r\n' + header + '\r\n\r\n' + BODY + '\r\n'
    raw = ('Subject: synthetic\r\n' + ('Content-Type: multipart/mixed; boundary=outer\r\n\r\n--outer\r\n' + part + '--outer--' if nested else part)).encode()
    response = import_mail(bank, token, raw)
    assert response.status_code == 400 and MESSAGE in response.json()['error']
    assert_not_saved(bank, token, before)


@pytest.mark.parametrize('encoding', ['base64', 'quoted-printable', '8bit'])
def test_supported_body_encodings_keep_decoded_korean_amounts(bank, encoding):
    token = login(bank, 'business'); before = ok(bank, token, 'state')
    body = 'INV-204 배분액 700원\nINV-205 배분액 500원'
    message = EmailMessage(); message['Subject'] = '합성 인코딩'
    message.set_content(body, charset='utf-8', cte=encoding)
    response = import_mail(bank, token, message.as_bytes())
    assert response.status_code == 200 and response.json() == {'text': body}
    assert_not_saved(bank, token, before)


@pytest.mark.parametrize('attachment', ['forwarded', 'truncated-multipart'])
def test_valid_nested_body_does_not_read_opaque_attachments(bank, attachment):
    token = login(bank, 'business'); before = ok(bank, token, 'state')
    body = 'INV-204 배분액 700원\nINV-205 배분액 500원'
    message = EmailMessage(); message['Subject'] = '합성 본문'
    message.set_content(body); message.add_alternative('<p>HTML 대체</p>', subtype='html')
    if attachment == 'forwarded':
        forwarded = EmailMessage(); forwarded.set_content('INV-204: 99999\nINV-205: 99999')
        message.add_attachment(forwarded)
        raw = message.as_bytes()
    else:
        message.make_mixed(); message.set_boundary('outer')
        raw = message.as_bytes().replace(b'--outer--', b'--outer\nContent-Type: multipart/mixed; boundary=bad\nContent-Disposition: attachment; filename="unread.eml"\n\n--bad\nContent-Type: text/plain\n\nINV-204: 99999\n--outer--')
    response = import_mail(bank, token, raw)
    assert response.status_code == 200 and response.json() == {'text': body}
    assert_not_saved(bank, token, before)
