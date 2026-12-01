"""Prefixed zlib 1.3.2 deflate and bounded-inflate regression tests."""
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
ZLIB_DIR = ROOT / "port/third_party/zlib"
ZLIB_SOURCES = ("adler32.c", "crc32.c", "deflate.c", "inffast.c", "inflate.c", "inftrees.c", "trees.c", "uncompr.c",
                "zutil.c")
ZLIB_DEFINES = ("-DZ_PREFIX", "-Dz_errmsg=z_port_errmsg")

TEST_C = r"""
#include "zlib_prefixed.h"
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(cond) do { if (!(cond)) { fprintf(stderr, "line %d: %s\n", __LINE__, #cond); return 1; } } while (0)

static int fill_compressible(uint8_t *buf, unsigned size)
{
    unsigned i;
    for (i = 0; i < size; i++)
        buf[i] = (uint8_t)((i / 17u) ^ (i & 0x3fu));
    return 0;
}

static void fill_random(uint8_t *buf, unsigned size)
{
    uint32_t x = 0x12345678u;
    unsigned i;
    for (i = 0; i < size; i++) {
        x = x * 1664525u + 1013904223u;
        buf[i] = (uint8_t)(x >> 24);
    }
}

static int compress_block(z_stream *strm, int level, uint8_t const *in, unsigned in_len,
                          uint8_t *out, unsigned out_cap, unsigned *out_len)
{
    int rc;
    rc = z_deflateReset(strm);
    if (rc != Z_OK) return -1;
    rc = z_deflateParams(strm, level, Z_DEFAULT_STRATEGY);
    if (rc != Z_OK) return -1;
    strm->next_in = (Bytef *)in;
    strm->avail_in = (uInt)in_len;
    strm->next_out = (Bytef *)out;
    strm->avail_out = (uInt)out_cap;
    rc = z_deflate(strm, Z_FINISH);
    if (rc != Z_STREAM_END || strm->avail_in != 0) return -1;
    *out_len = (unsigned)(out_cap - strm->avail_out);
    return 0;
}

static int decompress_exact(uint8_t const *in, unsigned in_len, uint8_t *out, unsigned expected_len)
{
    z_stream strm;
    int rc;
    memset(&strm, 0, sizeof(strm));
    if (z_inflateInit(&strm) != Z_OK) return 0;
    strm.next_in = (Bytef *)in;
    strm.avail_in = (uInt)in_len;
    strm.next_out = (Bytef *)out;
    strm.avail_out = (uInt)expected_len;
    rc = z_inflate(&strm, Z_FINISH);
    if (rc != Z_STREAM_END || strm.avail_in != 0 || strm.total_out != expected_len) {
        z_inflateEnd(&strm);
        return 0;
    }
    z_inflateEnd(&strm);
    return 1;
}

int main(void)
{
    z_stream dstrm;
    uint8_t *raw;
    uint8_t *comp;
    uint8_t *restored;
    unsigned sizes[2] = { 65536u, 262144u };
    unsigned i;

    memset(&dstrm, 0, sizeof(dstrm));
    CHECK(z_deflateInit2(&dstrm, 3, Z_DEFLATED, 15, 6, Z_DEFAULT_STRATEGY) == Z_OK);

    for (i = 0; i < 2; i++) {
        unsigned sz = sizes[i];
        unsigned clen1 = 0, clen3 = 0;
        raw = (uint8_t *)malloc(sz);
        comp = (uint8_t *)malloc(sz + 1024u);
        restored = (uint8_t *)malloc(sz);
        CHECK(raw && comp && restored);

        fill_compressible(raw, sz);
        CHECK(compress_block(&dstrm, 1, raw, sz, comp, sz + 1024u, &clen1) == 0);
        CHECK(clen1 < sz / 2u);
        memset(restored, 0, sz);
        CHECK(decompress_exact(comp, clen1, restored, sz) == 1);
        CHECK(memcmp(raw, restored, sz) == 0);

        CHECK(compress_block(&dstrm, 3, raw, sz, comp, sz + 1024u, &clen3) == 0);
        CHECK(clen3 < sz / 2u);
        memset(restored, 0, sz);
        CHECK(decompress_exact(comp, clen3, restored, sz) == 1);
        CHECK(memcmp(raw, restored, sz) == 0);

        /* Strict zip-bomb check: stream expands to sz + 1 while caller expects sz. */
        {
            uint8_t *bomb_in = (uint8_t *)calloc(sz + 1u, 1);
            unsigned bomb_clen = 0;
            CHECK(bomb_in != NULL);
            CHECK(compress_block(&dstrm, 3, bomb_in, sz + 1u, comp, sz + 1024u, &bomb_clen) == 0);
            CHECK(decompress_exact(comp, bomb_clen, restored, sz) == 0);
            free(bomb_in);
        }

        /* Trailing garbage and truncated stream must both fail. */
        CHECK(decompress_exact(comp, clen3 - 1u, restored, sz) == 0);
        comp[clen3] = 0xAAu;
        CHECK(decompress_exact(comp, clen3 + 1u, restored, sz) == 0);

        /* Incompressible data must return overflow when output cap < raw size. */
        fill_random(raw, sz);
        CHECK(compress_block(&dstrm, 3, raw, sz, comp, sz - 1u, &clen3) != 0);

        free(raw);
        free(comp);
        free(restored);
    }

    z_deflateEnd(&dstrm);
    return 0;
}
"""


def test_zlib_deflate_roundtrip_and_bounds(tmp_path):
    clang = shutil.which("clang")
    if not clang:
        pytest.skip("clang required")
    src = tmp_path / "test_zlib.c"
    src.write_text(TEST_C)
    exe = tmp_path / ("test_zlib.exe" if sys.platform == "win32" else "test_zlib")
    flags = ["--target=i686-pc-windows-msvc", "-fuse-ld=lld", "-D_CRT_SECURE_NO_WARNINGS"] if sys.platform == "win32" else []
    objs = []
    for name in ZLIB_SOURCES:
        obj = tmp_path / (name + ".o")
        res = subprocess.run([clang, *flags, "-std=gnu11", *ZLIB_DEFINES, "-w", "-I", str(ZLIB_DIR),
                              "-c", str(ZLIB_DIR / name), "-o", str(obj)], capture_output=True, text=True)
        assert res.returncode == 0, res.stderr
        objs.append(str(obj))
    res = subprocess.run([clang, *flags, "-std=gnu89", "-Wall", "-Wextra", "-Werror", *ZLIB_DEFINES,
                          "-I", str(ZLIB_DIR), str(src), *objs, "-o", str(exe)], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr
