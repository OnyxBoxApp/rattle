// SPDX-License-Identifier: Apache-2.0
// The same doors as zip.so has, over the system's zlib. It is for testing the Python side where Rattle can't be built.
#include <stdint.h>
#include <string.h>
#include <zlib.h>
typedef uint8_t u8; typedef uint64_t usize;
static usize bound(usize n) { return 6 + n + 5 * (n / 65535 + 1); }
usize zip_door_compress_bound(usize len, uint32_t *told) {
    if (len >> 63) { *told = 1; return 0; }
    *told = 0; return bound(len);
}
usize zip_door_compress(const u8 *data, usize len, u8 level, u8 *out, usize room, uint32_t *told) {
    if (bound(len) > room) { *told = 1; return 0; }
    z_stream s; memset(&s, 0, sizeof s);
    deflateInit2(&s, level > 9 ? 9 : level, Z_DEFLATED, 15, 9, 0);
    static u8 none; s.next_in = (u8 *)(len ? data : &none); s.avail_in = len; s.next_out = out; s.avail_out = room;
    int end = deflate(&s, Z_FINISH); usize n = s.total_out; deflateEnd(&s);
    *told = end == Z_STREAM_END ? 0 : 99; return n;
}
usize zip_door_decompress(const u8 *data, usize len, u8 *out, usize room, uint32_t *told) {
    z_stream s; memset(&s, 0, sizeof s); inflateInit(&s);
    static u8 none, extra; s.next_in = (u8 *)(len ? data : &none); s.avail_in = len; s.next_out = room ? out : &extra; s.avail_out = room ? room : 1;
    int end = inflate(&s, Z_FINISH); usize n = s.total_out; int full = s.avail_out == 0 || n > room; inflateEnd(&s);
    if (end == Z_STREAM_END && n <= room) { *told = 0; return n; }
    *told = (end == Z_BUF_ERROR || end == Z_OK || end == Z_STREAM_END) && full ? 3 : 2; return 0;
}
// tests/kinds.rt, by hand
#define KIND(T, name) T kinds_door_##name(T it, uint32_t *told) { *told = 0; return it; }
KIND(uint8_t, same_u8) KIND(int8_t, same_i8) KIND(uint64_t, same_u64) KIND(int64_t, same_i64) KIND(_Bool, same_bool) KIND(double, same_f64) KIND(float, same_f32)
uint32_t kinds_door_sum(const uint32_t *row, usize n, uint32_t *told) { uint32_t s = 0; for (usize i = 0; i < n; i++) s += row[i]; *told = 0; return s; }
void kinds_door_double(int16_t *row, usize n, uint32_t *told) { for (usize i = 0; i < n; i++) row[i] *= 2; *told = 0; }
uint8_t kinds_door_first(const uint8_t *row, usize n, uint32_t *told) { *told = n ? 0 : 2; return n ? row[0] : 0; }
uint8_t kinds_door_pick(const uint8_t *row, usize n, usize at, uint32_t *told) { if (!(at < n)) { *told = 1; return 0; } *told = 0; return row[at]; }
void kinds_door_swap(uint8_t *a, usize n, uint8_t *b, usize m, uint32_t *told) { if (n != m) { *told = 1; return; } for (usize i = 0; i < n; i++) { uint8_t t = a[i]; a[i] = b[i]; b[i] = t; } *told = 0; }
