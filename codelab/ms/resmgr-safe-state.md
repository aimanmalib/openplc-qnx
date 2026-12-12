id: resmgr-safe-state-ms
title: Output keadaan selamat sebagai resource manager QNX (satu jam, C)
summary: Tulis resource manager QNX kecil yang menyediakan satu output sebagai fail, hanya membenarkan pemiliknya menulis, dan memaksanya mati bila pemilik berhenti menulis.
categories: Porting & Open Source
tags: intermediate
platforms: QEMU
published: 2026-12-12
featured: false
status: published
authors: Aiman Malib
feedback_link: https://github.com/aimanmalib/openplc-qnx/issues

# Output keadaan selamat sebagai resource manager QNX (satu jam, C)

## Gambaran keseluruhan
Duration: 4:00

English summary: this is the Malay version of the [English codelab](https://github.com/aimanmalib/openplc-qnx/blob/main/codelab/en/resmgr-safe-state.md). It has the same steps and the same commands, so you can follow it with the English page open next to it.

<!--
Malay version of codelab/en/resmgr-safe-state.md. Every code block is byte-for-byte the same as in
the English page (tests/unit/test_codelab_safe.py), so the English run on the target
(scripts/qnx-codelab-safe.sh) covers these commands too. Terms: codelab/ms/ISTILAH.md.
-->

Output PLC yang memacu pam atau injap mesti pergi ke keadaan selamat yang diketahui bila program
yang memacunya berhenti. Dalam codelab ini anda menulis peraturan itu ke dalam *path space* (ruang
laluan) sistem pengendalian: sebuah *resource manager* (pengurus sumber) QNX yang menyediakan satu
output sebagai fail `/dev/safeout`.

Ia membuat tiga perkara, satu bagi setiap langkah:

1. Menyediakan output sebagai fail: `cat` membacanya, `echo 1 >` menghidupkannya.
2. Hanya membenarkan pemiliknya membuka fail untuk menulis. Pengguna lain mendapat `EACCES`,
   termasuk root.
3. Mematikan output bila pemilik berhenti menulis lebih lama daripada had masa, dan mengekalkannya
   mati sehingga pemilik menulis `reset`.

Ini prototaip pendidikan, bukan untuk mengawal jentera sebenar.

### Apa yang akan anda pelajari

- Bagaimana resource manager QNX memasang satu laluan dan menukar `open`, `read` dan `write`
  kepada mesej
- Kenapa semakan dalam *handler* (pengendali) `open` menghalang root sedangkan bit mod fail tidak
- Bagaimana *pulse* (denyut mesej) pemasa dalam gelung yang sama menukar denyut jantung yang hilang
  kepada keadaan selamat

### Apa yang anda perlukan

- QNX 8.0 Quick Start Target Image (QSTI) dalam QEMU, seperti dalam
  [codelab QSTI rasmi](https://qnx.github.io/codelabs/setup-qsti-qemu-on-ubuntu/), dengan sesi SSH
  sebagai `qnxuser`.
- Repositori ini dalam mesin tetamu. Jika anda sudah membuat codelab pertama, ia berada dalam
  `~/openplc-qnx` milik root; jika belum, jalankan `apk add git` dan
  `git clone https://github.com/aimanmalib/openplc-qnx.git ~/openplc-qnx` dalam shell root.
- Pengkompil C QSTI, `cc` (QNX clang). Ia sudah ada dalam imej.
- Kira-kira satu jam. Tiada PLC dan tiada pemasangan OpenPLC diperlukan.

Buka shell root sekali dengan `sudo -i` dan jalankan setiap arahan di situ.

## Dapatkan kod dan binanya
Duration: 5:00

Seluruh resource manager ialah satu fail kurang 200 baris, `codelab/src/safe-state/safeout.c`.
Salin ke folder kerja di bawah
`/tmp`, yang boleh dimasuki `qnxuser` juga (langkah kemudian menjalankan arahan sebagai `qnxuser`):

<!-- t5: replace get_code -->
```sh
mkdir -p /tmp/safe-state
cp ~/openplc-qnx/codelab/src/safe-state/safeout.c /tmp/safe-state/
```

Bina dalam mesin tetamu dengan amaran sebagai ralat:

<!-- t5: target -->
```sh
cd /tmp/safe-state
cc -Wall -Wextra -Werror -o safeout safeout.c
ls safeout
```

### Apa yang patut anda lihat

Tiada output pengkompil, kemudian `safeout`. Langkah seterusnya membaca fail ini bahagian demi
bahagian, kemudian menjalankannya.

## Bagaimana resource manager bermula
Duration: 7:00

Bahagian atas fail memegang seluruh keadaan output dalam beberapa pemboleh ubah. Hanya ada satu
output, jadi tiada struktur untuk dicari: `value` ialah output, `tripped` mengingati denyut jantung
yang terlepas, dan `owner` serta `timeout_s` datang dari baris arahan.

```c
/* SPDX-License-Identifier: GPL-3.0-only
 * safeout: one output as a file, written only by its owner, forced off when its heartbeat stops.
 * Codelab "A safe-state output as a QNX resource manager" (codelab/en/resmgr-safe-state.md).
 * Educational prototype, not for controlling real machinery. */
#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
struct _iofunc_ocb;
#define RESMGR_OCB_T struct _iofunc_ocb /* handlers get the iofunc OCB, with its offset */
#include <sys/dispatch.h>
#include <sys/iofunc.h>
#include <sys/neutrino.h>

static int value;                /* the output: 0 = off, the safe state; 1 = on */
static int tripped;              /* 1 after a missed heartbeat, until the owner writes "reset" */
static uid_t owner = (uid_t)-1;  /* -u: the only user who may open it for writing */
static int timeout_s;            /* -t: seconds between writes before the output is forced off */
static timer_t deadline;         /* fires a pulse when no write came in time */
static iofunc_attr_t attr;       /* owner, mode and times of /dev/safeout */

static int io_open(resmgr_context_t *ctp, io_open_t *msg, RESMGR_HANDLE_T *handle, void *extra);
static int io_read(resmgr_context_t *ctp, io_read_t *msg, RESMGR_OCB_T *ocb);
static int io_write(resmgr_context_t *ctp, io_write_t *msg, RESMGR_OCB_T *ocb);
static int on_deadline(message_context_t *ctp, int code, unsigned flags, void *handle);
static void arm(void);
```

`main()` membaca pilihan, kemudian membuat apa yang setiap resource manager QNX buat:

- `dispatch_create()` mencipta saluran, tempat mesej kepada proses ini tiba.
- `iofunc_func_init()` mengisi dua jadual dengan pengendali lalai bagi setiap mesej. Tiga entri
  diganti: `open`, `read` dan `write`.
- `iofunc_attr_init()` menerangkan fail: mod `0644`, pemilik dari `-u`.
- `resmgr_attach()` meminta pengurus proses menghantar setiap mesej untuk `/dev/safeout` ke saluran
  ini. Mulai saat itu, `open("/dev/safeout")` dalam mana-mana proses menjadi mesej kepada proses ini.
- Gelung `for` menunggu mesej (`dispatch_block()`) dan memanggil pengendali yang sepadan
  (`dispatch_handler()`). Satu thread melayan semuanya, jadi pengendali tidak pernah berlumba.

Pemasa denyut jantung di tengah-tengah ialah untuk langkah 6.

```c
int main(int argc, char **argv)
{
    const char *path = "/dev/safeout";
    int opt;
    while ((opt = getopt(argc, argv, "u:t:p:")) != -1)
    {
        if (opt == 'u')
            owner = (uid_t)atoi(optarg);
        else if (opt == 't')
            timeout_s = atoi(optarg);
        else if (opt == 'p')
            path = optarg;
        else
        {
            fprintf(stderr, "usage: safeout [-u owner-uid] [-t heartbeat-seconds] [-p path]\n");
            return 2;
        }
    }

    dispatch_t *dpp = dispatch_create();
    resmgr_connect_funcs_t connect_funcs;
    resmgr_io_funcs_t io_funcs;
    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &connect_funcs, _RESMGR_IO_NFUNCS, &io_funcs);
    connect_funcs.open = io_open;
    io_funcs.read = io_read;
    io_funcs.write = io_write;

    iofunc_attr_init(&attr, S_IFNAM | 0644, NULL, NULL);
    if (owner != (uid_t)-1)
        attr.uid = owner;
    if (!dpp || resmgr_attach(dpp, NULL, path, _FTYPE_ANY, 0, &connect_funcs, &io_funcs, &attr) == -1)
    {
        perror("safeout: resmgr_attach");
        return 1;
    }

    if (timeout_s > 0)
    {
        int code = pulse_attach(dpp, MSG_FLAG_ALLOC_PULSE, 0, on_deadline, NULL);
        int coid = message_connect(dpp, MSG_FLAG_SIDE_CHANNEL);
        struct sigevent ev;
        SIGEV_PULSE_INIT(&ev, coid, SIGEV_PULSE_PRIO_INHERIT, code, 0);
        if (code == -1 || coid == -1 || timer_create(CLOCK_MONOTONIC, &ev, &deadline) == -1)
        {
            perror("safeout: heartbeat timer");
            return 1;
        }
        arm();
    }

    printf("safeout: %s ready\n", path);
    fflush(stdout);
    dispatch_context_t *ctp = dispatch_context_alloc(dpp);
    for (;;)
    {
        if (dispatch_block(ctp) != NULL)
            dispatch_handler(ctp);
    }
}
```

### Apa yang patut anda lihat

Tiada apa untuk dijalankan dalam langkah ini. Perhatikan susunannya: pilihan, jadual, pasang, gelung.

## Baca dan tulis output
Duration: 7:00

`io_read()` menjawab bacaan. Ia mencetak output ke dalam penimbal kecil (`1`, atau `0 tripped`
selepas denyut jantung terlepas) dan memulangkan bahagian selepas ofset pembaca, jadi `cat`
membacanya sekali lalu berhenti. Penimbal itu `static` kerana jawapan dihantar selepas pengendali
pulang.

```c
static int io_read(resmgr_context_t *ctp, io_read_t *msg, RESMGR_OCB_T *ocb)
{
    int status = iofunc_read_verify(ctp, msg, ocb, NULL);
    if (status != EOK)
        return status;
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE)
        return ENOSYS;

    static char text[32];
    int len = snprintf(text, sizeof text, "%d%s\n", value, tripped ? " tripped" : "");
    size_t off = (size_t)ocb->offset < (size_t)len ? (size_t)ocb->offset : (size_t)len;
    size_t n = (size_t)len - off;
    if (n > msg->i.nbytes)
        n = msg->i.nbytes;
    ocb->offset += (off_t)n;
    _IO_SET_READ_NBYTES(ctp, n);
    return _RESMGR_PTR(ctp, text + off, n);
}
```

`io_write()` mengambil paling banyak beberapa bait dengan `resmgr_msgget()`, menerima `0`, `1`
atau `reset`, dan menolak yang lain dengan `EINVAL`. Setiap tulisan yang diterima juga memanggil
`arm()`, denyut jantung langkah 6. Baris `tripped` ialah untuk langkah 8.

```c
static int io_write(resmgr_context_t *ctp, io_write_t *msg, RESMGR_OCB_T *ocb)
{
    int status = iofunc_write_verify(ctp, msg, ocb, NULL);
    if (status != EOK)
        return status;
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE)
        return ENOSYS;

    char text[8] = "";
    size_t nbytes = _IO_WRITE_GET_NBYTES(msg);
    if (nbytes == 0 || nbytes >= sizeof text)
        return EINVAL;
    if (resmgr_msgget(ctp, text, nbytes, sizeof msg->i) != (ssize_t)nbytes)
        return EIO;

    if (strcmp(text, "reset\n") == 0 || strcmp(text, "reset") == 0)
        tripped = 0;
    else if (text[0] == '0' || text[0] == '1')
    {
        if (tripped && text[0] == '1')
            return EBUSY;
        value = text[0] - '0';
    }
    else
        return EINVAL;

    arm();
    _IO_SET_WRITE_NBYTES(ctp, nbytes);
    return EOK;
}
```

Mulakannya tanpa pilihan: tiada semakan pemilik dan tiada denyut jantung. `$!` menyimpan ID prosesnya untuk `kill`, dan `waitfor`
pulang bila laluan itu wujud.

<!-- t5: target -->
```sh
cd /tmp/safe-state
./safeout &
safeout_pid=$!
waitfor /dev/safeout
cat /dev/safeout
echo 1 > /dev/safeout
cat /dev/safeout
echo 7 > /dev/safeout || echo "7 refused"
kill "$safeout_pid"
```

### Apa yang patut anda lihat

`safeout: /dev/safeout ready`, kemudian `0`, kemudian `1` selepas tulisan. Menulis `7` gagal dengan
`Invalid argument`, iaitu `EINVAL` dari `io_write()`. Baris terakhir menghentikan resource manager,
dan `/dev/safeout` hilang bersamanya.

## Hanya pemilik boleh menulis
Duration: 8:00

Bit mod fail tidak menghalang root. Output PLC patut menerima arahan dari satu program sahaja, jadi
`io_open()` menyemak siapa yang membuka fail sebelum pengendali lalai melihatnya. Bila pembukaan
meminta akses tulis dan `-u` diberi, ia membaca kelayakan klien dengan `ConnectClientInfo()` dan
menolak pengguna lain dengan `EACCES`. Bacaan kekal terbuka kepada semua.

```c
static int io_open(resmgr_context_t *ctp, io_open_t *msg, RESMGR_HANDLE_T *handle, void *extra)
{
    (void)handle;
    if ((msg->connect.ioflag & _IO_FLAG_WR) && owner != (uid_t)-1)
    {
        struct _client_info info;
        if (ConnectClientInfo(ctp->info.scoid, &info, 0) == -1)
            return errno;
        if (info.cred.euid != owner)
            return EACCES;
    }
    return iofunc_open_default(ctp, msg, &attr, extra);
}
```

Mulakannya dengan `qnxuser` sebagai pemilik, kemudian cuba menulis sebagai root, sebagai `qnxuser`
(`on -u` menjalankan arahan sebagai pengguna lain), dan membaca sebagai `qnxuser`:

<!-- t5: target -->
```sh
cd /tmp/safe-state
./safeout -u "$(id -u qnxuser)" &
safeout_pid=$!
waitfor /dev/safeout
ls -l /dev/safeout
echo 1 > /dev/safeout || echo "root refused"
on -u qnxuser sh -c 'echo 1 > /dev/safeout' && echo "owner wrote 1"
on -u qnxuser cat /dev/safeout
kill "$safeout_pid"
```

### Apa yang patut anda lihat

`ls -l` menunjukkan fail milik `qnxuser` dengan mod `rw-r--r--`. Bit mod sahaja akan membenarkan
root menulis. Tulisan root gagal dengan `Permission denied` (`EACCES`), kemudian `owner wrote 1`,
dan `qnxuser` membaca `1`.

## Paksa keadaan selamat bila denyut jantung berhenti
Duration: 7:00

Pemilik membuktikan ia masih hidup dengan menulis. Dengan `-t`, `main()` mencipta pemasa yang
tamatnya ialah pulse, iaitu mesej kecil, dihantar ke saluran yang sama dengan mesej fail
(`pulse_attach()`, `message_connect()`, `SIGEV_PULSE_INIT`, `timer_create()`). `arm()` memulakan
semula pemasa, dan setiap tulisan yang diterima memanggilnya. Jika tiada tulisan dalam had masa,
pulse tiba dan `on_deadline()` mematikan output serta menetapkan `tripped`.

```c
static void arm(void)
{
    if (timeout_s <= 0)
        return;
    struct itimerspec its = {.it_value = {.tv_sec = timeout_s}};
    timer_settime(deadline, 0, &its, NULL);
}

static int on_deadline(message_context_t *ctp, int code, unsigned flags, void *handle)
{
    (void)ctp, (void)code, (void)flags, (void)handle;
    if (!tripped)
    {
        value = 0;
        tripped = 1;
        fprintf(stderr, "safeout: no write for %d s, output forced to 0\n", timeout_s);
    }
    return 0;
}
```

Pulse melalui gelung `dispatch_block()` yang sama dengan `open`, `read` dan `write`. Tiada thread
kedua dan tiada kunci, dan tulisan yang tiba dahulu memulakan semula pemasa sebelum pulse sampai.

### Apa yang patut anda lihat

Tiada apa untuk dijalankan dalam langkah ini. Cari tiga tempat yang menyentuh pemasa:
`timer_create()` dalam `main()`, `arm()` dalam `io_write()`, dan `on_deadline()`.

## Lihat keadaan selamat
Duration: 8:00

Mulakannya dengan pemilik dan denyut jantung dua saat. Penulisnya ialah gelung yang menulis `1`
setiap saat sebagai `qnxuser`, seperti PLC yang menyegarkan outputnya pada setiap imbasan.
Kemudian bunuh penulis itu seolah-olah ia rosak:

<!-- t5: target -->
```sh
cd /tmp/safe-state
./safeout -u "$(id -u qnxuser)" -t 2 &
safeout_pid=$!
waitfor /dev/safeout
on -u qnxuser sh -c 'while :; do echo 1; sleep 1; done > /dev/safeout' &
writer=$!
sleep 4
cat /dev/safeout
kill -9 "$writer"
sleep 3
cat /dev/safeout
```

### Apa yang patut anda lihat

`1` semasa penulis berjalan. Selepas dibunuh, `safeout` mencetak
`no write for 2 s, output forced to 0`, dan fail membaca `0 tripped`. Tiada apa yang perlu
mengesan kerosakan itu: tulisan yang hilang sudah cukup. Biarkan `safeout` berjalan untuk langkah
seterusnya.

## Pulih dengan sengaja
Duration: 6:00

Selepas tersandung (*trip*), output tidak boleh hidup semula sendiri bila penulis kembali. Lihat
`io_write()` sekali lagi: semasa `tripped` ditetapkan, `1` ditolak dengan `EBUSY`. Menulis `0`
masih diterima. Hanya `reset` membersihkan trip, dan pemilik mesti terus menulis selepas itu:

<!-- t5: target -->
```sh
on -u qnxuser sh -c 'echo 1 > /dev/safeout' || echo "1 refused while tripped"
on -u qnxuser sh -c 'echo reset > /dev/safeout; echo 1 > /dev/safeout'
cat /dev/safeout
sleep 3
cat /dev/safeout
```

### Apa yang patut anda lihat

`Resource busy` dan `1 refused while tripped`, kemudian `1` selepas reset. Tiada siapa menulis
selepas itu, jadi tiga saat kemudian output membaca `0 tripped` semula.

## Kemas
Duration: 2:00

<!-- t5: target -->
```sh
kill "$safeout_pid"
sleep 1
ls /dev/safeout || echo "safeout stopped"
```

### Apa yang patut anda lihat

`No such file or directory` dan `safeout stopped`. Laluan itu hidup selagi proses yang
memasangnya hidup.

## Bagaimana OpenPLC atas QNX memakai bahagian yang sama
Duration: 3:00

`/dev/openplc` dalam codelab pertama ialah resource manager jenis yang sama, dibina dalam runtime
PLC sebagai plugin (`plugins/qnx_resmgr/qnx_resmgr_dev.c`). `io_open()` miliknya menolak tulisan
ke output, termasuk dari root, dan thread servisnya berjalan pada keutamaan tetap di bawah imbasan
PLC. Watchdog port ini (`port/qnx/watchdog/openplc-wd.c`) ialah proses berasingan dengan gelung
yang sama: runtime menghantarnya satu pulse setiap imbasan, pemasanya sendiri menghantar pulse
setiap detik, dan bila pulse imbasan berhenti ia menandakan loji tersandung supaya output ditahan
selamat.

Struktur `safeout` mengikut contoh output selamat projek
[QNX-PLC](https://github.com/bartoszmilewski-engineeringsupport/qnx-plc) (MIT). Kod di sini ditulis
untuk codelab ini.

## Langkah seterusnya
Duration: 3:00

- Tambah fail kedua, `/dev/safeout/state`, yang membaca `ok` atau `tripped`, dengan
  `_RESMGR_FLAG_DIR` dan carian pada `msg->connect.path` seperti dalam `qnx_resmgr_dev.c`.
- Hadkan `reset` kepada pengguna lain daripada penulis, supaya program yang tersandung tidak boleh
  membersihkan trip sendiri.
- Jalankan PLC penuh dengan codelab pertama,
  [Jalankan PLC sumber terbuka atas QNX 8.0](https://aimanmalib.github.io/openplc-qnx/codelab/ms/).
- Baca tentang resource manager dalam
  [dokumentasi QNX 8.0](https://www.qnx.com/developers/docs/8.0/) (Getting Started with QNX
  Neutrino, "Resource Managers").
