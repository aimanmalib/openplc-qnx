id: run-openplc-on-qnx-ms
title: Jalankan PLC sumber terbuka atas QNX 8.0 (tanpa perkakasan)
summary: Pasang OpenPLC Runtime v4 atas QNX 8.0 dalam QEMU, jalankan program tangki air, dan gerakkan input PLC melalui resource manager QNX di /dev/openplc.
categories: Porting & Open Source
tags: intermediate
platforms: QEMU
published: 2026-12-11
featured: false
status: published
authors: Aiman Malib
feedback_link: https://github.com/aimanmalib/openplc-qnx/issues

# Jalankan PLC sumber terbuka atas QNX 8.0 (tanpa perkakasan)

## Gambaran keseluruhan
Duration: 3:00

English summary: this is the Malay version of the [English codelab](https://github.com/aimanmalib/openplc-qnx/blob/main/codelab/en/run-openplc-on-qnx.md). It has the same steps and the same commands, so you can follow it with the English page open next to it.

<!--
Malay version of codelab/en/run-openplc-on-qnx.md. Every code block is byte-for-byte the same as in
the English page (tests/unit/test_codelab_ms.py), so the English T5 run covers these commands too.
Change a command in the English page first, then copy it here. The term table is in the same folder.
-->

Anda akan memasang OpenPLC Runtime v4 atas QNX 8.0 yang berjalan dalam QEMU, memuatkan program
tangki air yang kecil, dan melihat PLC mengawal pam simulasi. Selepas itu anda akan membaca dan
menulis input PLC sebagai fail biasa di bawah `/dev/openplc`. Fail ini disediakan oleh sebuah
*resource manager* (pengurus sumber) QNX, dan anda akan mengubah cara pengurus sumber itu menerima satu nilai.

Ini prototaip pendidikan, bukan untuk mengawal jentera sebenar.

Arahan, output dan nama fail kekal dalam bahasa Inggeris, sama seperti di skrin anda. Jadual istilah
ada dalam folder `codelab/ms/` repositori ini.

### Apa yang akan anda pelajari

- Bagaimana *scan cycle* (kitaran imbasan) PLC berjalan sebagai *thread* (bebenang) masa nyata atas QNX
- Bagaimana *resource manager* QNX menukar `open`, `read` dan `write` pada satu laluan kepada mesej
- Bagaimana mengubah pengendali tulis (*write handler*) untuk satu input PLC, membina semula *plugin* (pemalam) dan melihat hasilnya
- Bagaimana menulis sensor anda sendiri sebagai proses yang menyuap data kepada PLC

### Apa yang anda perlukan

- QNX 8.0 Quick Start Target Image (QSTI) yang berjalan dalam QEMU, dan *guest* (mesin tetamu) itu boleh
  mencapai rangkaian. Ikut dahulu codelab rasmi (dalam bahasa Inggeris) untuk
  [Ubuntu](https://qnx.github.io/codelabs/setup-qsti-qemu-on-ubuntu/) atau
  [WSL](https://qnx.github.io/codelabs/qsti-qemu-on-wsl/).
- Sesi SSH ke mesin tetamu sebagai `qnxuser`, dan kata laluan pengguna itu (kata laluan lalai imej
  dalam codelab QSTI). Imej ini menolak log masuk SSH sebagai root; biarkan begitu.
- Kira-kira sejam. Perkakasan PLC tidak diperlukan.
- Pilihan: [OpenPLC Editor](https://github.com/Autonomy-Logic/openplc-editor/releases) di komputer anda.
  Setiap langkah juga boleh dibuat tanpanya.

Buka satu *shell* root dengan `sudo -i` (sekali sahaja) dan jalankan setiap arahan dalam codelab ini
di situ, kecuali jika langkah itu menyatakan sebaliknya.

## Pasang OpenPLC Runtime dengan satu arahan
Duration: 8:00

*Installer* (pemasang) membaca semua tetapannya daripada `port/qnx/openplc-qnx.conf`: laluan
pemasangan, pakej `apk`, pengkompil, *plugin* yang dihidupkan dan port. Ia memasang pakej, mengambil
teg huluan OpenPLC Runtime yang versinya ditetapkan, menggunakan tampalan (*patch*) dalam `patches/` dan membina
teras PLC secara natif dengan clang di mesin tetamu. Tiada apa-apa yang dikompil silang
(*cross-compile*).

Mula-mula, bawa repositori ini ke mesin tetamu:

```sh
apk add git
git clone https://github.com/aimanmalib/openplc-qnx.git ~/openplc-qnx
```

Lihat apa yang akan dibuat oleh pemasang sebelum ia membuatnya:

```sh
cd ~/openplc-qnx
sh port/qnx/install-qnx.sh --dry-run
```

Kemudian pasang:

```sh
cd ~/openplc-qnx
sh port/qnx/install-qnx.sh
```

### Apa yang patut anda lihat

Satu baris `==>` bagi setiap langkah: pakej `apk`, salinan repositori ini di `/opt/openplc-qnx`, teg
huluan, tampalan, binaan natif, venv Python, psutil, sijil HTTPS, kemudian folder data,
`plugins.conf` dan skrip kawalan. Baris terakhir menamakan arahan seterusnya.
Jika pemasang dijalankan sekali lagi, setiap langkah melaporkan bahawa hasilnya sudah ada. Yang
berbeza hanya salinan repositori: ia dikemas kini supaya `git pull` membawa masuk tampalan baharu.

## Mulakan servis
Duration: 3:00

QSTI memulakan servisnya sendiri dengan *System Launch and Monitor* (SLM) QNX dan tidak mempunyai
OpenRC, jadi pemasang menambah satu skrip kawalan kecil, `openplc-ctl`. Skrip ini memulakan pelayan
REST dengan `on -d` QNX; pelayan REST pula memulakan teras PLC, yang menjalankan kitaran imbasan.
Teras menyimpan soketnya dalam `/run/runtime`. `/run` bukan sebahagian daripada imej QNX, jadi skrip
menambahnya ke ruang laluan (*path space*) pengurus proses dengan `ln -sP` (pautan yang kekal hingga
but seterusnya).

```sh
openplc-ctl start
openplc-ctl status
ls -l /run
```

Tunggu sehingga pelayan REST menjawab:

```sh
apk add curl
until curl -sk https://127.0.0.1:8443/api/version; do sleep 2; done
echo
```

### Apa yang patut anda lihat

`status` melaporkan `started`, dan `/api/version` memulangkan objek JSON kecil dengan versi runtime.
Log ada dalam `/var/log/openplc-runtime.log`.

## Muatkan program tangki
Duration: 6:00

Program tangki ada dalam `demo/tank/st/tank.st`. Ia membaca paras tangki daripada `%IW0` dan satu
input henti (simulasi) daripada `%IX0.3`, lalu memacu pam pada `%QX0.0` dan penggera paras tinggi
pada `%QX0.1`. Pam hidup apabila paras di bawah 300 dan mati apabila di atas 800. Penggera hidup
apabila paras melebihi 950.

Ada dua cara untuk memuatkannya.

**Dengan OpenPLC Editor (pilihan).** Buka projek dalam `demo/tank/editor/`, pilih runtime jauh di
`https://<guest>:8443` dan tekan muat naik (*upload*). `docs/hantar/RAKAM-EDITOR.md` menyenaraikan
setiap klik. Runtime hanya menghidupkan *plugin* yang fail tetapannya ada di dalam berkas
(*bundle*) yang dimuat naik. Berkas Editor tidak mengandungi `conf/qnx_resmgr.json`, jadi
`/dev/openplc` kekal mati selepas muat naik dari Editor. Untuk langkah yang memakai `/dev/openplc`,
guna laluan curl di bawah.

**Dengan curl (tanpa Editor).** Repositori ini membawa muatan (*payload*) yang dibina oleh Editor
untuk projek ini, `demo/tank/payload/program.zip`. Arahan di bawah menyalin muatan itu, menambah
fail tetapan *plugin* `/dev/openplc` dan membuang tetapan Modbus master (dalam codelab ini tangki simulasi bercakap
dengan PLC melalui `/dev/openplc`, bukan Modbus). Kemudian cipta pengguna pertama, log masuk dan
muat naik:

```sh
cd ~/openplc-qnx
python3 scripts/payload.py variant demo/tank/payload/program.zip /tmp/tank-devfs.zip \
  --add conf/qnx_resmgr.json=plugins/qnx_resmgr/qnx_resmgr.json --drop conf/modbus_master.json
API=https://127.0.0.1:8443/api
export OPENPLC_USER=student
OPENPLC_PASSWORD="$(head -c 12 /dev/urandom | od -An -tx1 | tr -d ' \n')"
export OPENPLC_PASSWORD
LOGIN="{\"username\":\"$OPENPLC_USER\",\"password\":\"$OPENPLC_PASSWORD\"}"
curl -sk -X POST "$API/create-user" -H 'Content-Type: application/json' -d "$LOGIN"
echo
TOKEN=$(curl -sk -X POST "$API/login" -H 'Content-Type: application/json' -d "$LOGIN" \
  | sed -n 's/.*"access_token" *: *"\([^"]*\)".*/\1/p')
curl -sk -H "Authorization: Bearer $TOKEN" -F file=@/tmp/tank-devfs.zip "$API/upload-file"
echo
```

Runtime mengkompil program itu di mesin tetamu. Tunggu keputusannya, kemudian mulakan PLC:

```sh
until curl -sk -H "Authorization: Bearer $TOKEN" "$API/compilation-status" \
  | grep -E '"status" *: *"(SUCCESS|FAILED)"'; do sleep 3; done
curl -sk -H "Authorization: Bearer $TOKEN" "$API/start-plc"
echo
curl -sk -H "Authorization: Bearer $TOKEN" "$API/status"
echo
```

Kata laluan itu rawak dan hanya wujud dalam *shell* ini. Jangan tutup *shell* ini: langkah seterusnya
memakai `$TOKEN`, `$OPENPLC_USER` dan `$OPENPLC_PASSWORD`.

### Apa yang patut anda lihat

`compilation-status` berakhir dengan `"status": "SUCCESS"`, dan `/api/status` melaporkan `RUNNING`.

## Perhatikan tangki
Duration: 4:00

Tiada tangki sebenar. `demo/tank/plant.py` mensimulasikannya: air sentiasa mengalir keluar, dan
mengalir masuk selagi output pam hidup. Ia bercakap dengan PLC melalui `/dev/openplc`, iaitu fail
yang juga akan anda guna dari *shell*. `demo/tank/web.py` menyediakan satu halaman yang melukis
tangki. Kedua-duanya membaca tetapan daripada `demo/tank/tank.toml` dan hanya memakai pustaka
piawai Python.

```sh
cd ~/openplc-qnx
python3 demo/tank/plant.py --io devfs > /tmp/plant.log 2>&1 &
PLANT_PID=$!
python3 demo/tank/web.py --io devfs > /tmp/web.log 2>&1 &
WEB_PID=$!
sleep 5
cat /dev/openplc/iw/0
```

Buka `http://<guest>:8080` dalam pelayar di komputer anda. Jika QEMU anda memakai rangkaian
pengguna (*user networking*), majukan (*forward*) port 8080 mesin tetamu ke satu port di komputer
anda dahulu. Bahasa halaman itu boleh ditukar antara bahasa Inggeris dan bahasa Melayu.

![Halaman tangki, disediakan oleh web.py di mesin tetamu QNX, semasa program PLC berjalan](../en/img/tank-on-qnx.png)

### Apa yang patut anda lihat

Nombor paras berubah setiap beberapa saat. Paras turun, pam hidup di bawah 300, paras naik dan pam
mati di atas 800. Halaman menunjukkan keadaan PLC sebagai `RUNNING`.

## Gerakkan input PLC dari shell
Duration: 5:00

Setiap input dan output PLC ialah fail. Senaraikan fail-fail itu dan baca output pam:

```sh
ls /dev/openplc /dev/openplc/ix /dev/openplc/qx
cat /dev/openplc/status
cat /dev/openplc/qx/0.0
```

Sekarang tekan input henti (simulasi) dengan menulis `1` ke `ix/0.3`, dan perhatikan pam:

```sh
echo 1 > /dev/openplc/ix/0.3
sleep 2
cat /dev/openplc/qx/0.0
```

Output milik PLC, jadi tulisan ke output ditolak:

```sh
echo 1 > /dev/openplc/qx/0.0 || echo "refused, as expected"
```

Lepaskan input henti semula:

```sh
echo 0 > /dev/openplc/ix/0.3
```

### Apa yang patut anda lihat

`status` mencetak baris `key=value` dengan keadaan PLC dan satu pembilang kitaran. `qx/0.0` membaca
`0` selagi `ix/0.3` bernilai `1`, walau apa pun parasnya. Tulisan ke `qx/0.0` gagal dengan ralat
kebenaran (*permission error*). Selepas anda menulis `0`, pam kembali mengikut paras.

## Di dalam resource manager
Duration: 8:00

`/dev/openplc` bukan pemacu (*driver*) dan bukan sistem fail sebenar. Ia disediakan oleh *plugin*
`qnx_resmgr` dalam `plugins/qnx_resmgr/`, iaitu pustaka kongsi (*shared library*) yang dimuatkan
oleh teras PLC. Atas QNX, sesuatu proses mendaftarkan satu laluan dengan `resmgr_attach()`. Mulai
saat itu, apabila mana-mana program memanggil `open`, `read` atau `write` pada laluan itu, kernel
menghantar mesej kepada proses yang mendaftar, dan pengendali (*handler*) proses itu membalas. Itu
sahaja rahsianya: `cat` dan `echo` berfungsi tanpa tahu apa-apa tentang PLC.

Buka `plugins/qnx_resmgr/qnx_resmgr.c` dan ikuti satu tulisan:

1. `echo 1 > /dev/openplc/ix/0.3` menghantar mesej *open* untuk `ix/0.3`. Pengendali *open*
   memecahkan laluan kepada kawasan (`ix`), bait (`0`) dan bit (`3`), dan menolak alamat di luar
   julat yang ditetapkan dalam `qnx_resmgr.json` dengan `ENOENT`.
2. Mesej *write* sampai ke pengendali tulis, yang menyemaknya dengan pembantu `iofunc` lalai,
   membaca bait yang dihantar klien dan menghurai `0` atau `1`. Nilai lain ditolak dengan `EINVAL`.
3. Nilai itu masuk ke imej bayangan (*shadow image*; `qnx_shadow_set_in_bit` dalam
   `qnx_resmgr_shadow.c`), di bawah kunci warisan keutamaan (*priority inheritance*) yang singkat.
   Pengendali tidak pernah menyentuh penimbal runtime.
4. Pada permulaan imbasan seterusnya, cangkuk (*hook*) `cycle_start` menyalin input yang telah
   ditulis klien ke dalam penimbal PLC. Pada hujung imbasan, `cycle_end` menyalin output keluar
   semula untuk pengendali baca.

Klien yang perlahan atau tersangkut hanya boleh memegang kunci bayangan selama satu salinan bersaiz
tetap, tidak sekali-kali selama satu imbasan.

Sekarang ubah kodnya. Jadikan fail `ix` juga menerima perkataan `on` dan `off`. Cari tempat pengendali
tulis menukar teks klien kepada nombor, dan tambah:

```c
if (strncmp(text, "on", 2) == 0) value = 1;
else if (strncmp(text, "off", 3) == 0) value = 0;
```

Salin fail yang telah disunting ke *plugin* yang dipasang, bina semula di mesin tetamu, kemudian
hentikan dan mulakan PLC. Teras memuatkan *plugin* semula setiap kali PLC dimulakan, jadi servis
tidak perlu dimulakan semula:

```sh
cp ~/openplc-qnx/plugins/qnx_resmgr/qnx_resmgr.c /opt/openplc-qnx/plugins/qnx_resmgr/
make -C /opt/openplc-qnx/plugins/qnx_resmgr OPENPLC_SRC=/opt/openplc-runtime
curl -sk -H "Authorization: Bearer $TOKEN" "$API/stop-plc"
curl -sk -H "Authorization: Bearer $TOKEN" "$API/start-plc"
sleep 2
echo on > /dev/openplc/ix/0.3
cat /dev/openplc/qx/0.0
echo off > /dev/openplc/ix/0.3
```

### Apa yang patut anda lihat

Anda boleh menunjukkan baris tempat tulisan ke `ix/0.3` masuk ke imej bayangan. Selepas binaan
semula, `echo on` menghentikan pam sama seperti `echo 1` tadi.

## Hentikan pelayan web, PLC terus berjalan
Duration: 4:00

Pelayan REST ditulis dalam Python; teras PLC ialah proses natif berasingan dengan *thread* masa
nyatanya sendiri. Bunuh pelayan REST secara paksa dan perhatikan output:

```sh
kill -9 "$(cat /var/run/openplc-qnx/webserver.pid)"
for _ in 1 2 3 4 5; do cat /dev/openplc/iw/0 /dev/openplc/qx/0.0 | tr '\n' ' '; echo; sleep 1; done
pidin -F '%a %N' | grep -E 'python3|plc_main'
openplc-ctl start
```

### Apa yang patut anda lihat

Paras terus bergerak dan pam terus bertukar walaupun pelayan sudah tiada: kitaran imbasan tidak
bergantung padanya, dan `pidin` masih menyenaraikan `plc_main`. Halaman tangki menunjukkan keadaan
PLC sebagai tidak diketahui sehingga `openplc-ctl start` menghidupkan pelayan REST baharu. Pelayan itu
menemui teras yang sedang berjalan lalu mengambil alih.

## Kenapa ini perlukan OS masa nyata
Duration: 4:00

OpenPLC Runtime v4 huluan ditulis untuk penjadual (*scheduler*) masa nyata. *Thread* kitaran
imbasannya berjalan dengan keutamaan `SCHED_FIFO`, *watchdog*nya berjalan satu tahap keutamaan lebih tinggi, dan
kunci kongsinya memakai warisan keutamaan (`PTHREAD_PRIO_INHERIT`). Lihat `docs/ARCHITECTURE.md`
dalam [repositori huluan](https://github.com/Autonomy-Logic/openplc-runtime).

QNX menyediakan semua ini sebagai sifat asas mikrokernelnya (*microkernel*): penjadualan
*preemptive* berkeutamaan tetap, warisan keutamaan pada *mutex*, dan penghantaran mesej
(*message passing*) yang membolehkan pelayan berjalan pada keutamaan klien atau pada keutamaannya
sendiri. *Thread* servis `qnx_resmgr` berjalan pada keutamaan rendah yang tetap, atas saluran yang
tidak mengambil keutamaan klien, jadi skrip *shell* yang sibuk tidak boleh menaikkan keutamaannya
melebihi *thread* PLC. Baca panduan *System Architecture* dalam
[dokumentasi QNX 8.0](https://www.qnx.com/developers/docs/8.0/) tentang warisan keutamaan dan
penghantaran mesej.

Codelab ini tidak mengukur apa-apa. Ia menunjukkan mekanismenya, bukan pemasaannya.

## Latihan
Duration: 10:00

**1. Ubah ambang pam.** Ambang ialah pemalar dalam program. Ubah `LOW_LEVEL` dan `HIGH_LEVEL` dalam
`demo/tank/program.json`, jalankan `python3 demo/tank/generate.py` di komputer anda, kemudian bina
dan muat naik `demo/tank/editor/tank-st/` dari OpenPLC Editor. Perhatikan pam bertukar pada paras
baharu.

**2. Tambah penggera paras rendah.** Tambah output `low_alarm AT %QX0.2` yang hidup di bawah 100.
Selepas muat naik, hentikan simulator, tulis `50` ke `/dev/openplc/iw/0` dan baca
`/dev/openplc/qx/0.2`.

**3. Tulis sensor anda sendiri.** Hentikan simulator dan jadilah sensor itu sendiri. Skrip ini
mengisi tangki dengan tangan dari *shell*:

```sh
kill "$PLANT_PID"
for level in 100 250 400 600 850 900; do
  echo "$level" > /dev/openplc/iw/0
  sleep 1
  echo "level $level pump $(cat /dev/openplc/qx/0.0)"
done
```

Kemudian cuba selangkah lebih jauh: tulis program C kecil yang mendaftarkan laluannya sendiri, contohnya
`/dev/mysensor/level`, dengan `resmgr_attach()`, dan menyediakan satu nilai daripada pengendali
bacanya. Baca nilai itu dengan `cat`, dan salin ke `/dev/openplc/iw/0` dari gelung *shell*. Guna
`plugins/qnx_resmgr/qnx_resmgr.c` sebagai contoh.

**4. Tanya penasihat.** `demo/advisor/advisor.py` ialah proses berasingan yang membaca fail tangki
dan menerangkan dalam bahasa Inggeris dan bahasa Melayu apa yang sedang berlaku pada tangki. Ia
berjalan sebagai pengguna bukan root, tanpa keupayaan (*ability*) QNX, dan hanya membaca
`/dev/openplc`: program PLC yang memutuskan, penasihat hanya menerangkan, dan imbasan PLC tidak pernah
menunggunya. Mula-mula muat naik program tangki sekali lagi, kali ini dengan fail tangki yang boleh
dibaca oleh semua pengguna (hanya root boleh menulis input, dan tiada siapa boleh menulis output).
Kemudian mulakan simulator, cuba menulis sebagai pengguna penasihat, dan biarkan
penasihat berjalan:

<!-- t5: skip advisor exercise, not in the T5 run; scripts/qnx-advisor.sh runs the advisor on the target -->
```sh
cd ~/openplc-qnx
sed 's/"0660"/"0664"/' plugins/qnx_resmgr/qnx_resmgr.json > /tmp/qnx_resmgr-read.json
python3 scripts/payload.py variant demo/tank/payload/program.zip /tmp/tank-advisor.zip \
  --add conf/qnx_resmgr.json=/tmp/qnx_resmgr-read.json --drop conf/modbus_master.json
curl -sk -H "Authorization: Bearer $TOKEN" -F file=@/tmp/tank-advisor.zip "$API/upload-file"
echo
until curl -sk -H "Authorization: Bearer $TOKEN" "$API/compilation-status" \
  | grep -E '"status" *: *"(SUCCESS|FAILED)"'; do sleep 3; done
curl -sk -H "Authorization: Bearer $TOKEN" "$API/start-plc"
echo
python3 demo/tank/plant.py --io devfs > /tmp/plant.log 2>&1 &
PLANT_PID=$!
cd /opt/openplc-qnx/demo/advisor
on -u 1101:1101 python3 advisor.py --probe-write
on -u 1101:1101 python3 advisor.py --count 0 > /tmp/advisor.log 2>&1 &
ADVISOR_PID=$!
sleep 12
tail -n 3 /tmp/advisor.log
```

Hentikan penasihat dengan `kill "$ADVISOR_PID"` selepas anda membaca panelnya pada halaman tangki.
Tetapannya ada dalam `demo/advisor/advisor.toml` dan ayatnya dalam `demo/advisor/teks.json`;
`demo/advisor/README.md` menunjukkan mod pilihan yang menyusun ayat dengan model bahasa.

**5. Semak program anda.** `openplc-ctl check tank` bertindak sebagai sensor: ia menulis paras dan input
henti setiap langkah ke `/dev/openplc`, menunggu PLC mengimbas, dan mencetak `PASS` atau `FAIL` bagi
langkah itu, bersama nilai yang dijangka dan nilai yang diperoleh. Langkah-langkah, perkataan yang
dicetak dan had masanya disimpan dalam `demo/tank/check.toml`, jadi pensyarah boleh menulis fail
makmal untuk program lain tanpa menyentuh kod (`openplc-ctl check /laluan/ke/makmal.toml`). Hentikan
simulator dahulu: jika dua proses menulis ke input yang sama, kedua-duanya tidak boleh betul serentak,
dan penyemak akan memberitahu anda jika anda terlupa.

<!-- t5: skip lab checker exercise, the simulator is still running here; scripts/qnx-lab-check.sh runs it on the target -->
```sh
kill "$ADVISOR_PID" "$PLANT_PID" 2>/dev/null
openplc-ctl check tank
openplc-ctl check tank --lang ms
echo "exit $?"
```

### Apa yang patut anda lihat

Dalam latihan 3, output pam bernilai `1` pada paras rendah dan bertukar kepada `0` sebaik sahaja
paras melepasi 800.

Dalam latihan 4, `--probe-write` mencetak `refused (EACCES)` untuk output pam dan input henti.
Halaman tangki menunjukkan ayat penasihat dalam panel Penasihat. Selepas `kill "$ADVISOR_PID"` panel itu
menyatakan penasihat tidak berjalan, dan paras terus naik dan turun antara dua ambang: PLC tidak memerlukannya.

Dalam latihan 5, setiap langkah menunjukkan `PASS` dan baris terakhir menyatakan `9 of 9 steps passed`;
dengan `--lang ms` langkah yang sama menunjukkan `LULUS`. Jika anda menukar ambang dalam latihan 1,
langkah yang melepasi ambang itu akan gagal sehingga anda turut menukar `demo/tank/check.toml`.

## Penyelesaian masalah
Duration: 3:00

- **Pemasang berhenti.** Ia mencetak satu ayat dengan puncanya. Baca ayat itu, betulkan perkara
  itu dan jalankan semula; langkah yang sudah siap dilangkau.
- **`apk add` gagal.** Mesin tetamu perlukan akses rangkaian. Semak dengan `ping -c 1 oss.qnx.com`.
- **Program tidak dapat dikompil.** Jalankan semula permintaan `compilation-status` dari langkah
  muat; balasannya menunjukkan output pengkompil.
- **Servis tidak bermula.** Baca `/var/log/openplc-runtime.log`.
- **`/dev/openplc` tiada.** PLC mesti sedang berjalan: *plugin* dimuatkan semasa PLC bermula.
  Jalankan permintaan `status` dari langkah muat dan pastikan ia menyebut `RUNNING`.
- **Halaman tidak terbuka.** Semak pemajuan port untuk 8080 dan `/tmp/web.log`.

Bersihkan simulator dan halaman apabila anda selesai:

```sh
kill "$WEB_PID" 2>/dev/null || true
kill "$PLANT_PID" 2>/dev/null || true
```

## Langkah seterusnya
Duration: 2:00

- Tulis resource manager anda sendiri dalam codelab susulan satu jam,
  [Output keadaan selamat sebagai resource manager QNX](https://aimanmalib.github.io/openplc-qnx/codelab/ms/resmgr-safe-state/).
- Baca dokumentasi *plugin* [OpenPLC Runtime](https://github.com/Autonomy-Logic/openplc-runtime)
  huluan dan tulis *plugin* anda sendiri.
- Baca tentang *resource manager* dalam dokumentasi QNX dan
  [codelab QNX](https://qnx.github.io/codelabs/).
- Buka *issue* (isu) dalam repositori ini jika ada langkah yang tidak berjalan untuk anda.

Ini prototaip pendidikan, bukan untuk mengawal jentera sebenar.
