"""HTTP Range parallel downloader and sparse CE v609 fetcher tests (map_archive.c)."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import threading

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "port/linux/src"
WIN_SRC = ROOT / "port/windows/src"
WIN_INC = ROOT / "port/windows/include/posix"
MONOCYPHER = ROOT / "port/third_party/monocypher"


DRIVER_C = r"""
#ifdef _WIN32
#include <winsock2.h>
#include <windows.h>
int crash_reporter_process(void) { return 0; }
void mcc_memory_log_startup(void) {}
#else
#include <sys/select.h>
#endif

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "posix.h"
#include "map_archive.h"
#include "steam_net.h"

void platform_log(char const *fmt, ...) { (void)fmt; }
void platform_translate_path(char const *in, char *out, unsigned long cap) { snprintf(out, cap, "%s", in ? in : ""); }
char const *platform_data_root(void) { return "."; }
unsigned long system_milliseconds(void) { return 1000; }
void config_folder(char *out, unsigned long cap) { snprintf(out, cap, "."); }
void config_data_path(char const *sub, char *out, unsigned long cap) { snprintf(out, cap, "./%s", sub); }
int config_boolean(char const *name) { (void)name; return 1; }
int config_file_write(char const *path, void const *data, unsigned long size) { (void)path; (void)data; (void)size; return 0; }
char *config_file_read(char const *path, size_t *size_out) { (void)path; if (size_out) *size_out = 0; return NULL; }
int custom_edition_map_file_path(char const *name, char *path) { (void)name; (void)path; return 0; }
int custom_edition_map_installed(char const *name, unsigned long version) { (void)name; (void)version; return 0; }
void custom_edition_maps_look_again(void) {}
unsigned long map_share_hash_version(uint8_t const *h) {
    return ((unsigned long)h[0] << 24) | ((unsigned long)h[1] << 16) | ((unsigned long)h[2] << 8) | h[3];
}
void community_net_download_progress(int a, unsigned long b) { (void)a; (void)b; }
int community_net_address(char *out, int cap) { snprintf(out, (size_t)cap, "http://127.0.0.1"); return 1; }
int steam_net_available(void) { return 1; }
void game_network_pause_yield(void) {}
int posix_make_directory(char const *path) { (void)path; return 0; }
int posix_stat(char const *path, struct posix_file_information *info) { (void)path; (void)info; return -1; }
void *posix_directory_open(char const *path) { (void)path; return NULL; }
int posix_directory_next(void *directory, char *name, posix_ulong name_size) { (void)directory; (void)name; (void)name_size; return 0; }
void posix_directory_close(void *directory) { (void)directory; }

int steam_tcp_connect(char const *host, int port, unsigned long milliseconds)
{
    int sock;
    struct {
        uint16_t family;
        uint16_t port;
        uint32_t addr;
        uint8_t zero[8];
    } sa;
    unsigned a = 127, b = 0, c = 0, d = 1;
    (void)milliseconds;
    sscanf(host, "%u.%u.%u.%u", &a, &b, &c, &d);
    sock = posix_socket(2, 1, 0);
    if (sock < 0) return -1;
    memset(&sa, 0, sizeof(sa));
    sa.family = 2;
    sa.port = (uint16_t)(((port & 0xff) << 8) | ((port >> 8) & 0xff));
    ((uint8_t *)&sa.addr)[0] = (uint8_t)a;
    ((uint8_t *)&sa.addr)[1] = (uint8_t)b;
    ((uint8_t *)&sa.addr)[2] = (uint8_t)c;
    ((uint8_t *)&sa.addr)[3] = (uint8_t)d;
    if (posix_socket_connect(sock, &sa, sizeof(sa)) != 0) {
        posix_socket_close(sock);
        return -1;
    }
    return sock;
}

int steam_socket_wait(int sock, unsigned long milliseconds, int writing)
{
    fd_set set;
    struct timeval tv;
    FD_ZERO(&set);
#ifdef _WIN32
    FD_SET((SOCKET)sock, &set);
#else
    FD_SET(sock, &set);
#endif
    tv.tv_sec = (long)(milliseconds / 1000);
    tv.tv_usec = (long)((milliseconds % 1000) * 1000);
    return select(sock + 1, writing ? NULL : &set, writing ? &set : NULL, NULL, &tv);
}

