"""Alat bantu teks naskah peraturan, dipakai bersama oleh djp.py, tarik_massal.py, dan terbitkan.py.

- berlaku(pasal)        : tanggal/keterangan mulai berlaku UTAMA dari kalimat penutup
                          ("Undang-Undang ini mulai berlaku pada tanggal diundangkan"),
                          bukan dari ketentuan bertahap (mis. PPN UU HPP 1 April 2022).
- berlaku_rinci(pasal)  : ketentuan mulai berlaku yang berbeda per bagian (bertahap), tanpa kalimat penutup.
- bersih_ocr(teks)      : membetulkan salah baca OCR yang umum (Rp3O,OO -> Rp30,00; INOONESIA -> INDONESIA).
- pecah_diktum(teks)    : memecah naskah keputusan per diktum (KESATU, KEDUA, ...).
"""
import re

BULAN = {'januari': 1, 'februari': 2, 'pebruari': 2, 'maret': 3, 'april': 4, 'mei': 5, 'juni': 6, 'juli': 7,
         'agustus': 8, 'september': 9, 'oktober': 10, 'nopember': 11, 'november': 11, 'desember': 12}

def tanggal(s):
    m = re.search(r'(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})', s or '')
    if not m or m.group(2).lower() not in BULAN: return None
    return f'{int(m.group(3)):04d}-{BULAN[m.group(2).lower()]:02d}-{int(m.group(1)):02d}'

# kalimat penutup: "<Jenis peraturan> ini mulai berlaku ..." (Undang-Undang / Peraturan ... / Keputusan ... ini)
PENUTUP = re.compile(r'(?:Undang-Undang|Peraturan(?: [A-Z][\w-]*){0,5}|Keputusan(?: [A-Z][\w-]*){0,5})\s+ini\s+mulai\s+berlaku\s+'
                     r'(?:pada\s+tanggal\s+|sejak\s+tanggal\s+|pada\s+)?([^.;]{0,90})', re.I)

def berlaku(pasal):
    """(tanggal ISO atau None, keterangan). Kalimat penutup didahulukan; kalimat 'berlaku' lain hanya cadangan."""
    akhir = pasal[-4:]
    for p in reversed(akhir):
        m = PENUTUP.search(bersih_ocr(p.get('isi') or ''))
        if m:
            ket = m.group(1).strip().rstrip('.')
            return tanggal(ket), ket
    for p in reversed(pasal[-3:]):
        m = re.search(r'mulai berlaku (?:pada tanggal |sejak tanggal )?([^.]{0,80})', p.get('isi') or '', re.I)
        if m:
            ket = m.group(1).strip().rstrip('.')
            return tanggal(ket), ket
    return None, None

def berlaku_rinci(pasal):
    """Ketentuan mulai berlaku yang berbeda-beda per bagian (mis. UU HPP: PPN 1 April 2022, PPh Tahun Pajak 2022).
    Kalimat penutup peraturan tidak ikut; teks setelah kalimat pertama yang lengkap dipotong (sisa OCR)."""
    out = []
    for p in pasal[-3:]:
        isi = bersih_ocr(p.get('isi') or '')
        # butir ayat "(1) ... (2) ..." yang menempel dalam satu baris dipisah dulu
        isi = re.sub(r'\s+(\(\d{1,2}[a-z]?\))\s', r'\n\1 ', isi)
        for baris in isi.split('\n'):
            b = baris.strip().lstrip('@#').strip()
            if not re.search(r'berlaku', b, re.I) or not re.search(r'\d{4}|tahun pajak', b, re.I): continue
            if PENUTUP.search(b) and not re.search(r'ketentuan', b, re.I): continue   # kalimat penutup = tanggal utama
            lab = re.match(r'^(?:\(?[a-z0-9]{1,3}[.)]\s+)+', b, re.I)        # label butir (a. / 2. / (1)) jangan dianggap akhir kalimat
            lab, b = (lab.group(0), b[lab.end():]) if lab else ('', b)
            b = re.split(r'(?<=[a-z0-9)]{2})\.\s+(?=[A-Z])', b)[0].rstrip('.') + '.'   # satu kalimat saja
            if len(re.sub(r'[^A-Za-z]', '', b)) < 12: continue                 # hanya label/angka, tanpa isi
            b = lab + b
            if len(b) < 600 and b not in out: out.append(b)
    return out if len(out) > 1 else []

