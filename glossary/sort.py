import io
import os
import re
import unicodedata
import yaml

YamlLoader = getattr(yaml, 'CSafeLoader', yaml.SafeLoader)


class MyDumper(yaml.SafeDumper):
    def increase_indent(self, flow=False, indentless=False):
        return super(MyDumper, self).increase_indent(flow, False)


def str_presenter(dumper, data):
    return dumper.represent_scalar('tag:yaml.org,2002:str', data, style='"')


yaml.add_representer(str, str_presenter, Dumper=MyDumper)


ROOT_KEY_ORDER = [
    'id', 'root', 'from', 'cf', 'stems', 'stem', 'class', 'pretendant', 'transitivity', 'telicity',
    'bases', 'lishan_didan', 'meanings', 'words', 'pos', 'forms', 'ms', 'fs', 'sg', 'pl',
    'meaning_en', 'meaning_he', 'idioms', 'phrases', 'examples',
]

CLASS_KEY_ORDER = ['id', 'name', 'stem', 'weak_type', 'templates', 'irrealis', 'past', 'realis', 'imperative', 'notes']
PATTERN_KEY_ORDER = ['id', 'pattern', 'stem', 'pos', 'function', 'notes']

WORD_KEY_ORDER = [
    'id', 'word', 'lishan_didan', 'pos', 'gender', 'number', 'countability', 'invariable', 'case', 'usage', 'root', 'pattern',
    'from', 'forms', 'masculine_singular', 'feminine_singular', 'singular',
    'plural', 'feminine_plural', 'construct', 'suffixed', 'prefix', 'annexed', 'vocative', 'variant', 'meanings', 'cf', 'derived',
    'idioms', 'phrases', 'examples', 'transitivity', 'telicity',
    'meaning_en', 'meaning_he',
]


def normalize_data(item, key_order):
    if isinstance(item, str):
        return unicodedata.normalize('NFC', item)
    if isinstance(item, list):
        return [normalize_data(x, key_order) for x in item]
    if isinstance(item, dict):
        ordered = {}
        for k in key_order:
            if k in item:
                ordered[k] = normalize_data(item[k], key_order)
        for k in item.keys():
            if k not in ordered:
                ordered[k] = normalize_data(item[k], key_order)
        return ordered
    return item


def _max_id_num(items, prefix):
    pat = re.compile(rf'^{prefix}(\d+)$')
    max_n = 0

    def walk(obj):
        nonlocal max_n
        if isinstance(obj, dict):
            val = obj.get('id')
            if isinstance(val, str):
                m = pat.match(val)
                if m:
                    max_n = max(max_n, int(m.group(1)))
            for v in obj.values():
                walk(v)
        elif isinstance(obj, list):
            for x in obj:
                walk(x)

    walk(items)
    return max_n


def assign_ids(roots_data, words_data):
    next_r = _max_id_num(roots_data, 'r') + 1
    next_s = _max_id_num(roots_data, 's') + 1
    next_w = _max_id_num(words_data, 'w') + 1
    next_m = max(_max_id_num(roots_data, 'm'), _max_id_num(words_data, 'm')) + 1

    for r_item in roots_data:
        if not r_item.get('id'):
            r_item['id'] = f"r{next_r:04d}"
            next_r += 1
        for stem in r_item.get('stems') or []:
            if isinstance(stem, dict) and not stem.get('id'):
                stem['id'] = f"s{next_s:04d}"
                next_s += 1
            for m in stem.get('meanings') or []:
                if isinstance(m, dict) and not m.get('id'):
                    m['id'] = f"m{next_m:04d}"
                    next_m += 1

    for w_item in words_data:
        if not w_item.get('id'):
            w_item['id'] = f"w{next_w:04d}"
            next_w += 1
        for m in w_item.get('meanings') or []:
            if isinstance(m, dict) and not m.get('id'):
                m['id'] = f"m{next_m:04d}"
                next_m += 1


def dump_yaml(data, is_roots=False):
    stream = io.StringIO()
    yaml.dump(data, stream, Dumper=MyDumper, allow_unicode=True, sort_keys=False, width=1000)
    text = stream.getvalue()
    text = re.sub(r'^(\s*)- "(.*?)":', r'\1- \2:', text, flags=re.MULTILINE)
    text = re.sub(r'^(\s*)"(.*?)":', r'\1\2:', text, flags=re.MULTILINE)
    text = re.sub(r'\n- id:', r'\n\n- id:', text)
    if is_roots:
        text = re.sub(r'([^\n:]+)\n(    )- id:', r'\1\n\n\2- id:', text)
    return text.strip() + '\n'


