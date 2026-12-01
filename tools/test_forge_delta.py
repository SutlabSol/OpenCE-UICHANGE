"""Standalone tests for FGD1 trailer-only Forge map delta extraction,
reconstruction, and security validation (port/linux/game/forge_delta.c)."""
import os
from pathlib import Path
import shutil
import struct
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
GAME = ROOT / "port/linux/game"
MONOCYPHER = ROOT / "port/third_party/monocypher"
ZLIB = ROOT / "port/third_party/zlib"
ZLIB_SOURCES = ("adler32.c", "crc32.c", "deflate.c", "inffast.c", "inflate.c", "inftrees.c", "trees.c",
                "uncompr.c", "zutil.c")
ZLIB_DEFINES = ("-DZ_PREFIX", "-Dz_errmsg=z_port_errmsg")

DRIVER_C = r"""
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "forge_delta.h"
#include "monocypher.h"
#include "zlib_prefixed.h"

#define CHECK(cond) do { if (!(cond)) { fprintf(stderr, "CHECK FAILED line %d: %s\n", __LINE__, #cond); return 1; } } while (0)

static void write_u32_le(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)v;
    p[1] = (uint8_t)(v >> 8);
    p[2] = (uint8_t)(v >> 16);
    p[3] = (uint8_t)(v >> 24);
}

static void write_u16_le(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t)v;
    p[1] = (uint8_t)(v >> 8);
}

static uint32_t read_u32_le(uint8_t const *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static uint8_t *read_whole(char const *path, size_t *len_out)
{
    FILE *f = fopen(path, "rb");
    long sz;
    uint8_t *buf;
    if (!f || fseek(f, 0, SEEK_END) != 0 || (sz = ftell(f)) < 0 || fseek(f, 0, SEEK_SET) != 0) {
        if (f) fclose(f);
        return NULL;
    }
    buf = (uint8_t *)malloc((size_t)sz + 1u);
    if (!buf || ((size_t)sz > 0 && fread(buf, 1, (size_t)sz, f) != (size_t)sz)) {
        free(buf);
        fclose(f);
        return NULL;
    }
    fclose(f);
    *len_out = (size_t)sz;
    return buf;
}

static void make_base_and_forge(char const *base_path, char const *forge_path, uint32_t base_size, uint32_t trailer_size)
{
    uint8_t *base = (uint8_t *)malloc(base_size);
    uint8_t *trailer = (uint8_t *)malloc(trailer_size);
    uint32_t i, x = 0x13579BDFu;
    FILE *f;

    memset(base, 0, base_size);
    write_u32_le(base + 0x00u, 0x68656164u); /* 'head' */
    write_u32_le(base + 0x04u, 5u);          /* Xbox v5 */
    for (i = 0x800u; i < base_size; i++) {
        x = x * 1664525u + 1013904223u;
        base[i] = (uint8_t)(x >> 24);
    }

    f = fopen(base_path, "wb");
    fwrite(base, 1, base_size, f);
    fclose(f);

    /* Forge header tweaks + FLG1 trailer */
    write_u32_le(base + 0x0Cu, 0xABCDEF01u); /* modified Forge build metadata in header */
    write_u32_le(base + 0x1E4u, base_size);
    write_u32_le(base + 0x1E8u, trailer_size);
    write_u32_le(base + 0x1FCu, 0x464C4731u); /* 'FLG1' */

    memset(trailer, 0, trailer_size);
    snprintf((char *)trailer, trailer_size, "FORGE STATE v1\nBase Map: bloodgulch\nObjects: 42\n");
    for (i = 64u; i < trailer_size; i++)
        trailer[i] = (uint8_t)((i / 32u) ^ (i & 0x1fu));

    f = fopen(forge_path, "wb");
    fwrite(base, 1, base_size, f);
    fwrite(trailer, 1, trailer_size, f);
    fclose(f);

    free(base);
    free(trailer);
}

int main(int argc, char **argv)
{
    char const *dir;
    char base_path[512], forge_path[512], delta_path[512], out_path[512];
    char bad_base[512], mod_forge[512], stem[64];
    uint8_t full_hash[32], body_hash[32], p_body[32], p_full[32];
    unsigned long state_foff = 0, base_sz = 0, delta_sz = 0, p_base = 0, p_full_sz = 0;

    if (argc < 2)
        return 2;
    dir = argv[1];
    snprintf(base_path, sizeof(base_path), "%s/bloodgulch.map", dir);
    snprintf(forge_path, sizeof(forge_path), "%s/forge_arena.map", dir);
    snprintf(delta_path, sizeof(delta_path), "%s/forge_arena.fgd1", dir);
    snprintf(out_path, sizeof(out_path), "%s/reconstructed.map", dir);
    snprintf(bad_base, sizeof(bad_base), "%s/bad_base.map", dir);
    snprintf(mod_forge, sizeof(mod_forge), "%s/mod_forge.map", dir);

    /* 1. Stem allowlist / path traversal checks */
    CHECK(forge_delta_validate_stem("bloodgulch") == 1);
    CHECK(forge_delta_validate_stem("Timberland_CE-2") == 1);
    CHECK(forge_delta_validate_stem("") == 0);
    CHECK(forge_delta_validate_stem("../bloodgulch") == 0);
    CHECK(forge_delta_validate_stem("a/b") == 0);
    CHECK(forge_delta_validate_stem("a\\b") == 0);
    CHECK(forge_delta_validate_stem("bloodgulch.map") == 0);
    CHECK(forge_delta_validate_stem("has space") == 0);
    CHECK(forge_delta_validate_stem("AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA") == 0);

    /* 2. Extract + peek + reconstruct on 4 MiB map + 64 KiB trailer */
    make_base_and_forge(base_path, forge_path, 4u * 1024u * 1024u, 64u * 1024u);
    CHECK(forge_delta_inspect_map(forge_path, stem, sizeof(stem), &state_foff) == 1);
    CHECK(strcmp(stem, "bloodgulch") == 0);
    CHECK(state_foff == 4u * 1024u * 1024u);

    CHECK(forge_delta_extract(forge_path, base_path, delta_path, full_hash, body_hash, &base_sz, &delta_sz) == 1);
    CHECK(base_sz == 4u * 1024u * 1024u);
    /* Expect massive reduction (< 20 KiB vs 4.06 MiB) */
    CHECK(delta_sz < 20480u);

    CHECK(forge_delta_peek(delta_path, stem, sizeof(stem), &p_base, p_body, &p_full_sz, p_full) == 1);
    CHECK(strcmp(stem, "bloodgulch") == 0);
    CHECK(p_base == base_sz);
    CHECK(p_full_sz == base_sz + 64u * 1024u);
    CHECK(memcmp(p_body, body_hash, 32) == 0);
    CHECK(memcmp(p_full, full_hash, 32) == 0);

    CHECK(forge_delta_reconstruct(base_path, delta_path, out_path, full_hash) == 1);
    {
        size_t l1 = 0, l2 = 0;
        uint8_t *b1 = read_whole(forge_path, &l1);
        uint8_t *b2 = read_whole(out_path, &l2);
        CHECK(b1 && b2 && l1 == l2 && memcmp(b1, b2, l1) == 0);
        free(b1);
        free(b2);
    }
    printf("delta_sz=%lu full_sz=%lu\n", delta_sz, p_full_sz);

    /* 3. Base map body mismatch rejected + output unlinked */
    {
        size_t blen = 0;
        uint8_t *bb = read_whole(base_path, &blen);
        FILE *f;
        CHECK(bb != NULL);
        bb[0x900u] ^= 0x01u;
        f = fopen(bad_base, "wb");
        fwrite(bb, 1, blen, f);
        fclose(f);
        free(bb);
        CHECK(forge_delta_reconstruct(bad_base, delta_path, out_path, full_hash) == 0);
        CHECK(fopen(out_path, "rb") == NULL);
    }

    /* 4. Expected full hash mismatch rejected */
    {
        uint8_t wrong_hash[32];
        memcpy(wrong_hash, full_hash, 32);
        wrong_hash[0] ^= 0xFFu;
        CHECK(forge_delta_reconstruct(base_path, delta_path, out_path, wrong_hash) == 0);
        CHECK(fopen(out_path, "rb") == NULL);
    }

    /* 5. Corrupted delta / zip-bomb over-expansion rejected */
    {
        size_t dlen = 0;
        uint8_t *db = read_whole(delta_path, &dlen);
        char bad_delta[512];
        FILE *f;
        CHECK(db != NULL);
        snprintf(bad_delta, sizeof(bad_delta), "%s/corrupt.fgd1", dir);
        db[dlen - 5] ^= 0xAAu;
        f = fopen(bad_delta, "wb");
        fwrite(db, 1, dlen, f);
        fclose(f);
        CHECK(forge_delta_reconstruct(base_path, bad_delta, out_path, full_hash) == 0);
        CHECK(fopen(out_path, "rb") == NULL);

        /* Craft claim where full_size - base_size = 100 but compressed stream expands to 64 KiB (zip bomb) */
        db[dlen - 5] ^= 0xAAu;
        {
            uint16_t slen = (uint16_t)(db[12] | (db[13] << 8));
            size_t tail_off = 14u + slen + 72u + FORGE_DELTA_HEADER_BYTES;
            write_u32_le(db + 14u + slen + 36u, base_sz + 100u);
            write_u32_le(db + tail_off, 100u);
            f = fopen(bad_delta, "wb");
            fwrite(db, 1, dlen, f);
            fclose(f);
            CHECK(forge_delta_reconstruct(base_path, bad_delta, out_path, NULL) == 0);
        }

        /* Craft > 16 MiB trailer claim -> rejected by peek & reconstruct */
        write_u32_le(db + 14u + (db[12] | (db[13] << 8)) + 36u, base_sz + FORGE_DELTA_MAX_TRAILER + 1u);
        write_u32_le(db + 14u + (db[12] | (db[13] << 8)) + 72u + FORGE_DELTA_HEADER_BYTES, FORGE_DELTA_MAX_TRAILER + 1u);
        f = fopen(bad_delta, "wb");
        fwrite(db, 1, dlen, f);
        fclose(f);
        CHECK(forge_delta_peek(bad_delta, stem, sizeof(stem), NULL, NULL, NULL, NULL) == 0);
        CHECK(forge_delta_reconstruct(base_path, bad_delta, out_path, NULL) == 0);
        free(db);
    }

    /* 6. Modified body (e.g. baked/slim map) cleanly returns 0 for full-map fallback */
    {
        size_t flen = 0;
        uint8_t *fb = read_whole(forge_path, &flen);
        FILE *f;
        CHECK(fb != NULL);
        fb[0x1200u] ^= 0x7Fu;
        f = fopen(mod_forge, "wb");
        fwrite(fb, 1, flen, f);
        fclose(f);
        free(fb);
        CHECK(forge_delta_extract(mod_forge, base_path, delta_path, full_hash, body_hash, NULL, NULL) == 0);
    }

    return 0;
}
"""


