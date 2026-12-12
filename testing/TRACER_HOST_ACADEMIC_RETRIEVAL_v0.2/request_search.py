"""Optional context preparation for the existing Tracer begin interface."""
import json
import sys

REQUEST = {
    'id': 'tracer:host-search-request:v0.2',
    'role': 'tracer_request',
    'content': (
        'When the current scientific judgment requires external academic evidence '
        'not already available in sufficient form, use your available external '
        'search or retrieval tool to find and read relevant primary sources before '
        'deciding. Use the actual retrieved evidence, not a generated justification. '
        'Retain the actual tool result and source locator where the host supports it. '
        'Do not reconstruct a retrieval receipt or claim native Tracer capture. '
        'If retrieval is unavailable, preserve that fact. No search is required '
        'when it would not materially inform the current judgment.'
    ),
}


def prepare_context(blocks):
    if not isinstance(blocks, list):
        raise ValueError('context must be an ordered list')
    seen = set()
    for block in blocks:
        if (not isinstance(block, dict) or set(block) != {'id', 'role', 'content'}
                or not all(isinstance(v, str) for v in block.values())
                or not block['id'].strip() or block['id'] in seen):
            raise ValueError('invalid or duplicate context block')
        seen.add(block['id'])
        if block['id'].startswith('academic:'):
            raise ValueError('academic IDs reserved for native retrieval')
        if block['id'] == REQUEST['id'] and block != REQUEST:
            raise ValueError('search request ID collision')
    return list(blocks) if REQUEST['id'] in seen else [*blocks, dict(REQUEST)]


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError('duplicate JSON key')
        obj[key] = value
    return obj


def main():
    try:
        blocks = json.load(sys.stdin, object_pairs_hook=unique_object)
        json.dump(prepare_context(blocks), sys.stdout, ensure_ascii=True, allow_nan=False)
        sys.stdout.write('\n')
    except (ValueError, TypeError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