def tgl_dari_ket(ket, tgl_ditetapkan=None, tgl_diundangkan=None):
    """Keterangan mulai berlaku -> tanggal ISO: tanggal tertulis, 'diundangkan', 'ditetapkan', atau 'N hari sejak ...'."""
    import datetime as dt
    if not ket: return None
    t = tanggal(ket)
    if t: return t
    k = ket.lower()
    dasar = tgl_diundangkan if 'diundangkan' in k else tgl_ditetapkan if 'ditetapkan' in k else None
    if not dasar: return None
    m = re.search(r'(\d+)\s*(?:\([^)]*\))?\s*(hari|bulan)', k)
    if m and 'selama' not in k[:m.start()] and re.search(r'sejak|setelah|terhitung', k):
        d = dt.date.fromisoformat(dasar); n = int(m.group(1))
        if m.group(2) == 'hari': d = d + dt.timedelta(days=n)
        else:
            y, mo = divmod(d.month - 1 + n, 12); d = d.replace(year=d.year + y, month=mo + 1, day=min(d.day, 28))
        return d.isoformat()
    return dasar

# --- pembersih OCR -------------------------------------------------------------------------------
KATA = {
    'INOONESIA': 'INDONESIA', 'INDONES1A': 'INDONESIA', 'lNDONESIA': 'INDONESIA', 'REPUBLlK': 'REPUBLIK', 'REPUBUK': 'REPUBLIK',
    'PRESIOEN': 'PRESIDEN', 'MENTERl': 'MENTERI', 'KEUANGAN.': 'KEUANGAN.', 'Undang-Undanq': 'Undang-Undang', 'Undanq-Undang': 'Undang-Undang',
    'Peraturan Pemerintah': 'Peraturan Pemerintah', 'Pajak Penqhasilan': 'Pajak Penghasilan', 'Penqhasilan': 'Penghasilan',
    'tanqqal': 'tanggal', 'tangqal': 'tanggal', 'tanggai': 'tanggal', 'dlundangkan': 'diundangkan', 'diundanqkan': 'diundangkan',
    'Pasa1': 'Pasal', 'PasaI': 'Pasal', 'Pasai': 'Pasal', 'ayal': 'ayat', 'hurul': 'huruf',
}
_KATA_RE = re.compile(r'\b(' + '|'.join(re.escape(k) for k in sorted(KATA, key=len, reverse=True)) + r')\b')

def _angka(m):
    t = m.group(0)
    return t.translate(str.maketrans({'O': '0', 'o': '0', 'l': '1', 'I': '1', 'S': '5'}))

def bersih_ocr(teks):
    if not teks: return teks
    t = _KATA_RE.sub(lambda m: KATA[m.group(1)], teks)
    # token angka yang tercampur huruf mirip angka: Rp3O,OO -> Rp30,00 ; 2O22 -> 2022 ; 1O.000 -> 10.000
    t = re.sub(r'(?<=Rp)[0-9OolIS.,]+(?=\b)', _angka, t)
    t = re.sub(r'\b(?=[0-9OolI.,]*\d)(?=[0-9.,]*[OolI])[0-9OolI][0-9OolI.,]*[0-9OolI]\b', _angka, t)
    # "(21 Ketentuan" -> "(2) Ketentuan" : nomor ayat dengan kurung tutup terbaca angka 1
    t = re.sub(r'\((\d)1(?=\s+[A-Z])', r'(\1)', t)
    return t

# --- diktum keputusan ------------------------------------------------------------------------------
DIKTUM = ['KESATU', 'KEDUA', 'KETIGA', 'KEEMPAT', 'KELIMA', 'KEENAM', 'KETUJUH', 'KEDELAPAN', 'KESEMBILAN', 'KESEPULUH',
          'KESEBELAS', 'KEDUA BELAS', 'KETIGA BELAS', 'KEEMPAT BELAS', 'KELIMA BELAS', 'KEENAM BELAS', 'KETUJUH BELAS',
          'KEDELAPAN BELAS', 'KESEMBILAN BELAS', 'KEDUA PULUH']
_DIK_RE = re.compile(r'^\s*(' + '|'.join(sorted(DIKTUM + ['PERTAMA'], key=len, reverse=True)) + r')\s*[:.]?\s*(.*)$')
_DIK_IDX = lambda d: 0 if d == 'PERTAMA' else DIKTUM.index(d)   # keputusan lama memakai PERTAMA, KEDUA, ...

