"""Mengenali nomor peraturan dari teks (judul, kode JDIH, rujukan di riwayat) menjadi kunci yang seragam.

normalisasi('Peraturan Direktur Jenderal Pajak Nomor PER-8/PJ/2026')  -> ('PER', '8/PJ', 2026, 'PER-8/PJ/2026')
normalisasi('80/PMK.05/2007')                                          -> ('PMK', '80', 2007, '80/PMK.05/2007')
normalisasi('Undang-Undang Nomor 6 Tahun 1983')                        -> ('UU', '6', 1983, 'UU 6 Tahun 1983')
Peraturan/SE/Keputusan Dirjen diberi nomor 'N/UNIT' supaya PER-8/PJ dan PER-8/BC tidak tertukar.
"""
import re

AWALAN = [  # urutan penting: yang lebih panjang dulu
    (r'peraturan pemerintah pengganti undang-undang|perppu', 'PERPPU'),
    (r'undang-undang|\buu\b', 'UU'),
    (r'peraturan pemerintah|\bpp\b', 'PP'),
    (r'peraturan presiden|perpres', 'PERPRES'),
    (r'keputusan presiden|keppres|kepres|kpres', 'KEPPRES'),
    (r'peraturan menteri keuangan|\bpmk\b', 'PMK'),
    (r'keputusan menteri keuangan|\bkmk\b', 'KMK'),
    (r'surat edaran direktur jenderal|surat edaran', 'SE'),
    (r'keputusan direktur jenderal', 'KEP'),
    (r'peraturan direktur jenderal', 'PER'),
]
UNIT_INSTANSI = {'PJ': 4, 'BC': 5}

def _n(x): return str(int(x)) if x.isdigit() else x.lstrip('0') or x

def normalisasi(teks):
    t = re.sub(r'\s+', ' ', teks or '').strip()
    # PER-8/PJ/2026, SE-12/PJ/2026, KEP-123/PJ/2010, PER-22/BC/2021, PER-02/PJ.7/2009
    m = re.search(r'\b(PER|SE|KEP)\s*-?\s*0*(\d+[A-Z]?)\s*/\s*(PJ|BC|PB|PJ\.\d+|BC\.\d+)\.?\s*/\s*(\d{4})\b', t, re.I)
    if m:
        j, no, unit, th = m.group(1).upper(), _n(m.group(2)), m.group(3).upper(), int(m.group(4))
        return j, f'{no}/{unit}', th, f'{j}-{no}/{unit}/{th}'
    # 80/PMK.05/2007, 123/KMK.03/2002, 26/PMK.010/2022
    m = re.search(r'\b0*(\d+[A-Z]?)\s*/\s*(PMK|KMK)\.?\s*(\d+)?\s*/\s*(\d{4})\b', t, re.I)
    if m:
        no, j, unit, th = _n(m.group(1)), m.group(2).upper(), m.group(3), int(m.group(4))
        return j, no, th, f'{no}/{j}.{unit}/{th}' if unit else f'{no}/{j}/{th}'
    # 53/MK/EF.2/2026 (format nomor KMK sejak 2025)
    m = re.search(r'\b0*(\d+[A-Z]?)\s*/\s*MK\s*/\s*([A-Z]+(?:\.\d+)?)\s*/\s*(\d{4})\b', t, re.I)
    if m:
        no, unit, th = _n(m.group(1)), m.group(2).upper(), int(m.group(3))
        return 'KMK', f'{no}/MK/{unit}', th, f'{no}/MK/{unit}/{th}'
    # bentuk lain nomor KMK/KEP: 12/KM.10/2025, 13/KM.10/KF.4/2025, KEP-5/KM.1/2003, 61/MK.3/2010, 9/KMK.03/UP.4/2001
    m = re.search(r'(?:\b(?:KEP|KMK|PMK)\s*-?\s*)?\b0*(\d+[A-Za-z]?)\s*[-/]\s*((?:KMK|KM|MK|PMK|PJ)\b[A-Z0-9./ ]*?)\s*[/.]\s*((?:19|20)\d{2})\b', t, re.I)
    if m:
        no, unit, th = _n(m.group(1)), re.sub(r'[\s/]+', '/', m.group(2).upper()).strip('/.'), int(m.group(3))
        depan = t[:m.start()].lower()
        if 'peraturan menteri' in depan or unit.startswith('PMK'): j = 'PMK'
        elif 'keputusan menteri' in depan: j = 'KMK'
        elif 'peraturan direktur jenderal' in depan[-80:]: j = 'PER'
        elif 'surat edaran' in depan[-80:]: j = 'SE'
        elif 'direktur jenderal' in depan or unit.startswith('PJ'): j = 'KEP'
        else: j = 'KMK'
        if re.fullmatch(r'(KMK|PMK)\.\d+', unit): return j, no, th, f'{no}/{unit}/{th}'
        if j in ('PER', 'SE', 'KEP'): return j, f'{no}/{unit}', th, f'{j}-{no}/{unit}/{th}'
        return j, f'{no}/{unit}', th, f'{no}/{unit}/{th}'
    # "PMK 8 TAHUN 2026" / "Undang-Undang Nomor 6 Tahun 1983"
    m = re.search(r'(?:nomor|no\.)?\s*0*(\d+[A-Z]?)\s+tahun\s+(\d{4})', t, re.I)
    if m:
        depan = t[:m.start()].lower()
        jenis = None
        for pola, kode in AWALAN:
            if re.search(pola, depan): jenis = kode; break
        if jenis:
            no, th = _n(m.group(1)), int(m.group(2))
            return jenis, no, th, f'{jenis} {no} Tahun {th}'
    return None

def instansi(jenis, nomor):
    if jenis in ('UU',): return 1
    if jenis in ('PERPPU', 'PP', 'PERPRES', 'KEPPRES'): return 2
    if jenis in ('PER', 'SE', 'KEP') and '/' in str(nomor):
        return UNIT_INSTANSI.get(str(nomor).split('/')[1].split('.')[0], 4)
    return 3

def semua(teks):
    """Semua rujukan peraturan di dalam teks (untuk membaca pasal penutup)."""
    hasil = []
    for m in re.finditer(r'(?:(?:Peraturan|Keputusan|Surat Edaran)[A-Za-z ]{0,60}?(?:Nomor\s+|(?=(?:PER|KEP|SE)-))[A-Z0-9./ -]{1,40}?(?:Tahun\s+\d{4}|/\d{4}))', teks or ''):
        k = normalisasi(m.group(0))
        if k and k not in hasil: hasil.append(k)
    return hasil
