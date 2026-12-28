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

NAMA_PERATURAN = (r'(?:Undang\s*-?\s*[Uu]ndang|Peraturan\s+Pemerintah\s+Pengganti\s+Undang\s*-?\s*[Uu]ndang|Peraturan\s+Pemerintah'
                  r'|Peraturan\s+Presiden|Keputusan\s+Presiden|Peraturan\s+Menteri\s+Keuangan|Keputusan\s+Menteri\s+Keuangan'
                  r'|(?:Peraturan|Keputusan|Surat\s+Edaran)\s+Direktur\s+Jenderal(?:\s+[A-Z][a-z]+){1,3}'
                  r'|(?:Peraturan|Keputusan|Surat Edaran)[A-Za-z ]{0,60}?)')
RUJUKAN = re.compile(
    NAMA_PERATURAN + r'(?:\s+Republik\s+Indonesia)?\s*(?:(?:Nomor|No\.)\s*:?\s*|(?=(?:PER|KEP|SE)-))[A-Z0-9./ -]{1,40}?(?:Tahun\s+\d{4}|/\s*\d{4})'
    r'|\b\d+[a-z]?\s*/\s*(?:KMK|PMK|KM)\s*\.?\s*\d+(?:\s*/\s*[A-Z]+(?:\.\d+)?)?\s*/\s*\d{4}\b'
    r'|\b(?:PER|KEP|SE)\s*-\s*\d+[A-Z]?\s*/\s*(?:PJ|BC)[.\d]*\s*/\s*\d{4}\b')

def semua_posisi(teks):
    """Semua rujukan peraturan beserta letaknya: [(kunci, awal, akhir)]. Mengenali juga 'Undang-Undang Nomor ...'
    (termasuk hasil OCR 'UndangUndang'), Peraturan Pemerintah/Presiden, dan nomor tanpa awalan (123/KMK.04/1990)."""
    t = teks or ''
    hasil = []
    for m in RUJUKAN.finditer(t):
        x = re.sub(r'(?i)undang\s*-?\s*undang', 'Undang-Undang', m.group(0))
        k = normalisasi(x)
        if k: hasil.append((k, m.start(), m.end()))
    return hasil

def semua(teks):
    """Semua rujukan peraturan di dalam teks (untuk membaca pasal penutup)."""
    hasil = []
    for k, _, _ in semua_posisi(teks):
        if k not in hasil: hasil.append(k)
    return hasil

TINGKAT = {'UU': 1, 'PERPPU': 1, 'PP': 2, 'PERPRES': 2, 'KEPPRES': 2, 'PMK': 3, 'KMK': 3, 'PER': 4, 'KEP': 4, 'SE': 4}
FRASA_CABUT = re.compile(r'(?i)dicabut\s+dan\s+dinyatakan\s+tidak\s+berlaku|dinyatakan\s+(?:dicabut|tidak\s+berlaku)(?:\s+lagi)?|\bmencabut\b')

def kalimat_cabut(teks):
    """Potong teks pasal menjadi satuan pencabutan: per ayat ('(1) ...') dan per kalimat yang diawali
    'Pada saat' / 'Dengan berlakunya' / 'Dengan ditetapkannya'. Titik dan titik koma di dalam daftar (a. ...; b. ...)
    tidak memotong, supaya daftar panjang peraturan yang dicabut tetap satu satuan; butir yang diawali 'Pasal'
    ('c. Pasal 31 ayat (4) PMK ...') juga tidak memotong."""
    t = re.sub(r'\s+', ' ', teks or '')
    bagian = re.split(r'(?:(?<=[.;:])|^)\s*(?=\(\d+[a-z]?\)\s)|(?<=\.)(?<!\b[a-z]\.)(?<!\b\d\.)(?<!\b\d\d\.)\s+(?=(?:Pada saat|Dengan berlakunya|Dengan ditetapkannya|Peraturan [A-Za-z ]{0,40}ini mulai|Keputusan [A-Za-z ]{0,40}ini mulai|Pasal\s+[IVX\d]+\b))', t)
    return [b for b in bagian if b and FRASA_CABUT.search(b)]

# akhir kalimat: titik lalu huruf kapital, bukan singkatan ("No. 5", "PT. Abadi", "Tbk.") dan bukan nomor butir ("1. ")
AKHIR_KALIMAT = re.compile(r'(?<!\bNo)(?<!\bPT)(?<!\bTbk)(?<!\bCV)(?<!\b[A-Za-z])(?<!\b\d)(?<!\b\d\d)(?<!\b\d\d\d)\.\s+(?=[A-Z][a-z])')
# "Pajak Penghasilan Pasal 21", "Undang-Undang ... Pasal 4 ayat (2)" dsb. adalah bagian judul, bukan tanda pencabutan sebagian
JUDUL_PASAL = re.compile(r'(?i)(Penghasilan|Final|Penerapan|Pelaksanaan|Undang-Undang[^.;]{0,80}?)\s+Pasal\s+\d+[A-Z]?(\s+(?:dan(?:/atau)?|ayat)\s+(?:Pasal\s+)?\(?\d+\)?)*')

