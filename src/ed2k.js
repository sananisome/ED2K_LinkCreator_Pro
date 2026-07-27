/**
 * ed2k.js - ED2K Link Calculator Module for Node.js
 * =================================================
 * Accurately implements eMule / aMule ED2K file hashing standards.
 */

const fs = require('fs');
const path = require('path');
const md4 = require('./md4');

// eDonkey standard part size: 9,500 KiB = 9,728,000 bytes
const PARTSIZE = 9728000;
// Read buffer chunk size for smooth progress updates (512 KB)
const READ_CHUNK_SIZE = 512 * 1024;

/**
 * Calculates ED2K link for a file.
 *
 * @param {string} filePath - Absolute path to file
 * @param {object} options - { upper: boolean, buggy: boolean }
 * @param {function} progressCb - Callback(doneBytes, totalBytes)
 * @returns {Promise<string>} ed2k link
 */
async function calculateEd2kLink(filePath, options = {}, progressCb = null) {
    const { upper = false, buggy = false } = options;
    const name = path.basename(filePath);
    const stats = await fs.promises.stat(filePath);
    const size = stats.size;

    if (size === 0) {
        let digestHex = md4(Buffer.from('')).toString('hex');
        if (upper) digestHex = digestHex.toUpperCase();
        if (progressCb) progressCb(0, 0);
        return `ed2k://|file|${name}|0|${digestHex}|/`;
    }

    const fileHandle = await fs.promises.open(filePath, 'r');
    const blockHashes = [];
    let bytesReadTotal = 0;

    try {
        let currentBlockBuffer = [];
        let currentBlockSize = 0;

        let bytesToReadNext = Math.min(READ_CHUNK_SIZE, PARTSIZE);
        let buffer = Buffer.alloc(bytesToReadNext);

        while (bytesReadTotal < size) {
            const bytesRemainingInBlock = PARTSIZE - currentBlockSize;
            const chunkSize = Math.min(READ_CHUNK_SIZE, bytesRemainingInBlock, size - bytesReadTotal);

            const { bytesRead } = await fileHandle.read(buffer, 0, chunkSize, bytesReadTotal);
            if (bytesRead === 0) break;

            const slice = buffer.subarray(0, bytesRead);
            currentBlockBuffer.push(slice);
            currentBlockSize += bytesRead;
            bytesReadTotal += bytesRead;

            if (progressCb) {
                progressCb(bytesReadTotal, size);
            }

            // Block complete or end of file
            if (currentBlockSize === PARTSIZE || bytesReadTotal === size) {
                const fullBlockBuf = Buffer.concat(currentBlockBuffer);
                blockHashes.push(md4(fullBlockBuf));
                currentBlockBuffer = [];
                currentBlockSize = 0;
            }
        }
    } finally {
        await fileHandle.close();
    }

    let finalDigestBuf;

    if (buggy) {
        // Legacy v1.5 Bug mode: always MD4(concat(block_hashes))
        const concatHashes = Buffer.concat(blockHashes);
        finalDigestBuf = md4(concatHashes);
    } else {
        // Standard eMule / aMule algorithm
        if (blockHashes.length === 1) {
            // Single block: directly use single block MD4
            finalDigestBuf = blockHashes[0];
        } else {
            // Multi block: MD4(concat(block_hashes))
            const concatHashes = Buffer.concat(blockHashes);
            finalDigestBuf = md4(concatHashes);
        }
    }

    let hashHex = finalDigestBuf.toString('hex');
    if (upper) {
        hashHex = hashHex.toUpperCase();
    }

    return `ed2k://|file|${name}|${size}|${hashHex}|/`;
}

module.exports = {
    calculateEd2kLink,
    PARTSIZE
};
