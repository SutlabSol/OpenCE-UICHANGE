"""Loopback integration and security tests for the native PC host_file_share
pipeline (-DHOST_FILE_SHARE_NATIVE=1)."""
import hashlib
import os
from pathlib import Path
import shutil
import socket
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
HOST = ROOT / "port/android/host"
SRC = ROOT / "port/linux/src"
GAME = ROOT / "port/linux/game"
WIN_SRC = ROOT / "port/windows/src"
WIN_INC = ROOT / "port/windows/include/posix"
MONOCYPHER = ROOT / "port/third_party/monocypher"
ZLIB = ROOT / "port/third_party/zlib"
ZLIB_SOURCES = ("adler32.c", "crc32.c", "deflate.c", "inffast.c", "inflate.c", "inftrees.c", "trees.c",
                "uncompr.c", "zutil.c")
ZLIB_DEFINES = ("-DZ_PREFIX", "-Dz_errmsg=z_port_errmsg")


DRIVER_C = r"""
#ifdef _WIN32
#include <winsock2.h>
#include <windows.h>
int crash_reporter_process(void) { return 0; }
void mcc_memory_log_startup(void) {}
#else
#include <arpa/inet.h>
#include <unistd.h>
#endif

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <time.h>

void platform_log(char const *format, ...)
{
    va_list args;
    va_start(args, format);
    vfprintf(stderr, format, args);
    fputc('\n', stderr);
    va_end(args);
}

#include "host_file_share.h"
#include "mcc_sha256.h"
#include "posix.h"

#define ADDR(p) ((unsigned int)(uintptr_t)(p))

static void sleep_ms(int ms)
{
    struct timespec ts;
    ts.tv_sec = ms / 1000;
    ts.tv_nsec = (ms % 1000) * 1000000L;
    nanosleep(&ts, NULL);
}

static void sha256_file_bytes(void const *data, size_t len, unsigned char out[32])
{
    struct mcc_sha256 ctx;
    mcc_sha256_begin(&ctx);
    if (len)
        mcc_sha256_add(&ctx, data, (int)len);
    mcc_sha256_end(&ctx, out);
}

static uint32_t loopback_be(void)
{
    /* 127.0.0.1 in network byte order */
    uint8_t ip[4] = { 127, 0, 0, 1 };
    uint32_t out = 0;
    memcpy(&out, ip, 4);
    return out;
}

static int start_host(void)
{
    int i;
    for (i = 0; i < 40; i++) {
        if (host_fs_host_frame(1, 0))
            return 1;
        sleep_ms(25);
    }
    return 0;
}

static void stop_host(void)
{
    int i;
    for (i = 0; i < 20; i++) {
        host_fs_host_frame(0, 0);
        sleep_ms(15);
    }
}

static int wait_fetch(struct host_fs_fetch_status *st, unsigned int session, uint32_t prog[4])
{
    int i;
    for (i = 0; i < 400; i++) {
        memset(st, 0, sizeof(*st));
        host_fs_fetch_status(ADDR(st));
        if (session)
            host_fs_serve_progress(session, ADDR(prog));
        if (st->state == HOST_FS_FETCH_DONE ||
            st->state == HOST_FS_FETCH_FAILED_EARLY ||
            st->state == HOST_FS_FETCH_FAILED_LATE)
            return st->state;
        host_fs_host_frame(1, 0);
        sleep_ms(20);
    }
    return -1;
}

int main(int argc, char **argv)
{
    char const *work;
    char const *mode;
    char src_path[512], dst_path[512];
    uint8_t token[32], expected_sha[32];
    uint32_t session = 0x41424344u;
    size_t file_size = 512 * 1024;
    uint8_t *buf;
    FILE *f;
    struct host_fs_fetch_status st;
    uint32_t prog[4] = { 0, 0, 0, 0 };
    int port = HOST_FILE_SHARE_PORT;
    int port_be = ((port & 0xff) << 8) | ((port >> 8) & 0xff);
    size_t i;

    if (argc < 3)
        return 2;
    work = argv[1];
    mode = argv[2];
    snprintf(src_path, sizeof(src_path), "%s/source.bin", work);
    snprintf(dst_path, sizeof(dst_path), "%s/target.bin", work);

    memset(token, 0x5Au, sizeof(token));
    buf = (uint8_t *)malloc(file_size);
    if (!buf)
        return 3;

    if (!strcmp(mode, "incompressible")) {
        uint32_t x = 0xCAFEBABEu;
        for (i = 0; i < file_size; i++) {
            x = x * 1664525u + 1013904223u;
            buf[i] = (uint8_t)(x >> 24);
        }
    } else {
        for (i = 0; i < file_size; i++)
            buf[i] = (uint8_t)((i / 19u) ^ (i & 0x3fu));
    }
    sha256_file_bytes(buf, file_size, expected_sha);

    f = fopen(src_path, "wb");
    if (!f || fwrite(buf, 1, file_size, f) != file_size)
        return 4;
    fclose(f);

    if (!start_host()) {
        fprintf(stderr, "host failed to listen\n");
        return 5;
    }

    if (host_fs_serve_begin(session, ADDR(token), 1) < 0 ||
        !host_fs_serve_file(session, 0, ADDR(src_path), (unsigned int)file_size) ||
        !host_fs_serve_ready(session)) {
        fprintf(stderr, "serve setup failed\n");
        return 6;
    }

    if (!strcmp(mode, "wrong-token")) {
        uint8_t bad_token[32];
        memcpy(bad_token, token, 32);
        bad_token[0] ^= 0xffu;
        if (!host_fs_fetch_begin(loopback_be(), port, session, ADDR(bad_token), 1) ||
            !host_fs_fetch_file(0, 0, ADDR(dst_path), (unsigned int)file_size, ADDR(expected_sha)) ||
            !host_fs_fetch_start())
            return 7;
        wait_fetch(&st, session, prog);
        host_fs_fetch_stop();
        printf("state=%d files=%d why=%s\n", st.state, st.files_done, st.why);
    } else if (!strcmp(mode, "bad-hash")) {
        expected_sha[0] ^= 0xffu;
        if (!host_fs_fetch_begin(loopback_be(), port, session, ADDR(token), 1) ||
            !host_fs_fetch_file(0, 0, ADDR(dst_path), (unsigned int)file_size, ADDR(expected_sha)) ||
            !host_fs_fetch_start())
            return 8;
        wait_fetch(&st, session, prog);
        host_fs_fetch_stop();
        printf("state=%d files=%d why=%s\n", st.state, st.files_done, st.why);
    } else if (!strcmp(mode, "per-ip-cap")) {
        int sockets[20];
        int s, connected = 0, seventeenth_rejected = 0;
        struct {
            uint16_t family;
            uint16_t port;
            uint32_t addr;
            uint8_t zero[8];
        } sa;
        memset(&sa, 0, sizeof(sa));
        sa.family = 2;
        sa.port = (uint16_t)port_be;
        sa.addr = loopback_be();

        for (s = 0; s < 16; s++) {
            sockets[s] = posix_socket(2, 1, 0);
            if (sockets[s] >= 0 && posix_socket_connect(sockets[s], &sa, sizeof(sa)) == 0)
                connected++;
            else if (sockets[s] >= 0) {
                posix_socket_close(sockets[s]);
                sockets[s] = -1;
            }
            sleep_ms(10);
        }
        /* Wait briefly so accept thread registers all 16 */
        sleep_ms(100);
        sockets[16] = posix_socket(2, 1, 0);
        if (sockets[16] >= 0) {
            if (posix_socket_connect(sockets[16], &sa, sizeof(sa)) == 0) {
                char probe[1];
                int n;
                sleep_ms(100);
                n = posix_socket_recv(sockets[16], probe, 1, 0);
                if (n <= 0)
                    seventeenth_rejected = 1;
            } else {
                seventeenth_rejected = 1;
            }
            posix_socket_close(sockets[16]);
        }
        for (s = 0; s < 16; s++) {
            if (sockets[s] >= 0)
                posix_socket_close(sockets[s]);
        }
        printf("connected=%d rejected=%d\n", connected, seventeenth_rejected);
    } else if (!strcmp(mode, "backoff")) {
        int s, attempt, fast_closed = 0;
        struct {
            uint16_t family;
            uint16_t port;
            uint32_t addr;
            uint8_t zero[8];
        } sa;
        memset(&sa, 0, sizeof(sa));
        sa.family = 2;
        sa.port = (uint16_t)port_be;
        sa.addr = loopback_be();
        for (attempt = 0; attempt < 5; attempt++) {
            s = posix_socket(2, 1, 0);
            if (s >= 0) {
                if (posix_socket_connect(s, &sa, sizeof(sa)) == 0) {
                    /* Send garbage handshake */
                    uint8_t garbage[64];
                    memset(garbage, 0xEE, sizeof(garbage));
                    posix_socket_send(s, garbage, sizeof(garbage), 0);
                    sleep_ms(80);
                    {
                        char b[16];
                        int n = posix_socket_recv(s, b, sizeof(b), 0);
                        if (n <= 0 && attempt >= 3)
                            fast_closed++;
                    }
                } else if (attempt >= 3) {
                    fast_closed++;
                }
                posix_socket_close(s);
            }
            sleep_ms(20);
        }
        printf("fast_closed=%d\n", fast_closed);
    } else {
        if (!host_fs_fetch_begin(loopback_be(), port, session, ADDR(token), 1) ||
            !host_fs_fetch_file(0, 0, ADDR(dst_path), (unsigned int)file_size, ADDR(expected_sha)) ||
            !host_fs_fetch_start())
            return 10;
        wait_fetch(&st, session, prog);
        host_fs_fetch_stop();
        {
            uint64_t received = ((uint64_t)st.received_high << 32) | st.received_low;
            uint64_t sent = ((uint64_t)prog[1] << 32) | prog[0];
            printf("state=%d files=%d received=%llu sent=%llu files_sent=%u\n",
                   st.state, st.files_done,
                   (unsigned long long)received,
                   (unsigned long long)sent,
                   (unsigned)prog[2]);
        }
    }

    host_fs_serve_end(session);
    stop_host();
    free(buf);
    return 0;
}
"""


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def native_driver(tmp_path_factory):
    clang = shutil.which("clang")
    if not clang:
        pytest.skip("clang not available")
    work = tmp_path_factory.mktemp("fs-native")
    driver_c = work / "driver.c"
    driver_c.write_text(DRIVER_C, encoding="utf-8")
    port = _free_port()
    exe = work / ("fs_native.exe" if os.name == "nt" else "fs_native")

    common_inc = [
        f"-I{HOST}", f"-I{SRC}", f"-I{GAME}", f"-I{MONOCYPHER}", f"-I{ZLIB}",
        "-DHOST_FILE_SHARE_NATIVE=1",
        "-DHOST_FILE_SHARE_ZSTD=1",
        f"-DHOST_FILE_SHARE_PORT={port}",
        *ZLIB_DEFINES,
    ]
    if os.name == "nt":
        abi = ["--target=i686-pc-windows-msvc", "-O2", "-std=gnu11", "-w",
               "-D_USE_32BIT_TIME_T", "-D_CRT_SECURE_NO_WARNINGS", "-D_CRT_NONSTDC_NO_WARNINGS",
               "-D_WINSOCK_DEPRECATED_NO_WARNINGS", "-DWIN32_LEAN_AND_MEAN", "-DNOMINMAX", "-D_WIN32_WINNT=0x0A00",
               f"-I{WIN_INC}"]
        sources = [
            driver_c,
            HOST / "host_file_share.c",
            HOST / "host_file_share_crypto.c",
            SRC / "port_zstd.c",
            GAME / "mcc_sha256.c",
            MONOCYPHER / "monocypher.c",
            WIN_SRC / "win32_posix.c",
            WIN_SRC / "win32_net.c",
            *(ZLIB / z for z in ZLIB_SOURCES),
        ]
        cmd = [clang, *abi, *common_inc, *map(str, sources), "-fuse-ld=lld",
               "-lws2_32", "-liphlpapi", "-lbcrypt", "-lwinmm", "-o", str(exe)]
    else:
        cmd = [clang, "-m32", "-O2", "-std=gnu11", "-w", "-D_GNU_SOURCE", *common_inc,
               str(driver_c), str(HOST / "host_file_share.c"), str(HOST / "host_file_share_crypto.c"),
               str(SRC / "port_zstd.c"), str(GAME / "mcc_sha256.c"), str(MONOCYPHER / "monocypher.c"),
               str(SRC / "posix_net.c"),
               *(str(ZLIB / z) for z in ZLIB_SOURCES), "-lpthread", "-o", str(exe)]

    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 and os.name != "nt":
        pytest.skip("32-bit POSIX native toolchain unavailable")
    assert res.returncode == 0, res.stdout + res.stderr
    return exe


