"""Tests and empirical benchmark for PR 5: port_zstd, STORED_ZSTD=2 in port_tag_store,
legacy zlib compatibility transcoding, and Ed25519 + TOFU owner-key pinning."""
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "port/linux/src"
ZLIB = ROOT / "port/third_party/zlib"
MONOCYPHER = ROOT / "port/third_party/monocypher"
TOML = ROOT / "port/third_party/tomlc17"
ZLIB_SOURCES = ("adler32.c", "crc32.c", "deflate.c", "inffast.c", "inflate.c", "inftrees.c", "trees.c",
                "uncompr.c", "zutil.c")
ZLIB_DEFINES = ("-DZ_PREFIX", "-Dz_errmsg=z_port_errmsg")


DRIVER_C = r"""
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#ifdef _WIN32
#include <direct.h>
#endif

#include "port_zstd.h"
#include "port_tag_store.h"
#include "port_tag_meta.h"
#include "zlib_prefixed.h"
#include "monocypher.h"
#include "monocypher-ed25519.h"

#define CHECK(cond) do { if (!(cond)) { fprintf(stderr, "CHECK FAILED line %d: %s\n", __LINE__, #cond); return 1; } } while (0)

void platform_log(const char *fmt, ...) { (void)fmt; }

void posix_random_bytes(void *buffer, unsigned long size)
{
    static uint32_t state = 0xA5A51234u;
    uint8_t *out = (uint8_t *)buffer;
    unsigned long i;
    for (i = 0; i < size; i++) {
        state = state * 1664525u + 1013904223u;
        out[i] = (uint8_t)(state >> 24);
    }
}

int posix_stat(const char *path, struct posix_file_information *info)
{
    struct stat st;
    if (!path || !info || stat(path, &st) != 0)
        return -1;
    memset(info, 0, sizeof(*info));
#ifdef S_ISDIR
    if (S_ISDIR(st.st_mode))
        info->flags = _posix_file_is_directory;
#elif defined(_S_IFDIR)
    if ((st.st_mode & _S_IFDIR) != 0)
        info->flags = _posix_file_is_directory;
#endif
    info->size_low = (unsigned long)(st.st_size & 0xffffffffUL);
    info->size_high = (unsigned long)(((unsigned long long)st.st_size) >> 32);
    return 0;
}

char *config_file_read(const char *path, size_t *size_out)
{
    FILE *f = fopen(path, "rb");
    long sz;
    char *buf;
    if (size_out) *size_out = 0;
    if (!f || fseek(f, 0, SEEK_END) != 0 || (sz = ftell(f)) < 0 || fseek(f, 0, SEEK_SET) != 0) {
        if (f) fclose(f);
        return NULL;
    }
    buf = (char *)malloc((size_t)sz + 1u);
    if (!buf || (sz > 0 && fread(buf, 1, (size_t)sz, f) != (size_t)sz)) {
        free(buf);
        fclose(f);
        return NULL;
    }
    fclose(f);
    buf[sz] = 0;
    if (size_out) *size_out = (size_t)sz;
    return buf;
}

int port_tag_profiles_file_write(const char *path, const void *data, unsigned long size)
{
    FILE *f = fopen(path, "wb");
    if (!f) return 0;
    if (size > 0 && fwrite(data, 1, size, f) != size) {
        fclose(f);
        return 0;
    }
    return fclose(f) == 0;
}

int port_tag_profiles_file_replace(const char *from_path, const char *to_path)
{
    remove(to_path);
    return rename(from_path, to_path) == 0;
}

unsigned long long test_clock_us(void)
{
    return (unsigned long long)clock() * 1000000ULL / (unsigned long long)CLOCKS_PER_SEC;
}

static void fill_pattern(uint8_t *buf, size_t len, uint8_t seed)
{
    size_t i;
    for (i = 0; i < len; i++)
        buf[i] = (uint8_t)(((i / 11u) + seed) ^ (i & 0x1fu));
}

int main(int argc, char **argv)
{
    char const *dir;
    char zstd_folder[512], compat_folder[512], root_dir[512];
    char p[512];
    if (argc < 2) return 2;
    dir = argv[1];
    snprintf(zstd_folder, sizeof(zstd_folder), "%s/store_zstd", dir);
    snprintf(compat_folder, sizeof(compat_folder), "%s/store_compat", dir);
    snprintf(root_dir, sizeof(root_dir), "%s/profiles", dir);
#ifdef _WIN32
    _mkdir(zstd_folder);
    _mkdir(compat_folder);
    _mkdir(root_dir);
#else
    mkdir(zstd_folder, 0755);
    mkdir(compat_folder, 0755);
    mkdir(root_dir, 0755);
#endif

    /* 1. port_zstd compress + exact decompress + rejection tests */
    {
        size_t raw_len = 65536u;
        uint8_t *raw = (uint8_t *)malloc(raw_len);
        uint8_t *comp;
        uint8_t *dec = (uint8_t *)malloc(raw_len);
        size_t cap = port_zstd_compress_bound(raw_len);
        size_t clen;
        comp = (uint8_t *)malloc(cap);
        fill_pattern(raw, raw_len, 3);
        clen = port_zstd_compress(comp, cap, raw, raw_len, 3);
        CHECK(clen > 0 && clen < raw_len / 4u);
        CHECK(port_zstd_decompress_exact(dec, raw_len, comp, clen) == 1);
        CHECK(memcmp(raw, dec, raw_len) == 0);
        CHECK(port_zstd_decompress_exact(dec, raw_len - 1u, comp, clen) == 0);
        CHECK(port_zstd_decompress_exact(dec, raw_len, comp, clen - 1u) == 0);
        comp[clen / 2u] ^= 0xFFu;
        CHECK(port_zstd_decompress_exact(dec, raw_len, comp, clen) == 0);
        free(dec);
        free(comp);
        free(raw);
    }

    /* 2. port_tag_store STORED_ZSTD=2 write/read + legacy zlib transcode */
    {
        size_t tags_sz = 4096u;
        size_t reg_sz = 32768u;
        size_t bundle_sz = tags_sz + reg_sz;
        uint8_t *bundle = (uint8_t *)malloc(bundle_sz);
        uint8_t *read_buf = (uint8_t *)malloc(bundle_sz);
        struct port_tag_store_region regions[1];
        long h;
        unsigned long open_sz = 0, stored = 0;
        const char *files[1] = { "rifle.weap.tagref" };

        regions[0].offset = 0;
        regions[0].size = (unsigned long)reg_sz;
        fill_pattern(bundle, tags_sz, 7);
        fill_pattern(bundle + tags_sz, reg_sz, 19);
        CHECK(port_tag_store_write(zstd_folder, "rifle.weap.tagref", bundle, (unsigned long)bundle_sz,
            (unsigned long)tags_sz, regions, 1, &stored) == 1);
        CHECK(stored > 0 && stored < (unsigned long)reg_sz);

        h = port_tag_store_open(zstd_folder, "rifle.weap.tagref", &open_sz);
        CHECK(h >= 0 && open_sz == (unsigned long)bundle_sz);
        CHECK(port_tag_store_read(h, 0, read_buf, (unsigned long)bundle_sz) == 1);
        CHECK(memcmp(read_buf, bundle, bundle_sz) == 0);
        port_tag_store_close(h);

        /* Verify tags.pack record uses STORED_ZSTD (2) */
        snprintf(p, sizeof(p), "%s/tags.pack", zstd_folder);
        {
            size_t psz = 0;
            uint8_t *pb = (uint8_t *)config_file_read(p, &psz);
            CHECK(pb && psz > 48);
            CHECK((pb[16 + 20] | (pb[16 + 21] << 8)) == 2u);
            free(pb);
        }

        /* Export in legacy zlib compat mode -> zero STORED_ZSTD flags left, still reads identically */
        CHECK(port_tag_store_export_subset_compat(zstd_folder, compat_folder, files, 1, 1) == 1);
        snprintf(p, sizeof(p), "%s/tags.pack", compat_folder);
        {
            size_t psz = 0;
            uint8_t *pb = (uint8_t *)config_file_read(p, &psz);
            uint32_t fl;
            CHECK(pb && psz > 48);
            fl = (uint32_t)pb[16 + 20] | ((uint32_t)pb[16 + 21] << 8) |
                 ((uint32_t)pb[16 + 22] << 16) | ((uint32_t)pb[16 + 23] << 24);
            CHECK(fl == 0u || fl == 1u);
            free(pb);
        }
        h = port_tag_store_open(compat_folder, "rifle.weap.tagref", &open_sz);
        CHECK(h >= 0 && open_sz == (unsigned long)bundle_sz);
        memset(read_buf, 0, bundle_sz);
        CHECK(port_tag_store_read(h, 0, read_buf, (unsigned long)bundle_sz) == 1);
        CHECK(memcmp(read_buf, bundle, bundle_sz) == 0);
        port_tag_store_close(h);
        free(read_buf);
        free(bundle);
    }

    /* 3. Ed25519 manifest signing + TOFU owner-key pinning */
    {
        unsigned char sk1[64], pk1[32], sk2[64], pk2[32], seed2[32];
        char pk1_hex[65], pk2_hex[65], sig1[129], sig2[129];
        const char *manifest = "OCEM 1\nid 0123456789abcdef0123456789abcdef\nowner ABCD-EFGH\nrevision 2\nunreliable 0\nname Brutes\n";
        char tampered[256];

        CHECK(port_tag_meta_load_or_create_key(root_dir, sk1, pk1) == 1);
        /* Reloading preserves exact same key */
        {
            unsigned char sk1_again[64], pk1_again[32];
            CHECK(port_tag_meta_load_or_create_key(root_dir, sk1_again, pk1_again) == 1);
            CHECK(memcmp(pk1, pk1_again, 32) == 0);
        }
        port_tag_meta_hex_encode(pk1, 32, pk1_hex);
        CHECK(port_tag_meta_sign_manifest_bytes(sk1, manifest, strlen(manifest), sig1) == 1);
        CHECK(port_tag_meta_verify_manifest_bytes(pk1_hex, sig1, manifest, strlen(manifest)) == 1);

        /* Tamper 1 byte -> verification fails */
        strcpy(tampered, manifest);
        tampered[45] ^= 0x01;
        CHECK(port_tag_meta_verify_manifest_bytes(pk1_hex, sig1, tampered, strlen(tampered)) == 0);

        /* TOFU first-use pin -> 1, repeat -> 1 */
        CHECK(port_tag_meta_tofu_check_and_pin(root_dir, "ABCD-EFGH", pk1_hex, 1) == 1);
        CHECK(port_tag_meta_tofu_check_and_pin(root_dir, "ABCD-EFGH", pk1_hex, 1) == 1);

        /* Unsigned downgrade against pinned owner -> -1 */
        CHECK(port_tag_meta_tofu_check_and_pin(root_dir, "ABCD-EFGH", NULL, 0) == -1);

        /* Impersonation with second valid keypair -> -1 */
        memset(seed2, 0x77, sizeof(seed2));
        crypto_ed25519_key_pair(sk2, pk2, seed2);
        port_tag_meta_hex_encode(pk2, 32, pk2_hex);
        CHECK(port_tag_meta_sign_manifest_bytes(sk2, manifest, strlen(manifest), sig2) == 1);
        CHECK(port_tag_meta_verify_manifest_bytes(pk2_hex, sig2, manifest, strlen(manifest)) == 1);
        CHECK(port_tag_meta_tofu_check_and_pin(root_dir, "ABCD-EFGH", pk2_hex, 1) == -1);

        /* Unpinned legacy unsigned share -> 0 (allowed backward-compat) */
        CHECK(port_tag_meta_tofu_check_and_pin(root_dir, "LEGACY-99", NULL, 0) == 0);
    }

    /* 4. Optional empirical benchmark if tags.pack path passed in argv[2] */
    if (argc >= 3) {
        size_t raw_sz = 0;
        uint8_t *raw = (uint8_t *)config_file_read(argv[2], &raw_sz);
        if (raw && raw_sz > 0) {
            size_t zcap = port_zstd_compress_bound(raw_sz);
            uint8_t *zout = (uint8_t *)malloc(zcap);
            uint8_t *zdec = (uint8_t *)malloc(raw_sz);
            uLongf zlicap = (uLongf)(raw_sz + raw_sz / 10u + 128u);
            uint8_t *zliout = (uint8_t *)malloc(zlicap);
            uint8_t *zlidec = (uint8_t *)malloc(raw_sz);
            unsigned long long t0, t1, t2, t3, t4, t5;
            size_t zlen = 0, zlilen = 0;
            int iters = raw_sz > (2u * 1024u * 1024u) ? 1 : 5, it;

            t0 = test_clock_us();
            for (it = 0; it < iters; it++)
                zlen = port_zstd_compress(zout, zcap, raw, raw_sz, 3);
            t1 = test_clock_us();
            for (it = 0; it < iters; it++)
                CHECK(port_zstd_decompress_exact(zdec, raw_sz, zout, zlen) == 1);
            t2 = test_clock_us();

            t3 = test_clock_us();
            for (it = 0; it < iters; it++) {
                z_stream s;
                memset(&s, 0, sizeof(s));
                CHECK(z_deflateInit(&s, 6) == Z_OK);
                s.next_in = (Bytef *)raw;
                s.avail_in = (uInt)raw_sz;
                s.next_out = (Bytef *)zliout;
                s.avail_out = (uInt)zlicap;
                CHECK(z_deflate(&s, Z_FINISH) == Z_STREAM_END);
                zlilen = (size_t)s.total_out;
                z_deflateEnd(&s);
            }
            t4 = test_clock_us();
            for (it = 0; it < iters; it++) {
                z_stream s;
                memset(&s, 0, sizeof(s));
                CHECK(z_inflateInit(&s) == Z_OK);
                s.next_in = (Bytef *)zliout;
                s.avail_in = (uInt)zlilen;
                s.next_out = (Bytef *)zlidec;
                s.avail_out = (uInt)raw_sz;
                CHECK(z_inflate(&s, Z_FINISH) == Z_STREAM_END);
                z_inflateEnd(&s);
            }
            t5 = test_clock_us();
            printf("BENCHMARK raw=%zu zlib6=%zu zstd3=%zu zstd_c_us=%llu zstd_d_us=%llu zlib_c_us=%llu zlib_d_us=%llu\n",
                   raw_sz, zlilen, zlen,
                   (unsigned long long)(t1 - t0), (unsigned long long)(t2 - t1),
                   (unsigned long long)(t4 - t3), (unsigned long long)(t5 - t4));
            free(zlidec); free(zliout); free(zdec); free(zout); free(raw);
        }
    }

    printf("ALL_OK\n");
    return 0;
}
"""


