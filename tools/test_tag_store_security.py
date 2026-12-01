"""Tests for port_tag_store hardening, subset export, and atomic delta merge."""
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import zlib

import pytest

ROOT = Path(__file__).resolve().parents[1]
ZLIB_DIR = ROOT / "port/third_party/zlib"
ZLIB_FILES = ("adler32.c", "crc32.c", "deflate.c", "inffast.c", "inflate.c", "inftrees.c", "trees.c", "uncompr.c", "zutil.c")

TAG_FILE_SIG = 0x5254434F
PACK_SIG = 0x5054434F
INDEX_SIG = 0x4954434F
STORED_DEFLATED = 1

DRIVER_C = r"""
#include "platform.h"
#include "port_tag_profiles.h"
#include "port_tag_store.h"
#include "posix.h"

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

#ifdef _WIN32
#include <direct.h>
#endif

void platform_log(const char *format, ...)
{
	va_list ap;
	va_start(ap, format);
	vfprintf(stderr, format, ap);
	fprintf(stderr, "\n");
	va_end(ap);
}

int posix_stat(const char *path, struct posix_file_information *info)
{
	struct stat st;

	memset(info, 0, sizeof(*info));
	if (stat(path, &st) != 0)
		return -1;
	if ((st.st_mode & S_IFDIR) != 0)
		info->flags |= _posix_file_is_directory;
	info->size_low = (unsigned long)st.st_size;
	return 0;
}

int port_tag_profiles_file_write(const char *path, const void *bytes, unsigned long size)
{
	FILE *f = fopen(path, "wb");
	int ok;

	if (!f)
		return 0;
	ok = !size || fwrite(bytes, 1, size, f) == size;
	if (fclose(f) != 0)
		ok = 0;
	return ok;
}

int port_tag_profiles_file_replace(const char *from, const char *to)
{
	remove(to);
	return rename(from, to) == 0;
}

int port_tag_profiles_files(const char *folder, char ***names, long *count)
{
	*names = NULL;
	*count = 0;
	return 0;
}

void port_tag_profiles_files_free(char **names, long count)
{
	(void)names;
	(void)count;
}

int main(int argc, char **argv)
{
	const char *cmd;

	if (argc < 3)
		return 2;
	cmd = argv[1];

	if (!strcmp(cmd, "read_expect_fail"))
	{
		unsigned long sz = 0;
		long h = port_tag_store_open(argv[2], argv[3], &sz);
		if (h >= 0)
		{
			unsigned char *buf = malloc(sz ? sz : 1);
			int ok = buf && port_tag_store_read(h, 0, buf, sz);
			free(buf);
			port_tag_store_close(h);
			return ok ? 1 : 0;
		}
		return 0;
	}
	if (!strcmp(cmd, "read_exact"))
	{
		unsigned long sz = 0;
		long h = port_tag_store_open(argv[2], argv[3], &sz);
		unsigned char *buf;
		FILE *out;

		if (h < 0)
			return 1;
		buf = malloc(sz ? sz : 1);
		if (!buf || !port_tag_store_read(h, 0, buf, sz))
		{
			free(buf);
			port_tag_store_close(h);
			return 1;
		}
		port_tag_store_close(h);
		out = fopen(argv[4], "wb");
		if (!out || fwrite(buf, 1, sz, out) != sz)
		{
			if (out) fclose(out);
			free(buf);
			return 1;
		}
		fclose(out);
		free(buf);
		return 0;
	}
	if (!strcmp(cmd, "export_subset"))
	{
		const char *files[4];
		int n = argc - 4;
		int i;

		if (n < 0 || n > 4)
			return 2;
		for (i = 0; i < n; i++)
			files[i] = argv[4 + i];
		return port_tag_store_export_subset(argv[2], argv[3], files, n) ? 0 : 1;
	}
	if (!strcmp(cmd, "merge"))
	{
		const char *src = argv[4];
		const char *dst = argv[5];
		return port_tag_store_merge(argv[2], argv[3], &src, &dst, 1) ? 0 : 1;
	}
	return 2;
}
"""


