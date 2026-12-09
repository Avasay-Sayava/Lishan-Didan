import yaml
import sys
import os
import re
import shutil
import subprocess
import unicodedata

TAB_LENGTH = 6.0

def superscript(text):
    return r"\textsuperscript{\textsubscript{" + text + r"}}\!"

def subscript(text):
    return r"\textsubscript{" + text + r"}"

def to_roman(n):
    val = [
        (1000, 'm'), (900, 'cm'), (500, 'd'), (400, 'cd'),
        (100, 'c'), (90, 'xc'), (50, 'l'), (40, 'xl'),
        (10, 'x'), (9, 'ix'), (5, 'v'), (4, 'iv'), (1, 'i')
    ]
    res = []
    for arabic, roman in val:
        count, n = divmod(n, arabic)
        res.append(roman * count)
    return "".join(res)

def format_latex(text, smallcaps=True):
    if not text:
        return ""

    import re
    # 1. Turn ALL CAPS abbreviations (like PRO, NV, 3M) into small caps
    if smallcaps:
        text = re.sub(r'(?<![A-Za-z0-9])(?=[A-Z0-9]{2,})(?=[A-Z0-9]*[A-Z])([A-Z0-9]+)(?![A-Za-z0-9])', lambda m: r"{\small \textnormal{\textsc{" + m.group(1).lower() + r"}}}", text)
    
    # 2. Turn _i into a subscript using the user's custom subscript format
    text = re.sub(r'_([a-zA-Z0-9]+)', lambda m: subscript(r"\textnormal{" + m.group(1) + r"}"), text)

    text = text.replace("&", r"\&")
    text = text.replace("~", r"\textasciitilde{}")
    text = text.replace("+", superscript("+"))
    text = text.replace("/∅", superscript("∅"))

    return text

POS_ABBREV = {
    "noun": "n.",
    "adjective": "adj.",
    "preposition": "prep.",
    "adverb": "adv.",
    "pronoun": "pron.",
    "conjunction": "conj.",
    "particle": "part.",
    "interjection": "interj.",
    "numeral": "num.",
    "expression": "expr.",
    "quantifier": "quant.",
}

GENDER_ABBREV = {
    "masculine": "m.",
    "feminine": "f.",
    "common": "m./f.",
}

NUMBER_ABBREV = {
    "plural": "pl.",
    "plurale_tantum": "pl.tant.",
    "singular": "sg.",
}

FORM_ABBREV = {
    "masculine_singular": "ms.",
    "feminine_singular": "fs.",
    "feminine_plural": "fpl.",
    "singular": "sg.",
    "plural": "pl.",
    "construct": "cstr.",
    "suffixed": "suff.",
    "prefix": "pref.",
    "annexed": "annex.",
    "vocative": "voc.",
    "variant": "var.",
    "ms": "ms.",
    "fs": "fs.",
    "fpl": "fpl.",
    "sg": "sg.",
    "pl": "pl.",
}

CASE_ABBREV = {
    "vocative": "voc.",
}

USAGE_ABBREV = {
    "archaic": "arch.",
    "dated": "dated",
    "colloquial": "colloq.",
    "literary": "lit.",
    "formal": "form.",
    "rare": "rare",
    "vulgar": "vulg.",
    "childish": "child.",
    "endearment": "endear.",
    "pejorative": "pej.",
    "figurative": "fig.",
    "euphemistic": "euph.",
    "humorous": "hum.",
    "ironic": "iron.",
    "honorific": "hon.",
}

def format_case(case):
    c = (case or "").strip().lower()
    return CASE_ABBREV.get(c, c) if c else ""

def format_usage(usage):
    if not usage:
        return ""
    items = usage if isinstance(usage, list) else [usage]
    parts = []
    for item in items:
        u = (str(item) if item is not None else "").strip().lower()
        if u:
            parts.append(USAGE_ABBREV.get(u, u))
    return ", ".join(parts)

def format_pos(pos, gender="", number="", countability="", invariable=False):
    p = POS_ABBREV.get(pos.strip().lower(), pos.strip()) if pos else ""
    n = NUMBER_ABBREV.get(number.strip().lower(), number.strip()) if number else ""
    g = GENDER_ABBREV.get(gender.strip().lower(), gender.strip()) if gender else ""
    c = countability.strip().lower() if countability else ""
    if n == "pl.tant.":
        res = "pl.tant."
    elif c == "mass":
        res = f"mass.{g}" if g else "mass."
    elif c == "collective":
        res = f"coll.{g}" if g else "coll."
    elif n == "pl.":
        res = f"{p}{n}" if p else n
    else:
        res = f"{p}{g}" if (p and g) else (p or g)
    if invariable and (pos or "").strip().lower() in ("adjective", "noun"):
        return f"{res} invar." if res else "invar."
    return res

def format_verb_label(entry):
    transitivity = entry.get('transitivity', '')
    telicity = entry.get('telicity', '')
    if transitivity == "transitive":
        return "(tr.)"
    elif transitivity == "intransitive":
        if telicity == "telic":
            return "(intr., tel.)"
        elif telicity == "atelic":
            return "(intr., atel.)"
        else:
            return "(intr.)"
    return ""

