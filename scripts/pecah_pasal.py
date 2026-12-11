"""Pecah teks peraturan (hasil `pdftotext -layout`) menjadi unit per pasal.

Format kolom `isi` yang dihasilkan (sama dengan yang dibaca aplikasi):
  "(1) ..."     ayat
  "a. ..."      huruf / angka tingkat pertama
  "  1. ..."    tingkat kedua (dua spasi di depan)
  "@1. ..."     kalimat perintah perubahan (Pasal I angka n) pada peraturan perubahan
  "#Pasal 14"   judul pasal yang diubah, di dalam peraturan perubahan
Pemakaian:  python pecah_pasal.py naskah.txt [peraturan_id] > pasal.json
"""
import json, re, sys

NOISE = [r'^\s*-\s*\d+\s*-\s*$', r'^\s*\d+\s*$', r'(?i)^\s*(www\.)?jdih\.kemenkeu\.go\.id\s*$', r'(?i)^\s*www\.peraturan\.go\.id\s*$',
         r'^\s*SALINAN\s*$', r'(?i)^\s*PRES\s?I\s?DEN\s*$', r'(?i)^\s*REPUBLIK INDONESIA\s*$', r'^\s*SK No\b.*$',
         r'(?i)^\s*MENTERI KEUANGAN\s*$', r'^\s*\d{4}, No\.\s*\d+.*$']
PASAL = re.compile(r'^Pasal (\d+[A-Z]?|[IVXLC]+)$')
ANGKA = re.compile(r'^(\d+)\.\s+(Ketentuan|Di antara|Pasal|Lampiran|Penjelasan|Judul|BAB|Bagian|Paragraf|Huruf|Ayat)\b')
BAB = re.compile(r'^(BAB [IVXLC]+[A-Z]?|Bagian [A-Z][a-z]+|Paragraf \d+[A-Z]?)$')

def potong_batang_tubuh(lines):
    """Ambil baris dari Pasal pertama / BAB I sampai sebelum 'Agar setiap orang mengetahuinya'."""
    start = end = None
    for i, l in enumerate(lines):
        s = l.strip()
        if start is None and (s in ('BAB I', 'Pasal 1', 'Pasal I')):
            start = i
        if start is not None and 'Agar setiap orang mengetahuinya' in s:
            end = i; break
    if start is None:
        raise SystemExit('Batang tubuh tidak ditemukan (tidak ada "BAB I" / "Pasal 1" / "Pasal I").')
    return lines[start:end]

def paragraf(lines):
    paras = []
    def add(k, t, ind): paras.append([k, re.sub(r'\s+', ' ', t).strip(), ind])
    pending_title = None
    for raw in lines:
        if not raw.strip() or any(re.match(p, raw) for p in NOISE): continue
        ind = len(raw) - len(raw.lstrip()); s = raw.strip()
        if PASAL.match(s): add('H', s, ind); continue
        if BAB.match(s): add('B', s, ind); pending_title = True; continue
        if pending_title and paras and paras[-1][0] == 'B' and s.upper() == s and not s.startswith('('):
            paras[-1][1] += ' · ' + s; continue
        pending_title = None
        if ANGKA.match(s): add('A', s, ind); continue
        if re.match(r'^\((\d+[a-z]?)\)\s*', s): add('Y', s, ind); continue
        if re.match(r'^([a-z]|\d+)\.\s+\S', s): add('L', s, ind); continue
        if paras:
            k, t, i = paras[-1]
            if k in ('H', 'B') or (k == 'L' and ind <= i + 1 and t.rstrip().endswith(',')):
                add('P', s, ind); continue
            paras[-1][1] = re.sub(r'\s+', ' ', t + ' ' + s)
        else:
            add('P', s, ind)
    out, letter = [], False
    for k, t, i in paras:
        if k in ('Y', 'H', 'A', 'B'): letter = False
        if k == 'L':
            if re.match(r'^[a-z]\.', t): letter = True
            elif letter: t = '  ' + t
        out.append([k, t])
    return out

def susun_unit(paras, pid):
    units, cur, bab = [], None, ''
    perubahan = any(k == 'H' and t == 'Pasal I' for k, t in paras)
    for k, t in paras:
        if perubahan:
            if k == 'H' and re.match(r'^Pasal [IVXLC]+$', t):
                cur = {'bab': t, 'nomor_pasal': t.split()[1], 'lines': []}; units.append(cur); continue
            if k == 'A':
                m = re.search(r'Pasal (\d+[A-Z]?) (diubah|sehingga|dihapus)|yakni Pasal (\d+[A-Z]?)', t)
                n = (m.group(1) or m.group(3)) if m else 'I angka ' + t.split('.')[0]
                cur = {'bab': 'Pasal I', 'nomor_pasal': n, 'lines': []}; units.append(cur)
                cur['lines'].append('@' + t); continue
            if cur is None: continue
            cur['lines'].append('#' + t if k in ('H', 'B') else t)
        else:
            if k == 'B': bab = t; continue
            if k == 'H':
                cur = {'bab': bab, 'nomor_pasal': t.split()[1], 'lines': []}; units.append(cur); continue
            if cur is None: continue
            cur['lines'].append(t)
    return [{'peraturan_id': pid, 'bab': u['bab'], 'nomor_pasal': u['nomor_pasal'], 'urutan': i + 1,
             'isi': '\n'.join(u['lines'])} for i, u in enumerate(units)]

def pecah(teks, pid=None):
    return susun_unit(paragraf(potong_batang_tubuh(teks.split('\n'))), pid)

if __name__ == '__main__':
    teks = open(sys.argv[1], encoding='utf8').read()
    pid = int(sys.argv[2]) if len(sys.argv) > 2 else None
    json.dump(pecah(teks, pid), sys.stdout, ensure_ascii=False, indent=1)