@pytest.fixture(scope="module")
def zstd_store_exe(tmp_path_factory):
    clang = shutil.which("clang")
    if not clang:
        pytest.skip("clang not available")
    work = tmp_path_factory.mktemp("zstd-tag-store")
    guard = work / "stub_preinclude.h"
    guard.write_text(
        "#pragma once\n"
        "#include <stddef.h>\n"
        "#ifndef __HALO_LINUX_POSIX_H\n"
        "#define __HALO_LINUX_POSIX_H\n"
        "typedef unsigned long posix_ulong;\n"
        "enum { _posix_file_is_directory = 1 };\n"
        "void posix_random_bytes(void *buffer, unsigned long size);\n"
        "struct posix_file_information { unsigned long flags; unsigned long size_low; unsigned long size_high; };\n"
        "int posix_stat(const char *path, struct posix_file_information *info);\n"
        "#endif\n"
        "#ifndef __HALO_LINUX_PLATFORM_H\n"
        "#define __HALO_LINUX_PLATFORM_H\n"
        "void platform_log(const char *fmt, ...);\n"
        "#endif\n"
        "#ifndef PORT_CONFIG_H\n"
        "#define PORT_CONFIG_H\n"
        "char *config_file_read(const char *path, size_t *size_out);\n"
        "#endif\n"
        "#ifndef PORT_TAG_PROFILES_H\n"
        "#define PORT_TAG_PROFILES_H\n"
        "#define MAXIMUM_PATH_LENGTH 1024\n"
        "int port_tag_profiles_file_write(const char *path, const void *data, unsigned long size);\n"
        "int port_tag_profiles_file_replace(const char *from_path, const char *to_path);\n"
        "#endif\n"
    )
    drv = work / "driver.c"
    drv.write_text(DRIVER_C, encoding="utf-8")
    exe = work / ("zstd_store_test.exe" if sys.platform == "win32" else "zstd_store_test")
    flags = ["--target=i686-pc-windows-msvc", "-fuse-ld=lld", "-D_CRT_SECURE_NO_WARNINGS", "-D_CRT_NONSTDC_NO_WARNINGS"] if sys.platform == "win32" else []

    objs = []
    for csrc in [SRC / "port_zstd.c", TOML / "tomlc17.c", MONOCYPHER / "monocypher.c",
                 MONOCYPHER / "monocypher-ed25519.c", *(ZLIB / f for f in ZLIB_SOURCES)]:
        obj = work / f"{csrc.stem}.o"
        res = subprocess.run([clang, *flags, "-O2", "-std=gnu11", "-w", *ZLIB_DEFINES,
                              f"-I{ZLIB}", f"-I{MONOCYPHER}", f"-I{SRC}",
                              "-c", str(csrc), "-o", str(obj)], capture_output=True, text=True)
        assert res.returncode == 0, res.stderr
        objs.append(str(obj))

    cmd = [
        clang, *flags, "-O2", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter", "-Wno-missing-field-initializers",
        *ZLIB_DEFINES,
        "-include", str(guard),
        "-I", str(work),
        "-I", str(SRC),
        "-I", str(ZLIB),
        "-I", str(MONOCYPHER),
        "-I", str(TOML),
        str(drv),
        str(SRC / "port_tag_store.c"),
        str(SRC / "port_tag_meta.c"),
        *objs,
        "-o", str(exe),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    assert res.returncode == 0, res.stdout + res.stderr
    return exe


def test_zstd_tag_store_and_tofu(zstd_store_exe, tmp_path):
    import zlib
    raw_bench_file = tmp_path / "bench_input.bin"
    tags_pack = ROOT / "port/assets/props/source/tags.pack"
    tags_index = ROOT / "port/assets/props/source/tags.index"
    if tags_pack.is_file() and tags_index.is_file():
        idx = tags_index.read_bytes()
        pack = tags_pack.read_bytes()
        sample = bytearray()
        if len(idx) >= 16:
            count = struct.unpack_from("<IIII", idx, 0)[3]
            pos = 16
            for _ in range(count):
                if pos + 32 > len(idx):
                    break
                off, ssz, flg, _ = struct.unpack_from("<IIII", idx, pos + 16)
                pos += 32
                chunk = pack[off:off + ssz]
                if flg == 1:
                    sample += zlib.decompress(chunk)
                else:
                    sample += chunk
        if not sample:
            sample = bytearray(((i // 17) ^ (i & 0x3f)) & 0xff for i in range(512 * 1024))
        raw_bench_file.write_bytes(bytes(sample))
    else:
        raw_bench_file.write_bytes(bytes((((i // 13) ^ (i & 0x3f)) & 0xff) for i in range(512 * 1024)))

    res = subprocess.run([str(zstd_store_exe), str(tmp_path), str(raw_bench_file)],
                         capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "ALL_OK" in res.stdout
    print(res.stdout.strip())