def _run(exe, tmp_path, mode):
    work = tmp_path / mode
    work.mkdir(exist_ok=True)
    res = subprocess.run([str(exe), str(work), mode], capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stdout + res.stderr
    return work, res.stdout.strip(), res.stderr.strip()


def test_native_compressed_transfer(native_driver, tmp_path):
    work, out, err = _run(native_driver, tmp_path, "compressed")
    assert "state=3 files=1" in out, out + err
    assert (work / "source.bin").read_bytes() == (work / "target.bin").read_bytes()


def test_native_incompressible_fallback(native_driver, tmp_path):
    work, out, err = _run(native_driver, tmp_path, "incompressible")
    assert "state=3 files=1" in out, out + err
    assert (work / "source.bin").read_bytes() == (work / "target.bin").read_bytes()


def test_native_wrong_token_rejected_early(native_driver, tmp_path):
    work, out, err = _run(native_driver, tmp_path, "wrong-token")
    assert "state=4" in out, out + err
    assert not (work / "target.bin").exists()


def test_native_bad_hash_rejected_late(native_driver, tmp_path):
    work, out, err = _run(native_driver, tmp_path, "bad-hash")
    assert "state=5" in out and "SHA-256" in out, out + err


def test_native_per_ip_connection_cap(native_driver, tmp_path):
    _, out, err = _run(native_driver, tmp_path, "per-ip-cap")
    assert "connected=16 rejected=1" in out, out + err


def test_native_failed_handshake_backoff(native_driver, tmp_path):
    _, out, err = _run(native_driver, tmp_path, "backoff")
    assert "fast_closed=2" in out, out + err
