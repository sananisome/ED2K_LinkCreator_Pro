/**
 * md4.js - Pure JavaScript RFC 1320 MD4 Hash Implementation
 * ========================================================
 * High-performance MD4 digest calculation operating directly on Node.js Buffers.
 */

function f(x, y, z) { return (x & y) | (~x & z); }
function g(x, y, z) { return (x & y) | (x & z) | (y & z); }
function h(x, y, z) { return x ^ y ^ z; }
function lrot(n, c) { return (n << c) | (n >>> (32 - c)); }

function md4(buf) {
    const origLen = buf.length;
    const bitLen = origLen * 8;
    const padLen = (origLen % 64 < 56) ? (56 - origLen % 64) : (120 - origLen % 64);
    const totalLen = origLen + padLen + 8;
    const padded = Buffer.alloc(totalLen);

    buf.copy(padded);
    padded[origLen] = 0x80;

    // Write 64-bit original bit length (little-endian)
    padded.writeUInt32LE(bitLen & 0xffffffff, totalLen - 8);
    padded.writeUInt32LE(Math.floor(bitLen / 0x100000000), totalLen - 4);

    let A = 0x67452301;
    let B = 0xefcdab89;
    let C = 0x98badcfe;
    let D = 0x10325476;

    const X = new Uint32Array(16);

    for (let offset = 0; offset < totalLen; offset += 64) {
        for (let i = 0; i < 16; i++) {
            X[i] = padded.readUInt32LE(offset + i * 4);
        }

        const AA = A;
        const BB = B;
        const CC = C;
        const DD = D;

        // Round 1
        A = lrot(A + f(B, C, D) + X[0], 3);
        D = lrot(D + f(A, B, C) + X[1], 7);
        C = lrot(C + f(D, A, B) + X[2], 11);
        B = lrot(B + f(C, D, A) + X[3], 19);
        A = lrot(A + f(B, C, D) + X[4], 3);
        D = lrot(D + f(A, B, C) + X[5], 7);
        C = lrot(C + f(D, A, B) + X[6], 11);
        B = lrot(B + f(C, D, A) + X[7], 19);
        A = lrot(A + f(B, C, D) + X[8], 3);
        D = lrot(D + f(A, B, C) + X[9], 7);
        C = lrot(C + f(D, A, B) + X[10], 11);
        B = lrot(B + f(C, D, A) + X[11], 19);
        A = lrot(A + f(B, C, D) + X[12], 3);
        D = lrot(D + f(A, B, C) + X[13], 7);
        C = lrot(C + f(D, A, B) + X[14], 11);
        B = lrot(B + f(C, D, A) + X[15], 19);

        // Round 2
        A = lrot(A + g(B, C, D) + X[0] + 0x5a827999, 3);
        D = lrot(D + g(A, B, C) + X[4] + 0x5a827999, 5);
        C = lrot(C + g(D, A, B) + X[8] + 0x5a827999, 9);
        B = lrot(B + g(C, D, A) + X[12] + 0x5a827999, 13);
        A = lrot(A + g(B, C, D) + X[1] + 0x5a827999, 3);
        D = lrot(D + g(A, B, C) + X[5] + 0x5a827999, 5);
        C = lrot(C + g(D, A, B) + X[9] + 0x5a827999, 9);
        B = lrot(B + g(C, D, A) + X[13] + 0x5a827999, 13);
        A = lrot(A + g(B, C, D) + X[2] + 0x5a827999, 3);
        D = lrot(D + g(A, B, C) + X[6] + 0x5a827999, 5);
        C = lrot(C + g(D, A, B) + X[10] + 0x5a827999, 9);
        B = lrot(B + g(C, D, A) + X[14] + 0x5a827999, 13);
        A = lrot(A + g(B, C, D) + X[3] + 0x5a827999, 3);
        D = lrot(D + g(A, B, C) + X[7] + 0x5a827999, 5);
        C = lrot(C + g(D, A, B) + X[11] + 0x5a827999, 9);
        B = lrot(B + g(C, D, A) + X[15] + 0x5a827999, 13);

        // Round 3
        A = lrot(A + h(B, C, D) + X[0] + 0x6ed9eba1, 3);
        D = lrot(D + h(A, B, C) + X[8] + 0x6ed9eba1, 9);
        C = lrot(C + h(D, A, B) + X[4] + 0x6ed9eba1, 11);
        B = lrot(B + h(C, D, A) + X[12] + 0x6ed9eba1, 15);
        A = lrot(A + h(B, C, D) + X[2] + 0x6ed9eba1, 3);
        D = lrot(D + h(A, B, C) + X[10] + 0x6ed9eba1, 9);
        C = lrot(C + h(D, A, B) + X[6] + 0x6ed9eba1, 11);
        B = lrot(B + h(C, D, A) + X[14] + 0x6ed9eba1, 15);
        A = lrot(A + h(B, C, D) + X[1] + 0x6ed9eba1, 3);
        D = lrot(D + h(A, B, C) + X[9] + 0x6ed9eba1, 9);
        C = lrot(C + h(D, A, B) + X[5] + 0x6ed9eba1, 11);
        B = lrot(B + h(C, D, A) + X[13] + 0x6ed9eba1, 15);
        A = lrot(A + h(B, C, D) + X[3] + 0x6ed9eba1, 3);
        D = lrot(D + h(A, B, C) + X[11] + 0x6ed9eba1, 9);
        C = lrot(C + h(D, A, B) + X[7] + 0x6ed9eba1, 11);
        B = lrot(B + h(C, D, A) + X[15] + 0x6ed9eba1, 15);

        A = (A + AA) >>> 0;
        B = (B + BB) >>> 0;
        C = (C + CC) >>> 0;
        D = (D + DD) >>> 0;
    }

    const res = Buffer.alloc(16);
    res.writeUInt32LE(A, 0);
    res.writeUInt32LE(B, 4);
    res.writeUInt32LE(C, 8);
    res.writeUInt32LE(D, 12);
    return res;
}

module.exports = md4;
