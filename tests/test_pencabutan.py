"""Pembaca kalimat pencabutan (kode.dicabut_dari_kalimat): kasus nyata dari naskah di database."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import kode as K


def baca(t):
    return {kd[3]: sb for kd, sb in K.dicabut_dari_kalimat(t)}


def test_uu_ocr_tanpa_tanda_hubung():
    h = baca('Pada saat Undang-Undang ini mulai berlaku, UndangUndang Nomor 13 Tahun 1985 tentang Bea Meterai '
             '(Lembaran Negara Republik Indonesia Tahun 1985 Nomor 69), dicabut dan dinyatakan tidak berlaku.')
    assert h == {'UU 13 Tahun 1985': False}


def test_rujukan_di_judul_tidak_dihitung():
    h = baca('Pada saat Peraturan Menteri ini mulai berlaku, Peraturan Menteri Keuangan Nomor 244/PMK.03/2008 tentang '
             'Jenis Jasa Lain sebagaimana dimaksud dalam Pasal 23 Undang-Undang Nomor 7 Tahun 1983 tentang Pajak '
             'Penghasilan sebagaimana telah diubah terakhir dengan Undang-Undang Nomor 36 Tahun 2008, dicabut dan dinyatakan tidak berlaku.')
    assert h == {'244/PMK.03/2008': False}


def test_perubahan_ikut_dicabut_dan_judul_pasal_bukan_sebagian():
    h = baca('Pada saat Peraturan Direktur Jenderal ini mulai berlaku, Peraturan Direktur Jenderal Pajak Nomor PER-31/PJ/2009 '
             'tentang Pedoman Teknis Pemotongan Pajak Penghasilan Pasal 21 dan/atau Pajak Penghasilan Pasal 26 sebagaimana '
             'telah diubah dengan Peraturan Direktur Jenderal Pajak Nomor PER-57/PJ/2009 dicabut dan dinyatakan tidak berlaku.')
    assert h == {'PER-31/PJ/2009': False, 'PER-57/PJ/2009': False}


def test_sebagian_pasal_dan_perubahannya():
    h = baca('Pada saat Peraturan Menteri ini mulai berlaku: a. ketentuan Pasal 4 dan Pasal 5 Peraturan Menteri Keuangan Nomor '
             '68/PMK.03/2010 tentang Batasan Pengusaha Kecil sebagaimana telah diubah dengan Peraturan Menteri Keuangan Nomor '
             '197/PMK.03/2013 tentang Perubahan atas Peraturan Menteri Keuangan Nomor 68/PMK.03/2010, dicabut dan dinyatakan '
             'tidak berlaku; b. Peraturan Menteri Keuangan Nomor 1/PMK.03/2020 tentang X, dicabut dan dinyatakan tidak berlaku.')
    assert h == {'68/PMK.03/2010': True, '197/PMK.03/2013': True, '1/PMK.03/2020': False}


def test_ayat_bukan_nomor_butir():
    h = baca('Pada saat Peraturan Pemerintah ini mulai berlaku, Pasal 2 ayat (3) Peraturan Pemerintah Nomor 80 Tahun 2010 tentang '
             'Tarif Pemotongan Pajak Penghasilan Pasal 21, dicabut dan dinyatakan tidak berlaku.')
    assert h == {'PP 80 Tahun 2010': True}


def test_daftar_dengan_nomor():
    h = baca('Pada saat Keputusan Menteri Keuangan ini mulai berlaku, Keputusan Menteri Keuangan Nomor 422/KMK.04/1998 tentang A, '
             'Nomor 117/KMK.04/1998 tentang B, dan Nomor 118/KMK.04/1998 tentang C, dinyatakan tidak berlaku.')
    assert h == {'422/KMK.04/1998': False, '117/KMK.04/1998': False, '118/KMK.04/1998': False}


def test_tetap_berlaku_tidak_dihitung():
    h = baca('Pada saat Peraturan Direktur Jenderal Pajak ini mulai berlaku: 1) Keputusan Direktur Jenderal Pajak Nomor '
             'KEP-161/PJ/2001 tentang A; 2) Keputusan Direktur Jenderal Pajak Nomor KEP-173/PJ./2004 tentang B; dinyatakan '
             'telah berlaku sepanjang tidak bertentangan dengan ketentuan dalam Peraturan Direktur Jenderal Pajak ini. '
             'Keputusan Direktur Jenderal Pajak Nomor KEP-338/PJ/2001 tentang C, dicabut dan dinyatakan tidak berlaku.')
    assert h == {'KEP-338/PJ/2001': False}


def test_peralihan_lalu_dicabut_utuh():
    h = baca('Pada saat Peraturan Menteri ini mulai berlaku: 1. Terhadap penyerahan yang dilakukan sebelumnya: a. berlaku '
             'ketentuan sebagaimana dimaksud dalam Peraturan Menteri Keuangan Nomor 36/PMK.03/2007 tentang Batasan Rumah; '
             '2. Peraturan Menteri Keuangan: a. Nomor 36/PMK.03/2007 tentang Batasan Rumah; b. Nomor 80/PMK.03/2008 tentang '
             'Perubahan, dicabut dan dinyatakan tidak berlaku.')
    assert h == {'36/PMK.03/2007': False, '80/PMK.03/2008': False}


def test_kecuali_di_judul_dan_sepanjang_di_butir_lain():
    assert baca('Pada saat Keputusan Menteri Keuangan ini mulai berlaku, Keputusan Menteri Keuangan Nomor 153/KMK.04/2000 '
                'Tentang Pengecualian Pajak Penghasilan Kecuali Bali dinyatakan tidak berlaku.') == {'153/KMK.04/2000': False}
    assert baca('Pada saat Keputusan Menteri Keuangan ini mulai berlaku: 1. Keputusan Menteri Keuangan Nomor 232/KMK.05/1996 '
                'tentang A; dan 2. Peraturan-peraturan lain yang mengatur C sepanjang mengenai bentuk dokumen, dinyatakan '
                'tidak berlaku.') == {'232/KMK.05/1996': False}
    assert baca('Pada saat Keputusan Menteri Keuangan ini mulai berlaku, Keputusan Menteri Keuangan Nomor 147/KMK.04/1998 tentang '
                'Penagihan sebagaimana telah diubah dengan Keputusan Menteri Keuangan Nomor 21/KMK.01/1999 kecuali sepanjang '
                'menyangkut kepabeanan dan cukai, dinyatakan tidak berlaku.') == {'147/KMK.04/1998': True, '21/KMK.01/1999': True}


def test_kalimat_bersyarat():
    assert baca('Dalam hal Wajib Pajak tidak memenuhi syarat, Keputusan Direktur Jenderal Pajak Nomor KEP-1/PJ/2001 dinyatakan tidak berlaku.') == {}


def test_kalimat_cabut_memotong_per_ayat():
    t = ('Pasal 10 (1) Peraturan Menteri Keuangan Nomor 5/PMK.03/2010 tentang A, dicabut dan dinyatakan tidak berlaku. '
         '(2) Peraturan Menteri ini mulai berlaku pada tanggal diundangkan.')
    k = K.kalimat_cabut(t)
    assert len(k) == 1 and '5/PMK.03/2010' in k[0]

def test_butir_daftar_diawali_pasal_tidak_memotong():
    # PMK 82 Tahun 2024 Pasal 57: butir "c. Pasal 31 ayat (4) PMK ..." dulu memotong daftar, sehingga butir a-b ikut
    # hilang dan pencabutan sebagian terbaca sebagai pencabutan utuh
    t = ('Pada saat Peraturan Menteri ini mulai berlaku: a. Peraturan Menteri Keuangan Nomor 109/PMK.04/2010 tentang '
         'Tata Cara Pembebasan Cukai (Berita Negara Republik Indonesia Tahun 2010 Nomor 263); c. Pasal 31 ayat (4) '
         'Peraturan Menteri Keuangan Nomor 59/PMK.04/2017 tentang Tidak Dipungut Cukai (Berita Negara Republik Indonesia '
         'Tahun 2017 Nomor 651); dan d. Pasal 13 ayat (1) Peraturan Menteri Keuangan Nomor 203/PMK.04/2017 tentang '
         'Ketentuan Ekspor dan Impor Barang (Berita Negara Republik Indonesia Tahun 2017 Nomor 1900), dicabut dan '
         'dinyatakan tidak berlaku.')
    ks = K.kalimat_cabut(t)
    assert len(ks) == 1
    h = {x[0][3]: x[1] for x in K.dicabut_dari_kalimat(ks[0])}
    assert h == {'109/PMK.04/2010': False, '59/PMK.04/2017': True, '203/PMK.04/2017': True}
