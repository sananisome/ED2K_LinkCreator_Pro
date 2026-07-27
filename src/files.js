const fs = require('fs');
const path = require('path');

async function collectFiles(entryPaths) {
    const files = [];

    async function collect(entryPath) {
        const stats = await fs.promises.stat(entryPath);
        if (stats.isFile()) {
            files.push({
                path: entryPath,
                name: path.basename(entryPath),
                size: stats.size
            });
            return;
        }
        if (stats.isDirectory()) {
            const entries = await fs.promises.readdir(entryPath, { withFileTypes: true });
            for (const entry of entries) {
                if (entry.isFile() || entry.isDirectory()) {
                    await collect(path.join(entryPath, entry.name));
                }
            }
        }
    }

    for (const entryPath of entryPaths) {
        await collect(entryPath);
    }
    return files;
}

module.exports = { collectFiles };
