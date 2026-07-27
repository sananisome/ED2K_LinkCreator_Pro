const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');
const test = require('node:test');
const { calculateEd2kLink } = require('../src/ed2k');
const { collectFiles } = require('../src/files');
const md4 = require('../src/md4');

test('MD4 matches the RFC 1320 vector', () => {
    assert.equal(md4(Buffer.from('abc')).toString('hex'), 'a448017aaf21d8525fc10ae87aa6729d');
});

test('calculateEd2kLink uses the standard single-block hash', async (t) => {
    const root = await fs.mkdtemp(path.join(os.tmpdir(), 'ed2k-link-'));
    t.after(() => fs.rm(root, { recursive: true, force: true }));

    const filePath = path.join(root, 'sample.bin');
    await fs.writeFile(filePath, 'abc');

    assert.equal(
        await calculateEd2kLink(filePath),
        'ed2k://|file|sample.bin|3|a448017aaf21d8525fc10ae87aa6729d|/'
    );
});

test('collectFiles resolves dropped files and folders to one file list', async (t) => {
    const root = await fs.mkdtemp(path.join(os.tmpdir(), 'ed2k-files-'));
    t.after(() => fs.rm(root, { recursive: true, force: true }));

    const nested = path.join(root, 'nested');
    const first = path.join(root, 'first.bin');
    const second = path.join(nested, 'second.bin');
    await fs.mkdir(nested);
    await fs.writeFile(first, 'a');
    await fs.writeFile(second, 'bc');

    const files = await collectFiles([root]);

    assert.deepEqual(
        files.map(({ path: filePath, name, size }) => [filePath, name, size]).sort(),
        [
            [first, 'first.bin', 1],
            [second, 'second.bin', 2]
        ].sort()
    );
});