def _store_key(data: bytes) -> bytes:
    h = 14695981039346656037
    for b in data:
        h = ((h ^ b) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return struct.pack("<IIII", len(data), h & 0xFFFFFFFF, h >> 32, zlib.crc32(data) & 0xFFFFFFFF)


def _write_store_files(folder: Path, bundles: dict, compress_data: bool = True, dead_regions: list = None):
    """Build valid OCTP/OCTI/OCTR files using Python's zlib.compress."""
    folder.mkdir(parents=True, exist_ok=True)
    regions_map = {}  # key_bytes -> (raw, stored, flags)

    for tag_name, (tags_bytes, region_list) in bundles.items():
        for raw in region_list:
            k = _store_key(raw)
            if k not in regions_map:
                if compress_data:
                    comp = zlib.compress(raw, 6)
                    if len(comp) <= len(raw) - len(raw) // 8 and len(raw) >= 64:
                        regions_map[k] = (raw, comp, STORED_DEFLATED)
                    else:
                        regions_map[k] = (raw, raw, 0)
                else:
                    regions_map[k] = (raw, raw, 0)

    for raw in (dead_regions or []):
        k = _store_key(raw)
        if k not in regions_map:
            regions_map[k] = (raw, raw, 0)

    # Write tags.pack (16-byte header: sig, version, gen, 0)
    pack_data = bytearray(struct.pack("<IIII", PACK_SIG, 1, 1, 0))
    entries = []
    for k, (raw, stored, flags) in regions_map.items():
        rec_off = len(pack_data) + 32
        pack_data += k + struct.pack("<IIII", len(stored), flags, 0, 0)
        pack_data += stored
        entries.append((k, rec_off, len(stored), flags))
    (folder / "tags.pack").write_bytes(pack_data)

    # Sort entries by key_compare: hash_high, hash_low, crc, size
    def key_sort_tuple(item):
        sz, lo, hi, crc = struct.unpack("<IIII", item[0])
        return (hi, lo, crc, sz)

    entries.sort(key=key_sort_tuple)
    idx_data = bytearray(struct.pack("<IIII", INDEX_SIG, 1, 1, len(entries)))
    for k, off, ssz, flg in entries:
        idx_data += k + struct.pack("<IIII", off, ssz, flg, 0)
    (folder / "tags.index").write_bytes(idx_data)

    # Write .tagref files
    for tag_name, (tags_bytes, region_list) in bundles.items():
        bundle_size = len(tags_bytes) + sum(len(r) for r in region_list)
        t_stored = zlib.compress(tags_bytes, 6)
        t_flags = STORED_DEFLATED if len(tags_bytes) >= 64 and len(t_stored) <= len(tags_bytes) - len(tags_bytes) // 8 else 0
        if not t_flags:
            t_stored = tags_bytes
        hdr = struct.pack("<IIIIIIII", TAG_FILE_SIG, 1, bundle_size, len(tags_bytes), len(t_stored), t_flags, len(region_list), 0)
        reg_recs = bytearray()
        off = 0
        for r in region_list:
            reg_recs += struct.pack("<I", off) + _store_key(r) + struct.pack("<I", 0)
            off += len(r)
        (folder / tag_name).write_bytes(hdr + reg_recs + t_stored)


@pytest.fixture(scope="module")
def store_exe(tmp_path_factory):
    clang = shutil.which("clang")
    if not clang:
        pytest.skip("clang required")
    work = tmp_path_factory.mktemp("tag-store-sec")
    guard = work / "test_platform_guard.h"
    guard.write_text(
        "#ifndef __HALO_LINUX_PLATFORM_H\n#define __HALO_LINUX_PLATFORM_H\n"
        "void platform_log(const char *format, ...);\n"
        "#endif\n"
    )
    (work / "posix.h").write_text(
        "#ifndef POSIX_H\n#define POSIX_H\n"
        "enum { _posix_file_is_directory = 1 };\n"
        "struct posix_file_information { unsigned long flags; unsigned long size_low; unsigned long size_high; };\n"
        "int posix_stat(const char *path, struct posix_file_information *info);\n"
        "#endif\n"
    )
    driver = work / "driver.c"
    driver.write_text(DRIVER_C)
    exe = work / ("store_test.exe" if sys.platform == "win32" else "store_test")
    flags = ["--target=i686-pc-windows-msvc", "-fuse-ld=lld", "-D_CRT_SECURE_NO_WARNINGS"] if sys.platform == "win32" else []
    zstd_obj = work / "port_zstd.o"
    zres = subprocess.run([clang, *(flags if sys.platform == "win32" else []), "-std=gnu11", "-w",
                           "-c", str(ROOT / "port/linux/src/port_zstd.c"), "-o", str(zstd_obj)],
                          capture_output=True, text=True)
    assert zres.returncode == 0, zres.stderr
    cmd = [
        clang, *flags,
        "-DZ_PREFIX", "-Dz_errmsg=z_port_errmsg",
        "-include", str(guard),
        "-I", str(work),
        "-I", str(ROOT / "port/linux/src"),
        "-I", str(ROOT / "port/third_party/zlib"),
        str(driver),
        str(ROOT / "port/linux/src/port_tag_store.c"),
        str(zstd_obj),
        *[str(ZLIB_DIR / f) for f in ZLIB_FILES],
        "-o", str(exe),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    return exe


def test_region_key_mismatch_rejected(store_exe, tmp_path):
    store = tmp_path / "tampered"
    raw = b"A" * 4096
    _write_store_files(store, {"a.weap.tagref": (b"TAGS" * 16, [raw])}, compress_data=False)
    # Flip 1 byte inside raw payload in tags.pack (keep key unchanged -> key mismatch!)
    pack = bytearray((store / "tags.pack").read_bytes())
    pack[-10] ^= 0x55
    (store / "tags.pack").write_bytes(pack)
    res = subprocess.run([str(store_exe), "read_expect_fail", str(store), "a.weap.tagref"])
    assert res.returncode == 0


def test_trailing_garbage_zlib_rejected(store_exe, tmp_path):
    store = tmp_path / "trailing"
    raw = b"Z" * 4096
    comp = zlib.compress(raw, 6) + b"GARBAGE"
    store.mkdir()
    k = _store_key(raw)
    pack_hdr = struct.pack("<IIII", PACK_SIG, 1, 1, 0)
    rec = k + struct.pack("<IIII", len(comp), STORED_DEFLATED, 0, 0)
    (store / "tags.pack").write_bytes(pack_hdr + rec + comp)
    idx = struct.pack("<IIII", INDEX_SIG, 1, 1, 1) + k + struct.pack("<IIII", 16 + 32, len(comp), STORED_DEFLATED, 0)
    (store / "tags.index").write_bytes(idx)
    t_raw = b"HDR!" * 4
    tagref = struct.pack("<IIIIIIII", TAG_FILE_SIG, 1, len(t_raw) + len(raw), len(t_raw), len(t_raw), 0, 1, 0)
    tagref += struct.pack("<I", 0) + k + struct.pack("<I", 0) + t_raw
    (store / "b.weap.tagref").write_bytes(tagref)
    res = subprocess.run([str(store_exe), "read_expect_fail", str(store), "b.weap.tagref"])
    assert res.returncode == 0


def test_inflated_stored_deflated_bomb_rejected(store_exe, tmp_path):
    store = tmp_path / "bad_flags"
    store.mkdir()
    raw = b"Q" * 128
    # Claim STORED_DEFLATED with stored_size >= key.size (rejected before inflate)
    k = _store_key(raw)
    pack = struct.pack("<IIII", PACK_SIG, 1, 1, 0) + k + struct.pack("<IIII", 128, STORED_DEFLATED, 0, 0) + raw
    (store / "tags.pack").write_bytes(pack)
    idx = struct.pack("<IIII", INDEX_SIG, 1, 1, 1) + k + struct.pack("<IIII", 16 + 32, 128, STORED_DEFLATED, 0)
    (store / "tags.index").write_bytes(idx)
    t_raw = b"T" * 32
    tagref = struct.pack("<IIIIIIII", TAG_FILE_SIG, 1, len(t_raw) + 128, len(t_raw), len(t_raw), 0, 1, 0)
    tagref += struct.pack("<I", 0) + k + struct.pack("<I", 0) + t_raw
    (store / "c.weap.tagref").write_bytes(tagref)
    res = subprocess.run([str(store_exe), "read_expect_fail", str(store), "c.weap.tagref"])
    assert res.returncode == 0


def test_export_subset_prunes_dead_and_unselected(store_exe, tmp_path):
    src = tmp_path / "src"
    dst = tmp_path / "dst"
    dst.mkdir()
    reg_keep = b"KEEP" * 1024
    reg_drop = b"DROP" * 2048
    reg_dead = b"DEAD" * 4096
    _write_store_files(src, {
        "keep.weap.tagref": (b"KEEP_TAGS" * 16, [reg_keep]),
        "drop.vehi.tagref": (b"DROP_TAGS" * 16, [reg_drop]),
    }, compress_data=True, dead_regions=[reg_dead])

    res = subprocess.run([str(store_exe), "export_subset", str(src), str(dst), "keep.weap.tagref"])
    assert res.returncode == 0
    assert (dst / "keep.weap.tagref").exists()
    assert not (dst / "drop.vehi.tagref").exists()
    assert (dst / "tags.pack").stat().st_size < (src / "tags.pack").stat().st_size

    out_bin = tmp_path / "out.bin"
    res2 = subprocess.run([str(store_exe), "read_exact", str(dst), "keep.weap.tagref", str(out_bin)])
    assert res2.returncode == 0
    assert out_bin.read_bytes() == (b"KEEP_TAGS" * 16) + reg_keep


def test_merge_collision_rename_and_rejects_poison(store_exe, tmp_path):
    target = tmp_path / "target"
    delta_good = tmp_path / "delta_good"
    delta_bad = tmp_path / "delta_bad"
    orig_reg = b"ORIG" * 512
    new_reg = b"NEWW" * 512
    _write_store_files(target, {"carbine.weap.tagref": (b"ORIG_TAGS" * 16, [orig_reg])})
    _write_store_files(delta_good, {"carbine.weap.tagref": (b"NEW_TAGS_" * 16, [new_reg])})

    res = subprocess.run([str(store_exe), "merge", str(delta_good), str(target),
                          "carbine.weap.tagref", "carbine 2.weap.tagref"])
    assert res.returncode == 0
    assert (target / "carbine.weap.tagref").exists()
    assert (target / "carbine 2.weap.tagref").exists()

    # Poisoned delta: corrupt region payload must leave target intact
    _write_store_files(delta_bad, {"poison.weap.tagref": (b"EVIL_TAGS" * 16, [b"X" * 2048])})
    p = bytearray((delta_bad / "tags.pack").read_bytes())
    p[-5] ^= 0xFF
    (delta_bad / "tags.pack").write_bytes(p)
    before_pack = (target / "tags.pack").read_bytes()
    res_bad = subprocess.run([str(store_exe), "merge", str(delta_bad), str(target),
                              "poison.weap.tagref", "poison.weap.tagref"])
    assert res_bad.returncode != 0
    assert not (target / "poison.weap.tagref").exists()
    assert (target / "tags.pack").read_bytes() == before_pack