def pecah_diktum(teks):
    """Naskah keputusan (KMK/KEP) tanpa 'Pasal': pecah per diktum KESATU, KEDUA, ... setelah 'MEMUTUSKAN'."""
    baris = teks.split('\n')
    mulai = next((i for i, b in enumerate(baris) if re.search(r'M\s*E\s*M\s*U\s*T\s*U\s*S\s*K\s*A\s*N', b)), 0)
    out, cur = [], None
    for b in baris[mulai:]:
        m = _DIK_RE.match(b)
        if m and ((not out and _DIK_IDX(m.group(1)) == 0) or (out and _DIK_IDX(m.group(1)) == _DIK_IDX(out[-1]['nomor_pasal']) + 1)):
            cur = {'bab': None, 'nomor_pasal': m.group(1), 'urutan': len(out) + 1, 'isi': m.group(2).strip()}
            out.append(cur); continue
        if cur is None: continue
        s = b.strip()
        if re.match(r'^(Ditetapkan di|Salinan sesuai|a\.n\.|MENTERI KEUANGAN|DIREKTUR JENDERAL)', s): cur = None; continue
        if s: cur['isi'] = (cur['isi'] + ' ' + s).strip() if cur['isi'] and not re.match(r'^([a-z]|\d+)\.\s', s) else (cur['isi'] + '\n' + s).strip()
    for x in out: x['isi'] = re.sub(r'[ \t]+', ' ', x['isi']).strip()
    return [x for x in out if x['isi']]


_PENUTUP_RE = re.compile(r'(BERITA|LEMBARAN)\s+NEGARA\s+REPUBLIK\s+INDONESIA\s+TAHUN\s+\d{4}\s+NOMOR\s+\d+', re.I)
LAMPIRAN_DIPOTONG = '\n\n[Lampiran tidak ditampilkan karena berupa tabel panjang. Lihat naskah resmi.]'


# Catatan tanda tangan elektronik di kaki halaman naskah resmi (BSrE/BSSN): bukan isi peraturan
_TTE = re.compile(r'(?:Dokumen\s+ini\s+(?:telah\s+)?(?:di)?tanda\s*tangani\s+(?:secara\s+elektronik\s+)?menggunakan\s+sertifikat\s+elektronik'
                  r'\s+yang\s+diterbitkan\s+oleh\s+Balai\s+(?:Besar\s+)?Sertifikasi\s+Elektronik\s*(?:\(\s*BSrE\s*\))?(?:\s*,?\s*BSSN)?\.?\s*)?'
                  r'(?:Untuk\s+memastikan\s+keaslian\s+tanda\s+tangan\s+elektronik[^\n]*?(?:verify\s*PDF\b|tte\.\w+\.go\.id\S*)\.?)'
                  r'|Dokumen\s+ini\s+(?:telah\s+)?(?:di)?tanda\s*tangani\s+(?:secara\s+elektronik\s+)?menggunakan\s+sertifikat\s+elektronik'
                  r'\s+yang\s+diterbitkan\s+oleh\s+Balai\s+(?:Besar\s+)?Sertifikasi\s+Elektronik\s*(?:\(\s*BSrE\s*\))?(?:\s*,?\s*BSSN)?\.?', re.I)

def hapus_tte(teks):
    """Buang catatan "Dokumen ini telah ditandatangani menggunakan sertifikat elektronik ... BSrE, BSSN. Untuk memastikan
    keaslian ... verifyPDF" yang ikut terbaca dari kaki halaman PDF."""
    if not teks or not re.search(r'(?i)bsre|keaslian\s+tanda\s+tangan\s+elektronik', teks): return teks
    t = re.sub(r'(?<=\S)[ \t]{2,}', ' ', _TTE.sub(' ', teks))
    return re.sub(r'[ \t]+$', '', re.sub(r'[ \t]+\n', '\n', t), flags=re.M).strip()

CATATAN_LAMPIRAN = '\n\n[Lampiran tidak ditampilkan di sini. Lihat naskah resmi.]'
_AGAR = re.compile(r'agar\s+setiap\s+orang\s+mengetahui', re.I)
_SESUDAH_TTD = re.compile(r'\bLAMPIRAN\b|\bTembusan\s*(?:Yth\.?)?\s*:|Salinan\s+sesuai\s+dengan\s+aslinya')

def potong_penutup(ps, jenis):
    """Peraturan tanpa Penjelasan (PMK, KMK, PER, KEP, SE, ...): teks sesudah bagian penutup ("Agar setiap orang
    mengetahuinya ... Ditetapkan di ... ttd. NAMA ... BERITA NEGARA ... NOMOR ...") adalah lampiran, bukan isi pasal.
    Lampiran itu dipotong dari pasal penutup, dan unit sesudah pasal penutup (lampiran yang terbaca sebagai pasal) dibuang.
    UU, PERPPU dan PP dibiarkan: sesudah penutupnya ada Penjelasan."""
    if jenis in ('UU', 'PERPPU', 'PP') or not ps: return ps
    for i, x in enumerate(ps):
        t = x.get('isi') or ''
        a = _AGAR.search(t)
        if not a: continue
        # tanda di tempat tanda tangan/cap yang terbaca sebagai huruf Kiril (Д, Ж, Ѽ) bukan teks
        t = t[:a.start()] + re.sub(r' ?(?<!\S)[\u0400-\u04FF](?!\S)', '', t[a.start():])
        d = re.compile(r'Ditetapkan\s+di\b', re.I).search(t, a.end())
        if d:
            m = _SESUDAH_TTD.search(t, d.end())
            if m and len(t) - m.start() > 40: t = t[:m.start()].rstrip() + CATATAN_LAMPIRAN
        x['isi'] = t
        return ps[:i + 1]
    return ps