@pytest.fixture(scope="module")
def delta_driver(tmp_path_factory):
    cc = shutil.which("clang") or shutil.which("cc")
    if not cc:
        pytest.skip("C compiler not available")
    work = tmp_path_factory.mktemp("forge-delta")
    drv = work / "driver.c"
    drv.write_text(DRIVER_C, encoding="utf-8")
    exe = work / ("forge_delta_test.exe" if os.name == "nt" else "forge_delta_test")

    zlib_objs = []
    for zn in ZLIB_SOURCES:
        zobj = work / f"{zn}.o"
        zres = subprocess.run([cc, "-O2", "-std=gnu11", "-w", *ZLIB_DEFINES, "-I", str(ZLIB),
                               "-c", str(ZLIB / zn), "-o", str(zobj)], capture_output=True, text=True)
        assert zres.returncode == 0, zres.stderr
        zlib_objs.append(str(zobj))

    mono_obj = work / "monocypher.o"
    mres = subprocess.run([cc, "-O2", "-std=gnu11", "-w", "-I", str(MONOCYPHER),
                           "-c", str(MONOCYPHER / "monocypher.c"), "-o", str(mono_obj)],
                          capture_output=True, text=True)
    assert mres.returncode == 0, mres.stderr

    res = subprocess.run([cc, "-O2", "-std=gnu89", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function",
                          "-D_CRT_SECURE_NO_WARNINGS",
                          *ZLIB_DEFINES, f"-I{GAME}", f"-I{MONOCYPHER}", f"-I{ZLIB}",
                          str(drv), str(GAME / "forge_delta.c"), str(mono_obj),
                          *zlib_objs, "-o", str(exe)], capture_output=True, text=True)
    assert res.returncode == 0, res.stdout + res.stderr
    return exe


def test_forge_delta_end_to_end_and_security(delta_driver, tmp_path):
    res = subprocess.run([str(delta_driver), str(tmp_path)], capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "delta_sz=" in res.stdout
    fields = dict(part.split("=") for part in res.stdout.strip().split())
    assert int(fields["delta_sz"]) < int(fields["full_sz"]) * 0.01