def dicabut_dari_kalimat(k):
    """Peraturan yang dicabut oleh satu kalimat pencabutan ('Pada saat ... mulai berlaku, PMK X tentang ...
    sebagaimana telah diubah dengan PMK Y, dicabut dan dinyatakan tidak berlaku'). Rujukan di dalam judul peraturan
    yang dicabut ('... tentang Pelaksanaan Undang-Undang Nomor 7 Tahun 1983 ...') tidak dihitung.
    Kembalikan [(kunci, sebagian)] -- sebagian=True bila hanya pasal/lampiran/bagian tertentu yang dicabut."""
    t = re.sub(r'\s+', ' ', k or '')
    if not FRASA_CABUT.search(t): return []
    if re.search(r'(?i)\b(dalam hal|apabila|jika|bilamana|dengan beralihnya|berakhirnya jangka waktu)\b', t[:FRASA_CABUT.search(t).start()]): return []
    pos = semua_posisi(t)
    if not pos: return []
    hasil, kepala, sb_kepala = [], None, False
    for n, (kd, a, e) in enumerate(pos):
        antara = t[(pos[n - 1][2] if n else 0):a]
        batas = not n or re.search(r';|\b(?:dan\s+)?[a-z]\.\s|\b\d+\.\s|\bdan\s*(?:(?:Nomor|No\.)\s*:?\s*)?$|,\s*(?:dan\s+)?(?:(?:Nomor|No\.)\s*:?\s*)?$|\bjo\.?\s*$|Pada saat|Dengan (?:berlaku|ditetapkan)nya', antara)
        ubah = re.search(r'(?i)diubah(?:\s+\w+){0,3}\s+dengan(?:\s+\w+){0,6}\s*:?\s*(?:[a-z]\.\s*)?(?:Nomor\s*)?$|terakhir\s+dengan\s*$', antara)
        if batas:   # yang dihitung hanya teks sesudah batas butir terakhir ("...; 2. Peraturan ... Nomor")
            bb = [m.end() for m in re.finditer(r';|\b[a-z]\.\s|\b\d+\.\s|\bdan\b|,|\bjo\.?|Pada saat|Dengan (?:berlaku|ditetapkan)nya', antara)]
            judul = re.search(r'(?i)\btentang\b', antara[bb[-1] if bb else 0:])
        else:
            judul = re.search(r'(?i)\btentang\b', antara)
        ikut = False
        if kepala is None or (batas and not judul):
            kepala = kd
        elif ubah and TINGKAT.get(kd[0], 9) >= TINGKAT.get(kepala[0], 9):
            ikut = True                            # perubahan dari peraturan yang dicabut: ikut dicabut, sebagian/utuh sama
        else:
            continue                               # rujukan di dalam judul
        # sebelum kalimat cabut (bukan sesudahnya)
        sisa = t[e:]
        akhir = AKHIR_KALIMAT.search(sisa)            # kata cabut harus di kalimat yang sama
        if akhir: sisa = sisa[:akhir.start() + 1]
        c = FRASA_CABUT.search(sisa)
        if not c and not re.search(r'(?i)\bmencabut\b', t[:a]): continue
        if c and re.search(r'(?i)(?:tetap|masih|dinyatakan\s+telah)\s+berlaku', sisa[:c.start()]): continue
        if ikut:
            hasil.append((kd, sb_kepala)); continue
        nb = re.search(r';\s*(?:dan\s+)?(?:\d+[.)]|[a-z][.)])\s', sisa)   # sampai butir berikutnya ("...; 3. Peraturan lain ... sepanjang ...")
        butir = sisa[:nb.start()] if nb else sisa
        awal = max([m.end() for m in re.finditer(r'(?i)Pada saat[^,]{0,80},|Dengan (?:berlaku|ditetapkan)nya[^,]{0,80},|\bmencabut\b|;|\b[a-z]\.\s|\b\d+\.\s|(?<![(\d])(?<!angka )(?<!butir )(?<!huruf )\d+\)\s', t[:a])]
                   + [m.end() for m in AKHIR_KALIMAT.finditer(t) if m.end() <= a] or [0])
        depan = JUDUL_PASAL.sub(' ', t[awal:a])
        if re.search(r'(?i)\b(?:tetap|masih)\s+berlaku|\bberlaku\s+ketentuan|\bdiberlakukan\b', depan): continue   # butir peralihan
        sebagian = bool(re.search(r'(?i)\b(Pasal\s+\d|Lampiran\b|huruf\s+[a-z]\b|angka\s+\d|ayat\s+\(|ketentuan[^.;]{0,60}(?:dalam|pada)\b|Bab\s+[IVX])', depan)) or \
                   bool(re.search(r'\bsepanjang\b|\bkecuali\b', butir[:(c.start() if c else 300)]))   # huruf kecil: "Kecuali Bali" di judul tidak dihitung
        hasil.append((kd, sebagian)); sb_kepala = sebagian
    # satu sebutan yang mencabut utuh sudah cukup ("1. ... Pasal 5 PMK X ...; 2. PMK X ... dicabut")
    urut = []
    for kd, sb in hasil:
        if kd not in urut: urut.append(kd)
    return [(kd, all(sb for k2, sb in hasil if k2 == kd)) for kd in urut]
