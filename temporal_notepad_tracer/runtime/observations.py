"""One strict import boundary. Files under private evidence are never executable inputs."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import os
import sys
import tempfile

from notepad import decode_json, digest


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def string(value):
    if not isinstance(value,str) or not value.strip():
        return False
    value.encode('utf-8')
    return True


def checksum(raw):
    return hashlib.sha256(raw).hexdigest()


class Inputs:
    """Command-local byte snapshots. A read-only reader never writes evidence."""
    def __init__(self, db=None):
        self.cache = {}
        self.receipts = {}
        self.directory = None
        if db is not None and str(db) != ':memory:':
            root = Path(db).resolve().parent
            if root.name == 'state':
                root = root.parent
            self.directory = root / 'evidence' / 'imports'

    def _retain(self, raw):
        key = checksum(raw)
        if self.directory is not None:
            folder = self.directory
            folder.mkdir(parents=True, mode=0o700, exist_ok=True)
            target = folder / (key + '.bin')
            # Install complete, immutable-by-convention files. Never replace evidence.
            with tempfile.NamedTemporaryFile(dir=folder) as tmp:
                tmp.write(raw)
                tmp.flush()
                os.fsync(tmp.fileno())
                try:
                    os.link(tmp.name, target)
                except FileExistsError:
                    require(not target.is_symlink() and target.read_bytes() == raw,
                            'private import evidence conflict')
        return key

    def retain(self, path, role):
        key = '-' if str(path) == '-' else str(Path(path).absolute())
        if key not in self.cache:
            data = sys.stdin.buffer.read() if key == '-' else Path(key).read_bytes()
            self.cache[key] = {'raw':data,'sha':self._retain(data)}
        entry = self.cache[key]
        self.receipts[role] = entry['sha']
        return entry

    def load(self, path, role):
        entry = self.retain(path,role)
        if 'value' not in entry and 'error' not in entry:
            try:
                entry['value'] = decode_json(entry['raw'].decode('utf-8'))
            except (ValueError, RecursionError):
                entry['error'] = True
        if 'error' in entry:
            raise ValueError('ambiguous or invalid JSON for '+role+' sha256='+entry['sha'])
        return entry['raw'], entry['value']

    def message(self, path, author, role=None):
        if isinstance(path, Message):
            require(path.author == author, 'unexpected message author')
            return path
        raw, obj = self.load(path,role or author)
        try:
            return parse(raw,obj,author)
        except RecursionError as exc:
            raise ValueError('message nesting is too deep') from exc


@dataclass(frozen=True)
class Message:
    raw: bytes
    author: str
    ident: str
    body: str
    room: str | None
    parent: str | None
    sent_at: object  # Optional report. Its type cannot decide a reply identity.
    canonical: str
    envelope: bool

    def binding(self):
        return dict(room_id=self.room, request_id=self.ident,
                    body_sha256=checksum(self.body.encode('utf-8')),
                    source_sha256=self.canonical, raw_sha256=checksum(self.raw))

    def parent_status(self, request_id, room):
        if not self.parent:
            return 'PARENT_UNVERIFIED'
        if not room or not self.room:
            return 'PARENT_SCOPE_UNVERIFIED'
        if self.room != room or self.parent not in (request_id, f'{room}~{room}~CalpicoMessage~{request_id}'):
            return 'PARENT_CONFLICT'
        return 'HOST_PARENT_MATCH'


def parse(raw, outer, author):
    require(isinstance(outer,dict), 'message object required')
    wrapped = 'message' in outer
    if wrapped:
        require(not {'channel','message_id','author','content','reply_to_id','sent_at'} & outer.keys(),
                'conflicting envelope fields')
    m = outer['message'] if wrapped else outer
    require(isinstance(m,dict) and 'message' not in m and m.get('author') == author
            and m.get('channel') == 'chatgpt' and string(m.get('message_id'))
            and isinstance(m.get('content'),dict) and isinstance(m['content'].get('text'),str),
            'invalid ChatGPT message')
    room = outer.get('room_id')
    require('room_id' not in outer or string(room), 'invalid room')
    require('room_id' not in m or m['room_id'] == room, 'room conflict')
    parent = m.get('reply_to_id')
    require(parent is None or string(parent), 'invalid parent')
    stamp = m.get('sent_at')
    # The decoder already rejected duplicate keys and non-finite numbers.
    # A unique unusable reply clock leaves the independently bound text intact.
    if author!='aeon':
        require(stamp is None or isinstance(stamp,str), 'invalid sent_at type')
        if stamp is not None:
            stamp.encode('utf-8')
    for value in (room, parent, m['message_id'], m['content']['text']):
        if value is not None:
            value.encode('utf-8')
    return Message(raw,author,m['message_id'],m['content']['text'],room,parent,stamp,digest(outer),wrapped)


def check_original(prep, obs):
    first = prep['packet']['context'][0]
    require(obs.ident == first['id'] and obs.body == first['content'], 'original request conflict')
    binding = prep.get('host_source')
    if binding:
        require(obs.room == binding['room_id'] and obs.canonical == binding['source_sha256'],
                'original source or room conflict')


def check_reply(prep, obs):
    request = prep['packet']['context'][0]['id']
    binding = prep.get('host_source')
    if binding:
        require(obs.parent_status(request, binding['room_id']) == 'HOST_PARENT_MATCH',
                'unverified reply room or parent')
    else:
        # Bare bridge and owned-host observations have no room contract.
        require(not obs.room and not obs.envelope and obs.parent in (None,request),
                'no prepared scope for supplied room or parent')