def potong_lampiran(teks, batas=150000):
    """Lampiran (mis. tabel tarif bea masuk hasil OCR) yang ikut masuk ke teks pasal penutup dipotong:
    setelah keterangan pengundangan "BERITA/LEMBARAN NEGARA ... TAHUN ... NOMOR ...", atau di judul LAMPIRAN
    setelah "Ditetapkan di", atau tepat sebelum tabel (>= 12 kode HS dalam 2.500 karakter). Sama dengan app (lampMulai)."""
    if not teks or len(teks) < 1500 or teks.rstrip().endswith(']') and '[Lampiran tidak ditampilkan' in teks[-150:]: return teks
    # dipotong hanya bila sisanya memang lampiran tabel (atau teks raksasa) — Penjelasan PP/UU tidak ikut terpotong
    tabel = lambda k: len(re.findall(r'\b\d{4}\.\d{2}(?:\.\d{2})?\b', teks[k:k + 60000])) >= 12
    sisa = lambda k: k >= 0 and len(teks) - k > 800 and (len(teks) > batas or tabel(k))
    k = -1
    d = re.search(r'Ditetapkan\s+di\b', teks, re.I)
    if d:
        m = _PENUTUP_RE.search(teks, d.start())
        if m and sisa(m.end()): k = m.end()
        else:
            l = re.compile(r'\bLAMPIRAN\b').search(teks, d.start())
            if l and sisa(l.start()): k = l.start()
    if k < 0:
        pos = []
        for m in re.finditer(r'\b\d{4}\.\d{2}(?:\.\d{2})?\b', teks):
            pos.append(m.start())
            if len(pos) >= 12 and m.start() - pos[-12] < 2500:
                k0 = pos[-12]; w0 = max(0, k0 - 1500); w = teks[w0:k0]
                h = re.search(r'\bLAMPIRAN\b|(?:\b(?:19|20)\d{2}\s+){3,}|(?:\(\d{1,2}\)\s*){4,}', w)
                if h: c = w0 + h.start()
                else:
                    e = max(w.rfind('.\n'), w.rfind('. '))
                    c = w0 + e + 1 if e >= 0 else k0
                if sisa(c): k = c
                break
    if k < 0: return teks
    return teks[:k].rstrip() + LAMPIRAN_DIPOTONG


# --- naskah utuh ------------------------------------------------------------------------------------
_KOP = re.compile(r'(?i)^\s*(SALINAN|KEMENTERIAN KEUANGAN|REPUBLIK INDONESIA|DIREKTORAT JENDERAL PAJAK|MENTERI KEUANGAN|'
                  r'PRESIDEN|www\.\S+|jdih\.\S+|-\s*\d+\s*-|\d+)\s*$')

def naskah_utuh(teks, batas=40000):
    """Naskah yang tidak berpasal/berdiktum (mis. Surat Edaran): seluruh isi jadi satu unit 'NASKAH' agar tetap bisa
    dibaca dan dicari. Dimulai dari 'MEMUTUSKAN'/'Menetapkan' bila ada, berhenti di blok tanda tangan."""
    baris = [b for b in teks.replace('\f', '\n').split('\n')]
    mulai = next((i for i, b in enumerate(baris) if re.search(r'M\s*E\s*M\s*U\s*T\s*U\s*S\s*K\s*A\s*N|^\s*Menetapkan\s*:', b)), 0)
    out, para = [], ''
    for b in baris[mulai:]:
        s = re.sub(r'[ \t]+', ' ', b).strip()
        if re.match(r'^(Ditetapkan di|Salinan sesuai dengan aslinya|Tembusan\s*:)', s): break
        if not s:
            if para: out.append(para); para = ''
            continue
        if _KOP.match(s): continue
        if re.match(r'^(\(\d+[a-z]?\)|[a-z]\.|\d+\.)\s', s) and para: out.append(para); para = s; continue
        para = (para + ' ' + s).strip()
    if para: out.append(para)
    isi = '\n'.join(out).strip()
    if len(isi) < 200: return []
    if len(isi) > batas: isi = isi[:batas].rsplit('\n', 1)[0] + '\n\n[Naskah dipotong. Lihat naskah resmi untuk selengkapnya.]'
    return [{'bab': None, 'nomor_pasal': 'NASKAH', 'urutan': 1, 'isi': isi}]