def format_idiom(idiom):
    ld = format_latex(idiom.get('lishan_didan', ''))
    meanings = idiom.get('meanings', [])
    if not meanings and idiom.get('meaning_en'):
        meanings = [idiom]
    m_strs = []
    for m in meanings:
        en = format_latex(m.get('meaning_en', '')).strip()
        if not en:
            continue
        label = format_verb_label(m)
        if label:
            m_strs.append(rf"\textbf{{{en} {label}}}")
        else:
            m_strs.append(rf"\textbf{{{en}}}")
    if m_strs:
        return rf"\textit{{{ld}}} " + "; ".join(m_strs)
    return rf"\textit{{{ld}}}"

def process_stem(stem, cf_formatter=None, stem_cf_key=None):
    cls = stem.get('stem', '')
    if cls == "Q":
        cls_str = r"\textbf{Q}"
    else:
        cls_str = rf"\textbf{{{cls}}}"
        
    pretendant = stem.get('pretendant')
    if pretendant:
        pretendant_str = rf"\textit{{{format_latex(pretendant, smallcaps=False)}}}"
    else:
        pretendant_str = ""

    bases = stem.get('bases', {})
    realis = format_latex(bases.get('realis', ''))
    irrealis = format_latex(bases.get('irrealis', ''))
    past = format_latex(bases.get('past', ''))
    imperative = format_latex(bases.get('imperative', ''))
    
    forms_list = []
    if irrealis:
        forms_list.append(irrealis)
    if past:
        forms_list.append(past)
    if realis:
        forms_list.append(realis)
    if imperative:
        forms_list.append(imperative)
        
    if forms_list:
        forms_str = "(" + ", ".join([f"\\textit{{{f}}}" for f in forms_list]) + ")"
    else:
        forms_str = ""
    
    meanings = stem.get('meanings', [])
    if not meanings and stem.get('meaning_en'):
        meanings = [{
            'meaning_en': stem.get('meaning_en', ''),
            'meaning_he': stem.get('meaning_he', ''),
        }]

    meaning_strs = []
    for meaning_entry in meanings:
        meaning = format_latex(meaning_entry.get('meaning_en', '')).strip()
        if meaning and meaning != "to":
            if not meaning.startswith("to ") and not meaning.startswith("to"):
                meaning = "to " + meaning
            transitivity = meaning_entry.get('transitivity', '')
            telicity = meaning_entry.get('telicity', '')
            label = ""
            if transitivity == "transitive":
                label = "(tr.)"
            elif transitivity == "intransitive":
                if telicity == "telic":
                    label = "(intr., tel.)"
                elif telicity == "atelic":
                    label = "(intr., atel.)"
                else:
                    label = "(intr.)"
            m_cf = cf_formatter(meaning_entry.get('id')) if cf_formatter else ""
            if label:
                meaning_strs.append(rf"\textbf{{{meaning} {label}}}{m_cf}")
            else:
                meaning_strs.append(rf"\textbf{{{meaning}}}{m_cf}")
    
    parts = []
    if cls_str: parts.append(cls_str)
    if pretendant_str: parts.append(pretendant_str)
    if forms_str: parts.append(forms_str)
    if meaning_strs:
        parts.append("; ".join(meaning_strs))
    if cf_formatter and stem_cf_key:
        s_cf = cf_formatter(stem_cf_key)
        if s_cf:
            parts.append(s_cf.strip())
    
    stem_out = " ".join(parts)

    idioms = stem.get('idioms', [])
    if idioms:
        idiom_parts = [format_idiom(idiom) for idiom in idioms]
        stem_out += r"\\[0.15em]" + "\n" + r"\hspace*{1em}$\Diamond$ " + "; ".join(idiom_parts)

    phrases = stem.get('phrases', [])
    if phrases:
        phrase_parts = []
        for phrase in phrases:
            ld = format_latex(phrase.get('lishan_didan', ''))
            en = format_latex(phrase.get('meaning_en', ''))
            phrase_parts.append(rf"\textit{{{ld}}} {en}")
        stem_out += r"\\[0.15em]" + "\n" + r"\hspace*{1em}$\circ$ " + "; ".join(phrase_parts)
    
    examples = stem.get('examples', [])
    if examples:
        ex_parts = []
        for ex in examples:
            ld = format_latex(ex.get('lishan_didan', ''))
            en = format_latex(ex.get('meaning_en', ''))
            ex_parts.append(rf"\textit{{{ld}}} {en}")
        stem_out += r"\\[0.15em]" + "\n" + r"\hspace*{1em}\textbar{} " + "; ".join(ex_parts)

    words = stem.get('words', [])
    if words:
        for word in words:
            forms = word.get('forms', {})
            headword = ""
            extra_forms = []
            if forms:
                if forms.get('ms'):
                    headword = format_latex(forms['ms'])
                    if forms.get('fs'):
                        extra_forms.append(rf"fs. \textit{{{format_latex(forms['fs'])}}}")
                    if forms.get('pl'):
                        extra_forms.append(rf"pl. \textit{{{format_latex(forms['pl'])}}}")
                elif forms.get('sg'):
                    headword = format_latex(forms['sg'])
                    if forms.get('pl'):
                        extra_forms.append(rf"pl. \textit{{{format_latex(forms['pl'])}}}")
                else:
                    for k, v in forms.items():
                        if not v:
                            continue
                        if not headword:
                            headword = format_latex(v)
                        else:
                            extra_forms.append(rf"{k}. \textit{{{format_latex(v)}}}")
            elif word.get('lishan_didan'):
                headword = format_latex(word.get('lishan_didan', ''))

            w_parts = []
            if headword:
                w_parts.append(rf"\textit{{{headword}}}")
            if extra_forms:
                w_parts.append("(" + ", ".join(extra_forms) + ")")
            pos = format_pos(word.get('pos', ''), word.get('gender', ''))
            if pos:
                w_parts.append(format_latex(pos))
            w_meanings = word.get('meanings', [])
            if not w_meanings and word.get('meaning_en'):
                w_meanings = [word]
            wm_strs = [rf"\textbf{{{format_latex(m.get('meaning_en', '')).strip()}}}" for m in w_meanings if m.get('meaning_en', '').strip()]
            if wm_strs:
                w_parts.append("; ".join(wm_strs))

            if w_parts:
                stem_out += r"\\[0.15em]" + "\n" + r"\hspace*{1em}-- " + " ".join(w_parts)

    return stem_out

