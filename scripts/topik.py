"""Usulan topik otomatis dari judul + subyek. Hasilnya hanya USULAN: periksa sebelum disetujui.
ID topik sama dengan tabel `topik` di data/db_dasar.json (dan di aplikasi)."""
import re

ATURAN = [  # (pola regex, id topik)
    (r'pph pasal 21|pasal 21|pph 21|pegawai|pekerjaan, jasa,? atau kegiatan|natura', 11),
    (r'pasal 22\b|pph 22', 12), (r'pasal 23\b|pph 23', 13), (r'pasal 4 ayat \(2\)|bersifat final', 14),
    (r'pasal 25\b|pasal 29\b|angsuran', 15), (r'penyusutan|amortisasi|wajib pajak badan|perseroan', 16),
    (r'orang pribadi', 17), (r'peredaran bruto tertentu|umkm', 18),
    (r'penghindaran pajak berganda|p3b|perjanjian internasional|tax treaty', 19),
    (r'pertambahan nilai|\bppn\b', 21), (r'faktur pajak', 22),
    (r'(fasilitas|dibebaskan|ditanggung pemerintah).*(pertambahan nilai|ppn)|(pertambahan nilai|ppn).*(fasilitas|dibebaskan|ditanggung pemerintah)', 23),
    (r'barang mewah|ppnbm', 24), (r'perdagangan melalui sistem elektronik|pmse', 25),
    (r'npwp|nomor pokok wajib pajak|pengusaha kena pajak', 31), (r'surat pemberitahuan|\bspt\b', 32),
    (r'pembayaran|penyetoran|sanksi administratif|imbalan bunga|tarif bunga', 33), (r'pemeriksaan', 34),
    (r'keberatan|banding|gugatan|peninjauan kembali', 35), (r'surat ketetapan|surat tagihan|ketetapan pajak', 36),
    (r'sistem inti administrasi perpajakan|coretax', 37),
    (r'surat teguran', 61), (r'surat paksa', 62), (r'penyitaan|sita', 63), (r'lelang', 64), (r'pencegahan', 65), (r'penyanderaan', 66),
    (r'pajak bumi dan bangunan|\bpbb\b', 41), (r'nilai jual objek pajak|njop', 43),
    (r'klasifikasi barang|tarif bea masuk|btki', 71), (r'nilai pabean', 72), (r'kawasan berikat|kite\b|fasilitas (kepabeanan|bea masuk)|tempat penimbunan', 73),
    (r'barang kiriman', 74),
    (r'penyusutan|amortisasi', 81), (r'pajak masukan|pengkreditan', 26), (r'pemungut pajak pertambahan nilai|pemungut ppn', 27),
    (r'pengembalian kelebihan pembayaran pajak pertambahan nilai|restitusi ppn', 28), (r'kegiatan membangun sendiri', 29),
    (r'pemanfaatan (barang kena pajak tidak berwujud|jasa kena pajak) dari luar', 83),
    (r'pembukuan|pencatatan', 38), (r'pengembalian kelebihan pembayaran|restitusi|pengembalian pendahuluan', 39), (r'pengungkapan ketidakbenaran', 84),
    (r'utang pajak|jatuh tempo', 67), (r'angsuran atau penundaan|penundaan pembayaran', 68), (r'penagihan seketika', 69), (r'daluwarsa penagihan|penghapusan piutang', 85),
    (r'surat pemberitahuan objek pajak|sppt', 44), (r'pengurangan pajak bumi|pengurangan pbb', 46), (r'keberatan.*bumi dan bangunan', 47),
    (r'pertambangan', 49), (r'perkebunan|perhutanan', 86),
    (r'pemberitahuan impor|pib\b', 77), (r'penumpang', 78), (r'keberatan.*(kepabeanan|bea)', 79), (r'bea keluar|ekspor', 87), (r'pembebasan bea masuk|keringanan bea masuk', 75), (r'antidumping|tindakan pengamanan|safeguard|bea masuk tambahan|imbalan', 76),
]
CADANGAN = [(r'penagihan', 62), (r'kepabeanan|bea masuk', 71), (r'pertambahan nilai|\bppn\b', 21)]  # hanya bila belum ada subtopik di induknya
INDUK = {1: [*range(11, 20), 81], 2: [*range(21, 30), 83], 3: [*range(31, 40), 84], 6: [*range(61, 70), 85], 4: [*range(41, 50), 86], 7: [*range(71, 80), 87]}
KATA_RELEVAN = r'pajak|pph|ppn|ppnbm|bea masuk|bea keluar|cukai|pabean|kepabeanan|faktur|npwp|surat paksa|penagihan|perpajakan|coretax|bumi dan bangunan'

def usul(teks):
    t = (teks or '').lower()
    hasil = []
    for pola, tid in ATURAN:
        if re.search(pola, t) and tid not in hasil: hasil.append(tid)
    for pola, tid in CADANGAN:
        if re.search(pola, t) and induk(tid) not in {induk(x) for x in hasil} and tid not in hasil: hasil.append(tid)
    return hasil

def relevan(teks):
    return bool(re.search(KATA_RELEVAN, (teks or '').lower()))

def induk(tid):
    for i, r in INDUK.items():
        if tid in r: return i
    return None
