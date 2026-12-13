"""Host retrieval of public scholarly text. Source content is untrusted data.

No participant-supplied receipt import. HTTPS retrieval is not peer review,
independent replication, or a semantic relevance oracle. Replay checks bytes
and derivation; a locally writable database is not an authenticated ledger.
"""
import base64
import hashlib
import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

MAX_BYTES = 2_000_000
# Narrow initial scope: proceedings, scholarly archives and review platforms.
HOSTS = {'proceedings.iclr.cc', 'aclanthology.org', 'openreview.net',
         'arxiv.org', 'export.arxiv.org', 'pubmed.ncbi.nlm.nih.gov',
         'pmc.ncbi.nlm.nih.gov', 'www.ebi.ac.uk', 'europepmc.org',
         'www.ijcai.org', 'proceedings.mlr.press', 'papers.nips.cc',
         'proceedings.neurips.cc'}


def validate_url(url):
    p = urlsplit(url)
    if (p.scheme != 'https' or p.hostname not in HOSTS or p.username or p.password
            or p.port not in (None, 443) or not p.path or p.fragment):
        raise ValueError('use an HTTPS scholarly source URL from the supported hosts, without fragment')
    return url


class ScholarlyRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class VisibleText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'noscript'):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript') and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.parts.append(data)


def extract(body, media_type):
    text = body.decode('utf-8', errors='strict')
    if media_type == 'text/html':
        p = VisibleText(); p.feed(text); p.close()
        text = ' '.join(p.parts)
    elif media_type != 'text/plain':
        raise ValueError('unsupported source media; use an accessible HTML or plain-text scholarly source')
    text = re.sub(r'\s+', ' ', text).strip()
    if not text:
        raise ValueError('empty scholarly source text')
    return text


def retrieve(url):
    """Only the host retrieval path creates receipts, before preparation."""
    validate_url(url)
    req = Request(url, headers={'User-Agent': 'Dao-Agentic-Tracer/0.6.6',
                                'Accept': 'text/html,text/plain'})
    with build_opener(ScholarlyRedirect()).open(req, timeout=20) as response:
        final = validate_url(response.geturl())
        if response.status != 200:
            raise ValueError('scholarly source retrieval did not return HTTP 200')
        media = response.headers.get_content_type()
        body = response.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        raise ValueError('scholarly source exceeds retrieval size limit')
    extract(body, media)
    return {'requested_url': url, 'final_url': final, 'media_type': media,
            'retrieved_at': datetime.now(timezone.utc).isoformat(),
            'sha256': hashlib.sha256(body).hexdigest(),
            'body_base64': base64.b64encode(body).decode('ascii')}


def materialize(receipts):
    """Replay without network. Produce exact source text and visible provenance."""
    if not isinstance(receipts, list):
        raise ValueError('academic retrieval receipts must be a list')
    blocks, metadata, seen = [], [], set()
    for r in receipts:
        if not isinstance(r, dict) or set(r) != {'requested_url', 'final_url', 'media_type', 'retrieved_at', 'sha256', 'body_base64'}:
            raise ValueError('invalid academic retrieval receipt')
        validate_url(r['requested_url']); validate_url(r['final_url'])
        stamp = datetime.fromisoformat(r['retrieved_at'])
        if stamp.utcoffset() is None:
            raise ValueError('invalid academic retrieval time')
        if len(r['body_base64']) > (MAX_BYTES + 2) // 3 * 4:
            raise ValueError('academic retrieval exceeds size limit')
        body = base64.b64decode(r['body_base64'], validate=True)
        if len(body) > MAX_BYTES or hashlib.sha256(body).hexdigest() != r['sha256']:
            raise ValueError('academic source bytes/hash mismatch')
        # URL is part of identity; mirrors are not independent corroboration.
        key = 'academic:' + hashlib.sha256((r['final_url'] + '\n' + r['sha256']).encode()).hexdigest()
        if key in seen:
            raise ValueError('duplicate academic source retrieval')
        seen.add(key)
        blocks.append({'id': key, 'role': 'external_evidence', 'content': extract(body, r['media_type'])})
        metadata.append({**{k:v for k,v in r.items() if k != 'body_base64'},
                         'block_id': key, 'origin': 'HOST_RETRIEVAL_RECORDED',
                         'semantic_support': 'NOT_EVALUATED'})
    return blocks, metadata