void steam_http_init(struct steam_http *http) { memset(http, 0, sizeof(*http)); http->socket = -1; }
void steam_http_close(struct steam_http *http) { if (http->socket >= 0) posix_socket_close(http->socket); http->socket = -1; }
int steam_https_get(char const *u, unsigned long m, unsigned char **b, unsigned long *s, int *st, char *e, int ec)
{ (void)u;(void)m;(void)b;(void)s;(void)st; if (e && ec) e[0]=0; return 0; }
int steam_http_get(struct steam_http *h, char const *host, char const *p, unsigned long m,
                   unsigned char **b, unsigned long *s, int *st, char *e, int ec)
{ (void)h;(void)host;(void)p;(void)m;(void)b;(void)s;(void)st; if (e && ec) e[0]=0; return 0; }

static int hex_decode(char const *hex, uint8_t *out, size_t n)
{
    size_t i;
    if (strlen(hex) != n * 2) return 0;
    for (i = 0; i < n; i++) {
        unsigned v = 0;
        if (sscanf(hex + i * 2, "%2x", &v) != 1) return 0;
        out[i] = (uint8_t)v;
    }
    return 1;
}

int main(int argc, char **argv)
{
    char err[256] = "";
    uint8_t b2b[32];
#ifdef _WIN32
    WSADATA wsa;
    WSAStartup(MAKEWORD(2, 2), &wsa);
#endif
    if (argc < 2) return 2;

    if (!strcmp(argv[1], "download")) {
        char const *host = argv[2];
        int port = atoi(argv[3]);
        char const *prefix = argv[4];
        char const *map_name = argv[5];
        unsigned long long size = strtoull(argv[6], NULL, 10);
        char const *hex = argv[7];
        char const *dir = argv[8];
        char const *fname = argv[9];
        int ok;
        if (!hex_decode(hex, b2b, 32)) return 3;
        map_archive_set_endpoint(host, port, prefix);
        ok = map_archive_download_direct(map_name, size, b2b, dir, fname, err, sizeof(err));
        printf("ok=%d err=%s\n", ok, err);
        return ok ? 0 : 1;
    }
    if (!strcmp(argv[1], "sparse")) {
        char const *host = argv[2];
        int port = atoi(argv[3]);
        char const *prefix = argv[4];
        char const *map_name = argv[5];
        unsigned long long size = strtoull(argv[6], NULL, 10);
        char const *tag_path = argv[7];
        char const *out_path = argv[8];
        unsigned long long fetched = 0;
        char const *tags[1];
        int ok;
        tags[0] = tag_path;
        map_archive_set_endpoint(host, port, prefix);
        ok = map_archive_fetch_sparse_ce(map_name, size, tags, 1, out_path, &fetched, err, sizeof(err));
        printf("ok=%d fetched=%llu err=%s\n", ok, (unsigned long long)fetched, err);
        return ok ? 0 : 1;
    }
    return 2;
}
"""


@pytest.fixture(scope="module")
def archive_exe(tmp_path_factory):
    clang = shutil.which("clang")
    if not clang:
        pytest.skip("clang not available")
    work = tmp_path_factory.mktemp("map-archive-range")
    guard = work / "stub_preinclude.h"
    guard.write_text(
        "#pragma once\n"
        "#include <stddef.h>\n"
        "#ifndef __HALO_LINUX_PLATFORM_H\n"
        "#define __HALO_LINUX_PLATFORM_H\n"
        "void platform_log(char const *fmt, ...);\n"
        "void platform_translate_path(char const *in, char *out, unsigned long cap);\n"
        "char const *platform_data_root(void);\n"
        "int custom_edition_map_file_path(char const *name, char *path);\n"
        "int custom_edition_map_installed(char const *name, unsigned long version);\n"
        "void custom_edition_maps_look_again(void);\n"
        "unsigned long map_share_hash_version(unsigned char const *h);\n"
        "#endif\n"
        "#ifndef PORT_CONFIG_H\n"
        "#define PORT_CONFIG_H\n"
        "void config_folder(char *out, unsigned long cap);\n"
        "void config_data_path(char const *sub, char *out, unsigned long cap);\n"
        "int config_boolean(char const *name);\n"
        "int config_file_write(char const *path, void const *data, unsigned long size);\n"
        "char *config_file_read(char const *path, size_t *size_out);\n"
        "#endif\n"
        "#ifndef COMMUNITY_NET_H\n"
        "#define COMMUNITY_NET_H\n"
        "void community_net_download_progress(int a, unsigned long b);\n"
        "int community_net_address(char *out, int cap);\n"
        "#endif\n"
        "#ifndef STEAM_NET_H\n"
        "#define STEAM_NET_H\n"
        "struct steam_http { int socket; char host[128]; };\n"
        "int steam_net_available(void);\n"
        "void steam_http_init(struct steam_http *http);\n"
        "void steam_http_close(struct steam_http *http);\n"
        "int steam_tcp_connect(char const *host, int port, unsigned long milliseconds);\n"
        "int steam_socket_wait(int socket, unsigned long milliseconds, int writing);\n"
        "int steam_https_get(char const *u, unsigned long m, unsigned char **b, unsigned long *s, int *st, char *e, int ec);\n"
        "int steam_http_get(struct steam_http *h, char const *host, char const *p, unsigned long m, unsigned char **b, unsigned long *s, int *st, char *e, int ec);\n"
        "#endif\n"
    )

    drv = work / "driver.c"
    drv.write_text(DRIVER_C, encoding="utf-8")
    exe = work / ("archive_test.exe" if sys.platform == "win32" else "archive_test")

    if sys.platform == "win32":
        abi = ["--target=i686-pc-windows-msvc", "-O2", "-std=gnu11", "-w",
               "-D_USE_32BIT_TIME_T", "-D_CRT_SECURE_NO_WARNINGS", "-D_CRT_NONSTDC_NO_WARNINGS",
               "-D_WINSOCK_DEPRECATED_NO_WARNINGS", "-DWIN32_LEAN_AND_MEAN", "-DNOMINMAX", "-D_WIN32_WINNT=0x0A00",
               f"-I{WIN_INC}"]
        objs = []
        for idx, csrc in enumerate([drv, SRC / "map_archive.c"]):
            obj = work / f"wrap_{idx}.o"
            res = subprocess.run([clang, *abi, "-include", str(guard), f"-I{SRC}", f"-I{MONOCYPHER}",
                                  "-c", str(csrc), "-o", str(obj)], capture_output=True, text=True)
            assert res.returncode == 0, res.stdout + res.stderr
            objs.append(str(obj))
        for idx, csrc in enumerate([MONOCYPHER / "monocypher.c", MONOCYPHER / "monocypher-ed25519.c",
                                    WIN_SRC / "win32_posix.c", WIN_SRC / "win32_net.c"]):
            obj = work / f"dep_{idx}.o"
            res = subprocess.run([clang, *abi, f"-I{SRC}", f"-I{MONOCYPHER}",
                                  "-c", str(csrc), "-o", str(obj)], capture_output=True, text=True)
            assert res.returncode == 0, res.stdout + res.stderr
            objs.append(str(obj))
        cmd = [clang, "--target=i686-pc-windows-msvc", *objs,
               "-fuse-ld=lld", "-lws2_32", "-liphlpapi", "-lbcrypt", "-lwinmm", "-o", str(exe)]
    else:
        objs = []
        for idx, csrc in enumerate([drv, SRC / "map_archive.c"]):
            obj = work / f"wrap_{idx}.o"
            res = subprocess.run([clang, "-O2", "-std=gnu11", "-w", "-D_GNU_SOURCE",
                                  "-include", str(guard), f"-I{SRC}", f"-I{MONOCYPHER}",
                                  "-c", str(csrc), "-o", str(obj)], capture_output=True, text=True)
            assert res.returncode == 0, res.stdout + res.stderr
            objs.append(str(obj))
        for idx, csrc in enumerate([MONOCYPHER / "monocypher.c", MONOCYPHER / "monocypher-ed25519.c",
                                    SRC / "posix_net.c"]):
            obj = work / f"dep_{idx}.o"
            res = subprocess.run([clang, "-O2", "-std=gnu11", "-w", "-D_GNU_SOURCE",
                                  f"-I{SRC}", f"-I{MONOCYPHER}",
                                  "-c", str(csrc), "-o", str(obj)], capture_output=True, text=True)
            assert res.returncode == 0, res.stdout + res.stderr
            objs.append(str(obj))
        cmd = [clang, *objs, "-lpthread", "-o", str(exe)]
    res = subprocess.run(cmd, capture_output=True, text=True)
    assert res.returncode == 0, res.stdout + res.stderr
    return exe


class RangeHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    payload = b""
    stats = None

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        with self.stats["lock"]:
            self.stats["requests"].append((self.path, self.headers.get("Range")))
        data = self.payload
        if self.path.startswith("/corrupt/"):
            ba = bytearray(data)
            ba[len(ba) // 2] ^= 0xFF
            data = bytes(ba)

        rng = self.headers.get("Range")
        allow_range = not self.path.startswith("/norange/")
        if rng and allow_range and rng.startswith("bytes="):
            spec = rng[6:]
            start_s, _, end_s = spec.partition("-")
            start = int(start_s)
            end = int(end_s) if end_s else len(data) - 1
            end = min(end, len(data) - 1)
            chunk = data[start:end + 1]
            self.send_response(206)
            self.send_header("Content-Length", str(len(chunk)))
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(data)}")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(chunk)
        else:
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(data)


def _serve(data: bytes):
    stats = {"lock": threading.Lock(), "requests": []}
    handler = type("H", (RangeHandler,), {"payload": data, "stats": stats})
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    return srv, stats


def _blake2b(data: bytes) -> str:
    return hashlib.blake2b(data, digest_size=32).hexdigest()


def test_parallel_range_download_and_fallbacks(archive_exe, tmp_path):
    data = os.urandom(3 * 1024 * 1024)
    digest = _blake2b(data)
    srv, stats = _serve(data)
    port = srv.server_address[1]
    try:
        # 1. Parallel 206 Range download
        d1 = tmp_path / "parallel"
        d1.mkdir()
        res = subprocess.run([str(archive_exe), "download", "127.0.0.1", str(port), "/range/",
                              "arena.map", str(len(data)), digest, str(d1), "arena.map"],
                             capture_output=True, text=True, timeout=60)
        assert res.returncode == 0, res.stdout + res.stderr
        assert (d1 / "arena.map").read_bytes() == data
        assert not (d1 / "arena.map.part").exists()
        range_reqs = [r for p, r in stats["requests"] if p.startswith("/range/") and r]
        assert len(range_reqs) >= 3

        # 2. Fallback when server ignores Range (200 OK)
        d2 = tmp_path / "norange"
        d2.mkdir()
        res2 = subprocess.run([str(archive_exe), "download", "127.0.0.1", str(port), "/norange/",
                               "arena.map", str(len(data)), digest, str(d2), "arena.map"],
                              capture_output=True, text=True, timeout=60)
        assert res2.returncode == 0, res2.stdout + res2.stderr
        assert (d2 / "arena.map").read_bytes() == data

        # 3. Corrupted payload rejected + .part removed
        d3 = tmp_path / "corrupt"
        d3.mkdir()
        res3 = subprocess.run([str(archive_exe), "download", "127.0.0.1", str(port), "/corrupt/",
                               "arena.map", str(len(data)), digest, str(d3), "arena.map"],
                              capture_output=True, text=True, timeout=60)
        assert res3.returncode != 0
        assert "BLAKE2b" in res3.stdout
        assert not (d3 / "arena.map").exists()
        assert not (d3 / "arena.map.part").exists()
    finally:
        srv.shutdown()


def test_sparse_ce_v609_range_fetch(archive_exe, tmp_path):
    total = 4 * 1024 * 1024
    tag_off = 0x3A0000
    tag_sz = 0x40000
    buf = bytearray(total)
    struct.pack_into("<II", buf, 0x00, 0x68656164, 609)
    struct.pack_into("<II", buf, 0x10, tag_off, tag_sz)
    buf[0x800:tag_off] = b"\xAB" * (tag_off - 0x800)
    base_va = 0x40440000
    struct.pack_into("<II", buf, tag_off + 0x00, base_va + 0x28, 0)
    struct.pack_into("<I", buf, tag_off + 0x0C, 1)
    name_va = base_va + 0x100
    struct.pack_into("<II", buf, tag_off + 0x28 + 0x10, name_va, base_va + 0x200)
    tag_path = b"weapons\\pistol\\pistol\x00"
    buf[tag_off + 0x100:tag_off + 0x100 + len(tag_path)] = tag_path
    buf[tag_off + 0x200:tag_off + 0x300] = b"PISTOL_TAG_BODY!" * 16

    ce_bytes = bytes(buf)
    srv, _ = _serve(ce_bytes)
    port = srv.server_address[1]
    out_file = tmp_path / "sparse.map"
    try:
        res = subprocess.run([str(archive_exe), "sparse", "127.0.0.1", str(port), "/range/",
                              "beavercreek.map", str(total), "weapons\\pistol\\pistol", str(out_file)],
                             capture_output=True, text=True, timeout=60)
        assert res.returncode == 0, res.stdout + res.stderr
        fields = dict(part.split("=", 1) for part in res.stdout.strip().split())
        fetched = int(fields["fetched"])
        assert fetched < total * 0.25
        got = out_file.read_bytes()
        assert len(got) == total
        assert got[:0x800] == ce_bytes[:0x800]
        assert got[tag_off:tag_off + tag_sz] == ce_bytes[tag_off:tag_off + tag_sz]
    finally:
        srv.shutdown()