VOWEL_BASE = str.maketrans('āēīōūáéíóúăĕĭŏŭ', 'aeiouaeiouaeiou')

ALPHABET = [
    '∅', '+∅', 'a', '+a', 'b', '+b', 'c', '+c', 'č', '+č', 'd', '+d', 'e', '+e',
    'ə', '+ə', 'f', '+f', 'g', '+g', 'ġ', '+ġ', 'h', '+h', 'i', '+i', 'j', '+j',
    'k', '+k', 'l', '+l', 'm', '+m', 'n', '+n', 'o', '+o', 'p', '+p', 'q', '+q',
    'r', '+r', 's', '+s', 'ṣ', '+ṣ', 'š', '+š', 't', '+t', 'u', '+u', 'v', '+v',
    'w', '+w', 'x', '+x', 'y', '+y', 'z', '+z', 'ž', '+ž'
]
_ALPHA_DICT = {ch: idx for idx, ch in enumerate(ALPHABET)}
_SORT_TOKENS = sorted(ALPHABET, key=len, reverse=True)
_SORT_REGEX = re.compile(f"({'|'.join(map(re.escape, _SORT_TOKENS))}|.)")


def sort_key_text(text):
    clean = unicodedata.normalize('NFC', str(text or '')).lower().replace('\u0306', '').replace('\u0301', '').translate(VOWEL_BASE)
    res = []
    for match in _SORT_REGEX.finditer(clean):
        tok = match.group(1)
        if tok in _ALPHA_DICT:
            res.append(_ALPHA_DICT[tok])
        else:
            res.append(999 + ord(tok))
    return tuple(res)


def sort_roots(roots_data):
    """Sort root entries in-place by Lishan Didan alphabetical order."""
    roots_data.sort(key=lambda item: (sort_key_text(item.get('root', '')), item.get('id', '')))


def sort_words(words_data):
    """Sort word entries in-place by Lishan Didan alphabetical order."""
    words_data.sort(key=lambda item: (sort_key_text(item.get('word', '')), item.get('id', '')))


def _strip_ids(obj):
    if isinstance(obj, dict):
        return {k: _strip_ids(v) for k, v in obj.items() if k != 'id'}
    if isinstance(obj, list):
        return [_strip_ids(x) for x in obj]
    return obj


def _count_ids(obj):
    if isinstance(obj, dict):
        return (1 if obj.get('id') else 0) + sum(_count_ids(v) for v in obj.values())
    if isinstance(obj, list):
        return sum(_count_ids(x) for x in obj)
    return 0


def deduplicate_entries(entries):
    """Drop exact duplicate entries (ignoring IDs), always preserving the copy with the most assigned IDs."""
    ordered = sorted(enumerate(entries), key=lambda pair: (-_count_ids(pair[1]), pair[0]))
    seen = set()
    kept = []
    for _, item in ordered:
        sig = yaml.dump(_strip_ids(item), allow_unicode=True, sort_keys=True)
        if sig in seen:
            continue
        seen.add(sig)
        kept.append(item)
    return kept


def main():
    print("Loading roots.yaml and words.yaml...")
    with open('roots.yaml', 'r', encoding='utf-8') as f:
        roots_data = yaml.load(f, Loader=YamlLoader) or []

    words_data = []
    has_words = os.path.exists('words.yaml')
    if has_words:
        with open('words.yaml', 'r', encoding='utf-8') as f:
            words_data = yaml.load(f, Loader=YamlLoader) or []

    print("Deduplicating, assigning stable IDs, and normalizing structure...")
    roots_data = deduplicate_entries(roots_data)
    if has_words:
        words_data = deduplicate_entries(words_data)
    assign_ids(roots_data, words_data)
    roots_data = normalize_data(roots_data, ROOT_KEY_ORDER)
    if has_words:
        words_data = normalize_data(words_data, WORD_KEY_ORDER)

    print("Sorting roots and words...")
    sort_roots(roots_data)
    if has_words:
        sort_words(words_data)

    print("Writing formatted yaml...")
    with open('roots.yaml', 'w', encoding='utf-8') as f:
        f.write(dump_yaml(roots_data, is_roots=True))

    if has_words:
        with open('words.yaml', 'w', encoding='utf-8') as f:
            f.write(dump_yaml(words_data, is_roots=False))

    print("Done! roots.yaml and words.yaml have been assigned IDs, normalized, sorted, and formatted.")


if __name__ == '__main__':
    main()