VOWEL_BASE = str.maketrans('āēīōūáéíóúăĕĭŏŭ', 'aeiouaeiouaeiou')

def get_initial(root):
    clean = root.replace('\u0306', '').replace('\u0301', '').translate(VOWEL_BASE)
    if clean.startswith('+') and len(clean) > 1:
        return clean[0:2]
    elif len(clean) > 0:
        return clean[0]
    return ""

def main():
    with open('roots.yaml', 'r') as f:
        data = yaml.safe_load(f)
        
    def normalize_data(item):
        if isinstance(item, str):
            return unicodedata.normalize('NFC', item)
        elif isinstance(item, list):
            return [normalize_data(x) for x in item]
        elif isinstance(item, dict):
            return {normalize_data(k): normalize_data(v) for k, v in item.items()}
        return item
        
    data = normalize_data(data)

        
    preamble = [
        r"\documentclass[11pt]{article}",
        r"\usepackage{fontspec}",
        r"\usepackage{amssymb}",
        r"\setmainfont{Charis SIL}",
        r"\usepackage{parskip}",
        r"\usepackage{titlesec}",
        r"\usepackage[margin=1in]{geometry}",
        r"\usepackage{tabto}",
        r"",
        r"% Semantic styling for part and sections",
        r"\titleformat{\section}{\normalfont\Large\bfseries\itshape}{\thesection}{}{}",
        r"",
        r"% Semantic command for glossary entries",
        r"\linespread{1.15}\selectfont",
        r"\newlength{\headwd}",
        rf"\newcommand{{\glossentry}}[2]{{\par\hangindent={TAB_LENGTH}em\hangafter=1\noindent\settowidth{{\headwd}}{{#1}}\ifdim\headwd>{TAB_LENGTH - 0.5}em #1\hspace{{1em}}#2\else\makebox[{TAB_LENGTH}em][l]{{#1}}#2\fi\par\vspace{{0.7em}}}}",
        r"",
        r"\begin{document}",
        r"",
    ]

    roots_latex = list(preamble) + [
        r"\part*{GLOSSARY OF ROOTS}",
        r"",
        r"Entries are arranged by roots. The irrealis, past, realis and imperative base",
        r"forms are given for each stem, followed by derived words. Historical Stem II",
        r"merged into Stem \textbf{I}; here, Stem \textbf{II} denotes the passive/unaccusative",
        r"stem (taking \textit{S}-suffixes in the past).",
        r""
    ]
    
    alphabet = [
        '∅', '+∅', 'a', '+a', 'b', '+b', 'c', '+c', 'č', '+č', 'd', '+d', 'e', '+e', 
        'ə', '+ə', 'f', '+f', 'g', '+g', 'ġ', '+ġ', 'h', '+h', 'i', '+i', 'j', '+j',
        'k', '+k', 'l', '+l', 'm', '+m', 'n', '+n', 'o', '+o', 'p', '+p', 'q', '+q',
        'r', '+r', 's', '+s', 'ṣ', '+ṣ', 'š', '+š', 't', '+t', 'u', '+u', 'v', '+v',
        'w', '+w', 'x', '+x', 'y', '+y', 'z', '+z', 'ž', '+ž'
    ]
    
    alpha_dict = {ch: idx for idx, ch in enumerate(alphabet)}
    
    tokens = sorted(alphabet, key=len, reverse=True)
    pattern = '|'.join(map(re.escape, tokens))
    regex = re.compile(f'({pattern}|.)')

    def sort_key(item):
        root = item.get('root', '').replace('\u0306', '').replace('\u0301', '').translate(VOWEL_BASE)
        res = []
        for match in regex.finditer(root):
            tok = match.group(1)
            if tok in alpha_dict:
                res.append(alpha_dict[tok])
            else:
                res.append(999 + ord(tok))
        return tuple(res)
        
    data.sort(key=sort_key)
    
    current_initial = None
    
    from collections import Counter
    root_counts = Counter(item.get('root', '') for item in data)
    root_seen = {}
    irrealis_entries = []
    
    words_data = []
    if os.path.exists('words.yaml'):
        with open('words.yaml', 'r', encoding='utf-8') as wf:
            words_data = yaml.safe_load(wf) or []
        words_data = normalize_data(words_data)

    patterns_by_id = {}
    if os.path.exists('patterns.yaml'):
        with open('patterns.yaml', 'r', encoding='utf-8') as pf:
            for p_it in normalize_data(yaml.safe_load(pf) or []):
                if p_it.get('id'):
                    patterns_by_id[p_it['id']] = p_it

    classes_by_id = {}
    if os.path.exists('classes.yaml'):
        with open('classes.yaml', 'r', encoding='utf-8') as cf_f:
            for c_it in normalize_data(yaml.safe_load(cf_f) or []):
                if c_it.get('id'):
                    classes_by_id[c_it['id']] = c_it

    def parse_root_ref(r_str):
        s = r_str.strip()
        cls = None
        m_cls = re.match(r'^(Q-III|Q-II|Q-I|III|II|I)\s+(.+)$', s)
        if m_cls:
            cls, s = m_cls.group(1), m_cls.group(2).strip()
        rom = None
        m_rom = re.match(r'^(.*?)\s*\(([ivxlcdm]+)\)\s*$', s, re.I)
        if m_rom:
            s, rom = m_rom.group(1).strip(), m_rom.group(2).lower()
        return cls, s, rom

    # Build unified ID registry & homonym numbering across roots and words
    id_registry = {}
    root_by_id = {}
    root_id_lookup = {}
    validation_warnings = []

    root_seen_reg = {}
    for item in data:
        raw_root = item.get('root', '')
        root_tex = format_latex(raw_root, smallcaps=False)
        root_seen_reg[raw_root] = root_seen_reg.get(raw_root, 0) + 1
        occ_roman = to_roman(root_seen_reg[raw_root])
        if root_counts[raw_root] > 1:
            r_disp = rf"{{$\sqrt{{\mbox{{\textit{{{root_tex}}}}}}}$}} ({occ_roman})"
        else:
            r_disp = rf"{{$\sqrt{{\mbox{{\textit{{{root_tex}}}}}}}$}}"

        r_id = item.get('id')
        if r_id:
            id_registry[r_id] = {'kind': 'root', 'label': r_disp, 'raw': raw_root}
            root_by_id[r_id] = (raw_root, occ_roman, r_disp)
        root_id_lookup[(raw_root, occ_roman)] = r_id or (raw_root, occ_roman)
        if root_counts[raw_root] == 1 or root_seen_reg[raw_root] == 1:
            root_id_lookup.setdefault((raw_root, None), r_id or (raw_root, occ_roman))

        for si, stem in enumerate(item.get('stems') or []):
            cls = stem.get('stem', '')
            s_label = rf"\textbf{{{cls}}} {r_disp}" if cls else r_disp
            s_id = stem.get('id') or (f"{r_id}#s{si}" if r_id else None)
            if s_id:
                id_registry[s_id] = {'kind': 'stem', 'label': s_label, 'raw': raw_root}
            for m in stem.get('meanings') or []:
                m_id = m.get('id')
                if m_id:
                    en = format_latex(m.get('meaning_en', '')).strip()
                    m_lbl = rf"{s_label} `{en}'" if en else s_label
                    id_registry[m_id] = {'kind': 'root_meaning', 'label': m_lbl, 'raw': raw_root}

    # Pre-sort words to compute homonym numbering consistently for ID registry
    words_sorted_for_reg = sorted(words_data, key=lambda w: sort_key({'root': w.get('word', '')}))
    word_counts_reg = Counter(w.get('word', '') for w in words_sorted_for_reg)
    word_seen_reg = {}
    for w_item in words_sorted_for_reg:
        raw_w = w_item.get('word', '')
        word_seen_reg[raw_w] = word_seen_reg.get(raw_w, 0) + 1
        if word_counts_reg[raw_w] > 1:
            w_disp = rf"\textit{{{format_latex(raw_w)}}} ({to_roman(word_seen_reg[raw_w])})"
        else:
            w_disp = rf"\textit{{{format_latex(raw_w)}}}"
        w_id = w_item.get('id')
        if w_id:
            id_registry[w_id] = {'kind': 'word', 'label': w_disp, 'raw': raw_w}
        for m in w_item.get('meanings') or []:
            m_id = m.get('id')
            if m_id:
                en = format_latex(m.get('meaning_en', '')).strip()
                m_lbl = rf"{w_disp} `{en}'" if en else w_disp
                id_registry[m_id] = {'kind': 'word_meaning', 'label': m_lbl, 'raw': raw_w}

    # Build cf. link graph (bidirectional by default, optional one_way: true, relation: synonym|antonym|compare)
    cf_map = {}

    def _add_cf(src, tgt, rel):
        if not src or not tgt or src == tgt:
            return
        lst = cf_map.setdefault(src, [])
        for existing_t, _ in lst:
            if existing_t == tgt:
                return
        lst.append((tgt, rel))

    def _collect_cf(src_id, raw_cf, ctx_label):
        if not raw_cf:
            return
        if isinstance(raw_cf, (str, dict)):
            raw_cf = [raw_cf]
        for entry in raw_cf:
            if isinstance(entry, str):
                tgt, one_way, rel = entry.strip(), False, 'compare'
            elif isinstance(entry, dict):
                tgt = str(entry.get('id') or entry.get('target') or '').strip()
                one_way = bool(entry.get('one_way')) or (entry.get('bidirectional') is False)
                rel = str(entry.get('relation') or 'compare').strip().lower()
                if rel not in ('synonym', 'antonym', 'compare'):
                    rel = 'compare'
            else:
                continue
            if not tgt:
                continue
            if tgt not in id_registry:
                validation_warnings.append(f"Broken cf. reference '{tgt}' in {ctx_label}")
                continue
            _add_cf(src_id, tgt, rel)
            if not one_way:
                _add_cf(tgt, src_id, rel)

    for item in data:
        r_id = item.get('id')
        r_raw = item.get('root', '')
        _collect_cf(r_id, item.get('cf'), f"root {r_id or r_raw} ({r_raw})")
        for si, stem in enumerate(item.get('stems') or []):
            s_key = stem.get('id') or (f"{r_id}#s{si}" if r_id else None)
            _collect_cf(s_key, stem.get('cf'), f"stem {stem.get('stem','')} of {r_id or r_raw}")
            for m in stem.get('meanings') or []:
                _collect_cf(m.get('id'), m.get('cf'), f"meaning {m.get('id','?')} of {r_raw}")

    for w_item in words_data:
        w_id = w_item.get('id')
        w_raw = w_item.get('word', '')
        _collect_cf(w_id, w_item.get('cf'), f"word {w_id or w_raw} ({w_raw})")
        for m in w_item.get('meanings') or []:
            _collect_cf(m.get('id'), m.get('cf'), f"meaning {m.get('id','?')} of {w_raw}")

    REL_LABELS = [('synonym', 'syn.'), ('antonym', 'ant.'), ('compare', 'cf.')]

    def format_cf_inner(source_id):
        if not source_id:
            return ""
        targets = cf_map.get(source_id)
        if not targets:
            return ""
        chunks = []
        for rel_key, rel_abbrev in REL_LABELS:
            labels = [id_registry[t]['label'] for t, r in targets if r == rel_key and t in id_registry]
            if labels:
                chunks.append(f"{rel_abbrev} " + ", ".join(labels))
        return "; ".join(chunks)

    def format_cf(source_id):
        inner = format_cf_inner(source_id)
        return f" ({inner})" if inner else ""

    def resolve_id_or_text(raw_val, kind_desc, owner_desc):
        val = (raw_val or '').strip()
        if not val:
            return ''
        if val in id_registry:
            return id_registry[val]['label']
        if re.match(r'^[rswm]\d+$', val):
            validation_warnings.append(f"Broken {kind_desc} reference '{val}' in {owner_desc}")
        return rf"\textit{{{format_latex(val, smallcaps=False)}}}"

    # Resolve & validate root: references on words (supports both r#### IDs and text refs)
    words_by_root = {}
    for w_item in words_data:
        w_root = (w_item.get('root') or '').strip()
        if w_root:
            r_cls, base_r, rom = parse_root_ref(w_root)
            if base_r in root_by_id:
                real_root, real_occ, _ = root_by_id[base_r]
                words_by_root.setdefault((real_root, real_occ), []).append(w_item)
            elif (base_r, rom) in root_id_lookup:
                words_by_root.setdefault((base_r, rom), []).append(w_item)
            else:
                validation_warnings.append(
                    f"Broken root reference '{w_root}' in word {w_item.get('id','?')} ({w_item.get('word','')})"
                )

    root_entries = []
    pretendant_entries = []

    for item in data:
        raw_root = item.get('root', '')
        root = format_latex(raw_root, smallcaps=False)
        stems = item.get('stems', [])
        r_id = item.get('id')

        stem_strs = []
        for si, stem in enumerate(stems):
            s_key = stem.get('id') or (f"{r_id}#s{si}" if r_id else None)
            stem_strs.append(process_stem(stem, cf_formatter=format_cf, stem_cf_key=s_key))

        joined_stems = (r"\\[0.4em]" + "\n").join(stem_strs)

        r_from = (item.get('from') or '').strip()
        if r_from:
            r_from_tex = resolve_id_or_text(r_from, 'from', f"root {r_id or '?'} ({raw_root})")
            joined_stems += r"\\[0.15em]" + "\n" + rf"\hspace*{{1em}}($<$ {r_from_tex})"

        r_cf_inner = format_cf_inner(r_id) if r_id else ""
        if r_cf_inner:
            joined_stems += r"\\[0.15em]" + "\n" + r"\hspace*{1em}" + r_cf_inner

        root_seen[raw_root] = root_seen.get(raw_root, 0) + 1
        occ_roman = to_roman(root_seen[raw_root])

        matched_words = list(words_by_root.get((raw_root, occ_roman), []))
        if root_counts[raw_root] == 1:
            matched_words.extend(words_by_root.get((raw_root, None), []))
        elif root_seen[raw_root] == 1:
            matched_words.extend(words_by_root.get((raw_root, None), []))

        for dw in matched_words:
            dw_parts = []
            dw_ld = format_latex(dw.get('word', '')).strip()
            if dw_ld:
                dw_parts.append(rf"\textit{{{dw_ld}}}")
            dw_pos = format_pos(dw.get('pos', ''), dw.get('gender', ''), dw.get('number', ''), dw.get('countability', ''), dw.get('invariable', False))
            if dw_pos:
                dw_parts.append(format_latex(dw_pos))
            dw_case = format_case(dw.get('case', ''))
            if dw_case:
                dw_parts.append(format_latex(dw_case))
            dw_usage = format_usage(dw.get('usage') or dw.get('register') or '')
            if dw_usage:
                dw_parts.append(format_latex(dw_usage))
            dw_ms = [rf"\textbf{{{format_latex(m.get('meaning_en', '')).strip()}}}" for m in dw.get('meanings', []) if m.get('meaning_en', '').strip()]
            if dw_ms:
                dw_parts.append("; ".join(dw_ms))
            if dw_parts:
                joined_stems += r"\\[0.15em]" + "\n" + r"\hspace*{1em}-- " + " ".join(dw_parts)

        if root_counts[raw_root] > 1:
            root_display = rf"{{$\sqrt{{\mbox{{\textit{{{root}}}}}}}$}} ({occ_roman})"
        else:
            root_display = rf"{{$\sqrt{{\mbox{{\textit{{{root}}}}}}}$}}"

        root_entries.append(('root', raw_root, (root_display, joined_stems)))

        for stem in stems:
            cls = stem.get('stem', '')
            irr = stem.get('bases', {}).get('irrealis', '').strip()
            if irr:
                irrealis_entries.append((irr, cls, root_display))
            pret = (stem.get('pretendant') or '').strip()
            if pret:
                pretendant_entries.append(('pretendant', pret, (cls, root_display)))

    all_root_items = root_entries # + pretendant_entries
    all_root_items.sort(key=lambda it: (sort_key({'root': it[1]}), 0 if it[0] == 'root' else 1))
    pret_counts = Counter(it[1] for it in pretendant_entries)
    pret_seen = {}

    for kind, raw_r, payload in all_root_items:
        initial = get_initial(raw_r)
        if initial != current_initial:
            current_initial = initial
            display_initial = format_latex(initial)
            roots_latex.append(rf"\section*{{{display_initial}}}")

        if kind == 'root':
            rdisp, jstems = payload
            roots_latex.append(rf"\glossentry{{{rdisp}}}{{{jstems}}}")
        else:
            cls, target_disp = payload
            pret_seen[raw_r] = pret_seen.get(raw_r, 0) + 1
            p_tex = format_latex(raw_r, smallcaps=False)
            if pret_counts[raw_r] > 1:
                p_disp = rf"{{$\sqrt{{\mbox{{\textit{{{p_tex}}}}}}}$}} ({to_roman(pret_seen[raw_r])})"
            else:
                p_disp = rf"{{$\sqrt{{\mbox{{\textit{{{p_tex}}}}}}}$}}"
            ref_str = rf"\textbf{{{cls}}} {target_disp}" if cls else target_disp
            roots_latex.append(rf"\glossentry{{{p_disp}}}{{$\rightarrow$ {ref_str}}}")

    general_entries = []
    for w_item in words_data:
        general_entries.append(('word', w_item.get('word', ''), w_item))
    # for irr, cls, root_display in irrealis_entries:
    #     general_entries.append(('verb', irr, (cls, root_display)))

    general_latex = list(preamble) + [
        r"\part*{GENERAL GLOSSARY}",
        r"",
        r"Words and nominal idioms.",
        r"",
        r"\textit{Note:} cstr.\ denotes the nominal construct stem; suff.\ denotes the bound stem before vowel-initial suffixes (pronominal suffixes and the relational enclitic \textit{-ət} $\sim$ \textit{-əd}, whereas before consonant-initial \textit{d-ay}/\textit{d-o} gemination does not occur, e.g.\ \textit{mənday}); pref.\ denotes an unstressed proclitic prefix; annex.\ denotes the annexation form used after the particle \textit{d-} (e.g.\ \textit{d-ay}, \textit{d-ayne}); invar.\ denotes an invariable word that does not inflect for gender or number.",
        r""
    ]

    if general_entries:
        general_entries.sort(key=lambda it: (sort_key({'root': it[1]}), 0 if it[0] == 'word' else 1))
        word_counts = Counter(it[1] for it in general_entries)
        word_seen = {}

        word_initial = None
        for kind, raw_word, payload in general_entries:
            w_init = get_initial(raw_word)
            if w_init != word_initial:
                word_initial = w_init
                general_latex.append(rf"\section*{{{format_latex(w_init)}}}")

            word_seen[raw_word] = word_seen.get(raw_word, 0) + 1
            if word_counts[raw_word] > 1:
                word_display = rf"\textit{{{format_latex(raw_word)}}} ({to_roman(word_seen[raw_word])})"
            else:
                word_display = rf"\textit{{{format_latex(raw_word)}}}"

            if kind == 'verb':
                cls, rdisp = payload
                ref_str = rf"\textbf{{{cls}}} {rdisp}" if cls else rdisp
                body = r"v. $\rightarrow$ " + ref_str
                general_latex.append(rf"\glossentry{{{word_display}}}{{{body}}}")
                continue

            w_item = payload
            top_pos = w_item.get('pos', '')
            top_gender = w_item.get('gender', '')
            top_number = w_item.get('number', '')

            w_forms = w_item.get('forms', {})
            w_countability = (w_item.get('countability') or '').strip().lower()
            w_invariable = bool(w_item.get('invariable', False))
            top_forms_str = ""
            f_bits = []
            if isinstance(w_forms, dict) and w_forms:
                def _format_form_item(fk, raw_val):
                    raw_fv = (str(raw_val) if raw_val is not None else '').strip()
                    if not raw_fv:
                        return None
                    if raw_fv in id_registry:
                        reg_raw = format_latex(id_registry[raw_fv]['raw'])
                        lbl = id_registry[raw_fv]['label']
                        if fk in ('construct', 'suffixed', 'prefix') and not reg_raw.endswith('-'):
                            lbl = lbl.replace(rf"\textit{{{reg_raw}}}", rf"\textit{{{reg_raw}-}}", 1)
                        return lbl
                    if re.match(r'^[rswm]\d+$', raw_fv):
                        validation_warnings.append(f"Broken forms.{fk} reference '{raw_fv}' in word {w_item.get('id','?')} ({w_item.get('word','')})")
                    f_val = format_latex(raw_fv)
                    if fk in ('construct', 'suffixed', 'prefix') and not f_val.endswith('-'):
                        f_val += '-'
                    return rf"\textit{{{f_val}}}"

                def _append_form_field(fk, label_prefix, fv):
                    items = fv if isinstance(fv, list) else [fv]
                    rendered = [r for r in (_format_form_item(fk, x) for x in items) if r]
                    if rendered:
                        f_bits.append(f"{label_prefix} " + ", ".join(rendered))

                ordered_keys = ('masculine_singular', 'ms', 'feminine_singular', 'fs', 'singular', 'sg', 'plural', 'pl', 'feminine_plural', 'fpl', 'construct', 'suffixed', 'prefix', 'annexed', 'vocative', 'variant')
                for fk in ordered_keys:
                    if w_forms.get(fk):
                        _append_form_field(fk, FORM_ABBREV[fk], w_forms[fk])
                for fk, fv in w_forms.items():
                    if fk not in ordered_keys and fv:
                        _append_form_field(fk, f"{fk}.", fv)
            if f_bits:
                top_forms_str = "(" + ", ".join(f_bits) + ")"

            meanings = w_item.get('meanings', [])
            groups = []
            group_index = {}
            for m in meanings:
                en = format_latex(m.get('meaning_en', '')).strip()
                if not en:
                    continue
                m_pos = m.get('pos', top_pos)
                m_gender = m.get('gender', top_gender if m_pos == top_pos else '')
                m_number = m.get('number', top_number if m_pos == top_pos else '')
                m_count = m.get('countability', w_countability if m_pos == top_pos else '')
                m_invar = bool(m.get('invariable', w_invariable if m_pos == top_pos else False))
                key = (m_pos, m_gender, m_number, m_count, m_invar)
                if key not in group_index:
                    group_index[key] = len(groups)
                    groups.append({'pos': m_pos, 'gender': m_gender, 'number': m_number, 'countability': m_count, 'invariable': m_invar, 'meanings': []})
                m_cf = format_cf(m.get('id'))
                m_usage = format_usage(m.get('usage', ''))
                m_tex = rf"\textbf{{{en}}}{m_cf}"
                if m_usage:
                    m_tex = rf"{format_latex(m_usage)} {m_tex}"
                groups[group_index[key]]['meanings'].append(m_tex)

            top_case = format_case(w_item.get('case', ''))
            top_usage = format_usage(w_item.get('usage') or w_item.get('register') or '')
            if not groups:
                head_parts = []
                pos_str = format_pos(top_pos, top_gender, top_number, w_countability, w_invariable)
                if pos_str:
                    head_parts.append(format_latex(pos_str))
                if top_case:
                    head_parts.append(format_latex(top_case))
                if top_usage:
                    head_parts.append(format_latex(top_usage))
                if top_forms_str:
                    head_parts.append(top_forms_str)
                body = " ".join(head_parts)
            else:
                group_lines = []
                for idx, g in enumerate(groups):
                    g_parts = []
                    pos_str = format_pos(g['pos'], g['gender'], g['number'], g['countability'], g['invariable'])
                    if pos_str:
                        g_parts.append(format_latex(pos_str))
                    if idx == 0 and top_case:
                        g_parts.append(format_latex(top_case))
                    if idx == 0 and top_usage:
                        g_parts.append(format_latex(top_usage))
                    if idx == 0 and top_forms_str:
                        g_parts.append(top_forms_str)
                    g_parts.append("; ".join(g['meanings']))
                    group_lines.append(" ".join(g_parts))
                body = (r"\\[0.4em]" + "\n").join(group_lines)

            w_root = (w_item.get('root') or '').strip()
            w_pattern_raw = (w_item.get('pattern') or '').strip()
            w_pattern = patterns_by_id[w_pattern_raw]['pattern'] if w_pattern_raw in patterns_by_id else w_pattern_raw
            if w_pattern_raw and re.match(r'^p\d+$', w_pattern_raw) and w_pattern_raw not in patterns_by_id:
                validation_warnings.append(f"Broken pattern reference '{w_pattern_raw}' in word {w_item.get('id','?')} ({w_item.get('word','')})")
            if w_root:
                r_cls, base_r, rom = parse_root_ref(w_root)
                if base_r in root_by_id:
                    _, _, r_tex = root_by_id[base_r]
                    if r_cls:
                        r_tex = rf"\textbf{{{r_cls}}} " + r_tex
                else:
                    r_tex = rf"$\sqrt{{\mbox{{\textit{{{format_latex(base_r, smallcaps=False)}}}}}}}$"
                    if r_cls:
                        r_tex = rf"\textbf{{{r_cls}}} " + r_tex
                    if rom:
                        r_tex += f" ({rom})"
                if w_pattern:
                    body += rf" ({r_tex}, \textit{{{format_latex(w_pattern, smallcaps=False)}}})"
                else:
                    body += rf" ({r_tex})"
            elif w_pattern:
                body += rf" (\textit{{{format_latex(w_pattern, smallcaps=False)}}})"

            w_from = (w_item.get('from') or '').strip()
            if w_from:
                w_from_tex = resolve_id_or_text(w_from, 'from', f"word {w_item.get('id','?')} ({w_item.get('word','')})")
                body += rf" ($<$ {w_from_tex})"

            w_cf_str = format_cf(w_item.get('id'))
            if w_cf_str:
                body += w_cf_str

            for form in w_item.get('derived', []):
                f_parts = []
                f_ld = format_latex(form.get('lishan_didan', '')).strip()
                if f_ld:
                    f_parts.append(rf"\textit{{{f_ld}}}")
                f_pos = format_pos(form.get('pos', ''), form.get('gender', ''), form.get('number', ''))
                if f_pos:
                    f_parts.append(format_latex(f_pos))
                f_meanings = form.get('meanings', [])
                if not f_meanings and form.get('meaning_en'):
                    f_meanings = [form]
                fm_strs = [rf"\textbf{{{format_latex(m.get('meaning_en', '')).strip()}}}" for m in f_meanings if m.get('meaning_en', '').strip()]
                if fm_strs:
                    f_parts.append("; ".join(fm_strs))
                f_from = (form.get('from') or '').strip()
                if f_from:
                    f_from_tex = resolve_id_or_text(f_from, 'from', f"derived {form.get('lishan_didan','')} in word {w_item.get('id','?')}")
                    f_parts.append(rf"($<$ {f_from_tex})")
                if f_parts:
                    body += r"\\[0.15em]" + "\n" + r"\hspace*{1em}-- " + " ".join(f_parts)

            idioms = w_item.get('idioms', [])
            if idioms:
                idiom_parts = [format_idiom(id_it) for id_it in idioms]
                body += r"\\[0.15em]" + "\n" + r"\hspace*{1em}$\Diamond$ " + "; ".join(idiom_parts)

            phrases = w_item.get('phrases', [])
            if phrases:
                phrase_parts = [
                    rf"\textit{{{format_latex(ph.get('lishan_didan', ''))}}} {format_latex(ph.get('meaning_en', ''))}"
                    for ph in phrases
                ]
                body += r"\\[0.15em]" + "\n" + r"\hspace*{1em}$\circ$ " + "; ".join(phrase_parts)

            examples = w_item.get('examples', [])
            if examples:
                ex_parts = [
                    rf"\textit{{{format_latex(ex.get('lishan_didan', ''))}}} {format_latex(ex.get('meaning_en', ''))}"
                    for ex in examples
                ]
                body += r"\\[0.15em]" + "\n" + r"\hspace*{1em}\textbar{} " + "; ".join(ex_parts)

            general_latex.append(rf"\glossentry{{{word_display}}}{{{body}}}")

    if validation_warnings:
        for w in validation_warnings:
            print(f"VALIDATION WARNING: {w}", file=sys.stderr)

    roots_latex.append(r"\end{document}")
    general_latex.append(r"\end{document}")

    targets = [
        ('roots-glossary', roots_latex),
        ('general-glossary', general_latex),
    ]

    for stem_name, content in targets:
        tex_file = f'{stem_name}.tex'
        with open(tex_file, 'w', encoding='utf-8') as f:
            f.write("\n".join(content))

    compiled = False
    if shutil.which('xelatex'):
        for stem_name, _ in targets:
            subprocess.run(['xelatex', '-interaction=nonstopmode', f'{stem_name}.tex'], stdin=subprocess.DEVNULL, check=True)
        compiled = True
    elif shutil.which('distrobox'):
        subprocess.run(
            ['distrobox', 'enter', 'tex', '--', 'bash', '-c',
             'cd "$1" && xelatex -interaction=nonstopmode roots-glossary.tex && xelatex -interaction=nonstopmode general-glossary.tex', '_', os.getcwd()],
            stdin=subprocess.DEVNULL, check=True
        )
        compiled = True
    else:
        print("Warning: xelatex not found in PATH; generated roots-glossary.tex and general-glossary.tex only.", file=sys.stderr)

    if compiled:
        for stem_name, _ in targets:
            for ext in ('.aux', '.log', '.tex'):
                aux_file = f'{stem_name}{ext}'
                if os.path.exists(aux_file):
                    os.remove(aux_file)

if __name__ == '__main__':
    main()
