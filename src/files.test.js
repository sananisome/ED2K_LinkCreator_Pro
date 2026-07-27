const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const os = require('node:os');
const path = require('node:path');
const test = require('node:test');
const { collectFiles } = require('./files');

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
